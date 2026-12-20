"""Routes for the commands agents ask to run: the user's Run once, Always run, Reject and
Stop on a command's card, marking a judged command seen, whether a served page can be framed,
and a conversation's allow list of rules.
Deciding and changing rules are taken only from the app's own page."""

import asyncio
import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import AllowedCommand, Command, Conversation, Run, now
from app.shapes.schemas import AllowedCommandOut, CommandOut, FrameOut
from app.shapes.serialize import allowed_command_out, command_event, command_out
from app.shell.commands import MAX_RULE, rules_here, tidy_rule

router = APIRouter(prefix="/api", tags=["commands"], dependencies=[Depends(require_origin)])

DECISION_TIMEOUT = 5.0
# Where a server's page may send the frame check: this machine only, a few times at most.
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
MOST_REDIRECTS = 5


class ApproveIn(BaseModel):
    # Also add this command's prefix to the conversation's allow list.
    """The user's way of approving a command's card.
    `remember` also adds the command's prefix to the conversation's allow list. `disposable` also
    allows such deletes in every project from now on: only on a delete KOLONİ found disposable,
    and with no rule. `remember_line` also never asks about this line again in this project
    ("Don't ask about this line again here"): only on Full auto's judge's own card, and with no
    rule."""

    remember: bool = False
    # Also allow such deletes in every project from now on (the app's) -
    # only on a delete KOLONİ found disposable, and with no rule.
    disposable: bool = False
    # Full auto's judge: also never ask about this line again in this project ("Don't ask about
    # this line again here") - only on the judge's own card, and with no rule.
    remember_line: bool = False


class RuleIn(BaseModel):
    # The command, as it is to be run; tidied to one space between its words.
    """A command to put on an allow list; tidied to one space between its words."""

    prefix: str = Field(max_length=4 * MAX_RULE)


async def _decide(
    command_id: str, decision: str, request: Request, session: Session, line: bool = False
) -> dict:
    """Pass the user's decision on a command to the runner and answer once the agent task has
    acted on it (5 s at most). 404 for an unknown command; 409 if it is no longer waiting."""
    command = session.get(Command, command_id)
    if command is None:
        raise HTTPException(404, "command not found")
    runner = request.app.state.runner
    # (a card decided on record - closed with its turn - is decided once: no later yes runs it)
    if command.status != "proposed" or not runner.commands.decide(command_id, decision):
        raise HTTPException(409, "this command is no longer waiting for a decision")
    if decision != "reject":  # (Full auto's judge: its line, not asked again - `line`: here)
        runner._risk_approved(command_id, line)
    # (What is measured: the user's answer from the app's own page - a turn that ends with the card
    # open, or KOLONİ's own no, is none.)
    command.decided_at = now()
    session.commit()
    # The agent task acts on the decision; answer once it has.
    deadline = asyncio.get_running_loop().time() + DECISION_TIMEOUT
    while True:
        await asyncio.sleep(0.01)
        session.refresh(command)
        if command.status != "proposed" or asyncio.get_running_loop().time() > deadline:
            return command_out(command)


@router.post(
    "/commands/{command_id}/approve",
    response_model=CommandOut,
    dependencies=[Depends(require_own_origin)],
)  # (and "always": a rule)
async def approve(
    command_id: str, body: ApproveIn, request: Request, session: Session = Depends(get_session)
):
    """Run a command that waits on the user's card: once, as an Always run rule (`remember`),
    or as a delete KOLONİ found disposable (`disposable`); `remember_line` also keeps Full auto's
    judge from asking about the line again in this project. 422 for `disposable` unless KOLONİ
    found the delete disposable and no rule is asked for; 422 for `remember_line` unless the card
    is Full auto's judge's and no rule or `disposable` is asked for; 409 for `remember` on a
    judge's card: it keeps no rule (Run once, or Reject)."""
    if (
        body.disposable
        and (command := session.get(Command, command_id)) is not None
        and (body.remember or not command.disposable)
    ):
        raise HTTPException(
            422, "only a delete KOLONİ found disposable allows such deletes, and with no rule"
        )
    if body.remember_line and (
        body.remember
        or body.disposable
        or (command := session.get(Command, command_id)) is None
        or command.asked_reason != "judge"
    ):
        raise HTTPException(
            422, "only a card of Full auto's judge keeps its line, and with no rule"
        )
    # (Always there would make a line the judge found risky a rule of yours, never judged again)
    if (
        body.remember
        and (command := session.get(Command, command_id)) is not None
        and command.asked_reason == "judge"
    ):
        raise HTTPException(409, "a card of Full auto's judge keeps no rule: Run once, or Reject")
    decision = "disposable" if body.disposable else "always" if body.remember else "once"
    return await _decide(command_id, decision, request, session, body.remember_line)


@router.post(
    "/commands/{command_id}/reject",
    response_model=CommandOut,
    dependencies=[Depends(require_own_origin)],
)
async def reject(command_id: str, request: Request, session: Session = Depends(get_session)):
    """Reject a command that waits on the user's card."""
    return await _decide(command_id, "reject", request, session)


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
