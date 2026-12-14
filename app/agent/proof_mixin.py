"""run_checks' pass (`ProofMixin`): KOLONİ runs the project's tests and the checks of what the work
wrote on the work as it stands, when the Orchestrator calls run_checks - nothing runs by itself at
an answer's end. Under the answer it writes what was checked and what was not - a message of role
"checked" (`_say_checked`), for every provider and CLI."""

import asyncio
import contextlib
import hashlib
import json
import logging
import math
import shutil
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from sqlalchemy import func, literal_column, or_, select

from app.agent import merge
from app.agent.before_mixin import NOT_YOURS
from app.agent.check_runs_mixin import SLOT_BUSY, WORKERS_ENV, Check, Slots
from app.agent.ctx import Ctx, _GateRefused
from app.agent.words import TESTS_TAIL_LINES
from app.checked import checks_now, failures, ledger, proof, proof_related, test_found
from app.checked.proof import Change, Row, TestRun
from app.db.models import (
    Agent,
    Command,
    Conversation,
    FileChange,
    Merge,
    Message,
    Run,
    ToolCall,
    now,
)
from app.judge import injection
from app.llm.model_client import ToolCallRequest
from app.shapes.serialize import message_out
from app.shell.commands import web_off_reason
from app.teams.roles import title_of
from app.teams.team import quoted
from app.toolbox.tools import ToolError
from app.workspace import Workspace, is_secret, secret_in_project

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

# KOLONİ's own test call on the Orchestrator's answer: left out of every agent's history
# (`ContextMixin._history_calls`) - a call added to an answer after the fact would have Anthropic's
# replay drop that answer's signed thinking. The Orchestrator hears the result in run_checks'
# answer; a later turn, from the record (`ledger.of_turn`'s "last tests": the Command is the
# Orchestrator's).
PROOF_CALL = proof.PROOF_CALL
# How long Put back's kept folder of a run stays, unclicked (or its chat deleted).
KEPT_DAYS = 3
# A test run's record that never ran: its card turned down; Full auto's judge refused it, or its
# card was parked for the morning (`_tests_judged`).
NOT_RAN = ("rejected", "refused", "parked")
# A pass that saw no change of the turn on record: any made after it is later - never "no pass
# made" (None).
NO_CHANGE_SEEN = datetime.min.replace(tzinfo=UTC)
# What of the failing output goes to the Orchestrator: its last lines, cut by characters too.
TESTS_TAIL_CHARS = 4000


@dataclass
class Proof:
    """What run_checks' passes found in one turn: their rows, the commands said yes to on a card
    (`yes`), the changes the last pass looked at, and its answer."""

    rows: list[Row] = field(default_factory=list)
    # The passes, as they happened (`proof.new_pass`), written with the Checked section (`passes`).
    passes: list[dict] = field(default_factory=list)
    # `BeforeMixin`: where a run of KOLONİ's goes instead of the Orchestrator's work (the old code's
    # throwaway copy; None: the work); and the failing tests that were failing before the turn.
    place: Workspace | None = None
    before_ids: list[str] = field(default_factory=list)
    # The commands said yes to on a card, by the folder they ran in: a yes covers that text in
    # that folder only - never another part's command of the same text.
    yes: dict[str, set[str]] = field(default_factory=dict)
    # Code style and types: each tool a card said no to this turn, (tool, folder) - its
    # yes is the line's in `yes`, as a test command's; and whether a tool of it is set up for the
    # turn's code (`KindsMixin._style_seen`, read once a pass off the event loop).
    style: set[tuple[str, str]] = field(default_factory=set)
    style_set_up: bool = False
    # The turn's first command that may have changed files off the record, and
    # how many more (`proof.unrecorded`, shortened); None: none. And the test files they
    # deleted (git's word): "Test removed" each.
    unrecorded: str | None = None
    # ...where each is an action of KOLONİ's own `git` tool (a revert): on record in git (G22).
    git_tool_only: bool = False
    gone_tests: list[str] = field(default_factory=list)
    # What this pass checks (`proof.checks_of`: After a change's parts).
    checks: proof.Checks = proof.Checks(frozenset(proof.PARTS), "check")
    changes: list[Change] = field(default_factory=list)
    # When the newest change its last pass saw was made: one made later was not tested.
    seen: datetime | None = None
    # The user stopped a check of the turn - no more of its runs start.
    stopped: bool = False
    # The newest change the kinds' last look saw (None: none made).
    kinds_seen: datetime | None = None
    # `CoverageMixin`: the line a run really runs where report flags were added, by its
    # (command, folder); its coverage rows to say after it.
    lines: dict[tuple[str, str], str] = field(default_factory=dict)
    covered: dict[tuple[str, str], list] = field(default_factory=dict)
    # ...and what was measured, by run, with the turn's last change then: a later pass that
    # reuses the run on the same work says it again.
    measured: dict[tuple[str, str], tuple] = field(default_factory=dict)
    # The (command, folder)s whose own card the user answered Always in this turn.
    always: set[tuple[str, str]] = field(default_factory=set)
    # "none": the Orchestrator said there are no tests.
    named_asked: str | None = None
    # The map parts none of the pass's runs is for (`FoundMixin._runs_found`).
    named_parts: list[str] = field(default_factory=list)
    # The project's tracked files as the pass's first run of KOLONİ's there started,
    # and when - every run of the pass is compared with that one look; and the turn's one
    # "Changed while" row: its files and the runs that changed them.
    look: tuple[proof.Before | None, datetime] | None = None
    changed_row: Row | None = None
    changed_files: list[str] = field(default_factory=list)
    changed_by: list[str] = field(default_factory=list)
    # run_checks (`ChecksToolMixin`): the call a pass runs for now.
    asked_call: str | None = None
    # run_checks' newest answer as it gave it - its verdict, rows, tests deleted - and its pass's
    # look: what the day's push question states (`_tests_fact`).
    answered: tuple | None = None
    # run_checks' other turns (`_checked_scope`); its pass with nothing changed there: tests run.
    also: tuple = ()
    whole: bool = False


