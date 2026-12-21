"""Routes for the sites the agents' browsers open, and their Ask first marks (0.2.1: no web card -
an old page's answer to one is a clear 410). All of it is the user's to say, from the app's own
page: a request that does not say where it is from - a command an agent runs - is not the user."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.db.models import AllowedWeb, Conversation, Project
from app.shapes.schemas import AllowedHostIn, AllowedWebOut, AskFirstIn
from app.shell.commands import new_web_rule, web_rules_here
from app.toolbox import browser

# What goes out of this machine unasked is the user's to say, from the app's own page: a
# request that does not say where it is from - a command an agent runs - is not the user.
router = APIRouter(prefix="/api", tags=["web requests"], dependencies=[Depends(require_own_origin)])
# What a page from before 0.2.1 hears when it still answers a web request's card.
NO_WEB_CARDS = (
    "web requests and actions on a site's page no longer wait on a card (0.2.1): Full auto's judge "
    "decides them, and a refused one says so on its row - ask for it again in your own words; "
    "reload the page"
)
# ...and when it adds a rule to GET from a host: a bare GET was never asked (0.2.1).
NO_HOST_RULES = (
    "a GET from a host needs no rule: a bare GET or HEAD goes without asking, and anything that "
    "sends is judged (0.2.1); reload the page"
)


@router.post("/web-requests/{request_id}/{word}", include_in_schema=False)
async def card_gone(request_id: str, word: str):
    """An old page's yes or no on a web request's card: 410, saying why (no card waits since
    0.2.1). Any other word is no route: 404."""
    del request_id
    if word not in ("approve", "reject"):
        raise HTTPException(404, "Not Found")
    raise HTTPException(410, NO_WEB_CARDS)


def _site_named(written: str) -> str:
    """A site's host, judged as `browser.site_of` judges it when an agent opens it: refused,
    with why, for this machine, its network, a name of one word."""
    address = written if "://" in written else f"https://{written}"
    try:
        host = browser.site_of(address)
    except browser.BrowserError as exc:
        raise HTTPException(422, str(exc).removesuffix(f"; {browser.NOT_HERE}")) from None
    if host is None:
        raise HTTPException(422, f"{written}: not a site out on the internet (http or https)")
    if len(host) > 253:  # (what a name can be, and the column holds)
        raise HTTPException(422, "a site's name is at most 253 characters")
    return host


def _keep(
    request: Request,
    session: Session,
    found: AllowedWeb | None,
    make: Callable[[], AllowedWeb],
    mark: bool,
) -> AllowedWeb:
    """The rule asked for: `found` as it is - marked Ask first if that is asked - or `make()`."""
    rule = found or make()
    if found is None or mark and not found.ask_first:
        rule.ask_first = bool(rule.ask_first) or mark  # pyrefly: ignore[unnecessary-type-conversion]  # (None till flushed)
        session.add(rule)
        session.commit()
        request.app.state.runner.emit_web_rules(rule.conversation_id, rule.project_id)
    return rule


@router.post("/conversations/{conversation_id}/allowed-web", response_model=AllowedWebOut)
async def allow_host(
    conversation_id: str,
    body: AllowedHostIn,
    request: Request,
    session: Session = Depends(get_session),
):
    """A site the agents' browsers open (`kind` "page"), in every chat of the project - its bare
    name, whatever the scheme or port, marked Ask first if `ask_first`; one that is already there
    stays the one rule it was. A host to GET from (`kind` "host") is no rule since 0.2.1: 410."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "conversation not found")
    if body.kind != "page":
        raise HTTPException(410, NO_HOST_RULES)
    host = _site_named(body.host.strip())
    found = session.scalar(
        web_rules_here(conversation).where(AllowedWeb.kind == body.kind, AllowedWeb.host == host)
    )
    return _keep(
        request,
        session,
        found,
        lambda: new_web_rule(conversation, body.kind, host),
        body.ask_first,
    )


@router.post("/projects/{project_id}/sites", response_model=AllowedWebOut)
async def add_site(
    project_id: str, body: AllowedHostIn, request: Request, session: Session = Depends(get_session)
):
    """A site the project's agents' browsers open, added on the Project page as "Allow this
    site" on a card adds it; `kind` is not read (a site)."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    host = _site_named(body.host.strip())
    found = session.scalar(
        select(AllowedWeb).where(
            AllowedWeb.project_id == project_id, AllowedWeb.kind == "page", AllowedWeb.host == host
        )
    )
    return _keep(
        request,
        session,
        found,
        lambda: AllowedWeb(project_id=project_id, kind="page", host=host),
        body.ask_first,
    )


@router.patch("/allowed-web/{rule_id}", response_model=AllowedWebOut)
async def ask_first(
    rule_id: str,
    body: AskFirstIn,
    request: Request,
    session: Session = Depends(get_session),
):
    """Mark a site Ask first, or take the mark off: a marked site is put to Full auto's judge
    every time an agent opens it (0.2.1's k-ag-kartsiz: no card)."""
    rule = session.get(AllowedWeb, rule_id)
    if rule is None or rule.kind != "page":
        raise HTTPException(404, "site not found")
    rule.ask_first = body.ask_first
    session.commit()
    request.app.state.runner.emit_web_rules(rule.conversation_id, rule.project_id)
    return rule


@router.delete("/allowed-web/{rule_id}", status_code=204)
async def remove_rule(rule_id: str, request: Request, session: Session = Depends(get_session)):
    """Take back a "search without asking" or "GET from this host" of a conversation, or a
    site of a project."""
    rule = session.get(AllowedWeb, rule_id)
    if rule is None:
        raise HTTPException(404, "rule not found")
    held_by = rule.conversation_id, rule.project_id
    session.delete(rule)
    session.commit()
    request.app.state.runner.emit_web_rules(*held_by)
    return Response(status_code=204)
