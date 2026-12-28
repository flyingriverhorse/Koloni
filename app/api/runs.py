"""Routes for a run (a turn): Stop, sending a message again, writing on the turn's notebook,
approving or rejecting its plan, and what it spent."""

import asyncio
import contextlib
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent import TERMINAL, plan_document
from app.agent.chain import outlived
from app.agent.merge import _recover_agents
from app.agent.words import approved_work
from app.api.conversations import new_turn, project_of, queue_or_start, refuse_above_shown
from app.api.deps import get_session, require_origin, require_own_origin
from app.api.usage import over_budget, spend
from app.db.models import Agent, Attachment, Conversation, Message, Run, now
from app.judge import masking
from app.shapes.schemas import (
    BoardPostIn,
    BoardPostOut,
    PlanApproveIn,
    PlanRejectIn,
    SendIn,
)
from app.shapes.schemas_at_work import PostMessageOut, RunSpentOut
from app.shapes.serialize import agent_out, conversation_out, message_out, run_out
from app.toolbox.tools import ToolError
from app.workspace.views import Refused

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.post("/{run_id}/cancel", status_code=202, dependencies=[Depends(require_origin)])
async def cancel_run(run_id: str, request: Request, session: Session = Depends(get_session)):
    """Stop a turn that has not ended; 409 where it has already finished - saying so where an
    agent of it works on after its answer (its own Stop, or Stop everything, ends that)."""
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    if run.status in TERMINAL:
        why = outlived(session, Run.id == run_id)
        raise HTTPException(409, f"this answer is over; {why}" if why else "run already finished")
    stop(session, request, run)
    return {}


def stop(session: Session, request: Request, run: Run) -> None:
    """The user's Stop on a turn that has not ended (also Stop everything's, `app.api.hold`)."""
    runner = request.app.state.runner
    if run.status != "queued" and runner.cancel(run.id):
        return
    # Never started, or its task is gone (the server restarted): settle it here.
    was_queued = run.status == "queued"
    if was_queued:
        messages = select(Message.id).where(Message.run_id == run.id)
        for file in session.scalars(select(Attachment).where(Attachment.message_id.in_(messages))):
            file.keep_in_project = False
    run.status = "cancelled" if was_queued else "interrupted"
    run.ended_at = now()
    settled = _recover_agents(session, Agent.run_id == run.id)  # (as a restart leaves them)
    session.commit()
    bus = request.app.state.bus
    for agent in settled:
        bus.emit(run.conversation_id, run.id, "agent.updated", agent_out(agent))
    bus.emit(run.conversation_id, run.id, "run.finished", run_out(run))
    if not was_queued:
        runner.start_next(run.conversation_id)


def _over(session: Session, conversation: Conversation, go_on: bool) -> None:
    """Held back as a message's turn is over the budget (`post_message`), unless the user said
    to go on over it - already their word, from the app's own page."""
    if (over := over_budget(session, conversation)) and not go_on:
        raise HTTPException(409, f"KOLONİ is {over}: say to go on over it")


