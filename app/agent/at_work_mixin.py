"""What goes on while the turn's agents are at work - `AtWorkMixin`: the Orchestrator held for
them (`_held_for_work`), a reply's several sub-agents opened together (`_together`), sub-agents
and commands in the background (`_cli_call`, `_command_later`), the sub-agents a CLI opener did
not wait for stopped (`_cancel_later`), one agent stopped (`stop_agent`), agents_at_work, the
user's word sent into the open turn (`word_came`), and the user's messages queued behind the
turn (`_unread_messages`).
"""

import asyncio
import contextlib
import json
import logging
import time
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select, update

from app.agent import candidates_plans, chat_candidates, lead_questions
from app.agent.chain import chain_of, plan_work
from app.agent.ctx import TERMINAL, Ctx, _through_stops
from app.agent.living_mixin import USERS_STOP, _opened_by
from app.agent.message_modes import HOW_PROPERTY
from app.agent.questions_mixin import USER_TOLD
from app.agent.spawn_mixin import INTERNAL, SPAWN_ENDED, SPAWN_ENDED_SEE
from app.agent.summary import _ById
from app.agent.words import (
    AGENT_TERMINAL,
    CALL_LET_GO,
    COMMAND_ENDED,
    COMMAND_LATER,
    COMMAND_QUIET,
    COMMAND_STOPPED,
    CUT_TOLD,
    END_UNREAD,
    NOT_HEARD,
    STEERED,
    STILL_AT_WORK,
    STOP_ASKED,
    STOP_FINISHED,
    STOP_KOLONIS,
    STOP_NONE,
    STOP_NOT_SPAWNED,
    STOP_NOT_YOURS,
    STOPPED_BY,
    USER_STOPPED,
    WHY_ENDING,
    WHY_NOT,
    WHY_TOPIC,
    WORD_MAYBE_UNREAD,
)
from app.checked.proof import PROOF_CALL
from app.db.models import (
    Agent,
    Command,
    Message,
    Question,
    Run,
    ToolCall,
    now,
)
from app.judge import injection
from app.llm import raw
from app.llm.delivery import NOT_SENT, UNKNOWN, Delivery
from app.llm.model_client import OwnStop, ToolCallRequest
from app.shapes.serialize import message_out, run_out
from app.shell import command_wait
from app.shell.command_runner import DRAIN_GRACE_SECONDS, KILL_SECONDS, OUTPUT_AT_MOST
from app.shell.commands import OutputMask
from app.teams.roles import title_of
from app.teams.team import quoted
from app.toolbox.tools import ToolError, parse_arguments
from app.toolbox.tools_at_work import (
    AGENTS_AT_WORK_SCHEMA,
    AT_WORK_HEAD,
    AT_WORK_LINE,
    AT_WORK_NONE,
    AT_WORK_SAID,
    COMMAND_BACKGROUND_PROPERTY,
    LEAD_TOOLS,
    NOT_OPEN,
    QUIET,
    QUIET_PROPERTY,
    SAID_MOST,
    SPAWN_BACKGROUND_PROPERTY,
    SPAWN_GOES_ON,
    SPAWN_WAIT_PROPERTY,
    STOP_AGENT_SCHEMA,
    WAITS_FOR_IT,
)
from app.toolbox.waits import waits_for

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)
LEADS_STOP = STOPPED_BY.format(who="the Orchestrator")
STOP_WAIT = KILL_SECONDS + DRAIN_GRACE_SECONDS  # (stop_command's, as for a command that serves)
# A background command's silence (`quiet_minutes`): its bounds, in minutes; a minute's
# seconds; how often it is looked at, in seconds.
QUIET_MOST, MINUTE, QUIET_LOOK = 1440, 60.0, 5.0

# Seen live (0.1.x, a team's "All at once" group): a Copilot Orchestrator gave its last answer
# while a Tester had just been opened: the turn ended, the Tester was cancelled and the rule was
# broken. Its answer is held till every agent of the turn is back, then it is told so
# (`_held_for_work`).
AT_WORK = ("proposed", "queued", "running", "waiting")
HELD_FOR_WORK = (
    "Not the end yet: agents were still at work as you answered ({what}). KOLONİ "
    "waited for them: read what came back, then answer."
)
HOLD_LOOK = 0.5  # seconds between looks at whether they are back