class ProofMixin:
    # run_checks' steps, run in order: the first that says what failed ends the pass.
    PROOF_STEPS: tuple[str, ...] = ("_proof_tests", "_proof_kinds")

    async def _proof_pass(self: "AgentRunner", ctx: Ctx) -> tuple[Proof | None, str | None]:
        """One pass of run_checks' steps, and what failed (None: nothing): only for an
        Orchestrator's own work in a project (not an answer, a discussion) with something to
        check (`proof.checks_of`: After a change not Nothing nor off for this chat) - the
        answer's changes, a command's change on no record, or else the whole suite; (None, None)
        where no pass is due. No review: a review is an agent the Orchestrator opens - the
        Checked line says who looked (`_asked_review`)."""
        if ctx.depth or ctx.answering or ctx.discussion or ctx.root is None:
            return None, None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            conversation = session.get_one(Conversation, ctx.cid)
            checks = proof.checks_of(session, conversation, session.get(Run, ctx.run_id))
            if project is None or not checks.on:
                return None, None
            also = self._checked_scope(session, ctx.run_id)
            found = proof.changes(session, ctx.run_id, ctx.agent_id, self._sharing(ctx), also)
            # (A change a command made is on no record - the pass opens for it.)
            by = {ctx.agent_id, *self._sharing(ctx)}
            ran = proof.unrecorded(session, ctx.run_id, by, ctx.root)
            # (the line names a model's own command where there is one, never the git tool's)
            theirs = ran and proof.unrecorded(session, ctx.run_id, by, ctx.root, own=False)
        tool_only = ran is not None and theirs is None
        unrecorded, gone = (
            await self._what_it_touched(ctx, theirs or ran, found) if ran else (None, [])
        )
        changed = any(one.in_project for one in found) or unrecorded is not None
        held = self._proofs.setdefault(ctx.run_id, Proof())
        held.changes, held.checks, held.also, held.whole = found, checks, also, not changed
        held.unrecorded, held.gone_tests, held.git_tool_only = unrecorded, gone, tool_only
        held.style_set_up = await self._style_seen(ctx, found)
        proof.new_pass(held.passes, "asked")
        for name in self.PROOF_STEPS:
            try:
                said = await getattr(self, name)(ctx, held)
            except Exception as exc:  # (a check that broke fails nothing of the turn: it says so)
                log.warning("run %s: KOLONİ's check %s failed: %r", ctx.run_id, name, exc)
                held.rows.append(
                    proof.row(
                        "tests",
                        "not_run",
                        proof.NOT_STARTED.format(first=str(exc) or type(exc).__name__),
                    )
                )
                said = None
            if said is not None:
                self._pass_ended(held)
                return held, said
        if "review" in held.checks.on:  # (who of the Orchestrator's Reviewers looked)
            self._asked_review(ctx, held, self._lead_opened(ctx.run_id, ctx.agent_id))
        self._pass_ended(held)
        return held, None

    def _calls_of(self: "AgentRunner", ctx: Ctx) -> int:
        """How many tool calls the agent has on record."""
        with self._factory() as session:
            return (
                session.scalar(
                    select(func.count())
                    .select_from(ToolCall)
                    .where(ToolCall.agent_id == ctx.agent_id)
                )
                or 0
            )

    def _asked_review(self: "AgentRunner", ctx: Ctx, held: "Proof", opened: list[str]) -> None:
        """run_checks' review line (`checks_now.review_note`), as of this pass: an earlier pass's
        is replaced. Who looked: the Orchestrator's own Reviewer or Security reviewer of this
        answer (`opened`) that finished, opened after the last call that changed a file on record
        - never what it found.
        shortcut: a change no call of this answer made - a command's, a CLI's with no call on
        record, a living agent's of an earlier answer - is not seen as later than the look; compare
        those too if a look is said beside a change made after it. A change after the last
        run_checks leaves its line, beside "Tests not run on the last change"."""
        from app.agent.review_mixin import REVIEWERS  # (here: it imports this module's)

        held.rows = [one for one in held.rows if not checks_now.is_review_note(one)]
        if any(one["kind"] in ("review", "finding") for one in held.rows):
            return
        order = literal_column("tool_calls.rowid")
        with self._factory() as session:
            last = session.scalar(
                select(func.max(order))
                .select_from(FileChange)
                .join(ToolCall, ToolCall.id == FileChange.tool_call_id)
                .where(
                    FileChange.run_id == ctx.run_id,
                    FileChange.status.not_in(ledger.NOT_WRITTEN),
                )
            )
            lookers = session.scalars(
                select(Agent.name)
                .join(ToolCall, ToolCall.id == Agent.tool_call_id)
                .where(
                    Agent.id.in_(opened),
                    Agent.role_name.in_(REVIEWERS),
                    Agent.status == "completed",
                    order > (last or 0),
                )
                .order_by(order)
            ).all()
        held.rows.append(proof.row("review", "note", checks_now.review_note(list(lookers))))

    def _lead_opened(self: "AgentRunner", run_id: str, lead_id: str) -> list[str]:
        """The agents the turn's Orchestrator opened by a call of its own, oldest first - a spawn,
        or a message that went on with an agent of an earlier turn (`_go_on` opens it by that
        call; a message that only messaged opens none): never one KOLONİ opened itself before
        0.2.0 (`PROOF_CALL`), nor a member of a discussion (opened by that call)."""
        with self._factory() as session:
            return list(
                session.scalars(
                    select(Agent.id)
                    .join(ToolCall, ToolCall.id == Agent.tool_call_id)
                    .where(
                        Agent.run_id == run_id,
                        Agent.parent_agent_id == lead_id,
                        ToolCall.name.in_(("spawn_agent", "message_agent")),
                        ~ToolCall.provider_call_id.startswith(proof.PROOF_CALL, autoescape=True),
                    )
                    .order_by(Agent.created_at, literal_column("agents.rowid"))
                )
            )

    @staticmethod
    def _pass_ended(held: "Proof") -> None:
        """A pass's end: how its tests came out."""
        held.passes[-1]["tests"] = proof.tests_state(held.rows)

    async def _what_it_touched(
        self: "AgentRunner", ctx: Ctx, ran: tuple[str, Any], found: list[Change]
    ) -> tuple[str | None, list[str]]:
        """What the unrecorded commands touched (`ran`: the first and when it started), and the
        test files they deleted. In a git project they count only where git lists a file written
        since the first of them started (or committed since the turn began) - then the first said
        with up to MOST_TOUCHED of them ("a.py, b.py - python gen.py"); None: they changed
        nothing (a question's `python main.py`). Not a git project: the command alone, as it may
        have changed anything. A deleted test file is a "Test removed" row, as one a change on
        record deleted."""
        command, since = ran
        head = (self._git_at.get(ctx.run_id) or {}).get("head")  # (`_git_start`)
        touched = await asyncio.to_thread(
            proof.touched_since, Path(ctx.folder), since, {one.path for one in found}, head
        )
        if touched is None:
            return command, []
        if not touched:
            return None, []
        gone = [
            path
            for path in touched
            if proof.is_test(path) and not (Path(ctx.folder) / path).exists()
        ]
        more = (
            f" +{len(touched) - proof.MOST_TOUCHED} more"
            if len(touched) > proof.MOST_TOUCHED
            else ""
        )
        return f"{', '.join(touched[: proof.MOST_TOUCHED])}{more} - {command}", gone

    def _sharing(self: "AgentRunner", ctx: Ctx) -> set[str]:
        """The turn's agents that work where the Orchestrator does, in its own copy: their changes
        are where the tests run."""
        place = self._works_in(ctx)
        return (
            set()
            if place is None
            else {
                one.agent_id
                for one in self._ctxs.values()
                if one.run_id == ctx.run_id and self._works_in(one) == place
            }
        )

    async def _proof_tests(self: "AgentRunner", ctx: Ctx, held: Proof) -> str | None:
        """The project's tests on the work as it stands: a fresh run on record stands for it, else
        each is run; what failed is said, as data, nothing sent back."""
        held.rows = [one for one in held.rows if one["kind"] not in ("tests", "coverage")]
        held.look = None  # (this pass's own look, taken as its first run starts)
        # (A command's change is on no record: what it changed is not known - tested.)
        if not (held.whole or held.unrecorded) and not proof.needs_tests(
            one.path for one in held.changes if one.in_project
        ):
            held.rows.append(proof.row("tests", "note", proof.NO_TESTS_ROW))
            return None
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            root = project.root_path if project is not None else None
            held.seen = proof.last_change(session, ctx.run_id, also=held.also) or NO_CHANGE_SEEN
        found = await self._map_made(ctx, root) if root else None
        runs = await self._runs_found(ctx, held, found)  # (the CI's, the user's, the named)
        if not runs:
            held.rows += self._no_runs_row(held)
            return None
        failing = await self._all_tests(ctx, held, runs)
        failed = await self._proof_before(ctx, held, failing) if failing else failing
        excused = {run.command for run, _output in failing} - {run.command for run, _o in failed}
        for one in held.rows:  # (failing before this turn - said as such)
            if one["kind"] == "tests" and one["state"] == "failed" and one["command"] in excused:
                one["before"] = True
        if not failed:
            return await self._after_pass(ctx, held, runs)  # (the green state)
        tail = "\n\n".join(
            "\n".join(output.rstrip().splitlines()[-TESTS_TAIL_LINES:]) for _run, output in failed
        ).replace("```", "'''")[-TESTS_TAIL_CHARS:]
        mine = NOT_YOURS.format(ids=", ".join(held.before_ids)) if held.before_ids else ""
        return checks_now.TESTS_FAILED_ASKED.format(
            command=", ".join(quoted(run.command) for run, _output in failed),
            read=failures.said((run.command, output) for run, output in failed),  # (fenced there)
            output=injection.noted(tail, "agent"),
        ) + (mine + self._request_said(ctx))

    def _request_said(self: "AgentRunner", ctx: Ctx) -> str:
        """What a red answer adds: the user's request, and what holds of it."""
        with self._factory() as session:
            return checks_now.request_told(session, ctx.run_id)

    def _fresh_of(self: "AgentRunner", ctx: Ctx, run: TestRun) -> tuple[Row, str] | None:
        """A fresh run on record that stands for `run`: its row and output; None: run it."""
        sharing = self._sharing(ctx) - {ctx.agent_id}
        held = self._proofs.get(ctx.run_id)
        also = held.also if held is not None else ()
        with self._factory() as session:
            ran = proof.fresh(
                session,
                ctx.run_id,
                ctx.agent_id,
                run,
                proof.last_change(session, ctx.run_id, also=also),
                sharing,
                proof.last_change(session, ctx.run_id, sharing, also),
            )
            if ran is None:
                return None
            limit = ran.timeout_seconds  # (a run on record that timed out: at its own limit)
            made = proof.tests_row(run, ran.exit_code, ran.output, ran.status, "", limit, limit)
            if made["state"] == "passed":  # (its "no count" sentence kept: the verdict reads it so)
                unread = test_found.unread_of(made["text"])
                who = self._who_ran(session, ran)
                said = made["text"].removesuffix(unread)  # (its count as read: kept)
                made["text"] = said + proof.RUN_BY.format(who=who) + unread
            return made, ran.output

    async def _tests_of(
        self: "AgentRunner", ctx: Ctx, run: TestRun, held: Proof, fresh: bool = True
    ) -> tuple[Row, str]:
        """One test command's row, and its output: from a fresh run on record, or run now.
        `fresh` False: run it now - the run on record failed on KOLONİ's own flags."""
        if fresh and (reused := self._fresh_of(ctx, run)) is not None:
            return reused
        how = self._may_run_tests(ctx, run)
        if how not in ("run", "ask"):
            return proof.row("tests", "not_run", proof.NOT_RUN.format(why=how), run.command), ""
        return await self._run_tests(ctx, run, how, held, None)

    @staticmethod
    def _who_ran(session, ran: Command) -> str:
        call = session.get(ToolCall, ran.tool_call_id) if ran.tool_call_id else None
        agent = session.get(Agent, ran.agent_id)
        return (
            "KOLONİ"
            if call is not None and call.provider_call_id.startswith(PROOF_CALL)
            else (
                "the Orchestrator"
                if agent is None or not agent.depth
                else agent.name or agent.role_name
            )
        )

    def _answer_waits(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether somebody is there waiting for the answer: a turn the user watches - not a turn
        on a task's words: it waits for its checks."""
        return ctx.run_id not in self._todo_turns

    def _runs_unasked(self: "AgentRunner", ctx: Ctx, run: TestRun) -> bool:
        """Whether KOLONİ's own run of `run` gets no card of the level's (`held.yes`): the user's
        own command. At Full auto a line not the user's or CI's is judged as an agent's own command
        is (`_tests_judged`). What asks at every level still asks - and, below Full auto, a line
        whose program an agent wrote (`commands.run`'s `planted`), as for the user's own
        command."""
        return run.yours

    def _may_run_tests(self: "AgentRunner", ctx: Ctx, run: TestRun) -> Literal["run", "ask"] | str:
        """As the Orchestrator's own run_command would be: "ask" - the user's own command, an Always
        run rule, the part's own test and Full auto pass the level's card (what asks at every level,
        and Full auto's judge, still ask), a command the Orchestrator named at Auto-edit gets
        one card a turn in a turn the user watches (`_runs_unasked`); else why not."""
        if off := web_off_reason(run.command, self._off()):
            return off
        return "ask"

    async def _run_tests(
        self: "AgentRunner",
        ctx: Ctx,
        run: TestRun,
        how: str,
        held: Proof,
        seconds: int | None,
    ) -> tuple[Row, str]:
        """Run one test command where the Orchestrator's work is (`_ws`: the project, or its own
        copy), on record as KOLONİ's call on run_checks' own message (`_proof_message`) - the user
        sees it run, and its card where one is asked."""
        with self._factory() as session:
            message_id = self._proof_message(session, ctx)
            runs, workers = proof.load_of(session)
        if message_id is None:
            return proof.row(
                "tests",
                "not_run",
                proof.NOT_RUN.format(why="the Orchestrator's answer is not on record"),
                run.command,
            ), ""
        if self._runs_unasked(ctx, run):  # (in its folder: no card of the level's for it)
            held.yes.setdefault(run.cwd, set()).add(run.command.strip())
        slot = self._slot(runs)
        try:
            return await self._as_check(
                ctx,
                run,
                lambda check: self._run_tests_now(
                    ctx, run, how, held, seconds, message_id, check, (slot, workers)
                ),
            )
        except asyncio.CancelledError:
            held.rows.append(proof.row("tests", "not_run", proof.STOPPED, run.command))
            raise

    async def _run_tests_now(
        self: "AgentRunner",
        ctx: Ctx,
        run: TestRun,
        how: str,
        held: Proof,
        seconds: int | None,
        message_id: str,
        check: Check,
        load: tuple[Slots, int],
    ) -> tuple[Row, str]:
        # (with coverage's report flags where they were added - the run's name stays its own)
        line = held.lines.get((run.command, run.cwd), run.command)
        # (and on its call the command it was built from: `proof._known_as`)
        args = {
            "command": line,
            **({"cwd": run.cwd} if run.cwd != "." else {}),
            **({"known_as": run.command} if line != run.command else {}),
        }
        request = ToolCallRequest(  # (one in `held.place` is aside: `ledger.ASIDE_CALL`)
            f"{PROOF_CALL if held.place is None else ledger.ASIDE_CALL}{uuid.uuid4().hex[:16]}",
            "run_command",
            json.dumps(args, ensure_ascii=False),
        )
        ((call_id, _payload),) = self._record_calls(ctx, message_id, [request])
        check.call_id = call_id
        self._set_call(ctx.cid, call_id, status="running", started_at=now())
        # (on the old code's throwaway copy where it is that run)
        ws, taken, given, (slot, workers) = (
            held.place or self._ws(ctx),
            [],
            {"seconds": seconds},
            load,
        )

        def left() -> int | None:  # (of `seconds`, less what other work held it up: rounded up)
            return None if seconds is None else math.ceil(seconds - look["other"])

        async def in_slot(args: dict) -> Workspace:
            # One of KOLONİ's runs at a time app-wide (or as Settings › When the work is done say) -
            # taken once it may start, never while its card waits; a turn the user watches waits
            # for it within its pass's wait, given that wait less only its waits for another run's
            # machine and for the copy - never KOLONİ's own steps (`proof.too_slow` reads the
            # limit: the whole wait where nothing held it up). (After the answer: its own limit.)
            if not check.started.done():
                check.started.set_result(None)
            asked = time.monotonic()
            try:
                await asyncio.wait_for(slot.acquire(), seconds)
            except TimeoutError:
                taken.append(False)
                raise ToolError(SLOT_BUSY) from None
            finally:
                look["other"] = time.monotonic() - asked
            taken.append(True)
            check.going.set_result(now())
            wait = left()
            await self._window_open(
                copy, look, self.commands.longest(ctx.cid) if wait is None else wait, taken
            )
            look["at"] = await self._sources_now(ctx, held, copy)
            if (wait := left()) is not None:
                if wait < 1:
                    taken.append(False)
                    raise ToolError(SLOT_BUSY)
                given["seconds"] = args["timeout_seconds"] = self._own_limit(ctx, wait)
                self._timeout_on_record(call_id, given["seconds"])
            look["began"] = time.monotonic()
            return ws

        copy = self._copies.get(self._works_in(ctx) or "")
        # (the project as the run starts - taken once it has its slot; what other work held it up)
        look: dict = {"other": 0.0}
        try:
            judged = await self._tests_judged(ctx, run, line, ws.root)  # (as an agent's)
            await self._may_use(ctx, run, line, call_id)  # (its card asks "Use it?")
            code, output, said, ended = await self._run_in_copy(
                ctx,
                ws,
                line,
                call_id,
                ask=how == "ask",
                once=held.yes.setdefault(run.cwd, set()),
                cwd=run.cwd,
                seconds=seconds,
                where=in_slot,
                env={WORKERS_ENV: str(workers)},
                over=lambda: False,  # (its answer waits for it to its end)
                judged=judged,
            )
        except _GateRefused as exc:
            self._set_call(ctx.cid, call_id, status="denied", result=str(exc), ended_at=now())
            return proof.row("tests", "not_run", proof.NOT_RUN.format(why=exc), run.command), ""
        except ToolError as exc:
            code, output, said, ended = None, "", f"error: {exc}", None
        except asyncio.CancelledError:
            # (Stopped - the turn, or the check alone, maybe after its turn: nothing of it is
            # left open - a card turned down, its call over; what the user said on it is kept.)
            self.commands.close_open(ctx.run_id, ctx.cid, calls=[call_id])
            self._set_call(
                ctx.cid, call_id, status="interrupted", result=proof.STOPPED, ended_at=now()
            )
            self._used(ctx, held, run, call_id)
            raise
        finally:
            self.commands.use_it.pop(call_id, None)  # (one refused before its card: none left)
            await self._window_close(copy, look)
            if True in taken:
                slot.release()
        await self._changed_said(ctx, held, run, look.get("at"))
        self._set_call(
            ctx.cid,
            call_id,
            status="denied" if ended in NOT_RAN else "failed" if code is None else "succeeded",
            result=said,
            ended_at=now(),
        )
        turned = self._used(ctx, held, run, call_id)  # (Always / Use it, Not this: its own card)
        run = run._replace(yours=run.yours or (run.command, run.cwd) in held.always)
        if ended in NOT_RAN or False in taken:  # (refused, parked: what its agent is told)
            why = said if ended in NOT_RAN[1:] else turned or "declined on its card"
            why = SLOT_BUSY if False in taken else why
            return proof.row("tests", "not_run", proof.NOT_RUN.format(why=why), run.command), ""
        longest = self._limit_of(ctx, call_id, given["seconds"])
        return proof.tests_row(
            run, code, output, ended, said, given["seconds"] or longest or 0, longest
        ), output

    async def _sources_now(
        self: "AgentRunner", ctx: Ctx, held: Proof, copy
    ) -> tuple[proof.Before | None, datetime] | None:
        """The project's tracked files as they are as the pass's first run of KOLONİ's starts, and
        when - what changed while its runs went on is said after each (`_changed_said`). Only in
        the project itself: None in a copy or on the old code's throwaway copy. One look serves
        them all - a file the related tests rewrote is no change to the whole suite's own look."""
        if copy is not None or held.place is not None:
            return None
        if held.look is None:
            held.look = (await asyncio.to_thread(proof.sources_before, Path(ctx.folder)), now())
        return held.look

    async def _changed_said(
        self: "AgentRunner",
        ctx: Ctx,
        held: Proof,
        run: TestRun,
        at: tuple[proof.Before | None, datetime] | None,
    ) -> None:
        """Say, never revert by itself, a tracked file of the project that changed while KOLONİ's
        own runs went on (since the pass's look, `at`) - by a run (a check that formats), the
        user's editor or another chat: on the turn's row with Put back, the user's click
        (`put_back_changed`); one an agent wrote on record since is not said.
        shortcut: a run that was stopped says nothing of what changed; say it there too if seen."""
        before, started = at or (None, None)
        if before is None:
            return
        with self._factory() as session:
            spare = set(
                session.scalars(
                    select(FileChange.path).where(
                        or_(FileChange.created_at >= started, FileChange.decided_at >= started)
                    )
                )
            )
        changed = await asyncio.to_thread(proof.changed_during, Path(ctx.folder), before, spare)
        if not changed:
            return
        await asyncio.to_thread(self._keep_changed, ctx, before, changed)
        self._changed_row(held, run.command, changed)

    def _changed_row(
        self: "AgentRunner", held: Proof, command: str, changed: dict[str, str]
    ) -> None:
        """The turn's one "Changed while" row, with the files a run found changed that no run
        before it had: written where it is, or new."""
        new = [rel for rel in changed if rel not in held.changed_files]
        if not new:
            return
        held.changed_files += new
        held.changed_by += [command] if command not in held.changed_by else []
        files = held.changed_files
        more = (
            f" +{len(files) - proof.MOST_TOUCHED} more" if len(files) > proof.MOST_TOUCHED else ""
        )
        made = proof.row(
            "changed_during",
            "note",
            proof.CHANGED_DURING.format(
                command=", ".join(held.changed_by),
                files=", ".join(files[: proof.MOST_TOUCHED]) + more,
            ),
        )
        if held.changed_row is not None:
            held.changed_row.update(made)  # (every key of a row: none of the old is left)
            return
        held.changed_row = made
        held.rows.append(made)

    def _changed_place(self: "AgentRunner", run_id: str) -> Path:
        """Where what Put back needs is kept, KOLONİ's own: the files' bytes before the run."""
        return self.settings.runtime_root / "changed-during" / run_id

    def _keep_changed(
        self: "AgentRunner", ctx: Ctx, before: proof.Before, changed: dict[str, str]
    ) -> None:
        """What Put back needs of `changed`: the project, the run's commit, and each file's
        digest after the run and bytes before it (none: the commit's) - never a secret file's
        (KOLONİ keeps no copy of one: changed before the run, it is the user's to put back).
        Kept folders of runs past KEPT_DAYS go."""
        self._prune_changed()
        place = self._changed_place(ctx.run_id)
        place.mkdir(parents=True, exist_ok=True)
        state = self._changed_state(ctx.run_id) or {"files": {}}
        state.update(folder=ctx.folder, head=before.head)
        for rel, after in changed.items():
            was = state["files"].get(rel)
            if (
                was
                and before.files.get(rel) is not None
                and hashlib.sha256(before.files[rel] or b"").hexdigest() == was["after"]
            ):
                was["after"] = after  # (as an earlier pass's run left it: put back to
                continue  # before that run, not to what it made)
            kept, secret = None, is_secret(rel) or secret_in_project(rel)
            if before.files.get(rel) is not None and not secret:
                kept = uuid.uuid4().hex
                (place / kept).write_bytes(before.files[rel] or b"")
            state["files"][rel] = {
                "after": after,
                "before": kept,
                "secret": secret and rel in before.files,
            }
        (place / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def _prune_changed(self: "AgentRunner") -> None:
        """Put back's kept folders not written to for KEPT_DAYS: gone - a row nobody clicked, or one
        whose chat was deleted (deleting a chat leaves its folder)."""
        edge = time.time() - KEPT_DAYS * 86400
        for one in (self.settings.runtime_root / "changed-during").glob("*"):
            with contextlib.suppress(OSError):
                if one.is_dir() and one.stat().st_mtime < edge:
                    shutil.rmtree(one, ignore_errors=True)

    def _changed_state(self: "AgentRunner", run_id: str) -> dict | None:
        try:
            return json.loads(
                (self._changed_place(run_id) / "state.json").read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            return None

    def put_back_changed(self: "AgentRunner", run_id: str) -> dict | None:
        """The user's Put back: each file changed while KOLONİ's run went on, as it was
        when the run started - where it is still as the run left it; one changed again since is
        refused, said. What was put back and what not; None: nothing waits. Blocking."""
        state = self._changed_state(run_id)
        if not state or not state.get("files"):
            return None
        folder, place = Path(state["folder"]), self._changed_place(run_id)
        done, refused = [], []
        for rel, one in list(state["files"].items()):
            kept = (place / one["before"]).read_bytes() if one.get("before") else None
            why = (
                f"{rel}: {proof.SECRET_KEPT}"
                if one.get("secret")
                else proof.put_back(
                    folder, rel, proof.Before(state.get("head"), {rel: kept}), one["after"]
                )
            )
            if why is not None:
                refused.append({"path": rel, "why": why})
            else:
                done.append(rel)
            # (put back, or refused for good: no more to keep of it)
            if why is None or one.get("secret") or why.endswith((proof.AGAIN, proof.OUTSIDE)):
                del state["files"][rel]
        if state["files"]:
            (place / "state.json").write_text(json.dumps(state), encoding="utf-8")
        else:
            shutil.rmtree(place, ignore_errors=True)
        return {"put_back": done, "refused": refused}

    def _own_limit(self: "AgentRunner", ctx: Ctx, seconds: int) -> int:
        """A run of KOLONİ's own given `seconds` (a check's wait), held to the app's Longest command
        where one is set (a set one may be under such a wait), so that never more is asked than
        a command may take (`plan_command` would refuse it)."""
        return min(seconds, self.commands.longest(ctx.cid) or seconds)

    def _limit_of(self: "AgentRunner", ctx: Ctx, call_id: str, wait: int | None) -> int | None:
        """The longest a run of KOLONİ's tests could take (`proof.tests_row`'s `longest`): with no
        wait of its own, the limit it ran with, on its record - the setting may change while it
        runs; else the app's longest command now. None: no limit."""
        longest = self.commands.longest(ctx.cid)
        if wait is not None:
            return longest
        with self._factory() as session:
            recorded = session.scalar(
                select(Command.timeout_seconds).where(Command.tool_call_id == call_id)
            )
        return recorded or longest  # (0 on record: none)

    def _timeout_on_record(self: "AgentRunner", call_id: str, seconds: int) -> None:
        """The limit a run really has, on its record: what is left of the wait once it held the
        machine - not what it was given before the wait (`proof.too_slow` reads it)."""
        with self._factory() as session:
            for one in session.scalars(select(Command).where(Command.tool_call_id == call_id)):
                one.timeout_seconds = seconds
            session.commit()

    @staticmethod
    async def _tests_put_back(copy, was: dict, kept: dict) -> None:
        """What the tests wrote in the Orchestrator's copy (a report, a cache) is not the turn's
        work: put back, as the Take-in check's is (`_check`) - never taken in, nor kept aside for
        the user. shortcut: a run that was stopped leaves its files in the copy; put them back
        there too if a kept copy is seen holding them."""
        if copy is None:
            return
        touched = await asyncio.to_thread(copy.moved_since, was)
        copy.put_back(touched, was, kept)
        if touched:
            with contextlib.suppress(OSError):
                copy.save()

    def _say_checked(
        self: "AgentRunner", cid: str, run_id: str, due: bool, status: str = "completed"
    ) -> None:
        """What was checked of the answer's work, under it: a "checked" message (one a turn,
        written again where there is one), its rows in `blocks`, which no agent is given. Nothing
        where not `due` or the answer changed nothing. Under Nothing: that it was not checked, and
        the last test run an agent made."""
        if not due:
            return
        try:
            with self._factory() as session:
                rows = self._checked_rows(session, cid, run_id, status)
                if not rows:
                    return
                note = session.scalar(
                    select(Message).where(Message.run_id == run_id, Message.role == "checked")
                ) or Message(conversation_id=cid, run_id=run_id, role="checked")
                held = self._proofs.get(run_id)
                passes = [dict(one) for one in held.passes] if held is not None else []
                note.content = proof.checked_text(rows)
                note.blocks = {"rows": rows, **({"passes": passes} if passes else {})}
                session.add(note)
                session.commit()
                payload = message_out(note)
        except Exception as exc:  # (it fails nothing of the turn)
            log.warning("run %s: what was checked not said: %r", run_id, exc)
            return
        self.bus.emit(cid, run_id, "message.completed", payload)

    def _checked_rows(
        self: "AgentRunner", session, cid: str, run_id: str, status: str
    ) -> list[Row]:
        held = self._proofs.get(run_id)
        lead = next(
            (one for one in self._ctxs.values() if one.run_id == run_id and not one.depth), None
        )
        project = self._project(session, cid)
        found = (
            []
            if lead is None or project is None
            else proof.changes(session, run_id, lead.agent_id, *self._said_of(session, lead))
        )
        # (a pass that ran - run_checks with nothing changed too - is said with its real result)
        ran = held is not None and (held.unrecorded or held.whole)
        if project is None or not (any(one.in_project for one in found) or ran):
            return []
        if self._living.get(run_id):  # (its agents still at work: their work is not in yet)
            return [proof.row("not_checked", "note", proof.NOT_CHECKED_AT_WORK)]
        waiting = self._waiting_rows(session, found)
        checks = (
            held.checks
            if held is not None
            else proof.checks_of(
                session, session.get_one(Conversation, cid), session.get(Run, run_id)
            )
        )
        if not checks.on:
            # (Off for this chat: its own kind - the canvas draws no Checks node for it.)
            said = (
                proof.row("chat_off", "note", proof.OFF_FOR_CHAT)
                if checks.setting == "off"
                else proof.row("not_checked", "note", proof.NOT_CHECKED)
            )
            return [said, *self._last_run_rows(session, run_id), *waiting]
        if held is None or not held.rows:  # (run_checks was not called: Take in's own checks said)
            said = proof.row("not_checked", "note", checks_now.NOT_CHECKED_ASKED)
            return [said, *self._take_in_rows(session, run_id), *waiting]
        later = proof.last_change(session, run_id, also=self._said_scope(session, run_id))
        again = (
            [proof.row("tests", "not_run", checks_now.NOT_AGAIN_ASKED)]
            if held.seen is not None and later is not None and later > held.seen
            else []
        )
        tested = [
            *self._test_rows(session, run_id, lead.agent_id if lead else None, found, held),
            *self._kinds_left(session, run_id, cid, found, held),
            *self._take_in_rows(session, run_id),
        ]
        # (Said where the command is why it was tested - no recorded change, or
        # only documents: a change of code on record is tested anyway, and says nothing more.)
        unrecorded = (
            [proof.row("unrecorded", "note", proof.UNRECORDED.format(command=held.unrecorded))]
            if held.unrecorded
            and not held.git_tool_only
            and not proof.needs_tests(one.path for one in found if one.in_project)
            else []
        )
        return [*unrecorded, *held.rows, *tested, *again, *waiting]  # (test rows: `TestAskMixin`)

    @staticmethod
    def _take_in_rows(session, run_id: str) -> list[Row]:
        """What Take in's check of each sub-agent's work that went in could not run, and why (a
        part whose command cannot run just its files, one with none) - said here as on its card,
        never left out of a pass: once for each reason, with whose work it was (F636: one row a
        piece, a candidate's that stayed out too)."""
        found = session.execute(
            select(Merge.check, Merge.files, Agent.name)
            .join(Agent, Agent.id == Merge.agent_id)
            .where(Merge.run_id == run_id)
            .order_by(Merge.created_at, literal_column("merges.rowid"))
        ).all()
        whose: dict[str, dict[str, None]] = {}
        for check, files, name in found:
            if any(one.get("state") == "applied" for one in files or []):
                for said in (check or {}).get("said") or []:
                    if said != proof_related.NO_OWN_TESTS:
                        whose.setdefault(said, {})[title_of(name)] = None
        return [
            proof.row(
                "take_in", "note", f"Take in's check of {merge._named(list(names))}'s work: {said}"
            )
            for said, names in whose.items()
        ]

    @staticmethod
    def _waiting_rows(session, found: list[Change]) -> list[Row]:
        """One row for each agent whose work waits in Ready for you: it was not checked."""
        # (and one whose newer change of a path the project holds waits in a copy)
        waiting = list(
            dict.fromkeys(
                filter(None, (one.waiting if one.in_project else one.agent_id for one in found))
            )
        )
        names = {
            one: name or role
            for one, name, role in session.execute(
                select(Agent.id, Agent.name, Agent.role_name).where(Agent.id.in_(waiting))
            )
        }
        return [
            proof.row("waiting", "note", proof.WAITING.format(name=names.get(one, "an agent")))
            for one in waiting
        ]

    @staticmethod
    def _last_run_rows(session, run_id: str) -> list[Row]:
        """Under Nothing: the last test run an agent made in the turn, said as it is on record."""
        last = next(
            (
                one
                for one in session.scalars(
                    select(Command)
                    .where(
                        Command.run_id == run_id, Command.status == "exited", ledger.on_the_work()
                    )
                    .order_by(Command.ended_at.desc(), literal_column("commands.rowid").desc())
                )
                if ledger.read_test(one.command)
            ),
            None,
        )
        if last is None:
            return []
        made = proof.tests_row(
            TestRun(last.command, last.cwd or ".", True),
            last.exit_code,
            last.output,
            last.status,
            "",
            last.timeout_seconds,
            last.timeout_seconds,
        )
        since = proof.last_change(session, run_id)
        # ("passed", "failed"; else its row's own word: "gave no verdict", "ran none"...)
        how = (
            made["state"]
            if made["state"] in ("passed", "failed")
            else (made["text"].partition(": ")[0].removeprefix("Tests "))
        )
        return [
            proof.row(
                "tests",
                "note",
                proof.LAST_RUN.format(
                    command=last.command,
                    when="after" if since is None or last.ended_at > since else "before",
                    how="no exit code reported" if last.exit_code is None else how,
                ),
                last.command,
            )
        ]
