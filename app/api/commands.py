"""Routes for the commands agents run: Stop on a command's row, marking a judged command seen,
whether a served page can be framed, and a conversation's allow list of rules. No command waits
on a card (0.2.1): the old Run / Reject of one is a clear 410. Changing rules is taken only from
the app's own page."""

import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import AllowedCommand, Command, Conversation, Run
from app.shapes.schemas import AllowedCommandOut, CommandOut, FrameOut
from app.shapes.serialize import allowed_command_out, command_event, command_out
from app.shell.commands import MAX_RULE, rules_here, tidy_rule

router = APIRouter(prefix="/api", tags=["commands"], dependencies=[Depends(require_origin)])

# Where a server's page may send the frame check: this machine only, a few times at most.
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
MOST_REDIRECTS = 5


class RuleIn(BaseModel):
    # The command, as it is to be run; tidied to one space between its words.
    """A command to put on an allow list; tidied to one space between its words."""

    prefix: str = Field(max_length=4 * MAX_RULE)


@router.post(
    "/commands/{command_id}/stop",
    response_model=CommandOut,
    dependencies=[Depends(require_own_origin)],
)
async def stop(command_id: str, request: Request, session: Session = Depends(get_session)):
    """Stop a command that keeps running (a dev server), with every process it started - or
    one an agent runs to its end, alone: its agent is told and goes on (`Foreground`).
    The user's, from the app's own page: answered at once, "killed" follows on its record.
    One a CLI runs with its own tool ends that CLI's turn."""
    command = session.get(Command, command_id)
    if command is None:
        raise HTTPException(404, "command not found")
    runner = request.app.state.runner
    if not runner.commands.stop(command_id) and not (
        command.origin == "cli"
        and command.status in ("approved", "running")
        and runner.stop_cli(command.agent_id)
    ):
        raise HTTPException(409, "this command is not running")
    return command_out(command)


# (async: the bus is the event loop's, not a worker thread's)
@router.post(
    "/commands/{command_id}/seen",
    response_model=CommandOut,
    dependencies=[Depends(require_own_origin)],
)
async def seen(command_id: str, request: Request, session: Session = Depends(get_session)):
    """The user's OK on a command Full auto's judge refused, or one run as with it off as every
    judge was refused for want of room - it leaves Decided for you. (A record of the check of the
    user's words, gone in 0.2.0, kept from before: its "run" too.)"""
    command = session.get(Command, command_id)
    judged = command.judged if command is not None else None
    if command is None or not judged or judged.get("verdict") not in ("run", "refuse", "unasked"):
        raise HTTPException(404, "no command decided for you")
    if judged.get("seen"):
        raise HTTPException(409, "this one is seen already")
    command.judged = {**judged, "seen": True}  # (a new dict: the column sees it changed)
    session.commit()
    request.app.state.bus.emit(
        session.get_one(Run, command.run_id).conversation_id,
        command.run_id,
        "command.updated",
        command_event(command),
    )
    return command_out(command)


@router.get("/commands/{command_id}/frame", response_model=FrameOut)
async def frame(command_id: str, session: Session = Depends(get_session)):
    """Whether the page a command serves lets KOLONİ show it in a frame. Asks only its own
    address on this machine, as its output said it, and where that sends it on this
    machine; None where nothing answers, or it sends elsewhere (nothing is asked there)."""
    command = session.get(Command, command_id)
    if command is None:
        raise HTTPException(404, "command not found")
    if not command.preview_url:
        return {"frameable": None}
    url = httpx.URL(command.preview_url)
    try:
        async with httpx.AsyncClient(timeout=3, follow_redirects=False, trust_env=False) as client:
            for _hop in range(MOST_REDIRECTS + 1):
                async with client.stream("GET", url) as answer:
                    headers = answer.headers
                if not answer.is_redirect:
                    break
                url = url.join(headers["location"])
                if url.scheme != "http" or url.host not in LOOPBACK:
                    return {"frameable": None}
            else:
                return {"frameable": None}
    except httpx.HTTPError:
        return {"frameable": None}
    ancestors = re.search(
        r"frame-ancestors([^;]*)", headers.get("content-security-policy", ""), re.IGNORECASE
    )
    # shortcut: frame-ancestors naming KOLONİ's own address is taken as a no; upgrade if one does.
    refused = "x-frame-options" in headers or (ancestors and "*" not in ancestors[1].split())
    return {"frameable": not refused}


@router.post(
    "/conversations/{conversation_id}/allowed-commands",
    response_model=AllowedCommandOut,
    status_code=201,
    responses={200: {"model": AllowedCommandOut}},
    dependencies=[Depends(require_own_origin)],
)
async def add_rule(
    conversation_id: str,
    body: RuleIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Put a command on a conversation's allow list by hand, as "Always run" does when a
    command is approved: the conversation's own turns then run it without asking. It says
    what may run unasked, so it is taken only from the app's own page. A rule that is
    already there is answered with (200), not made twice."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "conversation not found")
    if conversation.project_id is None:
        raise HTTPException(422, "a chat with no folder runs no command")
    try:
        prefix = tidy_rule(body.prefix)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    there = rules_here(conversation).where(AllowedCommand.prefix == prefix)
    rule = session.scalar(there)
    if rule is None:
        rule = AllowedCommand(
            conversation_id=conversation_id, project_id=conversation.project_id, prefix=prefix
        )
        session.add(rule)
        try:
            session.commit()
        except IntegrityError:  # put there by somebody else just now
            session.rollback()
            rule = session.scalars(there).one()
            response.status_code = 200
        else:
            request.app.state.runner.commands.emit_rules(conversation_id)
    else:
        response.status_code = 200
    return allowed_command_out(rule)


@router.delete(
    "/allowed-commands/{rule_id}", status_code=204, dependencies=[Depends(require_own_origin)]
)
async def remove_rule(rule_id: str, request: Request, session: Session = Depends(get_session)):
    """Take a rule off its conversation's allow list."""
    rule = session.get(AllowedCommand, rule_id)
    if rule is None:
        raise HTTPException(404, "rule not found")
    conversation_id = rule.conversation_id
    session.delete(rule)
    session.commit()
    request.app.state.runner.commands.emit_rules(conversation_id)
    return Response(status_code=204)


# (last: its `{word}` would take every route of a command declared after it)
# What a page from before 0.2.1 hears when it still runs or rejects a command's card.
NO_CARDS = (
    "commands no longer wait on a card (0.2.1): Full auto's judge decides them, and a refused one "
    "says so on its row - ask for it again in your own words; reload the page"
)


@router.post(
    "/commands/{command_id}/{word}",
    dependencies=[Depends(require_own_origin)],
    include_in_schema=False,
)
async def card_gone(command_id: str, word: str):
    """An old page's Run once / Always run / Reject of a command's card: 410, saying why (no
    card waits since 0.2.1). Any other word is no route: 404."""
    del command_id
    if word not in ("approve", "reject"):
        raise HTTPException(404, "Not Found")
    raise HTTPException(410, NO_CARDS)
