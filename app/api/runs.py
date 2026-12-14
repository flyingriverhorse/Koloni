"""Routes for a run (a turn): Stop, the user's approval of CI commands, Stop this check and Put
back, sending a message again, writing on the turn's notebook, approving or rejecting its plan,
Fix it on held work, and what it spent."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent import TERMINAL
from app.agent.chain import outlived
from app.agent.merge import _recover_agents
from app.agent.stronger_mixin import FIX_HELD, HELD_WHY, HELD_WHY_TESTS, typed_of
from app.api.conversations import new_turn, queue_or_start, refuse_above_shown
from app.api.deps import get_session, require_origin, require_own_origin
from app.api.usage import over_budget, spend
from app.checked import ci_commands, proof_before
from app.checked.proof_kinds import PLAN_GO
from app.db.models import Agent, Conversation, Message, Run, now, project_of
from app.shapes.schemas import (
    BoardPostIn,
    BoardPostOut,
    CiApproveIn,
    HeldFixIn,
    PlanApproveIn,
    PlanRejectIn,
    SendIn,
)
from app.shapes.schemas_at_work import PostMessageOut, RunSpentOut
from app.shapes.serialize import agent_out, conversation_out, message_out, run_out
from app.todo import backlog
from app.toolbox.tools import ToolError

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


@router.post("/{run_id}/ci/approve", dependencies=[Depends(require_own_origin)])
def approve_ci(run_id: str, body: CiApproveIn, session: Session = Depends(get_session)):
    """ "Run these": the CI lines this turn's row showed are approved - exactly
    those, the user's own approval from the app's page; the end check runs them from the next
    change on. The offer goes by its name (`ci_commands.offer_id`, the row's `offer`): it must be
    on this turn's row, be the project's offer still, and its workflow files be as they are now -
    else 409, offered again after the next change (another turn may have offered other lines)."""
    run = session.get(Run, run_id)
    project = (
        project_of(session, session.get_one(Conversation, run.conversation_id)) if run else (None)
    )
    if project is None:
        raise HTTPException(404, "run not found")
    note = session.scalar(
        select(Message).where(Message.run_id == run_id, Message.role == "checked")
    )
    shown = any(
        row.get("kind") == "ci_offer" and row.get("offer") == body.offer
        for row in ((note.blocks or {}).get("rows") or [] if note else [])
    )
    known = dict(project.ci_commands or {})
    offered = known.get("offered") or {}
    if (
        not shown
        or offered.get("offer") != body.offer
        or offered.get("hash") != ci_commands.fingerprint(Path(project.root_path))
    ):
        raise HTTPException(
            409,
            "the CI commands changed since this turn offered them: they are "
            "offered again after the next change",
        )
    project.ci_commands = {**known, "approved": offered}
    session.commit()
    return {"approved": len(offered.get("commands") or [])}


@router.post("/{run_id}/green/keep", dependencies=[Depends(require_own_origin)])
async def keep_count(run_id: str, request: Request, session: Session = Depends(get_session)):
    """ "Keep N as the count": the user's word, from the app's own page, that the tests this
    turn's work in the project took away were meant to go - its Checked rows that say the drop
    make the counts of its run the project's last green state, the user on record with it
    (`proof_before.green_kept`). The same again changes nothing; 404 for no such turn, 409 with
    why where nothing is kept: no drop on its Checked note (or its work waits in a copy: Take in
    anyway), a row the count has moved past, a command kept under more than one folder."""
    if session.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")
    note, why = proof_before.green_kept(session, run_id)
    if note is None:
        raise HTTPException(409, why)
    session.commit()
    said = message_out(note)
    request.app.state.bus.emit(note.conversation_id, run_id, "message.completed", said)
    return said


@router.post("/{run_id}/check/stop", dependencies=[Depends(require_own_origin)])
async def stop_check(run_id: str, request: Request, session: Session = Depends(get_session)):
    """ "Stop this check": the turn's test run that runs now - its related
    tests while the answer waits, or its whole suite gone on after the answer - is stopped; what
    finished stays. The user's, from the app's own page, at every level."""
    if session.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")
    if not request.app.state.runner.stop_check(run_id):
        raise HTTPException(409, "no check of this turn is running")
    return {}


@router.post("/{run_id}/check/put-back", dependencies=[Depends(require_own_origin)])
async def put_back_check(run_id: str, request: Request, session: Session = Depends(get_session)):
    """Put back: the files that changed while KOLONİ's own run of this turn went on, as
    they were when it started - each only where it is still as the run left it (the user's
    click; KOLONİ never puts one back by itself). What was put back, and what not with why."""
    if session.get(Run, run_id) is None:
        raise HTTPException(404, "run not found")
    if request.app.state.runner.checking(run_id):  # (it may change them again)
        raise HTTPException(409, "a test run of this turn still goes on: put back once it ends")
    said = await asyncio.to_thread(request.app.state.runner.put_back_changed, run_id)
    if said is None:
        raise HTTPException(409, "nothing of this turn waits to be put back")
    return said


def stop(session: Session, request: Request, run: Run) -> None:
    """The user's Stop on a turn that has not ended (also Stop everything's, `app.api.hold`)."""
    runner = request.app.state.runner
    if run.status != "queued" and runner.cancel(run.id):
        return
    # Never started, or its task is gone (the server restarted): settle it here.
    was_queued = run.status == "queued"
    run.status = "cancelled" if was_queued else "interrupted"
    run.ended_at = now()
    if not was_queued:  # (a queued one is not the turn a backlog task is worked in)
        backlog.turn_ended(session, run, run.status)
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
    dependencies=[Depends(require_own_origin)],  # (it may go into a job's notebook)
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


# What the work turn of an approved plan is told; the plan follows it, word for word.
APPROVED = f"{PLAN_GO}\n\nThe approved plan:\n"


def later_turn(session: Session, run: Run) -> bool:
    """Whether a turn of `run`'s chat was started after it: its plan's work is not started then."""
    newest = session.scalar(
        select(Run.id)
        .where(Run.conversation_id == run.conversation_id)
        .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        .limit(1)
    )
    return newest != run.id


def start_work(session: Session, run: Run, plan: str, proposed: dict) -> tuple[Run, Message]:
    """An approved plan's work (`approve_plan`; a plan the user picked of their candidates',
    `candidates_plans`): `run`'s plan approved as `plan` (`proposed`: its record before), and the
    work in a new turn of the same topic that carries it - running, or queued behind a turn not
    over. Not committed."""
    run.plan = {**proposed, "text": plan, "status": "approved"}  # (a new dict: JSON is saved so)
    # (the user's click: it takes work in as a plain chat's turn - never their word, `by_user`)
    work, message = new_turn(
        session, run.conversation_id, run.topic_id, APPROVED + plan, users_click=True
    )
    message.typed = typed_of(session, run.id)  # (the plan is the agent's; the request, the user's)
    asked = session.scalar(
        select(Message)
        .where(Message.run_id == run.id, Message.role == "user")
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
        raise HTTPException(409, "this turn has no plan waiting for a decision")
    return run


# The decision is the user's, from the app's own page: an agent's command against the
# app's address neither starts the work nor turns it down.
@router.post("/{run_id}/plan/approve", dependencies=[Depends(require_own_origin)])
async def approve_plan(
    run_id: str, body: PlanApproveIn, request: Request, session: Session = Depends(get_session)
):
    """The plan, as it was or as the user edited it, is approved: the work starts in a new
    turn of the same topic that carries it, with the conversation's own model and tools."""
    run = _proposed(session, run_id)
    if later_turn(session, run):
        # The user wrote again instead: the work of an older plan would run beside, or
        # after, what came of that. It can still be turned down.
        raise HTTPException(409, "a later turn has started since this plan; reject it or ask again")
    conversation = session.get_one(Conversation, run.conversation_id)
    refuse_above_shown(conversation, body.shown_level)
    # The work spends as a message's turn does: held back the same way, the plan still
    # proposed.
    _over(session, conversation, body.over_budget)
    proposed = run.plan or {}  # (never empty: `_proposed` saw a plan)
    plan = (body.text or "").strip() or proposed["text"]
    work, message = start_work(session, run, plan, proposed)
    session.commit()
    if not run.by_user:  # (a plan for a message from no page: its work holds the level too)
        request.app.state.from_no_page[work.id] = work.conversation_id
    bus = request.app.state.bus
    bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
    bus.emit(run.conversation_id, work.id, "run.started", run_out(work))
    bus.emit(run.conversation_id, work.id, "message.created", message_out(message))
    bus.emit(run.conversation_id, None, "conversation.updated", conversation_out(conversation))
    if work.status == "running":
        request.app.state.runner.start(work.id)
    return {"run_id": work.id}


