"""The limits an agent works within - `LimitsMixin`: a turn's tokens and KOLONİ's monthly budget,
a role's tokens, how near an agent is to a limit, what is counted of an agent that repeats itself
(told as a fact, never a stop), the clocks of no progress, and the line about a slow Orchestrator
model. No count of steps: the owner's Claude Code counts none either; what is measured holds an
agent.
"""

import asyncio
import time
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import false, func, select

from app.agent.chain import chain_of
from app.agent.ctx import Ctx, _Slow
from app.agent.words import AGENT_TERMINAL, MINUTE, STOPPED_BY, KoloniWord
from app.api.usage import month_spend
from app.db.models import (
    Agent,
    Command,
    FileChange,
    Flag,
    Message,
    OwnRequest,
    Provider,
    Question,
    Run,
    ToolCall,
    WebRequest,
    now,
)
from app.db.settings_models import app_settings
from app.db.turn_models import CiWatch
from app.llm.model_client import ModelClient, OwnStop
from app.llm.providers import works_with_own_tools
from app.teams.roles import find_role, shown_name
from app.toolbox import signs

if TYPE_CHECKING:
    from app.agent import AgentRunner

# An agent that came to what its role lets one agent use: KOLONİ's own rule (OwnStop).
ROLE_TOKENS = "stopped at its role's limit of {limit} tokens: it used {used}"
# Told once to an agent - a sub-agent or the Orchestrator - that goes on repeating itself
# (`signs.Counts.going_round`): a fact and a way on; nothing is stopped (`_going_round`).
AGENT_NUDGE = "KOLONİ counted of your work: {why} Try another way, or write what you did and end."
# ...and what its opener is told, at the same moment, once (`_tell_opener`).
OPENER_TOLD = "KOLONİ counted of {name}'s work: {why}"
# A turn nobody watches - a To-do task's - and an agent that works on after its answer end where
# nothing real moved for STUCK_FLAG's minutes (`_progress`, `_agent_moved`), and, a last resort,
# after CEILING_FLAG's hours, their copies kept. Settings › Limits; a ceiling of "" is none.
STUCK_FLAG, STUCK_RANGE, STUCK_MINUTES = "stuck_minutes", (5, 1440), 30
CEILING_FLAG, CEILING_RANGE, CEILING_HOURS = "turn_hours", (1, 72), 8
TODO_TOO_LONG = (
    "stopped after {hours} hour{s}, the longest a To-do task's turn works: what it did is kept"
)
# An agent that works on after its answer, at Settings' ceiling of hours (`_living_ceiling`).
LIVED_TOO_LONG = (
    "stopped after {hours} hour{s}, the longest an agent works on after its answer: what it did "
    "is kept"
)
# A turn nobody watches - a To-do task's - ends where nothing real moved for Settings' minutes
# (`_progress`).
NO_PROGRESS = (
    "stopped: nothing moved in {minutes} minutes - no file of the answer changed, no "
    "agent finished its work, no failing command passed"
)
# A sub-agent's own clock (`_agent_moved`): this many minutes with nothing of its work moving -
# for one that works on after its answer, Settings' "Stuck after" minutes. Told once
# (AGENT_IDLE_NUDGE), and its opener once (AGENT_IDLE_TOLD); nothing is stopped - only one that
# works on after its answer, which nobody may watch, is then stopped (AGENT_IDLE).
# shortcut: a constant, not a setting; make it one if users ask.
WATCHED_MINUTES = 10
AGENT_IDLE_NUDGE = (
    "KOLONİ: nothing of your work has moved for {minutes} minutes. Try another way, or write "
    "your report and end."
)
AGENT_IDLE_TOLD = "KOLONİ: nothing of {name}'s work moved for {minutes} minutes."
AGENT_IDLE = "stopped: nothing of its work moved for {minutes} minutes"
# The Orchestrator's model silent this long is said in the chat (`_slow`) - measured 20 Nov 2026:
# Codex at its 5-hour limit answered every 7-10 min; a CLI's own silence limit
# (`model_first_token_seconds`, 15 min) is longer, so the line comes first. shortcut: a constant,
# not a setting; make it a setting if the user asks.
WATCHED_SLOW_MINUTES = 5
SLOW_SILENT = "No answer from {who} for {minutes} minutes - Stop ends the answer."


# Near a limit (`_near_a_limit`): this share of the role's tokens spent. Fixed, as the signs'
# counts are.
WRAP_UP_SHARE = 0.9
WRAP_UP = (
    "KOLONİ: {near} before you are stopped. Start nothing new: finish what you are on, or "
    "leave it where you can say how it stands, and write your report - what you did and "
    "what is left."
)
# Told once to an agent once KOLONİ has used most of its monthly budget (`_near_budget`):
# what the user is warned of, so the agent spends no more than the job needs.
BUDGET_NEAR = (
    "KOLONİ has used {least}{used}% of its monthly budget. Do what your task needs and nothing "
    "more: no extra checks, no work beyond it."
)
# How often KOLONİ's month is added up (`_near_budget`), not at every step.
# shortcut: an agent may be told up to this late; read it as tokens are counted if that is
# seen to matter.
BUDGET_EVERY = 60.0

