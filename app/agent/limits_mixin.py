"""The limits an agent works within - `LimitsMixin`: a turn's tokens and KOLONİ's monthly budget,
a role's steps and tokens, the app's step limit and the Continue card at it, how near an agent
is to a limit, the loop guard that stops an agent going round in circles, the clocks of no
progress, and the card about a slow Orchestrator model.
"""

import asyncio
import contextlib
import time
from collections import Counter
from collections.abc import AsyncGenerator
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING

from sqlalchemy import false, func, select

from app.agent.cards import _at_a_step_limit, _goes_on, _steps_of_chain
from app.agent.ctx import Ctx, _NobodyToAsk, _Slow, _Transcript
from app.agent.words import (
    AGENT_TERMINAL,
    ANSWER_PREFIX,
    CONTINUE_WORDS,
    GIVEN_UNDONE,
    LEFT_UNDONE,
    MAX_WHY,
    MINUTE,
    STEPS_ASKED,
    STEPS_CONTINUE,
    STEPS_STOP,
    TEAM_STOPPED,
    USER_STOPPED_HERE,
)
from app.api.usage import month_spend
from app.db.models import (
    Agent,
    Command,
    Conversation,
    FileChange,
    Flag,
    Message,
    OwnRequest,
    Provider,
    Question,
    Run,
    ToolCall,
    now,
)
from app.db.settings_models import app_settings
from app.llm.model_client import ModelClient, ModelInfo, ModelUnavailable, OwnStop
from app.llm.model_session import SessionStop
from app.llm.providers import works_with_own_tools
from app.nights import away
from app.shapes.serialize import question_out
from app.teams import recipe_run
from app.teams.roles import find_role, shown_name
from app.toolbox import signs
from app.toolbox.tools import ToolError
from app.workspace import standing_asks

if TYPE_CHECKING:
    from app.agent import AgentRunner

# An agent that came to what its role lets one agent use: KOLONİ's own rule (OwnStop).
ROLE_STEPS = "stopped at its role's limit of {limit} step{s}"
ROLE_TOKENS = "stopped at its role's limit of {limit} tokens: it used {used}"
# In a turn that is not a night's job, the first time the Orchestrator's loop guard stops it,
# it is told this and goes on (its counts start again); the next time, the user is asked on a card.
CIRCLING_NUDGE = (
    "KOLONİ: you seem to go round in circles: {tool} again and again, with the same "
    "result, and nothing moved in between. Try a different approach, or report what "
    "you did and end."
)
CIRCLING_ASKED = (
    "The Orchestrator has no step limit, and it seems to go round in circles: {why} "
    "Go on lets it carry on; Stop here ends it, with what it did so far. With no "
    "answer in 10 minutes its turn ends, its work kept."
)
CIRCLING_GO_ON = "Go on"
# The first time a sub-agent's loop guard stops it, it is told this and goes on (its counts
# start again); the next time it ends, failed with why, and its opener hears it - no card.
AGENT_NUDGE = (
    "KOLONİ: you keep repeating {tool} and nothing has changed between the calls. Try another "
    "way, or write your report and end."
)
# How long that card waits: then the turn ends by itself, so a queued message, the To-do run or
# the night goes on. shortcut: a fixed 10 minutes, not a setting; make it one if users ask.
CIRCLING_WAIT = 600.0
CIRCLING_NO_ANSWER = "No answer in 10 minutes"
# Said on the desktop as the card goes up.
CIRCLING_TOLD = (
    "The Orchestrator seems stuck: it repeated {tool} with the same result. Go on "
    "or Stop here in the chat; with no answer in 10 minutes its turn ends, its work "
    "kept."
)
# KOLONİ's line where nobody answered it.
CIRCLING_REPORT = (
    "No answer in 10 minutes: the Orchestrator's turn ended here, its work kept. It "
    "had opened {agents} and changed {files} in the project; it got stuck repeating "
    "{tool}."
)
CIRCLING_LANDED = "The Orchestrator ended after this turn's work was in the project: {why}"
TODO_TOO_LONG = (
    "stopped after {hours} hour{s}, the longest a To-do task's turn works: what it did is kept"
)
# A turn nobody watches - a To-do task's, a night's job - whose Orchestrator
# counts no steps, ends where nothing real moved for Settings' minutes (`_progress`).
NO_PROGRESS = (
    "stopped: nothing moved in {minutes} minutes - no file of the turn changed, no "
    "agent finished its work, no failing command passed"
)
# A sub-agent's own clock (`_agent_moved`): in a turn the user can be asked in, this many
# minutes with nothing of its work moving; in any other, Settings' "Stuck after" minutes. Told
# once (AGENT_IDLE_NUDGE), then stopped (AGENT_IDLE). shortcut: a constant, not a setting;
# make it one if users ask.
WATCHED_MINUTES = 10
AGENT_IDLE_NUDGE = (
    "KOLONİ: nothing of your work has moved for {minutes} minutes. Try another way, or write "
    "your report and end."
)
AGENT_IDLE = "stopped: nothing of its work moved for {minutes} minutes"
# What the opener of an agent KOLONİ's loop guard or its idle clock
# stopped is told last (`_see_through_failed`); and, gone on with in a later turn, what it is told
# with its result (`_stopped_before`), as STOPPED_BEFORE is of a step limit.
TRY_ANOTHER_WAY = (
    "Do not open the same job the same way again: give a narrower job, give it to another role "
    "or to a stronger model (tier), or do it yourself."
)
STOPPED_CIRCLING = (
    "{name} was stopped last time ({why}) - give it a narrower task, another role or a stronger "
    "model rather than the same task again.\n\n"
)
# Seen live: the Orchestrator reopened a lead that had failed at its step limit three times, the
# same task each time - told so with what the reopened one did (`_go_on`).
STOPPED_BEFORE = (
    "{name} failed last time at its step limit ({why}) - give it a smaller task or more steps, "
    "rather than the same task again.\n\n"
)
# A role whose agents KOLONİ stopped this often in a turn, going round or moving nothing, is opened
# again only on the user's word (`_third_opening`): asked on the spawn's card, or refused.
STOPPED_TWICE = 2
THIRD_ASKED = (
    "{role} was stopped twice this turn for going round in circles or moving nothing. Open it "
    "again?"
)
THIRD_REFUSED = (
    "{role} was stopped twice this turn; it is not opened a third time while nobody is here. Do "
    "the rest yourself, or end and say what is not done and why."
)
# The last step of an agent the loop guard stopped (`_last_step`, `_last_word`): told this, with no
# tools, for this many seconds at most.
LAST_STEP = (
    "KOLONİ stopped you: {why} In a few lines, write what you did and what is left. Call no tools."
)
LAST_STEP_SECONDS = 60.0
# In a turn that is not a night's job, the Orchestrator's model silent this long is asked about
# on a card (`_slow`) - measured 20 Nov 2026: Codex at its 5-hour limit answered every 7-10 min;
# a CLI's own silence limit (`model_first_token_seconds`, 15 min) is longer, so the card comes
# first. shortcut: a constant, not a setting; make it a setting if the user asks.
WATCHED_SLOW_MINUTES = 5
SLOW_SILENT = "{who} has not answered for {minutes} min."
SLOW_ASKED = "{said} Keep waiting, or stop this turn and pick another model?"
SLOW_WAIT = "Keep waiting"
SLOW_STOP = "Stop and pick another model"
# shortcut: one wording for every Orchestrator - a plan turn's (the team's strongest model) and a
# comparison side's (that side's model) are picked elsewhere; word it from `would_run`'s source
# if a user is seen sent to the wrong place.
SLOW_STOPPED = (
    "You stopped this turn: {said} What it did so far is kept. To go on, pick another "
    "model for the Orchestrator - in the chat's model picker, or on the Agents page "
    "where the Orchestrator role has a model of its own - and send your message again."
)