@router.post("/{run_id}/held/fix", status_code=202, dependencies=[Depends(require_own_origin)])
async def fix_held(
    run_id: str, body: HeldFixIn, request: Request, session: Session = Depends(get_session)
):
    """Fix it on a "Not taken in" row: the user's answer to its question starts
    a turn that goes on in the kept work's copy - the row's own kept copy, still undecided (409:
    decided since - Take in anyway, then Fix it)."""
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    refuse_above_shown(session.get_one(Conversation, run.conversation_id), body.shown_level)
    note = session.scalar(
        select(Message).where(Message.run_id == run_id, Message.role == "checked")
    )
    row = next(
        (
            one
            for one in ((note.blocks or {}).get("rows") or [] if note else [])
            if one.get("kind") == "not_taken" and one.get("merge_id") == body.merge_id
        ),
        None,
    )
    runner = request.app.state.runner
    why = (
        "that work is not this turn's held work"
        if row is None
        else runner.held_fix(run_id, body.merge_id)
    )
    if why:
        raise HTTPException(
            409,
            f"Fix it cannot go on in the kept work: {why}. Take it in "
            "(Take in anyway), then ask for the fix.",
        )
    conversation = session.get_one(Conversation, run.conversation_id)
    work, message = new_turn(
        session,
        run.conversation_id,
        run.topic_id,
        FIX_HELD.format(
            why=HELD_WHY.get((row or {}).get("reason") or "", HELD_WHY_TESTS),
            question=(row or {}).get("question") or "",
            reply=" ".join(body.reply.split()),
        ),
    )
    message.typed = " ".join(body.reply.split())  # (the question is the model's, not the user's)
    runner.resume_on(work.id, body.merge_id)
    conversation.updated_at = now()
    session.commit()
    bus = request.app.state.bus
    bus.emit(run.conversation_id, work.id, "run.started", run_out(work))
    bus.emit(run.conversation_id, work.id, "message.created", message_out(message))
    bus.emit(run.conversation_id, None, "conversation.updated", conversation_out(conversation))
    if work.status == "running":
        runner.start(work.id)
    return {"run_id": work.id}


@router.post("/{run_id}/plan/reject", dependencies=[Depends(require_own_origin)])
async def reject_plan(
    run_id: str, body: PlanRejectIn, request: Request, session: Session = Depends(get_session)
):
    """The plan is turned down, with why if the user said: nothing more runs of it."""
    run = _proposed(session, run_id)
    run.plan = {**(run.plan or {}), "status": "rejected", "why": (body.why or "").strip() or None}
    session.commit()
    request.app.state.bus.emit(run.conversation_id, run.id, "run.updated", run_out(run))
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
