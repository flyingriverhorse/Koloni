"""Routes for the commands agents run: Stop on a command's row, marking a judged command seen,
whether a served page can be framed. No command waits on a card (0.2.1): the old Run / Reject of
one is a clear 410, and so is an old page's Remove of an "Always run" rule (gone in 0.2.1)."""

import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Command, Run
from app.shapes.schemas import CommandOut, FrameOut
from app.shapes.serialize import command_event, command_out

router = APIRouter(prefix="/api", tags=["commands"], dependencies=[Depends(require_origin)])

# Where a server's page may send the frame check: this machine only, a few times at most.
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
MOST_REDIRECTS = 5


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


# What a page from before 0.2.1 hears when it removes an "Always run" rule (all of them dropped).
NO_RULES = (
    'the "Always run" rules are gone (0.2.1): a command one covered is read like any other, '
    "Full auto's judge looking at it unless it is ordinary; reload the page"
)


@router.delete(
    "/allowed-commands/{rule_id}",
    dependencies=[Depends(require_own_origin)],
    include_in_schema=False,
)
async def rule_gone(rule_id: str):
    """An old page's Remove of an "Always run" rule: 410, saying why."""
    del rule_id
    raise HTTPException(410, NO_RULES)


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