class AtWorkMixin:
    """`AgentRunner`'s part for what goes on beside the turn's agents at work."""

    def _at_work_init(self: "AgentRunner") -> None:
        """`AgentRunner.__init__`'s part for what goes on beside the turn's agents."""
        # Each sub-agent's own work while it runs (`_see_through_run`), and why one that was
        # stopped alone was (`stop_agent`).
        self._own_work: dict[str, asyncio.Task] = {}
        self._stopped_one: dict[str, str] = {}
        # The API Orchestrator's background spawns answered "started" (`_said_at_once`).
        self._went_on_calls: set[str] = set()
        # KOLONİ's record of each sub-agent at its end (`ledger.did`'s line, None for none), kept
        # as data for the note left for an opener that went on (set in `_see_through`, taken in
        # `_comes_later`); gone at the turn's end.
        self._did: dict[str, str | None] = {}
        # The API Orchestrator's background commands at work, by their call's id: (its turn, its
        # agent, its task) - and those of them over: (its turn, its agent), still read with
        # command_output from their record till the turn's end (`_shut_door`).
        self._commands_later: dict[str, tuple[str, str, asyncio.Task]] = {}
        self._commands_over: dict[str, tuple[str, str]] = {}
        # The silent spell watched of each of them that asked for it (`_quiet_arm`).
        self._quiet: dict[str, asyncio.Task] = {}
        # The user's words sent into a turn that no step of its Orchestrator read yet (by
        # the turn), what wakes its waits for them, the turns whose door is shut, the
        # Orchestrators woken to answer one now (no place waited for: `_back_to_listen`), and what
        # each was sent at its step.
        self._unheard: dict[str, list[str]] = {}
        self._word: dict[str, asyncio.Event] = {}
        self._door_shut: set[str] = set()
        self._listening: set[str] = set()
        self._seen_by: dict[str, list[str]] = {}
        # The user's words steered into its CLI's turn and taken there, or that may have been
        # (`_word_went`), by chat - what a session it goes on in has (`_session_marks`).
        self._steered_ids: dict[str, set[str]] = {}
        # The user's words to the Orchestrator about an agent that hears nothing (`to_lead`):
        # (its note's id, the agent's name, the words), by turn; and a word's spoken ask.
        self._told_lead: dict[str, list[tuple[str, str]]] = {}
        self._word_spoken: dict[str, dict | None] = {}
        # By turn, the messages left (`message_modes`) no turn of their receiver's took up yet.
        self._left: dict[str, set[str]] = {}
        # `LimitsMixin`'s: since when nothing of each agent's work moved by its own clock
        # (`_agent_moved`).
        self._agent_stamps: dict[str, datetime] = {}
        # The chat -> its turn whose message asked for candidates, while it runs
        # (`ChatRowsMixin._wish_begins`).
        self._wish_turns: dict[str, str] = {}
        self._lead_tools_init()  # (the Orchestrator's own tools: `LeadToolsMixin`)

    def _at_work_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_offered`'s schemas, with what goes on beside the turn's agents where it is this
        agent's: spawn_agent's `background` and message_agent's `how` (`_background_offered`);
        stop_agent, agents_at_work and the Orchestrator's own tools (`_lead_offered`) for the
        Orchestrator at its own work that may open agents (`_at_work_open`) - a CLI's too, over
        MCP; and, for the same agent as `background`, run_command's `background` and
        `quiet_minutes` where command_output and stop_command are its (`_serving_not`); and in a
        turn whose message asked for candidates, spawn_agent's `round_why` (`_wish_open`)."""
        if self._background_offered(ctx):
            goes_on = self._goes_on(ctx)
            for one in (s["function"] for s in schemas):
                if one["name"] == "spawn_agent" and goes_on:  # (its default: it goes on, S5)
                    one["description"] = one["description"].replace(WAITS_FOR_IT, SPAWN_GOES_ON)
                    one["parameters"]["properties"]["background"] = SPAWN_WAIT_PROPERTY
                elif one["name"] == "spawn_agent":
                    one["parameters"]["properties"]["background"] = SPAWN_BACKGROUND_PROPERTY
                elif one["name"] == "message_agent":
                    one["parameters"]["properties"]["how"] = HOW_PROPERTY
        if self._at_work_open(ctx) and any(s["function"]["name"] == "spawn_agent" for s in schemas):
            schemas.append(STOP_AGENT_SCHEMA)
            schemas.append(AGENTS_AT_WORK_SCHEMA)  # (who of them is at work)
            self._lead_offered(ctx, schemas)
        if self._background_offered(ctx) and self._serving_not(ctx) is None:
            for run in (s["function"] for s in schemas if s["function"]["name"] == "run_command"):
                run["parameters"]["properties"]["background"] = COMMAND_BACKGROUND_PROPERTY
                run["parameters"]["properties"][QUIET] = QUIET_PROPERTY
        if self._wish_open(ctx):
            chat_candidates.offered(self, ctx, [s["function"] for s in schemas])

    def _command_offered_later(self: "AgentRunner", ctx: Ctx, request, args: dict) -> bool:
        """Whether this run_command runs in the background (`_command_later`): asked with
        `background` and without `keep_running`, by the Orchestrator of an API model at its own
        work (`_background_offered`), where command_output and stop_command are its
        (`_serving_not`: its role has run_command, not in an answer). Else it
        runs as any command does, whatever it asked."""
        return (
            request.name == "run_command"
            and args.get("background") is True
            and not args.get("keep_running")
            and self._background_offered(ctx)
            and self._serving_not(ctx) is None
        )

    async def _command_later(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest, args: dict
    ) -> tuple[str, str]:
        """Start a background command as its own call would run it - the same list, judge,
        cards, places kept out and copy (`_run_call` with it, in a task) - and answer at once
        (COMMAND_LATER); its record's result is what it printed once it ends, when a note of
        KOLONİ's wakes the Orchestrator (`answers_out.woken`). No count of them: each says its
        id, and stop_command, the turn's Stop and the turn's end stop it. With
        `quiet_minutes` (1 to QUIET_MOST; else ToolError), its silences are watched too
        (`_quiet_arm`)."""
        quiet = args.get(QUIET)
        if quiet is not None and (
            isinstance(quiet, bool) or not isinstance(quiet, int) or not 1 <= quiet <= QUIET_MOST
        ):
            raise ToolError(f"{QUIET} must be a whole number of minutes, 1 to {QUIET_MOST}")
        alone = {key: value for key, value in args.items() if key not in ("background", QUIET)}
        later = replace(request, arguments=json.dumps(alone))
        task = asyncio.ensure_future(self._command_comes(ctx, call_id, later))
        self._commands_later[call_id] = (ctx.run_id, ctx.agent_id, task)

        def over(_done: asyncio.Future) -> None:
            self._commands_later.pop(call_id, None)
            if (spell := self._quiet.pop(call_id, None)) is not None:
                spell.cancel()  # (its silence watched no more: it lives and dies with it)
            if ctx.run_id not in self._door_shut:  # (one over after `_shut_door`: never kept)
                self._commands_over[call_id] = (ctx.run_id, ctx.agent_id)

        task.add_done_callback(over)
        self._answers_out.setdefault(ctx.agent_id, []).append(task)
        if quiet is not None:
            self._quiet_arm(ctx, call_id, quiet, [None])
        return "succeeded", COMMAND_LATER.format(id=call_id)

    def _quiet_arm(self: "AgentRunner", ctx: Ctx, call_id: str, minutes: int, mark: list) -> None:
        """Watch a background command's silent spell (`_quiet_spell`), in a task among
        its Orchestrator's answers out (`answers_out.woken`): done once its note is sent, which
        wakes it as the command's end does. Armed again for the next spell, once that is sent,
        while the command runs - a spell waits for it to print more first (`mark`: when it was
        last heard, at the note before). Never past the command: its end cancels it (`over`)."""
        spell = asyncio.ensure_future(self._quiet_spell(ctx, call_id, minutes, mark))
        self._quiet[call_id] = spell
        self._answers_out.setdefault(ctx.agent_id, []).append(spell)

        def again(done: asyncio.Future) -> None:
            if self._quiet.get(call_id) is done:
                del self._quiet[call_id]
            if (
                not done.cancelled()
                and done.exception() is None
                and call_id in self._commands_later
                and ctx.run_id not in self._door_shut  # (its turn's end, a Stop under way)
            ):
                self._quiet_arm(ctx, call_id, minutes, mark)

        spell.add_done_callback(again)

    async def _quiet_spell(
        self: "AgentRunner", ctx: Ctx, call_id: str, minutes: int, mark: list
    ) -> tuple[str, str, str]:
        """`_quiet_arm`'s wait: till the command, running (not while its card waits), has printed
        nothing for `minutes` - nothing new since `mark[0]`, where it is a note's - then KOLONİ's
        note to its Orchestrator, as at its end (`_command_comes`), and `mark` set.
        shortcut: looked at every QUIET_LOOK seconds; a minute's precision is all it is asked."""
        command_id, heard = None, None
        while heard is None or time.monotonic() - heard < minutes * MINUTE:
            await asyncio.sleep(QUIET_LOOK)
            if command_id is None:  # (on record once it is checked; it may wait on its card)
                with self._factory() as session:
                    command_id = session.scalar(
                        select(Command.id).where(Command.tool_call_id == call_id)
                    )
            heard = self.commands.heard_at(command_id) if command_id else None
            if heard is not None and mark[0] is not None and heard <= mark[0]:
                heard = None  # (silent since the last note: not again until it prints)
        mark[0] = heard
        opener = self._ctxs.get(ctx.agent_id, ctx)
        note = COMMAND_QUIET.format(id=call_id, minutes=minutes, s="" if minutes == 1 else "s")
        return "command", "", self._send(ctx, opener, note, delivered=False, koloni=True)

    async def _command_comes(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> tuple[str, str, str]:
        """`_command_later`'s command, and KOLONİ's note at its end - for `woken`."""
        status, output = await self._run_call(ctx, call_id, request)
        opener = self._ctxs.get(ctx.agent_id, ctx)
        note = COMMAND_ENDED.format(id=call_id, status=status)
        return "command", output, self._send(ctx, opener, note, delivered=False, koloni=True)

    def _command_later_of(self: "AgentRunner", ctx: Ctx, given: str):
        """The background command of this Orchestrator's turn that `given` names - by its call's
        id, or its own record's: (its call's id, its record) - or None. One over still is, till
        the turn's end; never another command of the turn."""
        with self._factory() as session:
            command = session.scalar(
                select(Command).where(
                    Command.run_id == ctx.run_id,
                    Command.agent_id == ctx.agent_id,
                    or_(Command.tool_call_id == given, Command.id == given),
                )
            )
            if command is None:  # (not on record: its check yet - or it ended before it was)
                later, whose = self._commands_later.get(given), (ctx.run_id, ctx.agent_id)
                mine = later is not None and later[:2] == whose
                return (given, None) if mine or self._commands_over.get(given) == whose else None
            if command.tool_call_id not in self._commands_later | self._commands_over:
                return None
            session.expunge(command)
        return command.tool_call_id, command

    async def _command_later_call(
        self: "AgentRunner",
        ctx: Ctx,
        name: str,
        found: tuple,
        since: object,
        waits: tuple[str, float] | None = None,
    ) -> str:
        """command_output and stop_command on one of its background commands (`_serving_call`);
        `waits`: the text command_output waits for in its output first, and how long."""
        call_id, command = found
        later = self._commands_later.get(call_id)
        if command is None and name == "command_output":
            return self._not_on_record(call_id, at_work=later is not None)
        if name == "stop_command":
            if later is None:
                return f"Command {call_id} has already ended: there is nothing to stop."
            task = later[2]
            task.cancel()  # (its process, with what it started, ends as the turn's Stop ends one)
            await asyncio.wait({task}, timeout=STOP_WAIT)
            self._command_stopped(ctx.cid, call_id)
            return f"Command {call_id} is stopped."
        if later is None:  # (over, its output handed already: again only as recall_output would)
            self._recallable_call(ctx, call_id)
        seen = ""
        if waits is not None:  # (in what it may read: kept, its secrets hidden)
            seen = await command_wait.waited(
                lambda: self.commands.live_outputs(ctx.cid).get(command.id),
                *waits,
                since,
                lambda: command_wait.kept_output(self._factory, command.id),
            )
        live = self.commands.live_outputs(ctx.cid).get(command.id)
        if live is None and seen:  # (over meanwhile: its record's, as it is now)
            with self._factory() as session:
                if (now_on := session.get(Command, command.id)) is not None:
                    session.expunge(now_on)
                    command = now_on
        if live is None:  # (not started yet, or just over: its record's)
            return seen + self.commands.output_of(
                command, since if isinstance(since, int) else None
            )
        start = (
            min(since, len(live)) if isinstance(since, int) else max(0, len(live) - OUTPUT_AT_MOST)
        )
        shown = live[start : start + OUTPUT_AT_MOST]
        end = start + len(shown)
        return seen + (
            f"Command {call_id} ({command.command}) runs in the background. Characters "
            f"{start}-{end} of {len(live)} of its output; for what it prints next, call again "
            f"with since={end}:\n{shown}"
        )

    def _not_on_record(self: "AgentRunner", call_id: str, at_work: bool) -> str:
        """command_output on a background command with no record of its own: checked still, or
        ended before it was - stopped with stop_command, or refused (its call's result)."""
        if at_work:
            return f"Command {call_id} has not started yet: it is being checked, or its card waits."
        with self._factory() as session:
            stopped = session.get_one(ToolCall, call_id).result == COMMAND_STOPPED
        why = "stop_command stopped it" if stopped else "its call's result says why"
        return f"Command {call_id} ended before it started: {why}."

    def _command_stopped(self: "AgentRunner", cid: str, call_id: str) -> None:
        """stop_command's end of its background command's call on record - its cancel passes
        through `_run_call`, which writes none. Only where it is still open: the turn's Stop ends
        its own (`_interrupt_open_calls`), and one over by itself first keeps its own."""
        with self._factory() as session:
            if session.get_one(ToolCall, call_id).status not in ("pending", "running"):
                return
        self._set_call(cid, call_id, status="interrupted", result=COMMAND_STOPPED, ended_at=now())

    async def _at_work_call(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> tuple[str, str]:
        """`_tool_call_4`'s part for `AT_WORK_TOOLS`: the call's status and what it is told. All
        succeed or raise but the `git` tool, whose action the user may decline."""
        if request.name == "git" and self._at_work_open(ctx):
            return await self._git_tool(ctx, call_id, parse_arguments(request.arguments))
        return "succeeded", await self._at_work_said(ctx, call_id, request)

    async def _at_work_said(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> str:
        """`_at_work_call`'s tools that only say something, held to the agent they are offered
        to (a CLI keeps the tools it was given at its start)."""
        name, args = request.name, parse_arguments(request.arguments)
        if not self._at_work_open(ctx):  # (as offered: update_plan, git's pr_comments hold more)
            raise ToolError(f"{name} is not available: {NOT_OPEN}")
        if name == "agents_at_work":
            return self._agents_at_work(ctx)
        if name in LEAD_TOOLS or name == "take_in":  # (take_in: `TakeInMixin`)
            return await self._lead_tool(ctx, call_id, name, args)
        named = args.get("name")
        if not isinstance(named, str) or not named.strip():
            raise ToolError("missing required argument: name")
        named = " ".join(named.split())
        with self._factory() as session:
            found = session.scalar(
                select(Agent.id)
                .where(
                    or_(
                        Agent.run_id.in_(chain_of(session, ctx.run_id)),
                        Agent.id.in_(self._living_in(ctx.cid)),
                    ),
                    Agent.depth > 0,
                    Agent.name == named,
                )
                .order_by(Agent.created_at.desc())  # (the newest of that name)
            )
        if found is None:
            raise ToolError(STOP_NONE.format(name=named))
        if why := await self.stop_agent(found, by=ctx):
            raise ToolError(why)
        return await self._stop_told.pop(found)  # (once its stop is through: `_stop_after`)

    async def stop_agent(
        self: "AgentRunner", agent_id: str, by: Ctx | None = None, failed: str | None = None
    ) -> str | None:
        """Stop one agent of the turn - by the user from its box (`by` None), or by the Orchestrator
        that opened it with spawn_agent (`by`). Its own work ends at once (its task:
        `_see_through_run`), the helpers it opened with it (`_halt`): its cards close; what it
        changed in a copy of its own is not taken in - kept for the user's Take in, as where it
        stops unfinished by itself, or left unmerged on its branch (`_take_in`) - while what it
        wrote with no copy of its own stays where it wrote it; its opener hears it ended, the rest
        of the turn goes on - any agent opened with spawn_agent, at any depth (the page's
        `canStop`). Not KOLONİ's own look of an old chat's Checked. Returns None once stopped, else
        why not: STOP_NONE (no such agent), STOP_NOT_YOURS (not one `by` opened with spawn_agent in
        this turn), STOP_FINISHED (it ended, or a stop of it is under way: the first stop stands -
        the user's Stop and KOLONİ's at one moment), STOP_NOT_SPAWNED (with no `by`: KOLONİ's look,
        or one not opened with spawn_agent - gone on with by message: the turn's Stop stops it), or
        STOP_ASKED (no work of its own under way, `_own_work`: opened, its place or its copy still
        being made, or it works on a message). `failed` (`_agent_due`, an idle agent that works on
        after its answer): KOLONİ's own stop - it ends failed with that why, which only its opener
        hears (its report), not cancelled; of an idle agent (no helper at work, no card:
        `_agent_busy`), so not halted."""
        with self._factory() as session:
            agent = session.get(Agent, agent_id)
            call = session.get(ToolCall, agent.tool_call_id or "") if agent else None
            cid = session.get_one(Run, agent.run_id).conversation_id if agent else ""
            opened = agent is not None and by is not None and _opened_by(session, agent, by)
            # (or one of its chat that works on past its answer: any answer's Orchestrator stops it)
            opened = opened or (
                by is not None and by.depth == 0 and agent_id in self._living_in(by.cid)
            )
        if agent is None:
            return STOP_NONE.format(name="that")
        mine = (
            call is not None
            and call.name == "spawn_agent"
            and not call.provider_call_id.startswith(PROOF_CALL)
        )
        if by is not None and not (mine and opened):
            # (Its own in this turn but KOLONİ's: its look.)
            kolonis = call is not None and call.provider_call_id.startswith(PROOF_CALL)
            ours = kolonis and agent.parent_agent_id == by.agent_id and agent.run_id == by.run_id
            if not ours:
                return STOP_NOT_YOURS.format(name=agent.name)
            return (STOP_FINISHED if agent.status in AGENT_TERMINAL else STOP_KOLONIS).format(
                name=agent.name
            )
        work = self._own_work.get(agent_id)
        if agent.status in AGENT_TERMINAL or (
            work is not None and (work.done() or work.cancelling())
        ):
            return STOP_FINISHED.format(name=agent.name)  # (or a stop of it under way: it stands)
        if work is None and by is None and self.settle_left(Agent.id == agent_id):
            return None  # (nothing of KOLONİ worked it any more: ended, as a restart ends it)
        # (Your own Stop reaches any agent that works on past its answer: no answer may be left
        # to stop it through.)
        yours = by is None and failed is None and call is not None and call.name == "spawn_agent"
        if not (mine or yours and self._lives_on(agent_id)):
            return STOP_NOT_SPAWNED.format(name=agent.name)
        if work is None:
            return STOP_ASKED.format(name=agent.name)
        why = self._stopped_one[agent_id] = failed or (LEADS_STOP if by is not None else USERS_STOP)
        if failed is not None:  # (on record as KOLONİ's own stop)
            self._set_agent(cid, agent_id, stopped_by_koloni=True)
        else:
            self._halt(agent.run_id, [agent_id], why)  # (its helpers too)
            self._stop_after(agent_id, agent.name, (cid, agent.run_id), by)  # (its line)
        work.cancel()
        if by is None and failed is None:
            # (its answer ended: a note its next answer reads - `_adopt_notes`)
            opener = self._ctxs.get(agent.parent_agent_id or "") or self._leads_after.get(
                agent.run_id
            )
            if opener is not None:
                self._send(opener, opener, USER_STOPPED.format(name=agent.name), False, koloni=True)
        return None

    async def _see_through_run(self: "AgentRunner", ctx: Ctx, child: Ctx) -> tuple[str, str | None]:
        """`_see_through`: the sub-agent's work, in its place among the agents at work - in a task
        of its own, which one Stop ends alone (`stop_agent`): then it ended "cancelled" - "failed"
        where KOLONİ stopped it - and its opener goes on with that as with an agent that
        stopped unfinished. The turn's Stop goes through it as ever."""
        # (Started at once, as the call it was: work that never waits is over before its
        # opener goes on.)
        work = self._own_work[child.agent_id] = asyncio.Task(
            self._see_through_place(ctx, child), loop=asyncio.get_running_loop(), eager_start=True
        )
        try:
            return await work
        except asyncio.CancelledError:
            why = self._stopped_one.get(child.agent_id)
            task = asyncio.current_task()
            if why is None or (task is not None and task.cancelling()):
                if why is not None:  # (its own Stop, then the turn's: kept as the turn's keeps it)
                    await self._through_any_stop(child.run_id, self._stopped_in_copy(child))
                raise
            self._line_ends(child)
            return ("cancelled" if why in (LEADS_STOP, USERS_STOP) else "failed"), why
        finally:
            self._own_work.pop(child.agent_id, None)
            self._stop_through(child.agent_id)

    def _line_ends(self: "AgentRunner", child: Ctx) -> None:
        """What hung on an agent that was stopped, its work over: its open calls and its helpers'
        with their cards, closed - and the helpers it waited for, whose work went with it, ended
        on record."""
        line = {child.agent_id}
        while more := {a for a, one in self._ctxs.items() if one.parent_id in line} - line:
            line |= more
        for one in line:
            self._interrupt_open_calls(child.run_id, child.cid, one)
        self._close_line(child.run_id, child.cid, child.agent_id)

    async def _cut_with_call(self: "AgentRunner", ctx: Ctx, agent_id: str) -> None:
        """An agent that hung on a call of `ctx`'s that was cut - its CLI let go of it
        (`_run_from_cli`), or `ctx` itself was stopped - and whose work went with it, wherever it
        stood (in line for a place, its copy being made, at work): ended on record as one stopped
        is, what it left kept (`_take_in`). Left open there it held the turn for good
        (`_still_at_work`), with nobody seeing it through. Not on the turn's Stop nor as KOLONİ
        closes: the turn's end says how those ended."""
        # (Its work may be on its way to its card already, its wait cut by a second cancel: one
        # commit of a branch at a time - and a Stop that came meanwhile is seen after it.)
        for saving in tuple(self._saving.get(ctx.run_id, ())):
            await _through_stops(saving)
        child = self._ctxs.get(agent_id)
        if child is None or self._turn_ends(ctx):
            return
        with self._factory() as session:
            if session.get_one(Agent, agent_id).status in AGENT_TERMINAL:
                return
        # (its own Stop - its opener is told of that one -, or its opener's: that is why)
        stopped = self._stop_of(agent_id) or self._stop_of(ctx.agent_id)
        self._line_ends(child)

        def ended() -> None:  # (told as it ends: the turn waits for it till then, `_held_for_work`)
            why = stopped or CALL_LET_GO
            self._set_agent(ctx.cid, agent_id, status="cancelled", error=why, ended_at=now())
            if stopped is None:
                said = CUT_TOLD.format(name=child.name)
                note = self._send(ctx, ctx, said, delivered=False, koloni=True)
                self._told_end(ctx, note, child.name)

        await self._through_any_stop(ctx.run_id, self._take_in(child, "cancelled", ended))

    def _stop_of(self: "AgentRunner", agent_id: str) -> str | None:
        """The Stop that ended an agent - its own, or one of an agent it works for; None: none."""
        return self._stopped_one.get(agent_id) or self._halt_why.get(agent_id)

    def _turn_ends(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether what cuts a call of `ctx`'s is the turn's Stop, or KOLONİ closing."""
        task = self._tasks.get(ctx.run_id)
        return self._closing or (task is not None and task.cancelling() > 0)

    def _told_end(self: "AgentRunner", ctx: Ctx, note: str, name: str) -> None:
        """A note says how an agent ended whose call `ctx`'s CLI let go of: the Orchestrator reads
        it before its answer ends, as a word of the user's (`_told_lead_word`: with no place to
        wait for) - its CLI may have answered by now that the agent is at work.
        shortcut: a sub-agent reads it only where it takes one more step; hold its end for it
        (`_answers_out`) if one is seen to report a helper as still at work."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return
        unread = END_UNREAD.format(name=name)
        if ctx.run_id in self._door_shut:
            self._koloni_line(ctx.cid, ctx.run_id, unread)
        else:
            self._told_lead_word(ctx, note, unread)

    @contextlib.asynccontextmanager
    async def _kept_if_cut(self: "AgentRunner", ctx: Ctx, agent_id: str):
        """A wait of `ctx`'s, in a call, for what comes of an agent - put in the list this gives.
        Cut once that is there (the agent is over; `ctx` stood in line for its own place again:
        `_settle`), it is no longer the call's result: it is left for `ctx` as a note."""
        came: list[tuple[str, str]] = []
        try:
            yield came
        except asyncio.CancelledError:
            if came:
                work = asyncio.get_running_loop().create_future()
                work.set_result(came[0])
                await self._left_unheard(ctx, agent_id, work)
            raise

    async def _left_unheard(
        self: "AgentRunner", ctx: Ctx, agent_id: str, work: "asyncio.Future[tuple[str, str]]"
    ) -> None:
        """What came of an agent (`work`, over), its opener's call let go of before that was its
        result: left as a note, as that of one it did not wait for (`_comes_later`). Not where its
        opener ends too."""
        child = self._ctxs.get(agent_id)
        if child is None or self._turn_ends(ctx) or self._stop_of(ctx.agent_id):
            return
        with contextlib.suppress(Exception):  # (the call is closed whatever becomes of it)
            name, _said, note = await self._comes_later(ctx, agent_id, child.name, work)
            self._told_end(ctx, note, name)

    async def _see_through_place(
        self: "AgentRunner", ctx: Ctx, child: Ctx
    ) -> tuple[str, str | None]:
        """`_see_through_run`'s work."""
        async with self._working(child, queued=True):
            self._set_agent(ctx.cid, child.agent_id, status="running", started_at=now())
            child, why = candidates_plans.held(self, child)  # (a plan's candidate only reads)
            if why:
                return "failed", why
            try:
                ended, error = await self._run_child(child)
            except asyncio.CancelledError:
                # Stop (the turn's, Stop everything's) in its work in a copy - not its own
                # Stop (`stop_agent`): `_take_in` keeps that, as where it stops by itself.
                if child.agent_id not in self._stopped_one:
                    await self._through_any_stop(child.run_id, self._stopped_in_copy(child))
                raise
            if ended == "completed" and chat_candidates.of_agent(self, child.agent_id):
                self._scored[child.agent_id] = await chat_candidates.measured(self, child)
            return ended, error

    def _background_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent may open one in the background - the Orchestrator of an API
        model at its own work (a plan turn has no spawn_agent). A CLI's
        always goes on (`_cli_call`); one under the Orchestrator waits for its own."""
        return not (
            ctx.depth
            or ctx.answering
            or ctx.discussion
            or getattr(ctx.model, "native", False)
            or getattr(ctx.model, "session", False)
        )

    def _goes_on(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the Orchestrator's spawn_agent goes on by default (0.2.0): where an agent it
        opens may outlive its answer (`_outlives`, as far as it is known before the agent is):
        a plain chat answer of the user's or a woken one. Elsewhere it waits
        unless asked not to (`background: true`)."""
        return self._background_offered(ctx) and self._users_chain(ctx.run_id)

    def _background(self: "AgentRunner", ctx: Ctx, request: ToolCallRequest) -> bool | None:
        """Whether this call is a spawn_agent that goes on, by one it is offered to
        (`_background_offered`): asked for (`background: true`: True); else None - `_cli_call`,
        whose wait a word or a question ends where it may not outlive the answer, and a question
        alone where it is waited for (`background: false`, a plan turn's: `lead_questions.held`).
        False: no such call, it runs as any other."""
        if request.name != "spawn_agent" or not self._background_offered(ctx):
            return False
        if candidates_plans.of(self, ctx.run_id):
            return None
        try:
            asked = parse_arguments(request.arguments)
        except ToolError:
            return False  # (its call refuses it with the reason)
        return True if asked.get("background") is True else None

    async def _call_or_later(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> tuple[str, str]:
        """`_run_tools`' call: a background spawn_agent of the API Orchestrator is answered as
        a CLI's is - "started" at once, its report a note later (`_cli_call`)."""
        if (goes := self._background(ctx, request)) is not False:
            return await self._cli_call(ctx, call_id, request, unless=goes is None)
        return await self._run_call(ctx, call_id, request)

    async def _held_for_work(self: "AgentRunner", ctx: Ctx) -> str | None:
        """The Orchestrator answered with agents of its turn still at work (opened together just
        before, or opened by a CLI that did not wait): it waits for them as for its own
        sub-agents, its place free, and what it is told then is returned. None: none was. A
        word of the user's into the turn wakes it too - to answer it, told who is still at work.
        shortcut: looked at every HOLD_LOOK seconds, not woken by their ends; an agent left
        at work on record by a bug holds the turn till Stop."""
        said = self._still_at_work(ctx)
        if said is None:
            return None
        async with self._handing_over(ctx):
            while self._still_at_work(ctx) is not None and not self._word_in(ctx):
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._word_comes(ctx), HOLD_LOOK)
            if self._word_in(ctx):  # (before its wait ends: it takes no place)
                self._listening.add(ctx.agent_id)  # (its next step answers the word)
        if ctx.agent_id in self._listening and (now := self._still_at_work(ctx)) is not None:
            return STILL_AT_WORK.format(what=now)
        return HELD_FOR_WORK.format(what=said)

    # --- the user's word into the open turn (Send now) ---------------------------------

    def takes_word(self: "AgentRunner", cid: str, topic_id: str | None) -> tuple[str | None, str]:
        """The turn of this chat a word of the user's sent now enters - (its id, "") - or
        (None, why it waits in the queue instead); (None, "") where no turn is open: it starts
        its own. A woken answer (`Run.woken`) and an approved plan's work take it (whose the turn is
        then: `_users_own_message`), Change and redo's not. Read from the turn's record only (the
        runner's own sets of it are filled after waits of its start), with nothing awaited:
        `post_message` puts the word on record and `word_came` in the same block: a turn that
        closes its door meanwhile has it or not."""
        with self._factory() as session:
            run = session.scalar(
                select(Run)
                .where(Run.conversation_id == cid, Run.status.not_in((*TERMINAL, "queued")))
                .order_by(Run.created_at, literal_column("runs.rowid"))
                .limit(1)
            )
            if run is None:
                return None, ""
            task = self._tasks.get(run.id)
            why = (
                WHY_ENDING
                if task is None or task.done() or run.id in self._door_shut
                else WHY_NOT.format(what="a To-do task's turn")
                if run.task_id
                else WHY_NOT.format(what="it writes a plan")
                if run.plan_turn
                else WHY_NOT.format(what="a comparison")
                if run.compare_id
                else WHY_NOT.format(what="your click started it, not a message of yours")
                if run.users_click and not plan_work(session, run.id)
                else WHY_NOT.format(what="not one you started")
                if not (run.by_user or run.woken or run.users_click)
                else WHY_TOPIC
                if run.topic_id != topic_id
                else ""
            )
        return (None, why) if why else (run.id, "")

    def word_came(
        self: "AgentRunner", run_id: str, message_id: str, words: str, spoken: dict | None = None
    ) -> None:
        """A word of the user's is on record in the open turn (`takes_word`): its
        Orchestrator reads it at its next step (`_history`: a step that is taken now, or one
        that a wait of its gives way to), and its turn does not end before one has
        (`_door_closes`). Into the turn of a CLI that takes it while it works, at once.
        `spoken`: what it asked of a spoken answer, kept for a turn of its own (`_requeue`)."""
        self._unheard.setdefault(run_id, []).append(message_id)
        self._back_at_screen(run_id)  # (a question that went on may be asked of them again)
        if spoken:  # (rare: kept only where it asked for one)
            self._word_spoken[message_id] = spoken
        self._word.setdefault(run_id, asyncio.Event()).set()
        lead = self._lead_of(run_id)
        if lead is not None and lead.agent_id in self._doors:
            asyncio.ensure_future(self._steer_word(lead, message_id, words))

    def _told_lead_word(self: "AgentRunner", lead: Ctx, note_id: str, unread: str) -> None:
        """`tell_at_work`'s word to the Orchestrator about an agent that hears nothing, left as
        KOLONİ's note: it wakes the Orchestrator's waits as a word of the user's does and holds
        the turn open till the note is read (`_word_in`) - never a turn of its own (it is no
        message of the user's); one the turn ends before reading is said in the chat, in the
        words `unread` (`_shut_door`)."""
        self._told_lead.setdefault(lead.run_id, []).append((note_id, unread))
        self._word.setdefault(lead.run_id, asyncio.Event()).set()

    def _told_lead_unread(self: "AgentRunner", run_id: str) -> list[tuple[str, str]]:
        """Those of `_told_lead` whose note the Orchestrator was not handed yet."""
        told = self._told_lead.get(run_id)
        if not told:
            return []
        with self._factory() as session:
            read = set(
                session.scalars(
                    select(Message.id).where(
                        Message.id.in_([one[0] for one in told]), Message.delivered_at.is_not(None)
                    )
                )
            )
        left = self._told_lead[run_id] = [one for one in told if one[0] not in read]
        return left

    async def _steer_word(self: "AgentRunner", lead: Ctx, message_id: str, words: str) -> None:
        """`word_came`'s word into the Orchestrator's CLI turn as it runs, as the user's own
        (`steer`) - measured 27 Nov 2026: Claude Code 2.1.332 (a second user line), Codex 0.172
        (`turn/steer`) and Copilot 1.0.114 (`session.send`, mode "immediate") take it into that
        turn. What came of it, once its CLI shows it: `_word_went`; its door shut, it stays
        unheard."""
        while lead.agent_id in self._changing:  # (an agent's note going in: right after it)
            await asyncio.sleep(0.05)
        told = USER_TOLD.format(words=quoted(words)) + self._how_said(lead, message_id)
        sent = await self._steer_sent(lead, told, kept=True)
        if isinstance(sent, Delivery):
            sent.then(lambda outcome: self._word_went(lead, message_id, words, outcome))

    def _word_went(
        self: "AgentRunner", lead: Ctx, message_id: str, words: str, outcome: str
    ) -> None:
        """A word of the user's steered into its Orchestrator's CLI turn - taken: heard;
        unknown: heard all the same, as it may have been read (never sent again), the user told
        so in the chat; not sent: unheard still - a step or run more reads it (`_door_closes`,
        `_requeue`). Either heard one is marked for a session it goes on in (`_session_marks`)."""
        if outcome == NOT_SENT:
            return
        self._steered_ids.setdefault(lead.cid, set()).add(message_id)
        self._drop_heard(lead.run_id, [message_id])
        if outcome == UNKNOWN:
            name = title_of(lead.name or lead.role)
            told = WORD_MAYBE_UNREAD.format(name=name, words=quoted(words))
            self._koloni_line(lead.cid, lead.run_id, told)

    def _session_marks(self: "AgentRunner", ctx: Ctx, messages: list[dict]) -> None:
        """What its run is sent, marked for a session it goes on in (`since_its_last_word`); a new
        one is sent it all. `steered`: the user's words and the notes its CLI read steered into a
        turn of its (`_word_went`, `_steer_notes`) - not sent again. `unread`: what stands before
        its last answer though it never read it - the user's words sent now, and KOLONİ's own to
        it (`_heard_later`: handed with this run, so no more with its next KOLONİ result) - sent.
        shortcut: known while KOLONİ runs: a word steered before a restart is sent again once."""
        steered, unread = self._steered_ids.get(ctx.cid, ()), self._unheard.get(ctx.run_id, ())
        unread = () if ctx.depth or ctx.answering or ctx.discussion else unread
        for one in messages:
            if isinstance(one, _ById):
                if one.message_id in steered:
                    one["steered"] = True
                elif one.message_id in unread:
                    one["unread"] = True
        if ctx.answering or ctx.discussion:  # (beside its work, whose words they are)
            return
        for words in self._heard_later.pop(ctx.agent_id, []):
            told: dict = next((one for one in reversed(messages) if one["content"] == words), {})
            if not told:
                told |= {"role": "user", "content": words}
                messages.append(told)
            told["unread"] = True

    def _word_in(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a word of the user's waits in this Orchestrator's turn, unread: one sent
        into it, one about an agent that hears nothing (`_told_lead_word`) - or a question."""
        return not (ctx.depth or ctx.answering or ctx.discussion) and bool(
            self._unheard.get(ctx.run_id)
            or self._told_lead_unread(ctx.run_id)
            or lead_questions.unread(self, ctx)
        )

    def _word_comes(self: "AgentRunner", ctx: Ctx) -> "asyncio.Future[bool]":
        """What is done when a word of the user's comes into this turn from now on (looked at
        and armed in one block: none slips in between)."""
        came = self._word.setdefault(ctx.run_id, asyncio.Event())
        came.clear()
        return asyncio.ensure_future(came.wait())

    def _hearing(self: "AgentRunner", ctx: Ctx) -> None:
        """The Orchestrator's model is asked now (`_slow`, arm): what it is sent was read
        in the same block (`_history`), with the user's words of its turn so far - heard once
        the step comes back (`_heard`). Never its answer's or its speech's, beside its work."""
        if not (ctx.depth or ctx.answering or ctx.discussion):
            self._seen_by[ctx.agent_id] = list(self._unheard.get(ctx.run_id, ()))

    def _heard(self: "AgentRunner", ctx: Ctx) -> None:
        """The Orchestrator's step came back: the words it was sent are heard (`_hearing`) -
        those steered into its CLI's turn, as its CLI showed them taken (`_word_went`)."""
        if not (ctx.depth or ctx.answering or ctx.discussion):
            self._drop_heard(ctx.run_id, self._seen_by.pop(ctx.agent_id, []))

    def _drop_heard(self: "AgentRunner", run_id: str, ids: list[str]) -> None:
        """Take `ids` off the turn's words that no step of its Orchestrator read yet - handed now,
        on record so (`delivered_at`)."""
        if ids:
            with self._factory() as session:
                session.execute(
                    update(Message)
                    .where(Message.id.in_(ids), Message.delivered_at.is_(None))
                    .values(delivered_at=now())
                )
                session.commit()
        left = [one for one in self._unheard.get(run_id, ()) if one not in ids]
        if left:
            self._unheard[run_id] = left
        else:
            self._unheard.pop(run_id, None)

    def _door_closes(self: "AgentRunner", ctx: Ctx, status: str) -> bool:
        """As the Orchestrator's loop would end (`_loop`): a word of the user's came that
        no step of its read - False, one step more, in which it answers it (`_listening`); else
        the door is shut: a word from now on starts its own turn. With nothing awaited from
        here to the turn's end on record that a word could come in by. Not its answer's loop."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return True
        if status == "completed" and self._word_in(ctx):
            self._listening.add(ctx.agent_id)
            return False
        self._door_shut.add(ctx.run_id)
        return True

    async def _listen_steps(self: "AgentRunner", ctx: Ctx, info) -> tuple[str, str | None]:
        """`_loop`: its steps for a word that came as its loop ended. Where it only answered
        (no call), what was checked at its end stands; any call goes on as its loop does."""
        calls = self._calls_of(ctx)
        status, error = await self._steps(ctx, info)
        self._listening.discard(ctx.agent_id)
        if status != "completed" or self._calls_of(ctx) == calls:
            return status, error
        return await self._loop_steps(ctx, info, (status, error))

    def _shut_door(self: "AgentRunner", run_id: str, cid: str | None) -> None:
        """`execute`'s end, however the turn ended (the turn is on record as over by now): the
        words no step read - a Stop, a failure, a turn that never came to its loop - each go on
        in a turn of their own (`_requeue`); a word about an agent its note was not read of is
        said in the chat. Never raises: the rest of the turn's end goes on."""
        try:
            # (Shut for good: a second Stop may leave the turn before it is on record as over.)
            # shortcut: a turn's id stays in the set for KOLONİ's life - drop it once the turn is
            # over on record if that is ever felt.
            self._door_shut.add(run_id)
            self._commands_over = {
                k: whose for k, whose in self._commands_over.items() if whose[0] != run_id
            }
            unheard = self._unheard.pop(run_id, [])
            unread = self._told_lead_unread(run_id)
            self._told_lead.pop(run_id, None)
            self._word.pop(run_id, None)
            mine = {
                one
                for one, known in self._ctxs.items()
                if known.run_id == run_id and not self._lives_on(one)
            }
            self._listening -= mine
            for agent_id in mine:
                for kept in (self._stopped_one, self._seen_by, self._did):
                    kept.pop(agent_id, None)
            if cid:
                for _note, said in unread:
                    self._koloni_line(cid, run_id, said)
                if unheard:
                    self._requeue(run_id, cid, unheard)
        except Exception:
            log.warning("run %s: its door did not close cleanly", run_id, exc_info=True)
        with contextlib.suppress(Exception):  # (after the words: they always go on)
            self._lead_tools_forget(run_id)  # (its plan shown, what its tools counted)

    def _requeue(self: "AgentRunner", run_id: str, cid: str, ids: list[str]) -> None:
        """Words of a turn none of its steps read, each into a turn of its own (`requeued`), in
        the order they were sent, started where nothing else of the chat is at work - only the
        user's own messages."""
        from app.api.conversations import requeued  # (it imports this package)

        with self._factory() as session:
            words = list(
                session.scalars(
                    select(Message)
                    .where(Message.id.in_(ids), Message.role == "user")
                    .order_by(Message.created_at, literal_column("messages.rowid"))
                )
            )
            spoken = [self._word_spoken.pop(word.id, None) for word in words]
            runs = requeued(session, session.get_one(Run, run_id), words, spoken)
            session.commit()
            sent = [
                (run_out(run), message_out(word)) for run, word in zip(runs, words, strict=True)
            ]
        for run_said, message_said in sent:
            self.bus.emit(cid, run_said["id"], "run.started", run_said)
            self.bus.emit(cid, run_said["id"], "message.created", message_said)
        self.start_next(cid)

    def _still_at_work(self: "AgentRunner", ctx: Ctx) -> str | None:
        """The turn's agents at work but its Orchestrator, by name - "Tester running" - with any a
        CLI opener did not wait for whose call is not over yet ("<name> finishing"). None: none is.
        One blocked on a file counts only where its holder lets go before the turn's end: one of
        another turn, or one still at work - not the Orchestrator, nor one done, which hold theirs
        till then."""
        with self._factory() as session:
            busy = {
                one.id: one
                for one in session.scalars(
                    select(Agent)
                    .where(
                        Agent.run_id == ctx.run_id,
                        Agent.depth > 0,
                        Agent.status.in_((*AT_WORK, "blocked")),
                    )
                    .order_by(Agent.created_at)
                )
                if not self._lives_on(one.id)  # (the answer ends before it: `_outlives`)
            }

            def lets_go(holder: str) -> bool:
                known = self._ctxs.get(holder)
                return (
                    known is None
                    or known.run_id != ctx.run_id
                    or (holder in busy and busy[holder].status != "blocked")
                )

            # (Nor one whose waits lead to the Orchestrator - a file it holds: that ends with it.)
            busy = {
                key: one
                for key, one in busy.items()
                if one.status != "blocked"
                or (
                    self.claims.cycle(ctx.agent_id, key) is None
                    and (one.waiting_for or self.claims.waiting(key))  # (else it waits for nothing)
                    # ("": for no file, but the computer or the user's hands - that ends)
                    and any(map(lets_go, [w.holder for w in self.claims.waiting(key)] or [""]))
                )
            }
            # And one a CLI opener did not wait for, ended on record but its call not over yet.
            closing = [
                self._ctxs[one[1]].name
                for one in self._later_work.get(ctx.run_id, ())
                if not one[3].done()
                and one[1] not in busy
                and one[1] in self._ctxs
                and not self._lives_on(one[1])
            ]
            if not busy and not closing:
                return None
            said = [f"{name} finishing" for name in closing]
            said += [f"{one.name} {one.status}" for one in busy.values()]
        return "; ".join(said)

    def _unread_messages(self: "AgentRunner", ctx: Ctx) -> list[str]:
        """The user's messages queued behind this turn (their own turns
        start after it) that this agent was not handed yet - handed here, once, in place of
        a new question card.
        shortcut: their turns still run after this one; fold them into it if they are seen
        to answer the same thing twice."""
        with self._factory() as session:
            rows = session.execute(
                select(Message.id, Message.content)
                .join(Run, Run.id == Message.run_id)
                .where(
                    Run.conversation_id == ctx.cid, Run.status == "queued", Message.role == "user"
                )
                .order_by(Message.created_at, literal_column("messages.rowid"))
            ).all()
        told = self._read_first.setdefault(ctx.agent_id, set())
        unread = [(id_, content) for id_, content in rows if id_ not in told]
        told.update(id_ for id_, _ in unread)
        return [content for _, content in unread]

    async def _opened_with(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest
    ) -> tuple[str, str]:
        """`_call_or_later` for one spawn of a reply's several; however it ends, its siblings are
        told it is opened or refused (`_arrive`)."""
        try:
            return await self._call_or_later(ctx, call_id, request)
        finally:
            self._arrive(call_id)  # (refused before it opened: the others go on)

    def _arrive(self: "AgentRunner", call_id: str) -> asyncio.Event | None:
        """A spawn call of a reply's several is opened (or refused): the event its siblings'
        agents start on once all are (`_run_tools`); None where it is asked for alone, or
        has arrived.
        shortcut: a CLI's spawn_agent calls come over MCP one at a time, not held so; hold them
        if a CLI opener is seen ending its answer before its other agents opened."""
        held = self._at_once.pop(call_id, None)
        if held is None:
            return None
        held[0].discard(call_id)
        if not held[0]:
            held[1].set()
        return held[1]

    async def _start_with_others(self: "AgentRunner", call_id: str) -> None:
        """An agent just opened starts once its reply's others are opened too (`_arrive`).
        The last one yields once, so that those already waiting go before it: one place free,
        the first that waited takes it - not always the first asked for."""
        if (together := self._arrive(call_id)) is not None:
            await (asyncio.sleep(0) if together.is_set() else together.wait())

    @staticmethod
    async def _together(work: list) -> None:
        """Run several things at once; if one breaks, the rest are stopped with it."""
        tasks = [asyncio.ensure_future(one) for one in work]
        try:
            await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

    def _cancel_later(self: "AgentRunner", run_id: str, agent_id: str | None = None) -> list[tuple]:
        """Stop the sub-agents CLI openers did not wait for - of one opener, or of the whole
        turn: nothing of them outlives what opened them, but one that outlives its answer
        (`_outlives`: its own Stop, Stop everything, its limit end it) - one below it ends with
        its opener (a CLI sub-agent's own helper). Returns them, for `_stopped_later`."""
        kept, ending = [], []
        for one in self._later_work.pop(run_id, []):
            lives = one[1] in self._living.get(run_id, ()) if agent_id else self._lives_on(one[1])
            ends = agent_id in (None, one[0]) and not lives
            (ending if ends else kept).append(one)
        if kept:
            self._later_work[run_id] = kept
        for one in ending:
            one[3].cancel()
        return ending

    async def _stopped_later(self: "AgentRunner", ending: list[tuple]) -> None:
        """Wait for those `_cancel_later` stopped; one still open on record is `cancelled`
        the way any agent's work ends (`_set_agent`: what it held is let go)."""
        await asyncio.shield(asyncio.gather(*(one[3] for one in ending), return_exceptions=True))
        with self._factory() as session:
            rows = {
                agent_id: (run_id, status)
                for agent_id, run_id, status in session.execute(
                    select(Agent.id, Agent.run_id, Agent.status).where(
                        Agent.id.in_([one[1] for one in ending])
                    )
                )
            }
        for _opener, child_id, cid, _work in ending:
            if child_id not in rows:
                continue
            run_id, status = rows[child_id]
            # Nor does a card of its own wait at Ready for you after it (a command) - of
            # one stopped; one that finished is left as it ended.
            if status != "completed":
                with contextlib.suppress(Exception):
                    self._interrupt_open_calls(run_id, cid, child_id)
            if status not in AGENT_TERMINAL:  # (the app closing under it: as recovery says it)
                how = "interrupted" if self._closing else "cancelled"
                with contextlib.suppress(Exception):
                    self._set_agent(cid, child_id, status=how, ended_at=now())

    async def _cli_call(
        self: "AgentRunner", ctx: Ctx, call_id: str, request: ToolCallRequest, unless: bool = False
    ) -> tuple[str, str]:
        """`_run_from_cli`'s call. Measured 27 Oct: Claude Code runs the
        MCP calls of one message one after another, so its two spawn_agent calls ran one after
        the other. A spawn_agent is answered as soon as `_see_through` says so - "started" once
        it may start - and the CLI goes on;
        what came of it comes later as a note, as a request not waited for does
        (`answers_out`): with the CLI's next tool result (`_deliver`), or - its turn over -
        in one step more, which `answers_out.woken` holds the turn open for until every one
        is back. The call's own record still ends with the report. One refused before it is
        opened, or one its opener waits for (`_see_through`), is answered as it ends - so is,
        `unless`, a default spawn's (`_background`) agent that may not outlive the answer."""
        if request.name != "spawn_agent" or ctx.answering or ctx.discussion:
            return await self._run_call(ctx, call_id, request)
        told = lead_questions.opening(self, call_id)
        work = asyncio.ensure_future(
            self._said_at_once(ctx, call_id, request, told)
            if self._background_offered(ctx)
            else self._run_call(ctx, call_id, request)
        )
        # `unless`: waited for where it may not outlive the answer, its place free (no git, 16 Dec),
        # till a word comes. `held` (waited for): a question alone; "waiting" from the start.
        held = unless and lead_questions.held(self, ctx, request)
        async with contextlib.AsyncExitStack() as stack:
            if held:  # (a Stop as its wait's place is given back too: `_back_to_listen`)
                stack.push_async_exit(lead_questions.stopped_with(work))
                await stack.enter_async_context(self._handing_over(ctx))
            try:
                await asyncio.wait((work, told), return_when=asyncio.FIRST_COMPLETED)
            except asyncio.CancelledError:
                # (waited for: what it held is given back before its call is closed)
                await lead_questions.stop_held(work, True)
                raise
            finally:
                self._opening.pop(call_id, None)
                one = lead_questions.one_place(self, call_id)  # (a question alone lets it go)
            if work.done() or not told.done():
                return await work
            with self._factory() as session:
                child_id, name = session.execute(
                    select(Agent.id, Agent.name).where(Agent.tool_call_id == call_id)
                ).one()
            if (
                (unless or one)
                and (held or one or not self._outlives(ctx, self._ctxs.get(child_id)))
                and not await self._word_first(ctx, child_id, work, held or one)
            ):
                return await work
        later = asyncio.ensure_future(self._comes_later(ctx, child_id, name, work))

        def settled(done: asyncio.Future) -> None:
            if done.cancelled():  # stopped before its first step, it never awaited the work
                work.cancel()
            elif done.exception() is not None:  # (retrieved: whoever dropped it, it is said)
                log.warning(
                    "agent %s: the report of %s was not left for it: %r",
                    ctx.agent_id,
                    name,
                    done.exception(),
                )

        later.add_done_callback(settled)
        if self._outlives(ctx, self._ctxs.get(child_id)):  # (its answer may end before it)
            self._lives(ctx, child_id, later, work)
        else:
            self._answers_out.setdefault(ctx.agent_id, []).append(later)
        self._later_work.setdefault(ctx.run_id, []).append((ctx.agent_id, child_id, ctx.cid, work))
        self._lend_slot(ctx)
        said = lead_questions.told_now(self, ctx, child_id, told.result())  # (wait's end)
        self._heard_started.add(child_id)  # (with its paid fact, where it has one: `_paid_told`)
        if self._background_offered(ctx):  # (its next step reads its history from the record)
            self._went_on_calls.add(call_id)
            self._set_call(ctx.cid, call_id, status="succeeded", result=said)
        return "succeeded", said

    async def _word_first(
        self: "AgentRunner", ctx: Ctx, child_id: str, work: asyncio.Future, held: bool = False
    ) -> bool:
        """Wait, its place free, for `work` - the agent `child_id`'s - till it ends or a word of
        the user's (`held`: a question alone) comes in (armed with nothing awaited between): whether
        the word came first and `work` still goes on; the Orchestrator then answers it at its next
        step. Stopped meanwhile, `work` unfinished is left where its loop's end stops it and waits
        for it (`_cancel_later`), as a background spawn's is - `held`, stopped with it and waited
        for, as one in its own call was (`lead_questions.stop_held`)."""
        try:
            async with self._handing_over(ctx):
                while not work.done() and not lead_questions.heard(self, ctx, held):
                    word = self._word_comes(ctx)
                    try:
                        await asyncio.wait((work, word), return_when=asyncio.FIRST_COMPLETED)
                    finally:
                        word.cancel()
                if not work.done():  # (before its wait ends: it takes no place)
                    self._listening.add(ctx.agent_id)
        except asyncio.CancelledError:
            if work.done():  # (cut as it stood in line for its own place again)
                await self._left_unheard(ctx, child_id, work)
            elif not await lead_questions.stop_held(work, held):
                later = (ctx.agent_id, child_id, ctx.cid, work)
                self._later_work.setdefault(ctx.run_id, []).append(later)
            raise
        return not work.done()  # (one over while it came back: its report is the call's answer)

    async def _said_at_once(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        request: ToolCallRequest,
        told: asyncio.Future,
    ) -> tuple[str, str]:
        """The API Orchestrator's background spawn, whose record stays what it was told at
        once ("started"): its steps read their history from the record, and the
        report comes as a note (`_comes_later`) - not twice. (A CLI's call record ends with the
        report: its CLI reads the call's own answer, not the record.)"""
        try:
            return await self._run_call(ctx, call_id, request)
        finally:
            # (Not one that was over before its opener went on: it was answered with its report.)
            if call_id in self._went_on_calls:
                self._went_on_calls.discard(call_id)
                self._set_call(ctx.cid, call_id, status="succeeded", result=told.result())

    async def _comes_later(
        self: "AgentRunner",
        ctx: Ctx,
        child_id: str,
        name: str,
        work: "asyncio.Future[tuple[str, str]]",
    ) -> tuple[str, str, str]:
        """What came of a sub-agent its CLI opener did not wait for, left for it as a note:
        (who, what it is told, the note's id), as `answers_out.woken` reads it.

        Whose word it is goes by where the text came from, never by what it says: KOLONİ's
        own only where the sub-agent never ran and the text is KOLONİ's fixed wording with
        nothing attached (an internal error). Anything else - a report - is the sub-agent's note,
        handed as data (`_from`), under a short KOLONİ word where the sub-agent did not finish."""
        try:
            status, said = await work
        except Exception as exc:  # (a bug of the call's: its opener hears of it, not nothing)
            log.warning("agent %s: spawn_agent %s failed: %r", ctx.agent_id, child_id, exc)
            status, said = "failed", INTERNAL
        # KOLONİ's record goes with the note as data only where its very line is in the text - with
        # the secrets given this turn hidden as the call's result hid them (`_run_call`).
        record = raw.hide(self._did.pop(child_id, None) or "", self.given_spellings(ctx.run_id))
        record = record if record and record in said.split("\n") else None
        await self._take_slot_back(ctx)
        self._tell_done(ctx, child_id)  # (where nobody watches the chat)
        if self._stopped_one.get(child_id) == LEADS_STOP:
            raise asyncio.CancelledError  # (its own stop_agent's answer said it: nothing to read)
        opener = self._ctxs.get(ctx.agent_id, ctx)
        with self._factory() as session:
            child = session.get(Agent, child_id)
            ran = child is None or child.started_at is not None
        if status != "succeeded" and not ran and said == INTERNAL:
            said = SPAWN_ENDED.format(name=name, status=status, said=said)
            return name, said, self._send(ctx, opener, said, delivered=False, koloni=True)
        if status != "succeeded":
            self._send(
                ctx,
                opener,
                SPAWN_ENDED_SEE.format(name=name, status=status),
                delivered=False,
                koloni=True,
            )
        sender = replace(ctx, agent_id=child_id)
        note = self._send(sender, opener, said, delivered=False, record=record)
        if child_id not in self._living.get(ctx.run_id, ()):  # (else once it is over: `_wake`)
            self._notes_now(opener)
        return name, said, note

    def _nudge(self: "AgentRunner", ctx: Ctx, words: str) -> None:
        """`words` follow the agent's last message (or its task) in what its next steps see."""
        with self._factory() as session:
            last = session.scalar(
                select(Message.id)
                .where(
                    Message.run_id == ctx.run_id,
                    Message.agent_id == ctx.agent_id,
                    Message.role == "assistant",
                )
                .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                .limit(1)
            )
        self._nudges.setdefault(ctx.agent_id, []).append((last, words))

    async def steer(self: "AgentRunner", ctx: Ctx, words: str, kept: bool = False) -> str | None:
        """Send `words` to an agent while it works - into its CLI's own turn at once
        (`STEERED`: Claude Code's, Codex's, Copilot's, agy's), with a CLI session's next KOLONİ tool
        result, or at its next step of KOLONİ's own; and from its next step or run on
        (`_nudge`) - not where they are `kept` in its conversation already (`_send`), which its
        later steps read. None once sent; else why it cannot hear them (NOT_HEARD: a native CLI
        whose turn has no door, or whose door did not take them), or that another
        message to it is on its way: one at a time to an agent (`_changing`).
        Only KOLONİ's own words around what the user decided, anything an agent wrote (a
        question, its options) `quoted()` inside them - never an agent's words as they are: a
        CLI's user line carries the user's authority."""
        sent = await self._steer_sent(ctx, words, kept)
        return sent if isinstance(sent, str) else None

    async def _steer_sent(
        self: "AgentRunner", ctx: Ctx, words: str, kept: bool = False
    ) -> "str | Delivery | None":
        """`steer`, with what was written into its CLI's turn where it was: what comes of it,
        once its CLI shows it (a `Delivery`) - one it refused is why it cannot hear them.
        shortcut: what waits on it (`then`) is added once the door returns - one settled before
        that is told at once, after its door's own record; hand `then` to the door if a waiter
        must ever be told before the run's next line is read."""
        name = title_of(ctx.name or ctx.role)
        while ctx.agent_id in self._changing and self._on_way.get(ctx.agent_id):  # (notes: wait)
            await asyncio.sleep(0.05)
        if ctx.agent_id in self._changing:  # (one at a time while it is written: each is settled)
            return f"can't be sent now: another message to {name} is on its way"
        self._changing.add(ctx.agent_id)
        sent: Delivery | None = None
        try:
            door = self._doors.get(ctx.agent_id)
            if door is not None:
                sent = await door(f"{STEERED}\n\n{words}")
                if sent.outcome == NOT_SENT:
                    return NOT_HEARD.format(name=name)
            elif getattr(ctx.model, "native", False):
                return NOT_HEARD.format(name=name)
            elif getattr(ctx.model, "session", False):
                # shortcut: a session that calls no KOLONİ tool again hears it only on a re-run;
                # steer its CLI live too once a session's input is measured mid-turn.
                self._heard_later.setdefault(ctx.agent_id, []).append(words)
        finally:
            self._changing.discard(ctx.agent_id)
        if not kept:
            self._nudge(ctx, words)
        return sent

    def _lead_of(self: "AgentRunner", run_id: str) -> Ctx | None:
        """The turn's Orchestrator (its depth-0 agent) while it is at work; None otherwise."""
        return next(
            (one for one in self._ctxs.values() if one.run_id == run_id and not one.depth), None
        )

    def stop_cli(self: "AgentRunner", agent_id: str) -> bool:
        """Stop on a command a CLI runs with its own tool - whose process KOLONİ does not
        hold - ends that CLI's turn; the command is closed with the rest of it (also one still
        waiting for its place after the yes). False: the agent's CLI is not at work."""
        for watch in [w for watches in self._watches.values() for w in watches]:
            if watch.end and watch.ctx and watch.ctx.agent_id == agent_id:
                watch.end(OwnStop("you stopped its command"))
                return True
        return False

    def _halt(
        self: "AgentRunner", run_id: str, agents: list[str], why: str, word: str = "Stop"
    ) -> None:
        """Agents of a turn - and the helpers they opened, at any depth - stop at their next
        step (`_hold_to_role`), saying `why`, and a card they wait on is answered `word`."""
        line = set(agents)
        while more := {
            a for a, known in self._ctxs.items() if known.parent_id in line and a not in line
        }:
            line |= more
        if not line:
            return
        self._halted.update(line)
        self._halt_why.update(dict.fromkeys(line, why))
        self._close_cards(run_id, list(line), word)

    def _close_cards(self: "AgentRunner", run_id: str, agents: list[str], word: str) -> None:
        """The cards these agents' calls wait on, answered `word` by KOLONİ; and their
        questions with the Orchestrator closed."""
        lead_questions.stopped(self, agents)
        with self._factory() as session:
            asked = session.scalars(
                select(Question.id)
                .join(Agent, Agent.tool_call_id == Question.tool_call_id)
                .where(
                    Question.status == "pending",
                    Question.leave,
                    Agent.id.in_(agents),
                    Agent.run_id == run_id,
                )
            ).all()
        for question_id in asked:
            self.answer_question(question_id, word)  # (not one the user answered first)

    # --- agents_at_work ------------------------------------------------------------------

    def _agents_at_work(self: "AgentRunner", ctx: Ctx) -> str:
        """agents_at_work: the agents of this turn at work now, below its Orchestrator - each
        one's name and role, how it stands and since when (this machine's clock), whether its
        opener went on without it, what it waits for (`waits.waits_for`: "unknown" where the
        records say nothing), its last words: masked, cut, quoted, after KOLONİ's note where they
        read like orders, and its marks, only where true (`_at_work_marks`). Read from this turn's
        record and from KOLONİ's own counts and clocks of its agents."""
        with self._factory() as session:
            chain = chain_of(session, ctx.run_id)  # (and those of this message's earlier answers)
            rows = session.scalars(
                select(Agent)
                .where(
                    or_(Agent.run_id.in_(chain), Agent.id.in_(self._living_in(ctx.cid))),
                    Agent.depth > 0,
                    Agent.status.in_((*AT_WORK, "blocked")),
                )
                .order_by(Agent.created_at, literal_column("agents.rowid"))
            ).all()
            last = {
                one.id: session.scalar(
                    select(Message.content)
                    .where(
                        Message.agent_id == one.id,
                        Message.role == "assistant",
                        Message.content != "",  # (not the step it streams now)
                    )
                    .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
                    .limit(1)
                )
                for one in rows
            }
            # (explain_wait: what each waits for, from KOLONİ's records - never guessed)
            waits = {one.id: waits_for(session, one) for one in rows}
            marks = {one.id: self._at_work_marks(session, one) for one in rows}
        if not rows:
            return AT_WORK_NONE
        later = {one[1] for run_id in chain for one in self._later_work.get(run_id, ())}
        at = now()
        lines = [AT_WORK_HEAD.format(n=len(rows))]
        for one in rows:
            since = one.started_at or one.created_at
            lines.append(
                AT_WORK_LINE.format(
                    name=one.name,
                    role=one.role_name,
                    status=AT_WORK_SAID.get(one.status, one.status),
                    at=since.replace(tzinfo=UTC).astimezone().strftime("%H:%M"),
                    minutes=max(0, int((at - since).total_seconds() // 60)),
                    later=", in the background" if one.id in later else "",
                    waits=lead_questions.waits(self, one.id) or waits[one.id] or "unknown",
                    said=_last_said(last.get(one.id)),
                )
                + marks[one.id]
            )
        return "\n".join(lines)

    def _at_work_marks(self: "AgentRunner", session, one: Agent) -> str:
        """agents_at_work: after an agent's line, only where true - the sign KOLONİ counts of it,
        while it stands in its counts (`signs.Counts`): from the third repeat until its work
        changes something (a file of its own, a command that passes, a write, an agent opened, a
        message sent); more reads alone, new ones too, do not clear it - and the minutes nothing
        of its work moved by its own clock (`_idle_for`), which says whether it is stuck now."""
        stand = [
            getattr(of.get(one.id), "_standing", None) for of in (self._counts, self._own_counts)
        ]
        said = next((sign["text"].rstrip(".") for sign in stand if sign), "")
        marks = f"; repeating: {said}" if said else ""
        if minutes := self._idle_for(session, one.id):
            marks += f"; nothing moved for {minutes} min"
        return marks


def _last_said(words: str | None) -> str:
    """An agent's last words as agents_at_work gives them: masked, cut, quoted - after KOLONİ's
    note where they read like orders; "nothing yet" for none."""
    if not words or not words.strip():
        return "nothing yet"
    shown = OutputMask(()).hide(" ".join(words.split()))
    shown = shown if len(shown) <= SAID_MOST else shown[: SAID_MOST - 1] + "…"
    return f"{injection.NOTE} {quoted(shown)}" if injection.scan(words, "agent") else quoted(shown)
