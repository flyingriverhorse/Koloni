"""What the web says of the user's models (`app.memory.models_md`): shown on the Models page, looked
up on their click alone, with Stop and Undo, and theirs to edit. The plan with the most left pays;
a key paid per token never does."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import memory as kept
from app.api.deps import get_session, require_own_origin
from app.api.usage import over_limit, over_month
from app.db.models import Provider
from app.db.settings_models import app_settings
from app.llm import own_models
from app.llm.limits import at_limit
from app.llm.model_client import ModelUnavailable
from app.llm.model_native import CodexSessionClient
from app.llm.plan_left import _known, _reading, _whole
from app.llm.providers import (
    ask_own,
    down_now,
    fast_model,
    list_providers,
    mode_of,
    search_clients,
)
from app.memory import models_md
from app.teams.roles import shown_name
from app.teams.team import guide
from app.toolbox import web

router = APIRouter(prefix="/api/models/web", tags=["models"])
OWN = [Depends(require_own_origin)]

NO_PLAN = "Research needs a plan. A key paid per token is never used for it."
# (A CLI may be signed in with a key of its own: only one that has said what is left of its plan is
# known to be on one.)
NOT_READ = "Research is paid by a plan, and none was read lately: press Read now on one."
USED_UP = "Research waits: every plan is at its limit now."
NOT_NOW = "Research waits: no plan can run now. Its frame says why."
NO_MODELS = "No model is open to agents."
SPENT = "{}'s plan is at its limit"
CLIS = ("claude_cli", "codex_cli", "copilot_cli")  # (agy is not: it cannot be held to no tools)


class PlanSpent(Exception):
    """The payer's plan reached its limit while a research was at work."""


@dataclass
class Research:
    """The research at work, or the last one's end, since the app started."""

    payer: str
    names: list[str]
    at: int = 0
    task: asyncio.Task | None = field(default=None, repr=False)
    error: str | None = None
    missed: int = 0
    kept: int = 0  # how many it looked up, each in the file
    left: list[str] = field(default_factory=list)  # whose turn did not come, where it stopped
    # Undo's file is of before it, or of before the one it goes on with.
    backed: bool = False
    goes_on: bool = False  # it looks up what the last one left

    def stopped(self, why: str, silent: Iterable[str] = ()) -> None:
        """It ended before its end: how is said, and what is left is noted, `silent` with it."""
        left = [one for at, one in enumerate(self.names) if at >= self.at or one in silent]
        # (One that left all it began with is no beginning: the next is the full one.)
        self.left = left if self.goes_on or left != self.names else []
        why = why.rstrip(".")
        self.error = f"It stopped, and nothing was changed: {why}."
        if self.kept:
            self.error = (
                f"It looked up {self.kept} of {len(self.names)} models and stopped: {why}. "
                "What it found is kept."
            )


class WebSays(BaseModel):
    name: str
    day: str
    # None: nothing was found.
    text: str | None
    version: str | None
    sources: list[str]
    # The user changed the entry: a research leaves it.
    yours: bool


class Researching(BaseModel):
    name: str
    at: int
    of: int
    payer: str


class ModelsWeb(BaseModel):
    says: list[WebSays]
    # How many models a research would look up, and whose plan would pay; or why it cannot start.
    models: int
    # How many of them the last research left as it stopped: another can look up these alone.
    rest: int
    payer: str | None
    why_not: str | None
    running: Researching | None
    # How the last one ended: why it failed, or how many models the search gave no answer for.
    error: str | None
    missed: int
    undo: bool


class ModelsFile(BaseModel):
    text: str


class ModelsFileIn(BaseModel):
    text: str = Field(max_length=models_md.MOST_FILE)
    # The text the page opened: another one there now is not written over.
    was: str = Field(max_length=models_md.MOST_FILE * 2)


def _root(request: Request) -> Path:
    return request.app.state.settings.runtime_root


def _last(request: Request) -> Research | None:
    """The research at work or the last one; None once the user took all it kept out of the file."""
    last: Research | None = getattr(request.app.state, "models_research", None)
    if last and last.backed and last.task and last.task.done():
        return last if models_md.says(models_md.load(_root(request))) else None
    return last


def _running(request: Request) -> Research | None:
    last = _last(request)
    return last if last and last.task and not last.task.done() else None


def _models(session: Session) -> list[tuple[str, str]]:
    """The models agents may use, each name once, with the model its alias runs ("": no alias)."""
    providers = {one.id: one for one in list_providers(session)}
    found: dict[str, str] = {}
    for entry in guide(providers.values()):
        provider = providers[entry.provider_id]
        # (One with no list is open with its own default.)
        for name in [name for name, _note in entry.models] or [entry.default]:
            if name is None:
                continue
            runs = (own_models.row_of(provider, name) or {}).get("resolved")
            found[name] = found.get(name) or (runs if runs and runs != name else "")
    return list(found.items())


