"""Routes for a run (a turn): Stop, sending a message again,
approving or rejecting its plan, and what it spent."""

import asyncio
import contextlib
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent import TERMINAL, AgentRunner, plan_document
from app.agent.chain import outlived
from app.agent.merge import _recover_agents
from app.agent.words import approved_work
from app.api.conversations import (
    _asked_first,
    new_turn,
    on_its_own,
    project_of,
    queue_or_start,
    refuse_above_shown,
)
from app.api.deps import get_session, require_origin, require_own_origin
from app.api.usage import over_budget, spend
from app.db.models import Agent, Conversation, Message, Run, now
from app.judge import masking
from app.shapes.schemas import (
    PlanApproveIn,
    PlanRejectIn,
    SendIn,
)
from app.shapes.schemas_at_work import PostMessageOut, RunSpentOut
from app.shapes.serialize import agent_out, conversation_out, message_out, run_out
from app.stops import to_its_end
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
    if was_queued := run.status == "queued":
        run.woken_by = None  # (taken out of the queue, it is no answer of the work it waited for)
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
        or (not run.by_user or run.unattended)
    ):
        raise HTTPException(409, "only a message of yours that was never sent can be sent")
    conversation = session.get_one(Conversation, run.conversation_id)
    refuse_above_shown(conversation, body.shown_level if body else None)
    _over(session, conversation, bool(body and body.over_budget))
    on_its_own(session, run)  # (the work it was to go into ended with the restart...)
    joined = request.app.state.runner.work_joined(session, conversation.id, run.topic_id)
    if joined and not _asked_first(message.content):  # (...and goes on with this, if cut short)
        run.woken_by, run.plan_turn = joined, False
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


def typed_of(session, run_id: str) -> str:
    """What the user typed for a turn - the one source of "the request" an approved plan's work
    reads: where KOLONİ or the page wrote the turn's message around the user's words, those words
    alone (`Message.typed`, set by the path that built it); else the message itself where it is the
    user's own from the app's page (`Run.by_user`); else nothing - a trigger's, a task's,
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
    """An approved plan's work (`approved`): `run`'s plan approved as `plan`, and the work in a
    new turn of the same topic that carries it, with its `document`'s full path - running, or
    queued behind a turn not over. Not committed."""
    proposed = run.plan or {}
    wrote = proposed.get("of") or run.id  # (the turn that wrote it: `_plan_goes_on`)
    # (a new dict: JSON is saved so. `proposed`: as its card had it, to tell which steps are still
    # those: `plan_list.as_proposed`)
    was = {"proposed": proposed.get("text")}
    run.plan = {**proposed, **was, "text": plan, "status": "approved"}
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


async def _taken_back(root: str, writing: asyncio.Future) -> None:
    """No work started: no document of it stays, once it is written."""
    path, _line = await writing
    if path:
        with contextlib.suppress(Refused, OSError):
            await asyncio.to_thread(plan_document.take_back, root, path)


# The decision is the user's, from the app's own page: an agent's command against the
# app's address neither starts the work nor turns it down.
@router.post("/{run_id}/plan/approve", dependencies=[Depends(require_own_origin)])
async def approve_plan(
    run_id: str, body: PlanApproveIn, request: Request, session: Session = Depends(get_session)
):
    """The plan, as it was or as the user edited it, is approved (`approved`)."""
    return {"run_id": await approved(request.app.state.runner, session, run_id, body)}


async def approved(
    runner: AgentRunner,
    session: Session,
    run_id: str,
    body: PlanApproveIn,
    put: Callable[[], None] = lambda: None,
) -> str:
    """The plan of `run_id` is approved, by its card's button or by the user's message
    (`PlanningMixin._start_plan`): it is kept as a document of the project (`plan_document`), and
    the work starts in a new turn of the same topic that carries it, with the conversation's own
    model and tools. The work's id; HTTPException where it may not be. `put`: called before each
    look at whether it may - the message's plan, moved onto its answer in the same commit."""
    put()
    run, conversation = _may_approve(session, run_id, body)
    proposed = run.plan or {}  # (never empty: `_proposed`)
    plan = (body.text or "").strip() or proposed["text"]
    project = project_of(session, conversation)
    path, line, writing, root = None, None, None, project.root_path if project else ""
    if root:
        name, design = proposed.get("name"), proposed.get("design")
        name = name or plan_document.title(plan) or typed_of(session, proposed.get("of") or run_id)
        session.rollback()  # (nothing read is held while the file is written)
        secrets = runner.given_spellings()
        writing = asyncio.ensure_future(
            asyncio.to_thread(plan_document.written, root, plan, name, bool(design), secrets)
        )
    try:
        if writing:
            path, line = await asyncio.shield(writing)
            # (a second click, a Reject, a message or a Stop may have come meanwhile)
            put()
            run, conversation = _may_approve(session, run_id, body)
        document = str(Path(root) / path) if path else None
        work, message = start_work(session, run, plan, document)
        session.commit()
    except BaseException:  # (a Stop too, which ends no write under way)
        if writing:
            await to_its_end(_taken_back(root, writing))
        raise
    bus = runner.bus
    bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
    bus.emit(run.conversation_id, work.id, "run.started", run_out(work))
    bus.emit(run.conversation_id, work.id, "message.created", message_out(message))
    bus.emit(run.conversation_id, None, "conversation.updated", conversation_out(conversation))
    if line:
        runner._koloni_line(run.conversation_id, work.id, line)
    if work.status == "running":
        runner.start(work.id)
    return work.id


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