# How a stop at the end of the steps given once more (`GIVEN_ONCE`) is on
# record (not "step_limit", whose words everywhere say the app's limit).
GIVEN_LIMIT = "stopped after the {steps} steps it was given"

# Near a limit (`_near_a_limit`): from this many steps left, or this share of the role's
# tokens spent. Fixed, as the signs' counts are.
WRAP_UP_STEPS = 2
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

OVER_LIMIT = "this turn used {used} tokens, over the limit of {limit}"
# Where the stop cut a step or a CLI at work: what that had spent by then is not all known.
OVER_LIMIT_AT_LEAST = "this turn used at least {used} tokens, over the limit of {limit}"
# What an agent is on record as having spent: all it sent and all it wrote.
SPENT = func.coalesce(Agent.input_tokens_total, 0) + func.coalesce(Agent.output_tokens, 0)
# The same of a request KOLONİ made itself in a turn: the turn spent it, no agent did.
ASKED = func.coalesce(OwnRequest.input_tokens, 0) + func.coalesce(OwnRequest.output_tokens, 0)

# A team's lead's steps on top of the app's limit, for each step of its recipe
# (`_recipe_steps`): open the step's agents, wait for them, read what came back, one to spare.
LEAD_STEPS_PER_RECIPE_STEP = 4
# Each Ask for changes runs the recipe again from its loop's step, so it gives its runner
# the recipe's steps once more - for this many rounds at most: past them a loop the user keeps
# sending back stops at the limit, not runs on unbounded.
ASKED_ROUNDS_PAID = 3
# Settings › Limits and money's "Steps an agent may take" (the `flags` row STEPS_FLAG); or
# `config.max_steps`. Held to MOST_STEPS_RANGE.
STEPS_FLAG = "max_steps"
MOST_STEPS_RANGE = (5, 200)


def app_steps(session, default: int) -> int:
    """The app's step limit for one agent's job, from the `flags` row STEPS_FLAG (Settings ›
    Limits and money): `default` where there is no row or its value is no whole number; a value
    outside MOST_STEPS_RANGE is held to that range."""
    row = session.get(Flag, STEPS_FLAG)
    try:
        low, high = MOST_STEPS_RANGE
        return min(high, max(low, int(row.value))) if row else default
    except ValueError:
        return default


@dataclass
class _LastWord:
    """The last step of a CLI session the loop guard stopped (`_last_word_bound`): its transcript
    (its message there counts as no step), the timeout it is held to, and the end it takes once
    that step is given (`end`; None: not given yet)."""

    transcript: _Transcript
    bound: asyncio.Timeout
    end: tuple[str, str | None] | None = None


def _session_stop(end: tuple[str, str | None]) -> SessionStop:
    """The SessionStop that ends a CLI session with the end `_circled` gave: (status, why)."""
    stop = SessionStop(end[1] or "")
    stop.ended = end[0]
    return stop


