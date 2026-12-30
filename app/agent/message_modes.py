"""The `how` of message_agent: whether the sender waits for the reply or goes on.

- "reply" (the default): the sender waits for a turn of the receiver's on it, or leaves a note
  for one at work, or writes it into the running turn of a CLI it works for.
- "leave": the sender goes on. A receiver not at work takes it up now, in a turn of its own; one
  at work is handed it at its next step - and where its work ends before it read it, it takes it
  up in a turn of its own then (a real queue). Its reply comes to the sender as a note, as a
  background agent's report does.
- "now": into the running work of one at work - a CLI's turn through its door, its outcome told
  as `_steer_message` tells it; else as "leave".

Offered to the Orchestrator of an API model only, as `spawn_agent`'s background
(`_background_offered`). Elsewhere it is sent as a reply, and said so - but an Orchestrator on a
CLI, whose calls of one message come one after another, never waits for the turn it starts: such a
message is left (`at_once`), answered as its spawn_agent is.
Reach is `_reachable`'s alone: `how` only picks among what it lets (a CLI at work with no door -
an agy that only reads - stays out of reach; one not at work is "leave" for "now" too). Every end
of a left message is told its sender: read, its reply, or why it was not taken up.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import replace
from typing import TYPE_CHECKING

from app.agent.cards import _sandboxed
from app.agent.ctx import Ctx
from app.db.models import Agent, Message
from app.llm.delivery import TAKEN, UNKNOWN
from app.teams.team import quoted
from app.toolbox.tools import WRITE_TOOLS, ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

HOWS = ("reply", "leave", "now")
HOW_PROPERTY = {
    "type": "string",
    "enum": list(HOWS),
    "description": (
        'Optional. "reply" (the default): you wait for its reply. "leave": you go on at once - '
        "one not at work takes it up now in a turn of its own, one at work is handed it at its "
        "next step (or takes it up once its work ends); its reply comes to you as a note. "
        '"now": into the running work of one at work (a CLI\'s turn too); else as "leave".'
    ),
}
# (What a left message's receiver is doing: at work, it reads it at its next step.)
AT_WORK = ("queued", "running", "blocked", "waiting")
LOOK = 0.5  # seconds between looks at whether it was read, or its work ended

LEFT_NOW = (
    "left: {name} takes it up now in a turn of its own; its reply comes to you as a note. Go on "
    "with your own work."
)
LEFT_AT_WORK = (
    "left: {name} is at work and is handed this at its next step; if its work ends first, it "
    "takes it up in a turn of its own, and its reply comes to you as a note. Go on with your own "
    "work."
)
AS_REPLY = 'how "{how}" is only the Orchestrator\'s, of an API model: sent as "reply". '
EARLIER = 'how "{how}": an agent of an earlier turn is gone on with as a reply. '
NOT_TAKEN_UP = "KOLONİ: your message ({words}) did not reach {name}: {why}; it is not sent again."


def how_of(runner: AgentRunner, ctx: Ctx, how: object) -> tuple[str, str]:
    """`how` as it is taken, and what the sender is told of it: "reply" where it is not offered.
    The result is (how, a note for the sender): "" as the note where `how` is taken as given,
    and the `AS_REPLY` text where "leave" or "now" falls back to "reply". ToolError for a `how`
    that is none of "reply", "leave", "now"."""
    if how is None or how == "reply":
        return "reply", ""
    if how not in HOWS:
        raise ToolError('how is one of "reply", "leave", "now"')
    if not runner._background_offered(ctx):
        return "reply", AS_REPLY.format(how=how)
    return str(how), ""


def on_a_cli(ctx: Ctx) -> bool:
    """Whether this is an Orchestrator on a CLI, natively or as a session, at its own work."""
    native, session = (getattr(ctx.model, one, False) for one in ("native", "session"))
    return bool(native or session) and not (ctx.depth or ctx.answering or ctx.discussion)


def at_once(runner: AgentRunner, ctx: Ctx, target: Ctx) -> bool:
    """Whether a message that has `target` go on is answered at once (`left`) though it was sent
    as a reply: an Orchestrator's on a CLI. Not where both are CLIs with tools of their own that
    write in the project itself: one such works there at a time, so it waits, as its spawn_agent
    does (`_see_through_told`; asked here without making `target` a copy, as `_native_place`
    would)."""
    if not on_a_cli(ctx):
        return False
    both = all(
        getattr(one.model, "native", False) and WRITE_TOOLS & {*one.tools} for one in (ctx, target)
    )
    return not both or not (
        (owner := runner._copy_owner(target)) is None
        or not _sandboxed(target.model)
        or runner._copies.get(owner, 0) is None  # (it could not be made)
        or runner._in_project(ctx, target)
    )


async def left(
    runner: AgentRunner,
    ctx: Ctx,
    call_id: str,
    target: Ctx,
    kind: str,
    body: str,
    files: list,
    how: str,
) -> tuple[str, str]:
    """`_message` for "leave" and "now", past its reach: on record as a note for the receiver,
    and what comes of it its sender's later (`_taken_up`, in `_answers_out`: its turn is not over
    before every one is). "now" for a CLI's running turn is steered instead (`_steer_message`).
    What the sender gets back is "succeeded" and the text of `LEFT_AT_WORK` where the receiver is
    at work, else `LEFT_NOW` - on a CLI `SPAWN_STARTED` (`at_once`: its receiver's turn is the
    message's one row in Talk)."""
    from app.agent.spawn_mixin import SPAWN_STARTED  # (it imports the runner's package)

    if how == "now" and kind == "steer":  # (its CLI's turn: what came of it is told)
        return await runner._steer_message(ctx, target, body, files)
    with runner._factory() as session:
        at_work = session.get_one(Agent, target.agent_id).status in AT_WORK
    runner._hand_files(ctx, files, target.agent_id)
    note = runner._send(ctx, target, body, delivered=False)
    if not (cli := on_a_cli(ctx)):
        runner._channel(ctx, ctx.agent_id, target.agent_id, "note", body)
    runner._left.setdefault(ctx.run_id, set()).add(note)  # (its turn still to come: `_deliver`)
    later = asyncio.ensure_future(_taken_up(runner, ctx, call_id, target, body, note))
    later.add_done_callback(_retrieved)
    runner._answers_out.setdefault(ctx.agent_id, []).append(later)
    said = SPAWN_STARTED if cli else LEFT_AT_WORK if at_work else LEFT_NOW
    return "succeeded", said.format(name=target.name)


def _retrieved(done: asyncio.Future) -> None:
    """Log a warning where the task of `_taken_up` ended in an error (a cancelled one is not)."""
    if not done.cancelled() and done.exception() is not None:
        log.warning("a left message's end was not told: %r", done.exception())


async def _taken_up(
    runner: AgentRunner, ctx: Ctx, call_id: str, target: Ctx, body: str, note: str
) -> tuple[str, str, str]:
    """A left message's life: read at its receiver's next step while it works (taken: told by
    `_nudge`, it wakes nobody); else, once its work is over, a turn of its own on it - the sender
    not waiting, in the receiver's turn lock and its place (`_reply_turn`, `_working`) - whose
    reply is the sender's note. (who, what it is told, a note's id), as `answers_out.woken`
    reads it; every end told its sender.
    shortcut: looked at every LOOK seconds, in memory - a restart loses the wait (the note stays
    on record, unread); wake it at its receiver's end if the looks are felt."""
    started = False
    try:
        while True:
            if await _read_while_at_work(runner, target, note):
                runner._message_went(ctx.agent_id, target, body, note, TAKEN)
                return target.name, "", note
            async with runner._turn_of(target.agent_id):
                if _read(runner, note):
                    continue  # (handed meanwhile, in another turn of its: taken)
                kind = next(
                    (k for one, k in runner._reachable(ctx) if one.agent_id == target.agent_id),
                    None,
                )
                if kind in ("note", "steer"):
                    continue  # (at work again: handed at its next step)
                if kind is None:
                    return _not_taken_up(runner, ctx, target, body, _why_not(runner, ctx, target))
                started = True
                status, result = await _turn(runner, ctx, target, kind, body, note)
            if status == "stopped":  # (its own Stop, the user's, as it took it up)
                runner._message_went(ctx.agent_id, target, body, note, UNKNOWN)
                return target.name, "", note
            return await _replied(runner, ctx, call_id, target, status, result)
    except asyncio.CancelledError:
        # (The turn stopped, or its sender's work ended: on its record, never dropped unsaid.)
        with contextlib.suppress(Exception):
            if started and _read(runner, note):  # (handed in its turn: it may have read it)
                runner._message_went(ctx.agent_id, target, body, note, UNKNOWN)
            elif not _read(runner, note):
                _not_taken_up(runner, ctx, target, body, "the turn ended first")
        raise
    except Exception as exc:
        log.warning("agent %s: a message left for %s failed: %r", ctx.agent_id, target.name, exc)
        if started and _read(runner, note):
            runner._message_went(ctx.agent_id, target, body, note, UNKNOWN)
            return target.name, "", note
        return _not_taken_up(runner, ctx, target, body, "an internal error")
    finally:
        runner._left.get(ctx.run_id, set()).discard(note)


async def _replied(
    runner: AgentRunner, ctx: Ctx, call_id: str, target: Ctx, status: str, result: str
) -> tuple[str, str, str]:
    """Its turn's reply, as `_message_turn` hands one back - the sender's note, from it."""
    if not runner._is_above(target.agent_id, ctx):
        status, result = runner._reply_read(ctx, call_id, status, result)
    sender = runner._ctxs.get(ctx.agent_id, ctx)
    reply = runner._send(replace(ctx, agent_id=target.agent_id), sender, result, False)
    runner._notes_now(sender)  # (into its CLI's turn, where that has a door)
    return target.name, result, reply


async def _read_while_at_work(runner: AgentRunner, target: Ctx, note: str) -> bool:
    """Whether its receiver was handed the note - looked at every `LOOK` seconds while it is at
    work; False once its work is over (or it waits for nothing: one not at work)."""
    while True:
        with runner._factory() as session:
            status = session.get_one(Agent, target.agent_id).status
        if _read(runner, note):
            return True
        if status not in AT_WORK:
            return False
        await asyncio.sleep(LOOK)


def _why_not(runner: AgentRunner, ctx: Ctx, target: Ctx) -> str:
    """Why a left message was not taken up: "it was stopped", else `_message_why_not`'s words."""
    with runner._factory() as session:
        stopped = session.get_one(Agent, target.agent_id).status == "cancelled"
    return "it was stopped" if stopped else runner._message_why_not(ctx, target)


def _read(runner: AgentRunner, note: str) -> bool:
    """Whether the note was handed to its receiver (it has a delivery time)."""
    with runner._factory() as session:
        return session.get_one(Message, note).delivered_at is not None


async def _turn(
    runner: AgentRunner, ctx: Ctx, target: Ctx, kind: str, body: str, note: str
) -> tuple[str, str]:
    """Its turn on the note, as `_message_turn`'s but its sender going on: a task of its own,
    on record as one its opener did not wait for (`_later_work`: Stop ends it, the turn's end
    waits for it), its sender's place lent and taken back once it is over (`_lend_slot`)."""
    runner._notes.pop(note, None)  # (its last words are its reply: not told to send one, `_from`)
    work = asyncio.ensure_future(runner._reply_turn(ctx, target, kind, body, left=note))
    entry = (ctx.agent_id, target.agent_id, ctx.cid, work)
    runner._later_work.setdefault(ctx.run_id, []).append(entry)
    runner._own_work[target.agent_id] = work  # (one Stop ends it alone: `stop_agent`)
    runner._went_on.add(target.agent_id)  # (not its sender's to close: `_settle_session`)
    runner._lend_slot(ctx)
    try:
        return await work
    except asyncio.CancelledError:
        task = asyncio.current_task()
        if task is None or task.cancelling() or not work.cancelled():
            raise
        await runner._stopped_later([entry])  # (its row: cancelled, its calls closed)
        return "stopped", ""
    finally:
        if runner._own_work.get(target.agent_id) is work:
            runner._own_work.pop(target.agent_id, None)
        if work.done():
            await runner._take_slot_back(runner._ctxs.get(ctx.agent_id, ctx))


def _not_taken_up(
    runner: AgentRunner, ctx: Ctx, target: Ctx, body: str, why: str
) -> tuple[str, str, str]:
    """A left message that was never taken up, told its sender - as a note, read as it comes.
    The result is (the receiver's name, the text told, the note's id)."""
    said = NOT_TAKEN_UP.format(words=quoted(body[:200]), name=target.name, why=why)
    sender = runner._ctxs.get(ctx.agent_id, ctx)
    return target.name, said, runner._send(sender, sender, said, delivered=False, koloni=True)