OVER_LIMIT = "the work on this message used {used} tokens, over the limit of {limit}"
# Where the stop cut a step or a CLI at work: what that had spent by then is not all known.
OVER_LIMIT_AT_LEAST = (
    "the work on this message used at least {used} tokens, over the limit of {limit}"
)
# What an agent is on record as having spent: all it sent and all it wrote.
SPENT = func.coalesce(Agent.input_tokens_total, 0) + func.coalesce(Agent.output_tokens, 0)
# The same of a request KOLONİ made itself in a turn: the turn spent it, no agent did.
ASKED = func.coalesce(OwnRequest.input_tokens, 0) + func.coalesce(OwnRequest.output_tokens, 0)


def unattended(session) -> tuple[int, int | None]:
    """The minutes with nothing moving that end a turn nobody watches, and the hours a To-do
    task's turn or an agent that works on after its answer works at most (None: no ceiling, an
    empty row) - as Settings › Limits and money has them; a row out of its range is held to it,
    one that is no whole number is the default, and so is an empty minutes row."""

    def read(name: str, low_high: tuple[int, int], default: int | None) -> int | None:
        row = session.get(Flag, name)
        if row is None:
            return default
        if row.value == "":
            return None
        try:
            return min(low_high[1], max(low_high[0], int(row.value)))
        except ValueError:
            return default

    return (
        read(STUCK_FLAG, STUCK_RANGE, STUCK_MINUTES) or STUCK_MINUTES,
        read(CEILING_FLAG, CEILING_RANGE, CEILING_HOURS),
    )