class LimitsMixin:
    """`AgentRunner`'s part for limits: budgets and token limits, step limits and the Continue
    card, the loop guard's and the idle clock's stops, and the card about a slow model."""

    def _over_budget(self: "AgentRunner", run_id: str, why: str | int) -> None:
        """Stop a turn the way Stop does - every agent, command and CLI of it ends with it - and
        have it recorded as failed, with `why`: a reason, or the token limit it went over (its
        sentence is made at the end: `_why_over`). Also how a turn that sent its planted test key
        out is stopped. Nothing where the turn is not running, or is stopped so already."""
        task = self._tasks.get(run_id)
        if task is None or run_id in self._over:
            return
        self._over[run_id] = why
        task.cancel()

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
        itself for them (`OwnRequest`) - and whether any of that was cut short."""
        spent = [
            session.execute(
                select(func.sum(tokens), func.max(of.cut_short)).where(of.run_id == run_id)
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
        at each message of it, against what the turn's others have reported. A job while
        the user is away is held to its night's time and money, and to the job's ceiling of
        hours, too (`_hold_to_away`)."""
        self._hold_to_away(ctx)
        with self._factory() as session:
            limit = app_settings(session).turn_token_limit
            used = limit and self._turn_spent(session, ctx.run_id)[0]
        if limit and used and used > limit:
            self._over_budget(ctx.run_id, limit)
            raise asyncio.CancelledError

    def _hold_to_role(self: "AgentRunner", ctx: Ctx, taken: int | None) -> None:
        """Before a model step, or a CLI, is started: an agent that has come to what its
        role lets one agent use stops here - that agent, not the turn (OwnStop: a rule of
        KOLONİ's own, so no class of failure and no advice about other providers).
        `taken`: the model steps of the job at hand so far (its task, or a turn on a
        message), as the app's own step limit counts them; a job given steps on top
        (`_given_steps`) is not held to its role's steps here: its budget holds it
        (`_step_limit`). Tokens: all the agent has
        reported, as the turn's token limit counts them - a model that reports nothing is
        not held. A CLI session is held at each message it writes (`_Transcript`), which
        is the step KOLONİ counts of it; one at work with its own tools takes none
        (`taken` is None). Either reports what it spent when it ends: by tokens it is
        held before it starts, a first or a later time. An agent `_halt` marked (its team
        stopped by the user, say) stops here too, with its why. An agent KOLONİ stopped that
        takes a step again - a reply turn on a message - is no longer marked as stopped by it: a
        stop of it after this is a new one, counted (`_koloni_stop`). Its last step after the
        loop guard's stop does not come here."""
        self._koloni_stopped.pop(ctx.agent_id, None)
        if ctx.agent_id in self._halted:
            self._stopped_by_koloni(ctx)
            raise OwnStop(self._halt_why.get(ctx.agent_id, TEAM_STOPPED))
        # (A job on a budget given on top runs its steps, not the role's.)
        if (
            taken is not None
            and ctx.role_steps is not None
            and (
                ctx.agent_id not in self._given_steps
                and taken + self._role_before(ctx) >= ctx.role_steps
            )
        ):
            self._stopped_by_koloni(ctx)
            raise OwnStop(
                ROLE_STEPS.format(limit=ctx.role_steps, s="" if ctx.role_steps == 1 else "s")
            )
        if ctx.role_tokens is None:
            return
        with self._factory() as session:
            used = session.scalar(select(SPENT).where(Agent.id == ctx.agent_id)) or 0
        if used > ctx.role_tokens:
            self._stopped_by_koloni(ctx)
            raise OwnStop(ROLE_TOKENS.format(limit=ctx.role_tokens, used=used))

    def _role_before(self: "AgentRunner", ctx: Ctx) -> int:
        """The steps of its own work an agent took before this job, where it was told to go on:
        in this turn, and in the earlier turns it goes on from (`continues_id`), as their records
        have them (`_steps_of_chain`, read once). 0 where its job's steps do not add up with its
        others (`_role_counts`)."""
        if not self._role_counts(ctx):
            return 0
        if ctx.agent_id not in self._role_taken and ctx.continues_id:
            with self._factory() as session:
                self._role_taken[ctx.agent_id] = _steps_of_chain(session, ctx.continues_id)
        return self._role_taken.get(ctx.agent_id, 0)

    def _given_limit(self: "AgentRunner", ctx: Ctx) -> str:
        """How a stop at the end of a job's steps is on record: "step_limit" (the app's limit)
        or, for a job given steps on top (`_given_steps`), GIVEN_LIMIT with that number - so the
        words that say the app's limit are not said of it."""
        given = self._given_steps.get(ctx.agent_id)
        return "step_limit" if given is None else GIVEN_LIMIT.format(steps=given)

    def _role_counts(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a job's steps add up with its agent's others against its role's limit. Not an
        answer's or a discussion's (`_goes_on`), nor one with a step limit of its own (a speech):
        each time it is woken counts on its own."""
        return _goes_on(ctx) and not ctx.max_steps

    def _role_now(self: "AgentRunner", ctx: Ctx) -> Ctx:
        """The agent's context with its role's step and token limits as they stand now (the user
        may have changed them since it was opened); where the role is gone, the ones it had. The
        role is found by name: an agent's record keeps no role id."""
        with self._factory() as session:
            role = find_role(session, ctx.role)
        return (
            ctx
            if role is None
            else replace(ctx, role_steps=role.max_steps, role_tokens=role.max_tokens)
        )

    def _stopped_by_koloni(self: "AgentRunner", ctx: Ctx) -> None:
        """Mark an agent as stopped by a limit, a rule or a count of KOLONİ's own
        (`stopped_by_koloni`): so its track record (`app.teams.record`) counts it as KOLONİ's
        stop, not as its failure."""
        self._set_agent(ctx.cid, ctx.agent_id, stopped_by_koloni=True)

    def _near_a_limit(self: "AgentRunner", ctx: Ctx) -> str:
        """What an agent is told before a step near the end of what it may do - one of its
        last steps, or most of its role's tokens spent - so that it ends with a report
        rather than being cut off in the middle of its work; "" when it is not near one.
        A CLI session is told with a tool result (`_session_loop`), its steps left
        kept at each message it writes (`_Transcript`). shortcut: a CLI with tools of its own
        is told only what its first prompt says - of tokens, not of steps: nothing reaches it
        between its steps."""
        left = self._steps_left.get(ctx.agent_id)
        if left is not None and left <= WRAP_UP_STEPS:
            return WRAP_UP.format(near=f"you have {left} step{'' if left == 1 else 's'} left")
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

    def _step_limit(self: "AgentRunner", ctx: Ctx) -> int | None:
        """The most model steps one agent takes on a job: the steps given on top
        (`_given_steps`) where it has them, else the app's step limit with a team lead's room for
        its recipe (`_recipe_steps`). None for the Orchestrator, which has no count of its own and
        no Continue card: teams and the messages between them can run a fixed count out after
        the work is in the project. What holds it instead: the loop guard (`_counted`,
        `_circled`), a limit the user set - its role's own (the Orchestrator role's
        `max_steps`) - the turn's tokens, a night's limits (`_hold_to_away`), the clock of no
        progress in a To-do task's turn or a night's job (`_progress`), and Stop. KOLONİ's
        monthly budget stops it only in a night's job while its night runs - the night's money was
        held, as it began, to what the budget had left (`app.nights.away.most_money`); elsewhere a
        new turn waits there (`app.api.usage.over_budget`)."""
        if (given := self._given_steps.get(ctx.agent_id)) is not None:
            return given
        if not ctx.depth:
            return None
        return self._app_steps() + self._recipe_steps(ctx)

    async def _circled(self: "AgentRunner", ctx: Ctx) -> tuple[str, str | None] | None:
        """How an agent KOLONİ stopped (`_stuck`) ends, as (status, why) - or None where it goes
        on. A stop that is not the loop guard's (no `_circling` call) ends it failed with why. A
        sub-agent's loop guard: `_sub_circled`. The Orchestrator's loop guard (`_counted`), in a
        turn that is not a night's job (`_attended`; a To-do task's turn is one): the first time it
        is told to try another way and goes on, then the user is asked on a card
        (`_circling_goes_on`); on Go on it goes on (None), its counts started again. Otherwise it
        ends. In a night's job it ends failed with why on record, and the night goes on with the
        next. A To-do task's turn that fails so gets its fix round, then is blocked, and its
        chat's queue goes on (`backlog.turn_ended`). In a turn that is not a night's job, where
        work of it is in the project (a change applied), the value is "completed", with KOLONİ's
        line (CIRCLING_REPORT where nobody answered the card, else why in CIRCLING_LANDED): a
        guard does not make red a turn whose work landed. The Orchestrator's end is the turn's:
        nothing more is waited for or told (`_guard_ended`, `_loop_steps`)."""
        why = self._stuck.pop(ctx.agent_id)
        call_id = self._circling.pop(ctx.agent_id, None)
        if call_id is None:
            return "failed", why
        if ctx.depth:
            return self._sub_circled(ctx, call_id, why)
        attended = self._attended(ctx)
        said = await self._circling_goes_on(ctx, call_id, why) if attended else ""
        if said is True:
            self._counts.pop(ctx.agent_id, None)
            return None
        self._stopped_by_koloni(ctx)
        self._guard_ended.add(ctx.agent_id)
        with self._factory() as session:  # (written in the project, or a copy taken in)
            landed = attended and session.scalar(
                select(FileChange.id)
                .where(FileChange.run_id == ctx.run_id, FileChange.status == "applied")
                .limit(1)
            )
        if not landed:
            if said:
                self._koloni_line(ctx.cid, ctx.run_id, said)
            return "failed", why
        self._koloni_line(ctx.cid, ctx.run_id, said or CIRCLING_LANDED.format(why=why))
        return "completed", None

    def _sub_circled(
        self: "AgentRunner", ctx: Ctx, call_id: str, why: str
    ) -> tuple[str, str | None] | None:
        """`_circled` for a sub-agent's loop guard, in any turn - never a card, never a line in
        the chat. The first time it is told to try another way or end (AGENT_NUDGE), its counts
        start again, and it goes on (None). The next time KOLONİ stops it (`_koloni_stop`): it ends
        failed with why, which its opener hears as of any agent that failed
        (`_see_through_failed`), and the turn goes on. Not one that waits on its own work - a
        command of it that still runs, an agent it opened still at work (`_waits_on_its_own`) -
        whose polls of it say the same each time: its counts are dropped and it goes on (told
        once already); the same failure STOP_AT times stops it all the same."""
        if ctx.agent_id in self._circling_told:
            counts = self._counts.get(ctx.agent_id)
            if not (counts and counts.same_failure()) and self._waits_on_its_own(ctx.agent_id):
                self._counts.pop(ctx.agent_id, None)
                return None
            self._koloni_stop(ctx.cid, ctx.agent_id, why)
            return "failed", why
        with self._factory() as session:
            tool = session.get_one(ToolCall, call_id).name
        self._told_once(ctx, AGENT_NUDGE.format(tool=tool))
        self._counts.pop(ctx.agent_id, None)
        return None

    def _waits_on_its_own(self: "AgentRunner", agent_id: str) -> bool:
        """`_sub_circled`: whether a command of the agent's still runs (a server too) or an agent
        it opened is still at work."""
        with self._factory() as session:
            return any(
                session.scalar(query.limit(1)) is not None
                for query in (
                    select(Command.id).where(
                        Command.agent_id == agent_id, Command.status == "running"
                    ),
                    select(Agent.id).where(
                        Agent.parent_agent_id == agent_id, Agent.status.not_in(AGENT_TERMINAL)
                    ),
                )
            )

    def _said_counted(self: "AgentRunner", ctx: Ctx, text: str) -> None:
        """Count an agent's message as it is kept - an API step's, a CLI session's as it closes
        (`_Transcript.end`) - in its counts (`signs.Counts.said`): the same message from SIGN_AT
        on puts its sign on its record; at STOP_AT the call that follows stops it as any loop
        does (`_stop_if_stuck`, `_circled`) - a message with no call after it ends its work
        anyway. Not a speech in a discussion nor an answer to a message: a speaker calls nothing
        that would set its count back."""
        if ctx.answering or ctx.discussion:
            return
        found = self._counts.setdefault(ctx.agent_id, signs.Counts()).said(text)
        if found is not None:
            self._set_agent(ctx.cid, ctx.agent_id, sign=found)

    def _told_once(self: "AgentRunner", ctx: Ctx, words: str) -> None:
        """The loop guard's one word to an agent before it is stopped (`_circling_told`)."""
        self._circling_told.add(ctx.agent_id)
        self._word_to(ctx, words)

    def _word_to(self: "AgentRunner", ctx: Ctx, words: str) -> None:
        """A guard's word to an agent (`_told_once`, `_agent_due`): in what it sees from its next
        step on - a CLI session's with this call's result.
        shortcut: a native CLI hears it only on a run again (as `steer`)."""
        self._nudge(ctx, words)
        if getattr(ctx.model, "session", False):  # (it hears it with this call's result)
            self._heard_later.setdefault(ctx.agent_id, []).append(words)

    # --- an agent KOLONİ stopped: what is told of it, and its last step ------------------

    def _koloni_stop(self: "AgentRunner", cid: str, agent_id: str, why: str) -> None:
        """Mark a sub-agent stopped by KOLONİ's loop guard (`_sub_circled`) or its idle clock
        (`stop_agent`'s `failed`): on record as KOLONİ's own stop, and marked with why - so its
        opener is told to try another way (`_try_another_way`), and the loop guard's stop takes
        its last step (`_last_step_due`). The stop is also counted against its role in the turn
        (`_third_opening`), once while it stays marked (a call beside the one that stopped it may
        stop it again) - but not for an agent of a step of a team's recipe, nor one KOLONİ's own
        look opened (a `koloni_` call): what they open is theirs."""
        self._set_agent(cid, agent_id, stopped_by_koloni=True)
        counts = agent_id not in self._koloni_stopped and agent_id not in self._in_recipe
        self._koloni_stopped[agent_id] = why
        ctx = self._ctxs.get(agent_id)
        with self._factory() as session:
            call = session.get(ToolCall, session.get_one(Agent, agent_id).tool_call_id or "")
            counts = counts and not (call and call.provider_call_id.startswith("koloni_"))
        if ctx is not None and counts:
            self._stopped_roles.setdefault(ctx.run_id, Counter())[ctx.role.casefold()] += 1

    def _try_another_way(self: "AgentRunner", child: Ctx, error: str | None) -> str:
        """`_see_through_failed`'s last words of an agent KOLONİ stopped (`_koloni_stop`) whose
        end on record is that stop itself: the rule, TRY_ANOTHER_WAY. "" for any other end - its
        result stays as it is - and for an agent `_halt` marked (its team stopped, say): no
        try-again advice after a halt."""
        if child.agent_id in self._halted or self._koloni_stopped.get(child.agent_id) != error:
            return ""
        return f"\n\n{TRY_ANOTHER_WAY}"

    def _stopped_before(self: "AgentRunner", name: str, past: Agent) -> str:
        """`_go_on`'s words, told with its result, of an agent of an earlier turn that failed at
        a step limit (STOPPED_BEFORE) or that KOLONİ stopped going round in circles or moving
        nothing (STOPPED_CIRCLING); "" for any other end. Read from its record, as the turn that
        marked it is over: KOLONİ's own stop (`stopped_by_koloni`) with its loop guard's or idle
        clock's why."""
        error = past.error or ""
        if past.status != "failed":
            return ""
        if _at_a_step_limit(error):
            why = f"{self._app_steps()} steps" if error == "step_limit" else error
            return STOPPED_BEFORE.format(name=name, why=why)
        idle = AGENT_IDLE.split("{", 1)[0]
        if past.stopped_by_koloni and error.startswith((signs.CIRCLING, idle)):
            return STOPPED_CIRCLING.format(name=name, why=error)
        return ""

    def _third_opening(self: "AgentRunner", ctx: Ctx, call_id: str, role: str, recipe: bool) -> str:
        """`_propose`, before an agent of `role` is opened (spawn_agent, a go on): where KOLONİ
        stopped STOPPED_TWICE of the role's agents in this turn (`_koloni_stop`), it is opened only
        on the user's word. In a turn that is not a night's job (`_attended`) the spawn's own card
        asks it, whatever "Ask before opening" says, with THIRD_ASKED as its reason (`chosen_why`;
        the Orchestrator never answers that card for the user: `_spawn_word`). In a night's job
        it is not opened at all: ToolError with THIRD_REFUSED. "": no such opening - fewer
        stops, a step of a team's recipe (`recipe`), or a call of KOLONİ's own."""
        if (
            recipe
            or self._stopped_roles.get(ctx.run_id, Counter())[role.casefold()] < STOPPED_TWICE
        ):
            return ""
        with self._factory() as session:
            call = session.get(ToolCall, call_id)
            if call is not None and call.provider_call_id.startswith("koloni_"):
                return ""
        if not self._attended(ctx):
            raise ToolError(THIRD_REFUSED.format(role=role))
        return THIRD_ASKED.format(role=role)

    @staticmethod
    def _third_why(third: str, why: str | None) -> str | None:
        """`_propose`'s reason on the card: THIRD_ASKED first, then the reason it has besides
        (PAID_SWITCH's words, the opener's own why), cut at MAX_WHY - the yes answers both;
        `why` alone where `third` is ""."""
        return f"{third} {why}"[:MAX_WHY] if third and why else third or why

    def _third_heard(self: "AgentRunner", child: Ctx, yes: bool, why: str | None) -> None:
        """`_spawn_word`: the user's yes on the card of a third opening (its reason `why` starts
        with THIRD_ASKED) - its role's count in the turn starts again. Not a yes to any other card
        of the role, which asked nothing of its stops."""
        counted = self._stopped_roles.get(child.run_id, Counter())
        if yes and (why or "").startswith(THIRD_ASKED.format(role=child.role)):
            counted.pop(child.role.casefold(), None)

    def _last_step_due(self: "AgentRunner", ctx: Ctx, end: tuple[str, str | None]) -> bool:
        """Whether an agent `_circled` ended takes its last step: a sub-agent its loop guard has
        just stopped (`_koloni_stop`'s mark, with this why), working in KOLONİ's loop or a CLI
        session - not where its role's tokens or the turn's are spent already (the step would go
        past them). Never after the user's Stop or the Orchestrator's, a limit, its provider's
        failure (none of them comes here), a Stop of its team (`_halt`: it stops at its next
        step), nor for the Orchestrator (its end is the turn's)."""
        if not (
            ctx.depth
            and end[0] == "failed"
            and end[1]
            and self._koloni_stopped.get(ctx.agent_id) == end[1]
            and ctx.agent_id not in self._halted
            and not getattr(ctx.model, "native", False)
        ):
            return False
        with self._factory() as session:
            limit = app_settings(session).turn_token_limit
            if limit and self._turn_spent(session, ctx.run_id)[0] >= limit:
                return False
            used = session.scalar(select(SPENT).where(Agent.id == ctx.agent_id)) or 0
        return ctx.role_tokens is None or used < ctx.role_tokens

    async def _last_step(
        self: "AgentRunner", ctx: Ctx, info: ModelInfo, end: tuple[str, str | None]
    ) -> tuple[str, str | None]:
        """`_steps`: `_circled`'s end, after - where it is due (`_last_step_due`) - one more model
        step with no tools offered, told LAST_STEP, held to LAST_STEP_SECONDS and to the turn's own
        limits, as any step (`_hold_to_limit`): what it writes is its last message, what its opener
        reads as "What it said last". Not one of its steps (no limit counts it); its tokens are its
        role's, as any step's. A call it asks for is not run;
        a failure, the time running out or an empty answer leave its end as it was.
        shortcut: its history keeps its calls and their results while no tools are offered - a
        provider that refuses that (Anthropic's API may) fails the step, unmeasured; offer its
        tools and run none of its calls if a last step is seen refused."""
        if self._last_step_due(ctx, end):
            self._nudge(ctx, LAST_STEP.format(why=end[1]))
            with contextlib.suppress(Exception):  # (not a Stop: that ends it, as ever)
                async with asyncio.timeout(LAST_STEP_SECONDS):
                    await self._model_step(ctx, replace(info, tools_supported=False))
        return end

    def _last_word(
        self: "AgentRunner", ctx: Ctx, end: tuple[str, str | None], last: _LastWord
    ) -> str:
        """`_session_loop`'s call after which `_circled` ended a CLI session: where its last step is
        due (`_last_step_due`), LAST_STEP to go with the call's result, and LAST_STEP_SECONDS from
        now for its last message, which is no step (`_Transcript.last_word`: not counted, nor held
        to a step limit or its role's - only to the turn's own limits, as any step). Where none is
        due it raises the SessionStop of its end."""
        if not self._last_step_due(ctx, end):
            raise _session_stop(end)
        last.end, last.transcript.last_word = end, True
        last.bound.reschedule(asyncio.get_running_loop().time() + LAST_STEP_SECONDS)
        return f"\n\n{LAST_STEP.format(why=end[1])}"

    @staticmethod
    def _last_word_over(last: _LastWord) -> None:
        """`_session_loop`: a call after its last step was given ends the session - not run."""
        if last.end is not None:
            raise _session_stop(last.end)

    @staticmethod
    @contextlib.asynccontextmanager
    async def _last_word_bound(transcript: _Transcript) -> AsyncGenerator[_LastWord]:
        """`_session_loop`'s session, held to its last step's seconds once one is given
        (`_last_word`): however it ends then - its seconds up, its provider failing, a stop of
        any kind but Stop (a cancel), or its own end after its last message (`last.end`) - it
        ends with the loop guard's stop: failed, with its why, never a limit's (no card for
        more)."""
        last = _LastWord(transcript, asyncio.timeout(None))
        try:
            async with last.bound:
                yield last
        except (TimeoutError, ModelUnavailable, SessionStop) as exc:
            if last.end is None:
                raise
            raise _session_stop(last.end) from exc

    async def _circling_goes_on(
        self: "AgentRunner", ctx: Ctx, call_id: str, why: str
    ) -> bool | str:
        """`_circled` for the Orchestrator in a turn that is not a night's job: the first time it
        is told to try another way or end (CIRCLING_NUDGE) and goes on; after that the user is
        asked on a card (Go on / Stop here), told on the desktop too (`_tell_stuck`). True: it
        goes on. Else CIRCLING_REPORT where nobody answered in CIRCLING_WAIT, "" for any other
        answer, and False where nobody can be asked.
        shortcut: a native CLI hears the nudge only on a run again (as `steer`)."""
        with self._factory() as session:
            tool = session.get_one(ToolCall, call_id).name
        if ctx.agent_id not in self._circling_told:
            self._told_once(ctx, CIRCLING_NUDGE.format(tool=tool))
            return True
        ids: list[str] = []

        def no_answer() -> None:
            if ids and (asked := self._answers.get(ids[0])) is not None and not asked.done():
                asked.set_result(CIRCLING_NO_ANSWER)

        timer = (self.call_later or asyncio.get_running_loop().call_later)(CIRCLING_WAIT, no_answer)
        self._tell_stuck(ctx, tool)
        try:
            _status, word = await self._ask_user(
                ctx,
                call_id,
                {
                    "question": CIRCLING_ASKED.format(why=why.removeprefix(signs.CIRCLING)),
                    "options": [CIRCLING_GO_ON, STEPS_STOP],
                },
                leave=True,
                ids=ids,
                tell=False,
            )
        except _NobodyToAsk:
            return False
        finally:
            timer.cancel()
        word = word.removeprefix(ANSWER_PREFIX)
        if word != CIRCLING_NO_ANSWER:
            return word == CIRCLING_GO_ON or ""
        with self._factory() as session:
            agents = (
                session.scalar(
                    select(func.count())
                    .select_from(Agent)
                    .where(Agent.run_id == ctx.run_id, Agent.depth > 0)
                )
                or 0
            )
            files = (
                session.scalar(
                    select(func.count(func.distinct(FileChange.path))).where(
                        FileChange.run_id == ctx.run_id, FileChange.status == "applied"
                    )
                )
                or 0
            )
        return CIRCLING_REPORT.format(
            agents=f"{agents} agent{'' if agents == 1 else 's'}",
            files=f"{files} file{'' if files == 1 else 's'}",
            tool=tool,
        )

    def _tell_stuck(self: "AgentRunner", ctx: Ctx, tool: str) -> None:
        """Tell the desktop, as the card goes up, that the Orchestrator seems stuck - as a
        night's end is told (`away.send`): where notices are on, within `_toasts`. Never fails
        the turn."""
        with contextlib.suppress(Exception):
            with self._factory() as session:
                project = self._project(session, ctx.cid)
                if not (app_settings(session).notify_desktop and self._toasts.take(ctx.cid)):
                    return
                note = (project.name if project else None, CIRCLING_TOLD.format(tool=tool))
            away.send(note)

    def _arm_todo_deadline(self: "AgentRunner", run_id: str) -> None:
        """Start a To-do task's turn's clocks: its Orchestrator counts no steps, so the turn ends
        where nothing moves (`_progress`) and, as a last resort, at Settings' ceiling of hours
        (`away.unattended`; none where it is empty) - as one over its budget ends: failed with
        why, its copies kept - so its task gets its fix round, then is blocked, and the run goes
        on. No ceiling here for a night's job: it has its own (`_arm_deadline`)."""
        self._progress(run_id, arm=True)
        with self._factory() as session:
            hours = away.unattended(session)[1]
        if run_id in self._away_jobs or not hours:  # (a night's job: `_arm_deadline`)
            return
        later = self.call_later or asyncio.get_running_loop().call_later
        self._away_timers[run_id] = later(hours * 3600.0, self._todo_ceiling, run_id, hours)

    def _todo_ceiling(self: "AgentRunner", run_id: str, hours: int) -> None:
        """`_arm_todo_deadline`'s hours are up: the turn stops (TODO_TOO_LONG, `_over_budget`) -
        but not while it waits for the user's word (`_waits_for_user`; a To-do task's card waits
        for it), as a night's job that waits is spared (`_deadline`): its ceiling is then looked
        at again a minute later."""
        with self._factory() as session:
            waits = self._waits_for_user(session, run_id)
        if waits:
            later = self.call_later or asyncio.get_running_loop().call_later
            self._away_timers[run_id] = later(MINUTE, self._todo_ceiling, run_id, hours)
            return
        self._over_budget(run_id, TODO_TOO_LONG.format(hours=hours, s="" if hours == 1 else "s"))

    def _waits_for_user(self: "AgentRunner", session, run_id: str) -> bool:
        """Whether a turn waits for the user's word: a card, a command, a change or an agent
        asked about, or a night's job that waits."""
        run = session.get(Run, run_id)
        if run is None:
            return False
        task = away.job_of(session, run.conversation_id)
        return (
            run.status == "waiting_approval"
            or self._asking.get(run_id, 0) > 0
            or (task is not None and task.away_state == "waits")
            or any(
                session.scalar(query.limit(1)) is not None
                for query in (
                    select(Command.id).where(
                        Command.run_id == run_id, Command.status == "proposed"
                    ),
                    select(Agent.id).where(Agent.run_id == run_id, Agent.status == "proposed"),
                    select(FileChange.id).where(
                        FileChange.run_id == run_id, FileChange.status == "proposed"
                    ),
                )
            )
        )

    def _progress(self: "AgentRunner", run_id: str, arm: bool = False) -> None:
        """Something real moved in a turn - a file of it changed, an agent finished its work, a
        command that failed passed (`_counted`): its clock of minutes with nothing moving
        (`away.unattended`) starts again. `arm`: start its clock (a To-do task's turn, a night's
        job); without it, a turn with no clock is not timed. At their end: `_progress_due`."""
        if (timer := self._progress_timers.pop(run_id, None)) is not None:
            timer.cancel()
        elif not arm:
            return
        with self._factory() as session:
            minutes = away.unattended(session)[0]
        later = self.call_later or asyncio.get_running_loop().call_later
        self._progress_timers[run_id] = later(minutes * 60.0, self._progress_due, run_id)

    def _progress_due(self: "AgentRunner", run_id: str) -> None:
        """`_progress`'s minutes are up: the turn stops as one over its budget does, failed with
        why (NO_PROGRESS) - unless it is not idle, and its clock starts again: it waits for the
        user (`_waits_for_user`), a command of it runs that does not keep running (a server's
        does not count) or a model step is under way (a command has no time limit unless the
        app's Longest command is set - the turn's ceiling of hours, where one is set, or its
        night's stop time ends one that hangs), a test run of its end check is at work or waits
        for the machine or for a copy another of KOLONİ's runs holds (`checking`), an agent below
        the Orchestrator moved within those minutes - a call of its work brought something new,
        or its work moved (`_worked_below`, `_agent_moved`; not an answer to a message: an
        exchange of messages alone does not keep it going) - or within those minutes a file of it
        changed (a native CLI's own edits too, on record as they are seen) or an agent of it
        finished. Nothing for a turn no longer on record."""
        with self._factory() as session:
            minutes = away.unattended(session)[0]
            if session.get(Run, run_id) is None:
                return
            since = now() - timedelta(minutes=minutes)
            busy = (
                self._waits_for_user(session, run_id)
                or self.checking(run_id)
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
        WATCHED_MINUTES in a turn that is not a night's job (`_attended`), else Settings'
        minutes; at their end `_agent_due`. Not an answer to a message (an exchange of messages
        alone keeps nothing going), nor the Orchestrator, nor a speech, nor a CLI working with its
        own tools - whose own reads KOLONİ does not see, and which is stopped only where it calls
        one of KOLONİ's tools (the loop guard): none is armed for them.
        shortcut: a native CLI that `cli_surface` runs the older way after its start has none
        either; arm it there if one is seen idle."""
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
        """`_agent_moved`'s minutes: WATCHED_MINUTES, or Settings' for a night's job."""
        if self._attended(ctx):
            return WATCHED_MINUTES
        with self._factory() as session:
            return away.unattended(session)[0]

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
        moved, it is told to try another way or end (AGENT_IDLE_NUDGE: its own word, not the loop
        guard's) and its clock starts again; where it was, KOLONİ stops it (`stop_agent`), failed
        with why (AGENT_IDLE), which its opener hears as of any agent that failed; the turn goes
        on. A CLI session is busy while it is heard from (`last_event_at`: a word or a call),
        which is all that shows of its model's time.
        shortcut: one `stop_agent` cannot stop - a step of a team's recipe, one not opened by
        spawn_agent, a turn on a message - is told, then left to its step limit and the turn's
        clocks; its clock ends here. Stop those too if one is seen idle.
        shortcut: no last step after the idle clock's stop: it cancels the agent's task; end it at
        its next call instead if its reports are missed."""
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
        if busy or not told:
            if not busy:
                self._word_to(ctx, AGENT_IDLE_NUDGE.format(minutes=minutes))
            self._agent_moved(ctx, arm=True, told=told or not busy)
            return
        stopping = asyncio.ensure_future(
            self.stop_agent(ctx.agent_id, failed=AGENT_IDLE.format(minutes=minutes))
        )
        self._telling.add(stopping)  # (held till it is done, as a notice is)
        stopping.add_done_callback(self._telling.discard)

    @staticmethod
    def _agent_busy(
        session, agent_id: str, since, heard: bool = False, model: bool = True
    ) -> bool | None:
        """`_agent_due`: None where an agent's work ended; else whether something of it is under
        way, which has a time limit of its own or waits for someone else: it waits itself (for
        its place, a file another holds, an agent it opened), a call of it is open (a card, a
        command, a reply it waits for), a command of it waits on its card or runs - not one that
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
                    ToolCall.agent_id == agent_id, ToolCall.status.in_(("pending", "running"))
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

    # --- an Orchestrator whose model is slow, in a turn that is not a night's job ----------

    def _slow(self: "AgentRunner", ctx: Ctx, arm: bool = False) -> None:
        """The Orchestrator of a turn that is not a night's job (`_attended`, read as its clock is
        first set) heard from its model - a step began, words
        or thinking came, a call of it began or ended (`_set_agent`'s `last_event_at`, `_touch`) -
        or, `arm`, its model is asked now: its slow clock starts again, and a card of it is closed.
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
        if slow is None and arm and self._attended(ctx):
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
        """`_slow`: its model is no longer asked, or was heard from - no clock, and its card is
        closed (it ends by itself; `_slow_ended` waits for that)."""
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

    async def _slow_ended(self: "AgentRunner", ctx: Ctx) -> None:
        """`_loop_end`: the Orchestrator's work is over - its card's end is waited for before the
        turn's is on record (its `_ask_user` puts the run back to "running" as it ends)."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return
        self._slow_off(ctx)
        slow = self._slow_turns.pop(ctx.run_id, None)
        if slow is not None and slow.card is not None:
            await asyncio.shield(asyncio.gather(slow.card, return_exceptions=True))

    def _slow_due(self: "AgentRunner", run_id: str) -> None:
        """`_slow`'s minutes are up: the user is asked on one card, unless the wait is not the
        model's - a card or anything else of the turn waits for the user (they are slow, not the
        model), a call of the Orchestrator's is at work (KOLONİ's time: a sub-agent, a command), or
        it is not at work itself (in line for a place): then its clock starts again. The card says
        its model and how long: the limits gone by with no word.
        shortcut: a CLI's spawn_agent answered at once stays at work on record till its sub-agent
        is back - no card meanwhile; tell the two apart if a CLI is seen silent then."""
        slow = self._slow_turns.get(run_id)
        ctx = self._ctxs.get(slow.agent_id) if slow is not None else None
        if (
            slow is None
            or ctx is None
            or slow.timer is None
            or (slow.card is not None and not slow.card.done())
        ):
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
        slow.waited += 1
        said = SLOW_SILENT.format(
            who=f"{provider} · {model}" if model else provider,
            minutes=slow.waited * WATCHED_SLOW_MINUTES,
        )
        slow.card = asyncio.ensure_future(self._slow_asked(ctx, said))

    async def _slow_asked(self: "AgentRunner", ctx: Ctx, said: str) -> None:
        """`_slow_due`'s card, asked beside the model's work, which keeps its place: Keep waiting -
        its clock again, a whole limit; Stop and pick another model - KOLONİ's line, then the turn
        ends as the user's Stop ends it, its work kept. No answer: it waits - this card never ends
        the turn by itself. The Orchestrator never answers it for the user (it has no `kind`).
        Closed, not answered, when its model
        is heard from or no longer asked (`_slow_off`), at Stop, and at the turn's end.
        shortcut: no "Use <model>" answer - the Orchestrator's model is the chat's, the user's own
        pick, and `_moved_on` moves no lead; offer the next of its tier if the user asks."""
        ids: list[str] = []
        try:
            _status, word = await self._ask_user(
                ctx,
                None,
                {"question": SLOW_ASKED.format(said=said), "options": [SLOW_WAIT, SLOW_STOP]},
                leave=True,
                ids=ids,
                aside=False,
            )
        except asyncio.CancelledError:
            self._slow_closed(ctx, ids)
            raise
        if word.removeprefix(ANSWER_PREFIX) == SLOW_STOP:
            self._koloni_line(ctx.cid, ctx.run_id, SLOW_STOPPED.format(said=said))
            self.cancel(ctx.run_id)
        elif (slow := self._slow_turns.get(ctx.run_id)) is not None and slow.timer is not None:
            self._slow_timer(ctx.run_id)

    def _slow_closed(self: "AgentRunner", ctx: Ctx, ids: list[str]) -> None:
        """`_slow_asked`'s card closed with no answer: on record as not answered."""
        if not ids:
            return
        with self._factory() as session:
            question = session.get_one(Question, ids[0])
            if question.status != "pending":
                return
            question.status = "cancelled"
            session.commit()
            payload = question_out(question)
        self.bus.emit(ctx.cid, ctx.run_id, "question.updated", payload)

    def _attended(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the user can be asked on a card in this turn: any turn but a night's job
        (`_away_jobs`) - a To-do task's turn is its chat's, and counts."""
        return ctx.run_id not in self._away_jobs

    async def _more_steps(self: "AgentRunner", ctx: Ctx) -> bool:
        """A sub-agent - a team's coordinator too - that came to the app's step limit asks the
        user on a card under the call that opened it: Continue gives it the project's
        `continue_steps` (the app's step limit in a chat with no project) on top of the steps its
        job took (`_give_steps`), and it goes on where it is (True); Stop here ends it (False),
        and where the user chose it the agent is not to go on in this turn (`_stopped_here`). The
        Orchestrator may answer the card for the user, either way (`_decide_after`): at once at
        Full auto or while the chat is under Away, and after the app's minutes where the user lets
        it - not where it is a CLI at Full auto alone, past the turn's tokens, or over KOLONİ's
        month budget or its provider's limits (`_lead_answers`). At Full auto the card comes once
        for each agent in a turn (`_budgeted`; a go on by message, `_go_on_gate`, counts as its
        once too): past that it ends. No card where nobody would be there to answer - a night's
        job (a To-do task's turn gets one) - nor for a job with a limit of its own (a speech), an
        answer, or a turn on another's message (its sender waits for the reply), nor for an agent
        `_halt` marked or one no call opened. Nor where its work is kept on a card of its own with
        Continue on it (`_kept_card_comes`: that ends at once and holds nobody up). Its role's
        step limit still holds: Continue gives at most what the role has left, and none is asked
        where it has none left."""
        if not await self._steps_card_offered(ctx):
            return False
        key = (ctx.run_id, ctx.name.casefold())
        taken = self._steps_used.get(ctx.agent_id, 0)
        with self._factory() as session:
            call_id = session.get_one(Agent, ctx.agent_id).tool_call_id
            project = self._project(session, ctx.cid)
            steps = project.continue_steps if project else self._app_steps()
        if (role := self._role_now(ctx).role_steps) is not None:
            steps = min(steps, role - self._role_before(ctx) - taken)
        if call_id is None or steps <= 0:
            return False
        go_on, ids = STEPS_CONTINUE.format(steps=steps), []
        try:
            _status, word = await self._ask_user(
                ctx,
                call_id,
                {
                    "question": STEPS_ASKED.format(name=ctx.name, taken=taken, steps=steps),
                    "options": [go_on, STEPS_STOP],
                },
                leave=True,
                ids=ids,
                kind="steps",
            )
        except _NobodyToAsk:
            return False
        by_user = self._who_answered(ctx, ids) == "The user"
        if word.removeprefix(ANSWER_PREFIX) != go_on:
            if by_user:  # (the Orchestrator's own Stop here is its decision: it knows it)
                self._stopped_here.add(key)
            return False
        how = self._how_lead(ctx)
        whose = (
            "the user's Continue" if by_user else f"the Orchestrator's answer for the user {how}"
        )
        self._budgeted[key] = self._give_steps(ctx, whose, taken, steps)
        self._nudge(ctx, CONTINUE_WORDS.format(steps=steps))
        return True

    async def _steps_card_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """`_more_steps`: whether its card is asked at all."""
        if (
            not ctx.depth
            or ctx.max_steps
            or not _goes_on(ctx)
            or ctx.in_turn
            or ctx.agent_id in self._halted
            or ctx.run_id in self._away_jobs
            or await self._kept_card_comes(ctx)
        ):
            return False
        return not ((ctx.run_id, ctx.name.casefold()) in self._budgeted and self._full_auto(ctx))

    def _left_undone(self: "AgentRunner", ctx: Ctx) -> str:
        """What its opener is told of an agent that stopped at a step limit, so its part is
        handed on, not taken for done: USER_STOPPED_HERE where the user ended it on its card,
        GIVEN_UNDONE where it had its more steps once in this turn (`_budgeted`), else
        LEFT_UNDONE - never to go on in the first two cases (`_go_on_gate`)."""
        key = (ctx.run_id, ctx.name.casefold())
        if key in self._stopped_here:
            return USER_STOPPED_HERE
        return GIVEN_UNDONE if key in self._budgeted else LEFT_UNDONE

    def _app_steps(self: "AgentRunner") -> int:
        """The app's step limit, as Settings › Limits and money has it (`app_steps`)."""
        with self._factory() as session:
            return app_steps(session, self.settings.max_steps)

    def _recipe_steps(self: "AgentRunner", ctx: Ctx) -> int:
        """A team lead's steps on top of the app's limit for its recipe: it runs the recipe step
        by step - opening each step's agents, waiting, reading what came back - and a recipe of
        six steps does not fit in the app's limit, so it has LEAD_STEPS_PER_RECIPE_STEP more
        for each step of its row's recipe, and as much again for each Ask for changes on it, up
        to ASKED_ROUNDS_PAID. Read at each step: a recipe is sent back while its runner works. 0
        for any agent but a team lead at depth 1. (The Orchestrator, which runs a row no lead
        runs, counts no steps of its own: `_step_limit`.)"""
        if ctx.depth != 1:
            return 0
        steps = 0
        with self._factory() as session:
            for row, _team, lead in self._rows(session, ctx.cid):
                if lead and lead.name == ctx.role and (state := self._live_state(row, ctx.run_id)):
                    asked = min(state.get("asked", 0), ASKED_ROUNDS_PAID)
                    steps += len(recipe_run.graph_of(state).steps) * (1 + asked)
        return LEAD_STEPS_PER_RECIPE_STEP * steps

    def _full_auto(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the turn runs at Full auto: its chat's level is Full auto and the turn is not a
        night's job (`_away_jobs`; a To-do task's turn counts). What that changes is decided where
        it is read: a command's checks, and which of KOLONİ's cards the Orchestrator answers for
        the user (`_decide_after`): Full auto alone never lets it answer a sub-agent's opening -
        the chat under Away, or the app's away setting after its minutes, does.
        shortcut: a session per call, at every command look too; cache it per run once a
        turn is seen to feel it (the level may change mid-turn: read it then)."""
        if ctx.run_id in self._away_jobs:
            return False
        with self._factory() as session:
            return session.get_one(Conversation, ctx.cid).permission_mode == "full_auto"

    def _standing_asks(self: "AgentRunner", run_id: str, standing: str | None, level: str) -> bool:
        """`standing_asks` at the turn's level (a To-do task's turn too)."""
        return standing_asks(standing, level)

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