def _rest(last: Research | None, models: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Those of `models` that the last research left."""
    return [one for one in models if last and one[0] in last.left]


def payer(session: Session) -> tuple[Provider, str]:
    """The plan that pays, and the model of it that sums up: of the plans whose use is known now,
    the one with the most left, on its fast model. ValueError says why there is none."""
    clis = [
        one
        for one in list_providers(session)
        if one.kind in CLIS and not one.base_url and one.enabled is not False
    ]
    if not clis:
        raise ValueError(NO_PLAN)
    now = datetime.now(UTC)
    read = [(one, reading) for one in clis if (reading := _reading(session, one, now))]
    plans = [(one, reading) for one, reading in read if reading.get("windows")]
    if not plans:
        raise ValueError(NOT_READ)
    # (At its limit it may go on with credits, which are money.)
    room = [(one, reading) for one, reading in plans if not at_limit(reading)]
    if not room:
        raise ValueError(USED_UP)
    # (One not known now may be past its limit, on credits.)
    use = [
        (one, max(used))
        for one, reading in room
        if (used := [w["used_percent"] for w in _known(reading, now) if _whole(w)])
    ]
    if not use:
        raise ValueError(NOT_READ)
    down, can = down_now(session), []
    for one, used in use:
        model = fast_model(one)
        if model is None or one.id in down or over_limit(session, one):
            continue
        can.append((100 - used, one, model))
    if not can:
        raise ValueError(NOT_NOW)
    _left, provider, model = max(can, key=lambda one: one[0])  # (the user's order, at equal)
    return provider, model


def _still_pays(factory, provider_id: str, name: str) -> None:
    """`PlanSpent` where the payer's plan, as last read, is at its limit now: what comes after it
    is credits."""
    with factory() as session:
        provider = session.get(Provider, provider_id)
        if provider and at_limit(_reading(session, provider, datetime.now(UTC))):
            raise PlanSpent(SPENT.format(name))


def _may(session: Session, root: Path) -> tuple[Provider, str, list[tuple[str, str]]]:
    """Who pays, its model, and the models to look up; ValueError says why not now."""
    provider, model = payer(session)
    if not (models := _models(session)):
        raise ValueError(NO_MODELS)
    if over := over_month(session):
        raise ValueError(f"Research waits: KOLONİ is {over}.")
    models_md.to_write(root)
    return provider, model, models


def _state(request: Request, session: Session) -> dict:
    root, last, running = _root(request), _last(request), _running(request)
    paid, why, models = None, None, _models(session)
    try:
        paid = shown_name(_may(session, root)[0].name)
    except ValueError as exc:
        why = str(exc)
    return {
        "says": [
            {
                "name": one.name,
                "day": one.day,
                "text": one.text,
                "version": one.version,
                "sources": list(one.sources),
                "yours": one.yours,
            }
            for one in models_md.says(models_md.load(root)).values()
        ],
        "models": len(models),
        "rest": len(_rest(last, models)),
        "payer": paid,
        "why_not": why,
        "running": running
        and {
            "name": running.names[running.at],
            "at": running.at + 1,
            "of": len(running.names),
            "payer": running.payer,
        },
        "error": last.error if last else None,
        "missed": last.missed if last else 0,
        "undo": (root / models_md.BEFORE).is_file(),
    }


@router.get("", response_model=ModelsWeb)
async def read_web(request: Request, session: Session = Depends(get_session)):
    """What the web says of each model as kept, and how a research stands."""
    return _state(request, session)


@router.get("/file", response_model=ModelsFile)
async def read_file(request: Request):
    """The whole of `models.md`."""
    return {"text": models_md.load(_root(request))}


@router.put("/file", response_model=ModelsFile, dependencies=OWN)
async def write_file(body: ModelsFileIn, request: Request):
    """The user's own edit of `models.md`; 409 where it changed since the page opened it, or
    is in an encoding that would lose letters."""
    root = _root(request)
    try:
        now = models_md.to_write(root)
    except models_md.NotWritten as exc:
        raise HTTPException(409, str(exc)) from None
    if now != body.was:
        raise HTTPException(409, "it changed since you opened it: open it again")
    models_md.save(root, body.text)
    return {"text": models_md.load(root)}


@router.post("/undo", response_model=ModelsWeb, dependencies=OWN)
async def undo(request: Request, session: Session = Depends(get_session)):
    """The file as it was before the last research."""
    if _running(request):
        raise HTTPException(409, "a research is at work: stop it first")
    if not (_root(request) / models_md.BEFORE).is_file():
        raise HTTPException(409, "there is nothing to undo")
    models_md.undo(_root(request))
    request.app.state.models_research = None  # (how it ended is no longer so)
    return _state(request, session)


@router.post("/stop", response_model=ModelsWeb, dependencies=OWN)
async def stop(request: Request, session: Session = Depends(get_session)):
    """End the research at work: what it looked up until now is kept."""
    if running := _running(request):
        assert running.task is not None
        running.task.cancel()
        await asyncio.wait([running.task])
    return _state(request, session)


def _search(factory, session: Session, provider: Provider) -> models_md.Search:
    """The web search a research makes: the user's own way first (SearXNG, the built-in one), and
    where a CLI searches, the payer's alone."""
    own, only, name = app_settings(session), provider.id, shown_name(provider.name)
    url, order = own.search_url, own.search_order
    # (A search runs on the user's own sign-in: one of another account would not be the payer's.)
    apart = (provider.options or {}).get("sign_in") == "koloni"

    async def by_payer(query: str) -> tuple[str, list[dict]] | None:
        for one in [] if apart else search_clients(factory, only=only):
            return name, await one.search(query)
        return None

    async def search(query: str) -> list[dict]:
        return (await web.results(query, url, order, paid=False, cli=by_payer))[1]

    return search


def _ask(request: Request, session: Session, provider: Provider, model: str) -> models_md.Ask:
    """One question to the payer's `model`, with no tools, on record as KOLONİ's own."""
    factory = request.app.state.session_factory
    client = request.app.state.providers.client(provider, model)
    # (Its session's sandbox lets it write in its own folder; a step's is read-only. And a step says
    # nothing of its plan: that is read after each answer, with no model called - `_still_pays`.)
    if silent := isinstance(client, CodexSessionClient):
        client = client.talker()
    asked, payer_id = (provider.name, mode_of(provider)), provider.id
    write_in = kept.write_in(session, models_md.KEPT)

    async def ask(messages: list[dict]) -> str:
        first, *rest = messages
        if write_in:
            first = {**first, "content": f"{first['content']}\n\n{write_in}"}
        said = (await ask_own(factory, asked, client, model, [first, *rest]))[0]
        if silent:
            with factory() as session:
                payer = session.get(Provider, payer_id)
                reading = payer and request.app.state.providers.limits.refresh(payer, now=True)
            if reading:
                await asyncio.shield(reading)
        return said

    return ask


@router.post("/research", response_model=ModelsWeb, dependencies=OWN)
async def start(request: Request, rest: bool = False, session: Session = Depends(get_session)):
    """Look the models up, in the background: the page reads how it goes. What it asks a model is on
    Usage as "KOLONİ itself". With `rest`, only those the last one left."""
    if _running(request):
        raise HTTPException(409, "a research is at work already")
    root = _root(request)
    try:
        provider, model, models = _may(session, root)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    last = _last(request)
    if rest and not (models := _rest(last, models)):
        # (Pressed on a page older than a restart or an Undo: it gets the button of now.)
        return _state(request, session)
    name, key = shown_name(provider.name), provider.api_key
    factory, payer_id = request.app.state.session_factory, provider.id
    search = _search(factory, session, provider)
    ask = _ask(request, session, provider, model)
    research = Research(name, [one for one, _runs in models], goes_on=rest)
    research.backed = rest and last is not None and last.backed

    def on_model(at: int) -> None:
        research.at = at
        _still_pays(factory, payer_id, name)

    def on_kept() -> None:
        research.kept += 1
        research.backed = True

    async def run() -> None:
        day = datetime.now().astimezone().date().isoformat()
        try:
            research.missed = await models_md.research(
                root, models, day, search, ask, on_model, on_kept, research.backed
            )
        except asyncio.CancelledError:
            research.stopped("you pressed Stop")
            raise
        except models_md.NoAnswer as exc:
            research.stopped(str(exc), exc.names)
        except (web.WebError, PlanSpent, models_md.NotWritten) as exc:
            research.stopped(str(exc))
        except ModelUnavailable as exc:
            reason = str(exc).replace(key, "[key]") if key else str(exc)
            research.stopped(f"{name} isn't answering ({reason})")
        except Exception as exc:  # (its kind only: nothing of what was read is repeated)
            research.stopped(f"an error of KOLONİ's own ({type(exc).__name__})")

    research.task = asyncio.get_running_loop().create_task(run())
    request.app.state.models_research = research
    return _state(request, session)
