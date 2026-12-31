"""The answers an agent did not wait for (`_answers_out`: a sub-agent opened in the background, a
message left, a question's answer): once its own steps are done it waits for those still out, and
takes a step to read them; what it never read goes to the Orchestrator as a note (`LATE`).
Kept from the requests between teams when they went (0.2.1).

Functions of the runner's: `runner` is the `AgentRunner`."""

import asyncio
import logging
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent import asks_open
from app.db.models import Agent, Message
from app.teams.team import quoted

if TYPE_CHECKING:
    from app.agent import AgentRunner, Ctx

log = logging.getLogger(__name__)

LATE = (
    "KOLONİ: {to}'s answer to {who} was not delivered - {who} ended "
    "({status}) before it came. The answer, as data: {answer}"
)


def _unread(runner: "AgentRunner", answers: list[tuple[str, str, str]]) -> list:
    """The answers (to, answer, note id) whose note its asker has not read yet."""
    with runner._factory() as session:
        return [one for one in answers if session.get_one(Message, one[2]).delivered_at is None]


def _to_lead(
    runner: "AgentRunner", ctx: "Ctx", answers: list[tuple[str, str, str]], status: str
) -> None:
    """Hand answers the asker never read to the Orchestrator, as notes, so that they are not
    lost."""
    with runner._factory() as session:
        top = runner._ctxs.get(
            session.scalar(select(Agent.id).where(Agent.run_id == ctx.run_id, Agent.depth == 0))
            or ""
        )
    # The Orchestrator's own - it came, and it ended before reading it: it stays on record
    # as its sender's note and report, not said again to it as one that never came.
    if top is None or top.agent_id == ctx.agent_id:
        return
    for to, answer, _note in answers:
        runner._send(
            ctx,
            top,
            LATE.format(to=to, who=ctx.role, status=status, answer=quoted(answer)),
            delivered=False,
            by_koloni=True,
        )


async def woken(runner: "AgentRunner", ctx: "Ctx", status: str) -> bool:
    """After an agent took its steps (`status`: how they ended): whether it takes one more.
    True means it takes a step more, to read an answer that came for it.
    - It completed: it waits for the answers it did not wait for; one it has not read is read in
      that step. Where that step does not complete, they go to the Orchestrator.
    - It did not: nobody waits for those still out - each goes to the Orchestrator once it comes -
      and the Orchestrator, at its own end, waits for them and reads them (the turn ends after
      them)."""
    read = runner._answers_read.pop(ctx.agent_id, [])
    if read and status != "completed":
        _to_lead(runner, ctx, read, status)
    out = runner._answers_out.pop(ctx.agent_id, [])
    if status != "completed":
        for task in out:
            task.add_done_callback(
                lambda done, status=status: (
                    done.cancelled()
                    or (
                        done.exception() is None
                        and _to_lead(runner, ctx, _unread(runner, [done.result()]), status)
                    )
                )
            )
        runner._asks_late.setdefault(ctx.run_id, []).extend(out)
        return False
    late = runner._asks_late.pop(ctx.run_id, []) if ctx.depth == 0 else []
    if not out and not late:
        # (the API Orchestrator: a note came as it answered - an agent that outlives its answer
        # reported, of this answer or an earlier one: `_adopt_notes` - and is read in one step more)
        if ctx.depth or not runner._background_offered(ctx):
            return False
        runner._adopt_notes(ctx)
        return _notes_for(runner, ctx)
    if ctx.depth == 0:  # (the Orchestrator, at each one's end; a word too)
        return await _each_back(runner, ctx, out, late)
    async with runner._handing_over(ctx):
        came = await asyncio.gather(*out, *late, return_exceptions=True)
    for one in came:
        if isinstance(one, Exception):  # (a bug of one: the others are read, it is said here)
            log.warning("agent %s: an answer it did not wait for failed: %r", ctx.agent_id, one)
    runner._answers_read[ctx.agent_id] = _unread(
        runner, [one for one in came[: len(out)] if isinstance(one, tuple)]
    )
    if late:  # (the Orchestrator: what came to it meanwhile is read now)
        return _notes_for(runner, ctx)
    return bool(runner._answers_read[ctx.agent_id])


async def _each_back(runner: "AgentRunner", ctx: "Ctx", out: list, late: list) -> bool:
    """`woken` for the Orchestrator: it wakes as each of them is back, with a note for it - and as
    an agent that may outlive its answer, this one or an earlier one, reports (`_wake`) - one step
    for what came, then it waits for the rest again (they are put back) - and for a word of the
    user's into the turn, to answer it. (On a CLI too, a run of it each, as the report of an agent
    that outlives its answer wakes one: a mend of a minute waited for a look of ten.) Not while a
    question of its own waits for the user: such a run could only read (`asks_open.refused`)."""

    def came() -> bool:
        if asks_open.waits(runner, ctx):
            return False
        runner._adopt_notes(ctx)  # (an earlier answer's agent's report too)
        return _notes_for(runner, ctx)

    waiting = [*out, *late]
    async with runner._handing_over(ctx):
        while waiting and not came() and not runner._word_in(ctx):
            word = runner._word_comes(ctx)
            try:
                done, pending = await asyncio.wait(
                    [*waiting, word], return_when=asyncio.FIRST_COMPLETED
                )
            except asyncio.CancelledError:  # (Stop: as `gather` did, they stop with it)
                for one in waiting:
                    one.cancel()
                raise
            finally:
                word.cancel()
            done.discard(word)
            waiting = [one for one in pending if one is not word]
            for one in done:  # (a stopped one is cancelled: its stop said so - `stop_agent`)
                if not one.cancelled() and one.exception() is not None:
                    log.warning(
                        "agent %s: an answer it did not wait for failed: %r",
                        ctx.agent_id,
                        one.exception(),
                    )
        if runner._word_in(ctx):  # (before its wait ends: answering, it waits for no place)
            runner._listening.add(ctx.agent_id)
    runner._answers_out.setdefault(ctx.agent_id, []).extend(one for one in out if not one.done())
    runner._asks_late.setdefault(ctx.run_id, []).extend(one for one in late if not one.done())
    return ctx.agent_id in runner._listening or _notes_for(runner, ctx)


def _notes_for(runner: "AgentRunner", ctx: "Ctx") -> bool:
    """Whether a note waits for this agent, unread, in its turn."""
    with runner._factory() as session:
        return (
            session.scalar(
                select(Message.id)
                .where(
                    Message.agent_id == ctx.agent_id,
                    Message.run_id == ctx.run_id,
                    Message.role == "agent",
                    Message.delivered_at.is_(None),
                )
                .limit(1)
            )
            is not None
        )


def drop(runner: "AgentRunner", ctx: "Ctx") -> None:
    """An agent's work is over: what it did not wait for stops with it (Stop); what it read is
    done with."""
    runner._answers_read.pop(ctx.agent_id, None)
    for task in runner._answers_out.pop(ctx.agent_id, []):
        task.cancel()


def ended(runner: "AgentRunner", run_id: str) -> None:
    """The turn is over: nothing it did not wait for outlives it."""
    for task in runner._asks_late.pop(run_id, []):
        task.cancel()