class LimitsMixin:
    """`AgentRunner`'s part for limits: budgets and token limits, what is told of an agent that
    repeats itself or moves nothing, the clocks of no progress, and the line about a slow
    model."""

    def _over_budget(self: "AgentRunner", run_id: str, why: str | int) -> None:
        """Stop a turn the way Stop does - every agent, command and CLI of it ends with it - and
        have it recorded as failed, with `why`: a reason, or the token limit it went over (its
        sentence is made at the end: `_why_over`). Also how a turn that sent its planted test key
        out is stopped. Its agents that outlive its answer stop too (`_over_living`), and what would
        wake a new one after it: its long commands and GitHub watches. Nothing where
        nothing of the turn is at work, or it is stopped so already."""
        task = self._tasks.get(run_id)
        if (task is None and not self._living.get(run_id)) or run_id in self._over:
            return
        self._over[run_id] = why
        if task is not None:
            task.cancel()
        self._over_living(run_id, why)
        self.end_long_commands(run_id)
        self.end_watches(CiWatch.run_id == run_id)

    def _why_over(self: "AgentRunner", run_id: str) -> str:
        """Why a turn over its budget was stopped. For the limit on tokens the sentence is
        made here, when everything of the turn has ended: what a step cut by the stop had
        reported is in the sum by now, and where an agent of the turn was cut before it
        said what it spent, the sum is only the least the turn used."""
        why = self._over[run_id]
        if isinstance(why, str):
            return why
        with self._factory() as session:
            used, cut = self._turn_spent(session, run_id)
        return (OVER_LIMIT_AT_LEAST if cut else OVER_LIMIT).format(used=used, limit=why)

    @staticmethod
    def _turn_spent(session, run_id: str) -> tuple[int, bool]:
        """What a turn is on record as having spent - its agents, and what KOLONİ asked
        itself for them (`OwnRequest`), with the rest of its message's chain (`chain_of`) - and
        whether any of that was cut short."""
        runs = chain_of(session, run_id)
        spent = [
            session.execute(
                select(func.sum(tokens), func.max(of.cut_short)).where(of.run_id.in_(runs))
            ).one()
            for tokens, of in ((SPENT, Agent), (ASKED, OwnRequest))
        ]
        return sum(used or 0 for used, _cut in spent), any(cut for _used, cut in spent)

    def _cut(
        self: "AgentRunner",
        ctx: Ctx,
        sent: int | None = None,
        made: int | None = None,
        read: int | None = None,
        written: int | None = None,
    ) -> None:
        """A model step, or a CLI's run, ended without coming to its end - Stop, a limit,
        a failure: what it had reported by then is counted, and the agent is on record as
        one whose numbers are only part of what it used."""
        with self._factory() as session:
            session.get_one(Agent, ctx.agent_id).cut_short = True
            session.commit()
        if sent is not None or made is not None:
            self._count_tokens(ctx, sent, made, read=read, written=written)

    def _hold_to_limit(self: "AgentRunner", ctx: Ctx) -> None:
        """Before a model step, or a CLI, is started: a turn whose agents (and a question
        KOLONİ asked a model for it) have reported more tokens than Settings let a
        turn use is stopped. Only what was reported counts - a model that reports nothing is not
        limited - and a CLI that keeps its own loop reports when it ends, so what it
        spends itself holds nothing back until then: it is checked before it starts and
        at each message of it, against what the turn's others have reported."""
        with self._factory() as session:
            limit = app_settings(session).turn_token_limit
            used = limit and self._turn_spent(session, ctx.run_id)[0]
        if limit and used and used > limit:
            self._over_budget(ctx.run_id, limit)
            raise asyncio.CancelledError

    def _hold_to_role(self: "AgentRunner", ctx: Ctx) -> None:
        """Before a model step, or a CLI, is started: an agent that has spent what its role lets one
        agent use stops here - that agent, not the turn (OwnStop: a rule of KOLONİ's own, so no
        class of failure and no advice about other providers). Tokens: all the agent has reported,
        as the turn's token limit counts them - a model that reports nothing is not held. A CLI
        session is held at each message it writes (`_Transcript`); one at work with its own tools
        reports what it spent when it ends: it is held before it starts, a first or a later time. An
        agent `_halt` marked (one the user or the Orchestrator stopped, and its helpers) stops here
        too, with its why."""
        if ctx.agent_id in self._halted:
            self._stopped_by_koloni(ctx)
            raise OwnStop(self._halt_why.get(ctx.agent_id, STOPPED_BY.format(who="the user")))
        if ctx.role_tokens is None:
            return
        with self._factory() as session:
            used = session.scalar(select(SPENT).where(Agent.id == ctx.agent_id)) or 0
        if used > ctx.role_tokens:
            self._stopped_by_koloni(ctx)
            raise OwnStop(ROLE_TOKENS.format(limit=ctx.role_tokens, used=used))

    def _role_now(self: "AgentRunner", ctx: Ctx) -> Ctx:
        """The agent's context with its role's token limit as it stands now (the user may have
        changed it since it was opened); where the role is gone, the one it had. The role is
        found by name: an agent's record keeps no role id."""
        with self._factory() as session:
            role = find_role(session, ctx.role, ctx.cid)
        return ctx if role is None else replace(ctx, role_tokens=role.max_tokens)

    def _stopped_by_koloni(self: "AgentRunner", ctx: Ctx) -> None:
        """Mark an agent as stopped by a limit, a rule or a count of KOLONİ's own
        (`stopped_by_koloni`): so its track record (`app.teams.record`) counts it as KOLONİ's
        stop, not as its failure."""
        self._set_agent(ctx.cid, ctx.agent_id, stopped_by_koloni=True)

    def _near_a_limit(self: "AgentRunner", ctx: Ctx) -> str:
        """What an agent is told before a step once most of its role's tokens are spent - so
        that it ends with a report rather than being cut off in the middle of its work; "" when
        it is not near that. A CLI session is told with a tool result (`_session_loop`).
        shortcut: a CLI with tools of its own is told only what its first prompt says: nothing
        reaches it between its steps."""
        if ctx.role_tokens is None:
            return ""
        with self._factory() as session:
            used = session.scalar(select(SPENT).where(Agent.id == ctx.agent_id)) or 0
        if used < ctx.role_tokens * WRAP_UP_SHARE:
            return ""
        return WRAP_UP.format(
            near=f"you have used {used} of the {ctx.role_tokens} tokens your role allows"
        )

    def _near_budget(self: "AgentRunner", ctx: Ctx) -> str:
        """What an agent is told once, at its first step after KOLONİ's month came to the share
        of its budget the user is warned at (`month_spend`'s `warn`, 80%) - in a chat with no
        folder too, by the currency nearest it where prices are in several; "" for one told
        already, and where no budget is set. Told once: not at every step.
        The month is added up at most every BUDGET_EVERY seconds."""
        if ctx.agent_id in self._budget_told:
            return ""
        with self._factory() as session:
            if app_settings(session).monthly_budget is None:
                return ""
            at, said = self._budget_read.get("koloni", (None, ""))
            if at is None or time.monotonic() - at >= BUDGET_EVERY:
                spend = month_spend(session)
                said = (
                    BUDGET_NEAR.format(
                        least="at least " if spend["at_least"] else "",
                        used=int(spend["share"] * 100 + 1e-9),  # (0.29 * 100 is 28.99…)
                    )
                    if spend["warn"]
                    else ""
                )
                self._budget_read["koloni"] = (time.monotonic(), said)
        if said:
            self._budget_told.add(ctx.agent_id)
        return said

    def _going_round(
        self: "AgentRunner", ctx: Ctx, counts: signs.Counts, found: dict | None
    ) -> None:
        """`_counted`: facts, never a stop. An agent that goes on repeating
        (`signs.Counts.going_round`) - a sub-agent or the Orchestrator - is told so once in its
        turn (AGENT_NUDGE), and its opener once, then (`_tell_opener`). Whether to go on, message
        it or stop it is theirs; the sign before that is on the chip and in `agents_at_work`, and
        the user has Stop."""
        why = counts.going_round(found)
        if why is None or ctx.agent_id in self._circling_told:
            return
        self._circling_told.add(ctx.agent_id)
        self._word_to(ctx, AGENT_NUDGE.format(why=why))
        self._tell_opener(ctx, why)

    def _tell_opener(self: "AgentRunner", ctx: Ctx, why: str) -> None:
        """What was counted of a sub-agent at work, told its opener (OPENER_TOLD)."""
        if ctx.depth:
            self._tell_opener_said(ctx, OPENER_TOLD.format(name=ctx.name or ctx.role, why=why))

    def _tell_opener_said(self: "AgentRunner", ctx: Ctx, said: str) -> None:
        """A fact about a sub-agent at work, as KOLONİ's note its opener reads at its next step
        (`_deliver`), as it reads that the user stopped one - where KOLONİ still holds the opener's
        context (`_ctxs`); nothing otherwise (the Orchestrator has no opener: the user sees its
        chip). An opener that ends before its next step never reads it: accepted.
        shortcut: an opener that waits in spawn_agent for this agent reads it with its result;
        wake it if openers are seen to miss it."""
        opener = self._ctxs.get(ctx.parent_id or "")
        if opener is not None:
            self._send(opener, opener, said, delivered=False, koloni=True)

    def _said_counted(self: "AgentRunner", ctx: Ctx, text: str) -> None:
        """Count an agent's message as it is kept - an API step's, a CLI session's as it closes
        (`_Transcript.end`) - in its counts (`signs.Counts.said`): the same message from SIGN_AT
        on puts its sign on its record; from AGAIN_AT on, the call that follows tells it and its
        opener (`_going_round`). Not a speech in a discussion nor an
        answer to a message: a speaker calls nothing that would set its count back."""
        if ctx.answering or ctx.discussion:
            return
        found = self._counts.setdefault(ctx.agent_id, signs.Counts()).said(text)
        if found is not None:
            self._set_agent(ctx.cid, ctx.agent_id, sign=found)

    def _word_to(self: "AgentRunner", ctx: Ctx, words: str) -> None:
        """KOLONİ's word to an agent (`_going_round`, `_agent_due`): in what it sees from its next
        step on - a CLI session's, and a native CLI's, with the result of its next call of
        KOLONİ's tools (`_heard_later`).
        shortcut: a native CLI that calls no KOLONİ tool again hears it only on a run again."""
        self._nudge(ctx, words)
        if getattr(ctx.model, "session", False) or getattr(ctx.model, "native", False):
            self._heard_later.setdefault(ctx.agent_id, []).append(KoloniWord(words))

    def _arm_todo_deadline(self: "AgentRunner", run_id: str) -> None:
        """Start the clocks of a turn on a task's words: nobody may watch it, so the turn ends
        where nothing moves (`_progress`) and, as a last resort, at Settings' ceiling of hours
        (`unattended`; none where it is empty) - as one over its budget ends: failed with why,
        its copies kept."""
        self._progress(run_id, arm=True)
        with self._factory() as session:
            hours = unattended(session)[1]
        if not hours:
            return
        later = self.call_later or asyncio.get_running_loop().call_later
        self._away_timers[run_id] = later(hours * 3600.0, self._todo_ceiling, run_id, hours)

    def _todo_ceiling(self: "AgentRunner", run_id: str, hours: int) -> None:
        """`_arm_todo_deadline`'s hours are up: the turn stops (TODO_TOO_LONG, `_over_budget`) -
        but not while it waits for the user's word (`_waits_for_user`; a To-do task's card waits
        for it): its ceiling is then looked at again a minute later."""
        with self._factory() as session:
            waits = self._waits_for_user(session, run_id)
        if waits:
            later = self.call_later or asyncio.get_running_loop().call_later
            self._away_timers[run_id] = later(MINUTE, self._todo_ceiling, run_id, hours)
            return
        self._over_budget(run_id, TODO_TOO_LONG.format(hours=hours, s="" if hours == 1 else "s"))

    def _arm_living_ceiling(self: "AgentRunner", agent_id: str) -> None:
        """An agent that works on after its answer (`_lives`) - nobody may watch it, and a native
        CLI's has no idle clock (`_agent_moved`) -: at Settings' ceiling of hours (`turn_hours`;
        none where it is empty) KOLONİ stops it (`_living_ceiling`). Its clock, by its own id
        among the turns' (`_away_timers`), goes as it ends (`_ended_living`)."""
        with self._factory() as session:
            hours = unattended(session)[1]
        later = self.call_later or asyncio.get_running_loop().call_later
        if hours:
            self._away_timers[agent_id] = later(
                hours * 3600.0, self._living_ceiling, agent_id, hours
            )
        # (its idle clock, set as it started at a watched agent's minutes: Settings' from now on)
        known = self._ctxs.get(agent_id)
        if known is not None and (idle := self._agent_clocks.pop(agent_id, None)) is not None:
            idle.cancel()
            self._agent_moved(known, arm=True)

    def _living_ceiling(self: "AgentRunner", agent_id: str, hours: int) -> None:
        """`_arm_living_ceiling`'s hours are up: the agent stops as the turn's limit stops one that
        outlived its answer (`_over_living`) - failed with why (LIVED_TOO_LONG), its copy kept -
        but not while a card of it waits for the user, as a To-do task's turn that waits is spared
        (`_todo_ceiling`): looked at again a minute later. Nothing for one that ended."""
        self._away_timers.pop(agent_id, None)
        work, known = self._own_work.get(agent_id), self._ctxs.get(agent_id)
        if work is None or work.done() or known is None or not self._lives_on(agent_id):
            return  # (ended, or waited for by its answer again: `_no_copy_lives`)
        with self._factory() as session:
            waits = any(
                session.scalar(query.limit(1)) is not None
                for query in (
                    select(Command.id).where(
                        Command.agent_id == agent_id, Command.status == "proposed"
                    ),
                    select(Question.id).where(
                        Question.agent_id == agent_id, Question.status == "pending"
                    ),
                    select(FileChange.id).where(
                        FileChange.agent_id == agent_id, FileChange.status == "proposed"
                    ),
                    select(WebRequest.id).where(
                        WebRequest.agent_id == agent_id, WebRequest.status == "proposed"
                    ),
                )
            )
        if waits:
            later = self.call_later or asyncio.get_running_loop().call_later
            self._away_timers[agent_id] = later(MINUTE, self._living_ceiling, agent_id, hours)
            return
        self._stopped_one[agent_id] = LIVED_TOO_LONG.format(
            hours=hours, s="" if hours == 1 else "s"
        )
        self._set_agent(known.cid, agent_id, stopped_by_koloni=True)
        work.cancel()

    def _waits_for_user(self: "AgentRunner", session, run_id: str) -> bool:
        """Whether a turn waits for the user's word: a card, a command or a change asked about."""
        run = session.get(Run, run_id)
        if run is None:
            return False
        return (
            run.status == "waiting_approval"
            or self._asking.get(run_id, 0) > 0
            or any(
                session.scalar(query.limit(1)) is not None
                for query in (
                    select(Command.id).where(
                        Command.run_id == run_id, Command.status == "proposed"
                    ),
                    select(FileChange.id).where(
                        FileChange.run_id == run_id, FileChange.status == "proposed"
                    ),
                )
            )
        )

    def _progress(self: "AgentRunner", run_id: str, arm: bool = False) -> None:
        """Something real moved in a turn - a file of it changed, an agent finished its work, a
        command that failed passed (`_counted`): its clock of minutes with nothing moving
        (`unattended`) starts again. `arm`: start its clock (a To-do task's turn); without it, a
        turn with no clock is not timed. At their end: `_progress_due`."""
        if (timer := self._progress_timers.pop(run_id, None)) is not None:
            timer.cancel()
        elif not arm:
            return
        with self._factory() as session:
            minutes = unattended(session)[0]
        later = self.call_later or asyncio.get_running_loop().call_later
        self._progress_timers[run_id] = later(minutes * 60.0, self._progress_due, run_id)

    def _progress_due(self: "AgentRunner", run_id: str) -> None:
        """`_progress`'s minutes are up: the turn stops as one over its budget does, failed with
        why (NO_PROGRESS) - unless it is not idle, and its clock starts again: it waits for the
        user (`_waits_for_user`), a command of it runs that does not keep running (a server's
        does not count) or a model step is under way (a command has no time limit unless the
        app's Longest command is set - the turn's ceiling of hours, where one is set, ends one
        that hangs), an agent below
        the Orchestrator moved within those minutes - a call of its work brought something new,
        or its work moved (`_worked_below`, `_agent_moved`; not an answer to a message: an
        exchange of messages alone does not keep it going) - or within those minutes a file of it
        changed (a native CLI's own edits too, on record as they are seen) or an agent of it
        finished. Nothing for a turn no longer on record."""
        with self._factory() as session:
            minutes = unattended(session)[0]
            if session.get(Run, run_id) is None:
                return
            since = now() - timedelta(minutes=minutes)
            busy = (
                self._waits_for_user(session, run_id)
                or (self._worked_below.get(run_id, since) > since)
                or any(
                    session.scalar(query.limit(1)) is not None
                    for query in (
                        select(Command.id).where(
                            Command.run_id == run_id,
                            Command.status == "running",
                            Command.keep_running.is_(False),
                        ),
                        select(Message.id).where(
                            Message.run_id == run_id, Message.status == "streaming"
                        ),
                        select(Agent.id).where(Agent.run_id == run_id, Agent.ended_at >= since),
                        select(FileChange.id).where(
                            FileChange.run_id == run_id, FileChange.created_at >= since
                        ),
                    )
                )
            )
        if busy:
            self._progress_timers.pop(run_id, None)
            self._progress(run_id, arm=True)
            return
        self._over_budget(run_id, NO_PROGRESS.format(minutes=minutes))

    # --- a sub-agent's own clock -----------------------------------------------------

    def _moved(self: "AgentRunner", ctx: Ctx) -> None:
        """`_counted`: something real of an agent's work moved - a file of its own changed, a
        failing command of it passed, an agent it opened finished: the turn's clock starts
        again (`_progress`), and so does its own (`_agent_moved`)."""
        self._progress(ctx.run_id)
        self._agent_moved(ctx)

    def _agent_moved(self: "AgentRunner", ctx: Ctx, arm: bool = False, told: bool = False) -> None:
        """A sub-agent's work moved - `_moved`, or a call of it that brought something new
        (`signs.Counts.heard`) - so its turn sees it at work (`_worked_below`) and its own clock
        starts again, its word of being idle unsaid. `arm`: its clock is set and nothing moved -
        it starts its work (`_run_child`: an agent opened moves its opener, not itself), or its
        minutes ran out (`_agent_due`: `told`, whether it was told it was idle). The clock is
        WATCHED_MINUTES, else - an agent that works on after its answer - Settings' minutes; at
        their end `_agent_due`. Not an answer to a message (an exchange of messages alone keeps
        nothing going), nor the Orchestrator, nor a speech, nor a CLI working with its own tools -
        whose own reads KOLONİ does not see: none is armed for them. shortcut: a native CLI that
        `cli_surface` runs the older way after its start has none either; arm it there if one is
        seen idle."""
        if not ctx.depth or ctx.answering:
            return
        if not arm:
            self._worked_below[ctx.run_id] = now()  # (alive for `_progress_due`)
            if ctx.agent_id in self._agent_stamps:  # (since when: `_idle_for` - its clock or not)
                self._agent_stamps[ctx.agent_id] = now()
        if (timer := self._agent_clocks.pop(ctx.agent_id, None)) is not None:
            timer.cancel()
        elif not arm or ctx.discussion or getattr(ctx.model, "native", False):
            return
        later = self.call_later or asyncio.get_running_loop().call_later
        minutes = self._agent_minutes(ctx)
        self._agent_clocks[ctx.agent_id] = later(minutes * 60.0, self._agent_due, ctx, told)
        self._agent_stamps.setdefault(ctx.agent_id, now())  # (its clock's first start)

    def _agent_minutes(self: "AgentRunner", ctx: Ctx) -> int:
        """`_agent_moved`'s minutes: WATCHED_MINUTES, or Settings' for one nobody may watch - an
        agent that works on after its answer (`_lives_on`), the one the clock stops."""
        if not self._lives_on(ctx.agent_id):
            return WATCHED_MINUTES
        with self._factory() as session:
            return unattended(session)[0]

    def _agent_clock_off(self: "AgentRunner", agent_id: str) -> None:
        """`_forget_turn`: an agent's own clock goes with its turn."""
        self._agent_stamps.pop(agent_id, None)
        if (timer := self._agent_clocks.pop(agent_id, None)) is not None:
            timer.cancel()

    def _idle_for(self: "AgentRunner", session, agent_id: str) -> int | None:
        """agents_at_work: the whole minutes, 1 or more, since nothing of an agent's work moved by
        its own clock (`_agent_moved`) - None for an agent with none, one ended, or one that waits
        on what has a time of its own or on someone else (`_agent_busy`: a command of it that
        does not keep running, a card, an agent it opened). Its model at work is no such wait: an
        agent that writes, or calls
        again and again, with nothing moving is said so. A note of KOLONİ's that wakes the
        Orchestrator (a background command's silence) moves no agent's clock."""
        stamp = self._agent_stamps.get(agent_id)
        if stamp is None or (minutes := int((now() - stamp).total_seconds() // 60)) < 1:
            return None
        busy = self._agent_busy(session, agent_id, stamp, model=False)
        return None if busy is not False else minutes

    def _agent_due(self: "AgentRunner", ctx: Ctx, told: bool = False) -> None:
        """`_agent_moved`'s minutes are up. An agent whose work ended: nothing. One busy
        (`_agent_busy`): its clock starts again. Else, where it was not `told` since it last
        moved, it is told so (AGENT_IDLE_NUDGE), and its opener too (AGENT_IDLE_TOLD: a fact,
        the opener decides), and its clock starts again. Where it was, nothing more - its clock
        starts again, told, till it moves - but one that works on after its answer, which nobody
        may watch, KOLONİ stops (`stop_agent`), failed with why (AGENT_IDLE), as its hours'
        ceiling does. A CLI session is busy while it is heard from (`last_event_at`: a word or a
        call), which is all that shows of its model's time.
        shortcut: one `stop_agent` cannot stop - one not opened by spawn_agent, a turn on a
        message - is told, then left to the turn's clocks; its clock ends here."""
        self._agent_clocks.pop(ctx.agent_id, None)
        ctx = self._ctxs.get(ctx.agent_id, ctx)  # (as it runs now: its model may have changed)
        if getattr(ctx.model, "native", False):  # (none for it: `_agent_moved`)
            return
        minutes = self._agent_minutes(ctx)
        heard = getattr(ctx.model, "session", False)
        with self._factory() as session:
            busy = self._agent_busy(
                session, ctx.agent_id, now() - timedelta(minutes=minutes), heard
            )
        if busy is None:
            return
        if busy or not told or not self._lives_on(ctx.agent_id):
            if not (busy or told):
                self._word_to(ctx, AGENT_IDLE_NUDGE.format(minutes=minutes))
                said = AGENT_IDLE_TOLD.format(name=ctx.name or ctx.role, minutes=minutes)
                self._tell_opener_said(ctx, said)
            self._agent_moved(ctx, arm=True, told=told or not busy)
            return
        stopping = asyncio.ensure_future(
            self.stop_agent(ctx.agent_id, failed=AGENT_IDLE.format(minutes=minutes))
        )
        self._telling.add(stopping)  # (held till it is done, as a notice is)
        stopping.add_done_callback(self._telling.discard)

    def _agent_busy(
        self: "AgentRunner",
        session,
        agent_id: str,
        since,
        heard: bool = False,
        model: bool = True,
    ) -> bool | None:
        """`_agent_due`: None where an agent's work ended; else whether something of it is under
        way, which has a time limit of its own or waits for someone else: it waits itself (for
        its place, a file another holds, an agent it opened), a call of it is open (a card - not a
        secret's -, a command, a reply it waits for), a command of it waits or runs - not one that
        keeps running, a server's -, its model writes a message, a card
        of it waits for the user, or an agent it opened is at work - or a file of its own changed
        `since` (a native CLI's own edits, on record as they are seen, and never counted).
        `heard`: a CLI session, whose model's time shows only as a word or a call of it on record
        (`last_event_at`) - it is under way where it was heard from a minute past `since`: the
        stamp of the call that set its clock comes a moment after it (`_counted`), and is no sign.
        shortcut: its thinking, and a word of its own retry, write no record: a session that
        thinks for the minutes without a word or a call is taken for idle; stamp them if seen.
        `model` False (`_idle_for`): its model at work - a message it writes - is not under way."""
        agent = session.get(Agent, agent_id)
        if agent is None or agent.status in AGENT_TERMINAL:
            return None
        after = since + timedelta(minutes=1)
        return agent.status != "running" or any(
            session.scalar(query.limit(1)) is not None
            for query in (
                select(Agent.id).where(
                    Agent.id == agent_id, (Agent.last_event_at >= after) if heard else false()
                ),
                select(ToolCall.id).where(
                    ToolCall.agent_id == agent_id,
                    ToolCall.status.in_(("pending", "running")),
                    ToolCall.id.not_in(list(self._secret_asks)),
                ),
                select(Command.id).where(
                    Command.agent_id == agent_id,
                    Command.status.in_(("proposed", "running")),
                    Command.keep_running.is_(False),
                ),
                select(Message.id).where(
                    Message.agent_id == agent_id,
                    (Message.status == "streaming") if model else false(),
                ),
                select(Question.id).where(
                    Question.agent_id == agent_id, Question.status == "pending"
                ),
                select(FileChange.id).where(
                    FileChange.agent_id == agent_id,
                    (FileChange.status == "proposed") | (FileChange.created_at >= since),
                ),
                select(Agent.id).where(
                    Agent.parent_agent_id == agent_id, Agent.status.not_in(AGENT_TERMINAL)
                ),
            )
        )

    # --- an Orchestrator whose model is slow ----------------------------------------------

    def _slow(self: "AgentRunner", ctx: Ctx, arm: bool = False) -> None:
        """The Orchestrator of a turn heard from its model - a step began, words
        or thinking came, a call of it began or ended (`_set_agent`'s `last_event_at`, `_touch`) -
        or, `arm`, its model is asked now: its slow clock starts again.
        Not `_progress`'s notion of a turn that moves: an open model step is busy there, and here
        that is the slow model itself.
        shortcut: no sub-agent has one - a provider that fails it moves it on (`_moved_on`), and
        its opener waits in a call; give it one if a slow sub-agent is felt.
        shortcut: a step's tool call being written gives no word (no delta): one written for
        WATCHED_SLOW_MINUTES is asked about too; count its pieces if that is seen.
        shortcut: its own answer to a message and its speech in a discussion, beside its work,
        neither touch the clock nor have one (`_slow_off` too); give them one if a slow speech is
        felt."""
        if arm:
            self._hearing(ctx)  # (what its model is sent now holds the user's words so far)
        if ctx.depth or ctx.answering or ctx.discussion:
            return
        slow = self._slow_turns.get(ctx.run_id)
        if slow is None and arm:
            slow = self._slow_turns[ctx.run_id] = _Slow(ctx.agent_id)
        if slow is None or slow.agent_id != ctx.agent_id or not (arm or slow.timer):
            return
        self._slow_off(ctx)
        self._slow_timer(ctx.run_id)

    def _slow_timer(self: "AgentRunner", run_id: str) -> None:
        """`_slow`'s clock, set anew: WATCHED_SLOW_MINUTES from now."""
        slow = self._slow_turns[run_id]
        if slow.timer is not None:
            slow.timer.cancel()  # (one that went off: nothing)
        later = self.call_later or asyncio.get_running_loop().call_later
        slow.timer = later(WATCHED_SLOW_MINUTES * 60.0, self._slow_due, run_id)

    def _slow_off(self: "AgentRunner", ctx: Ctx) -> None:
        """`_slow`: its model is no longer asked, or was heard from - no clock."""
        slow = self._slow_turns.get(ctx.run_id)
        if (
            slow is not None
            and slow.agent_id == ctx.agent_id
            and not (ctx.depth or ctx.answering or ctx.discussion)
        ):
            slow.off()

    def _slow_dropped(self: "AgentRunner", run_id: str) -> None:
        """`_forget_turn`: what `_slow_ended` did not take - nothing is left of the turn."""
        if (slow := self._slow_turns.pop(run_id, None)) is not None:
            slow.off()

    def _slow_ended(self: "AgentRunner", ctx: Ctx) -> None:
        """`_loop_end`: the Orchestrator's work is over - its clock goes."""
        if not (ctx.depth or ctx.answering or ctx.discussion):
            self._slow_dropped(ctx.run_id)

    def _slow_due(self: "AgentRunner", run_id: str) -> None:
        """`_slow`'s minutes are up: KOLONİ's line in the chat says so, once - the clock is set
        again only when its model is heard from - unless the wait is not the model's: a card or
        anything else of the turn waits for the user (they are slow, not the model), a call of the
        Orchestrator's is at work (KOLONİ's time: a sub-agent, a command), or it is not at work
        itself (in line for a place): then its clock starts again. Nothing is stopped: Stop is
        the user's.
        shortcut: the line is said once a turn (`_koloni_line`), so a second silence of the same
        model in it is not said again; word them apart if users miss it.
        shortcut: a CLI's spawn_agent answered at once stays at work on record till its sub-agent
        is back - no line meanwhile; tell the two apart if a CLI is seen silent then."""
        slow = self._slow_turns.get(run_id)
        ctx = self._ctxs.get(slow.agent_id) if slow is not None else None
        if slow is None or ctx is None or slow.timer is None:
            return
        with self._factory() as session:
            lead = session.get_one(Agent, ctx.agent_id)
            busy = (
                lead.status != "running"
                or self._waits_for_user(session, run_id)
                or (
                    session.scalar(
                        select(ToolCall.id)
                        .where(
                            ToolCall.agent_id == ctx.agent_id,
                            ToolCall.status.in_(("pending", "running")),
                            ToolCall.id.not_in(list(self._secret_asks)),
                        )
                        .limit(1)
                    )
                    is not None
                )
            )
            provider, model = shown_name(lead.provider_name or "Its CLI"), lead.model_id
        if busy:
            self._slow_timer(run_id)
            return
        said = SLOW_SILENT.format(
            who=f"{provider} · {model}" if model else provider, minutes=WATCHED_SLOW_MINUTES
        )
        self._koloni_line(ctx.cid, run_id, said)

    @staticmethod
    def _cannot_be_held(model: ModelClient | None, provider: Provider | None = None) -> bool:
        """Whether an agent would work with tools of its own, and so cannot be held to KOLONİ's
        rules for what it does unasked. Such a CLI has tools, web tools and sub-agents of its
        own, and KOLONİ sees of them only what it asks about: Codex, Claude Code and Copilot ask
        before each tool KOLONİ judges, and native agy through its hook, but what each does
        without asking (its own rules, agy that reads) is not held. That goes for every one of
        them. Told by the client (`native`), or by how its provider is set up
        (`providers.OWN_TOOLS`) - either is enough."""
        return bool(getattr(model, "native", False)) or (
            provider is not None and works_with_own_tools(provider)
        )