# Sent on the user's word, from the app's own page: an agent's request starts no turn.
@router.post(
    "/{run_id}/send", response_model=PostMessageOut, dependencies=[Depends(require_own_origin)]
)
async def send_again(
    run_id: str,
    request: Request,
    body: SendIn | None = None,
    session: Session = Depends(get_session),
):
    """A message of the user's still queued when KOLONİ restarted, sent now: its turn runs, or
    waits behind one at work, as the newest - nothing is ever sent again by itself."""
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    message = session.scalar(
        select(Message)
        .where(Message.run_id == run.id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )
    if (
        message is None
        or run.status != "interrupted"
        or run.started_at is not None
        or (not run.by_user or run.unattended or run.compare_id is not None)
    ):
        raise HTTPException(409, "only a message of yours that was never sent can be sent")
    conversation = session.get_one(Conversation, run.conversation_id)
    refuse_above_shown(conversation, body.shown_level if body else None)
    _over(session, conversation, bool(body and body.over_budget))
    queue_or_start(session, run)
    # The newest turn: last in the chat, in what its Lead is given and in the queue.
    run.ended_at, run.created_at = None, now()
    message.created_at = conversation.updated_at = run.created_at
    conversation.archived_at = None  # (the user writes in it again: it is back, as on a message)
    session.commit()
    bus = request.app.state.bus
    bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
    bus.emit(run.conversation_id, run.id, "message.created", message_out(message))
    bus.emit(run.conversation_id, None, "conversation.updated", conversation_out(conversation))
    if run.status == "running":
        request.app.state.runner.start(run.id)
    return {"message": message_out(message), "run": run_out(run)}


@router.post(
    "/{run_id}/notes",
    response_model=BoardPostOut,
    status_code=201,
    dependencies=[Depends(require_own_origin)],  # (every agent at work reads it as the user's)
)
async def write_note(
    run_id: str, body: BoardPostIn, request: Request, session: Session = Depends(get_session)
):
    """The user writes on a turn's shared notebook; every agent at work reads it."""
    if session.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")
    text = body.content.strip()
    if not text:
        raise HTTPException(422, "the note is empty")
    try:
        note = request.app.state.runner.note_from_user(run_id, text)
    except ToolError as exc:
        raise HTTPException(422, str(exc)) from None
    if isinstance(note, str):
        raise HTTPException(409, note)
    return note


def typed_of(session, run_id: str) -> str:
    """What the user typed for a turn - the one source of "the request" an approved plan's work
    reads: where KOLONİ or the page wrote the turn's message around the user's words, those words
    alone (`Message.typed`, set by the path that built it); else the message itself where it is the
    user's own from the app's page (`Run.by_user`); else nothing - a trigger's, a task's, a night's,
    an agent's words are never taken for the user's."""
    first = session.scalar(
        select(Message)
        .where(Message.run_id == run_id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )
    if first is None or first.typed is not None:
        return first.typed if first is not None else ""
    run = session.get(Run, run_id)
    return first.content if run is not None and run.by_user else ""


def later_turn(session: Session, run: Run) -> bool:
    """Whether a turn of `run`'s chat was started after it: its plan's work is not started then."""
    newest = session.scalar(
        select(Run.id)
        .where(Run.conversation_id == run.conversation_id)
        .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        .limit(1)
    )
    return newest != run.id


def start_work(session: Session, run: Run, plan: str, document: str | None) -> tuple[Run, Message]:
    """An approved plan's work (`approve_plan`): `run`'s plan approved as `plan`, and the work in a
    new turn of the same topic that carries it, with its `document`'s full path - running, or
    queued behind a turn not over. Not committed."""
    proposed = run.plan or {}
    wrote = proposed.get("of") or run.id  # (the turn that wrote it: `_plan_goes_on`)
    run.plan = {**proposed, "text": plan, "status": "approved"}  # (a new dict: JSON is saved so)
    # (the user's click: it takes work in as a plain chat's turn - never their word, `by_user`)
    told = approved_work(plan, bool(proposed.get("design")), document)
    work, message = new_turn(session, run.conversation_id, run.topic_id, told, users_click=True)
    message.typed = typed_of(session, wrote)  # (the plan is the agent's; the request, the user's)
    asked = session.scalar(
        select(Message)
        .where(Message.run_id == wrote, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    )  # (what of the request they pasted, as the page marked it, is never their word: `push_words`)
    message.pasted = asked.pasted if asked is not None else None
    session.get_one(Conversation, run.conversation_id).updated_at = now()  # (activity, as ever)
    return work, message


def _proposed(session: Session, run_id: str) -> Run:
    """The turn whose plan waits for a decision, or 404 / 409."""
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    if not run.plan or run.plan["status"] != "proposed":
        raise HTTPException(409, "this answer has no plan waiting for a decision")
    return run


def _may_approve(session: Session, run_id: str, body: PlanApproveIn) -> tuple[Run, Conversation]:
    """The turn whose plan can be approved now, and its chat; else 404 / 409."""
    run = _proposed(session, run_id)
    if later_turn(session, run):
        # The user wrote again instead: the work of an older plan would run beside, or
        # after, what came of that. It can still be turned down.
        raise HTTPException(
            409, "a later answer has started since this plan; reject it or ask again"
        )
    conversation = session.get_one(Conversation, run.conversation_id)
    refuse_above_shown(conversation, body.shown_level)
    # The work spends as a message's turn does: held back the same way, the plan still
    # proposed.
    _over(session, conversation, body.over_budget)
    return run, conversation


# The decision is the user's, from the app's own page: an agent's command against the
# app's address neither starts the work nor turns it down.
@router.post("/{run_id}/plan/approve", dependencies=[Depends(require_own_origin)])
async def approve_plan(
    run_id: str, body: PlanApproveIn, request: Request, session: Session = Depends(get_session)
):
    """The plan, as it was or as the user edited it, is approved: it is kept as a document of the
    project (`plan_document`), and the work starts in a new turn of the same topic that carries
    it, with the conversation's own model and tools."""
    run, conversation = _may_approve(session, run_id, body)
    runner, proposed = request.app.state.runner, run.plan or {}  # (never empty: `_proposed`)
    plan = (body.text or "").strip() or proposed["text"]
    project = project_of(session, conversation)
    path, line, root = None, None, project.root_path if project else ""
    if root:
        name, design = proposed.get("name"), proposed.get("design")
        name = name or typed_of(session, proposed.get("of") or run_id)
        session.rollback()  # (nothing read is held while the file is written)
        path, line = await asyncio.to_thread(
            plan_document.written, root, plan, name, bool(design), runner.given_spellings()
        )
    try:
        if root:  # (a second click, a Reject or a message may have come meanwhile)
            run, conversation = _may_approve(session, run_id, body)
        document = str(Path(root) / path) if path else None
        work, message = start_work(session, run, plan, document)
        session.commit()
    except Exception:
        if path:  # (no work started: no document of it stays)
            with contextlib.suppress(Refused, OSError):
                await asyncio.to_thread(plan_document.take_back, root, path)
        raise
    bus = request.app.state.bus
    bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
    bus.emit(run.conversation_id, work.id, "run.started", run_out(work))
    bus.emit(run.conversation_id, work.id, "message.created", message_out(message))
    bus.emit(run.conversation_id, None, "conversation.updated", conversation_out(conversation))
    if line:
        runner._koloni_line(run.conversation_id, work.id, line)
    if work.status == "running":
        runner.start(work.id)
    return {"run_id": work.id}


@router.post("/{run_id}/plan/reject", dependencies=[Depends(require_own_origin)])
async def reject_plan(
    run_id: str, body: PlanRejectIn, request: Request, session: Session = Depends(get_session)
):
    """The plan is turned down, with why if the user said: nothing more runs of it, and the chat's
    next answer is told (`PlanningMixin._plans_refused`). Reports that waited while it did are read
    now."""
    run = _proposed(session, run_id)
    # (on record without its secrets: those given on a card are known for their answer alone)
    why = masking.masked(body.why or "", request.app.state.runner.given_spellings()) or None
    said = {"status": "rejected", "why": why, "decided_at": now().isoformat()}
    run.plan = {**(run.plan or {}), **said}
    session.commit()
    request.app.state.bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
    request.app.state.runner.plan_rejected(run.id)
    return {}


@router.get("/{run_id}/spent", response_model=RunSpentOut)
def run_spent(run_id: str, session: Session = Depends(get_session)):
    """What the turn cost so far, for the line over its chat (`usage.spend`): None where
    nothing of it is priced - never a made-up zero; at least where a part of it is not."""
    if session.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")
    found = spend(session, [Run.id == run_id])
    unpriced = bool(found["unpriced_runs"])
    priced = found["spent"] is not None and not (unpriced and not found["spent"])
    return {
        "spent": found["spent"] if priced else None,
        "currency": found["currency"] if priced else None,
        "at_least": priced and (found["at_least"] or unpriced),
    }
