"""The end check's test runs that do not hold the chat on the whole suite - `ProofLaterMixin`. At
the end of a watched turn the tests related to the changed files run first (`proof_related`): the
answer waits for those, and a failure goes back to the agent like any failed check. Then the
whole suite starts. The answer waits for it too where its last whole run on record in the project
took at most SHORT_SUITE_SECONDS (`last_whole_took`): a short suite is the answer's check, and a
failure goes back like any other. Else - or where it runs longer this time - it goes on after the
answer, as a pull request's CI does: its row under the report (Checked) says "Full tests running"
and is written again when it ends (`_checked_update`). A failure then offers Fix it, and one line
of KOLONİ's in the chat says so (`LATE_FAILED`); nothing starts by itself. A
turn nobody waits on (an Away job's, a To-do task's) and work in a copy (a branch turn's: taken
in or set aside under the run) wait for the whole suite to end. Every one of KOLONİ's test runs
at a turn's end is a task of its own (`Check`): the user may stop it ("Stop this check",
`stop_check`), a newer run in the project takes the place of one going on after its turn, and
Stop everything, putting the chat away and KOLONİ closing end it. Settings › When the work is
done says how many go at once and how many test processes each may start (`proof.load_of`).
`_still_failing` says what a turn that changed nothing tells of the failing checks before it."""

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.ctx import Ctx
from app.agent.merge import Written, _digest
from app.checked import ledger, proof, proof_related, test_found
from app.checked.proof import Row, TestRun
from app.db.models import Command, Conversation, FileChange, Merge, Message, Run, ToolCall, now
from app.shapes.serialize import message_out
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof
    from app.workspace import copies

# A run that waited for the machine, or for its copy, past what its pass had left of the wait.
SLOT_BUSY = "another of KOLONİ's test runs held the machine past the wait"

log = logging.getLogger(__name__)

# How long the answer waits for a whole suite where no related tests ran first: one over by then
# is said and sent back; one still running goes on after the answer. (After related tests that
# passed, none - they were the answer's check - unless the suite is known short: below.)
DETACH_SECONDS = 60
# A whole suite whose last whole run on record in the project took at most this long is waited for
# after related tests that passed - at most that and SHORT_MARGIN_SECONDS more: one slower this
# time goes on after the answer as a long one does. (Live: a 6 s suite never waited for.)
SHORT_SUITE_SECONDS = 30
SHORT_MARGIN_SECONDS = 10
# KOLONİ's line in the chat where a whole suite gone on after the answer failed: the command as
# KOLONİ ran it (`ledger._short`: one line, cut, its backticks made quotes) and the counts its own
# parser read - nothing of the output's own words.
LATE_FAILED = (
    "The full tests finished after the answer and failed: `{command}`{counts}. Nothing was sent "
    "back to fix: you decide (Fix it under Checked)."
)
YOU_STOPPED = "you stopped the check"
BY_YOU = "{what} stopped by you at {clock} - not checked"
BY_YOU_EARLY = "{what} stopped by you before they started - not checked"
BUSY_HERE = (
    "its tests run on after a turn, or wait for the machine: stop them first (Stop this "
    "check, under the turn's answer)"
)
# What KOLONİ's own test runs are given besides the environment an agent's command gets.
# shortcut: only pytest-xdist's `-n auto` reads it; vitest's / jest's workers are not set - set
# theirs once measured.
WORKERS_ENV = "PYTEST_XDIST_AUTO_NUM_WORKERS"


def _future() -> asyncio.Future:
    """A new future on the running loop."""
    return asyncio.get_running_loop().create_future()


def last_whole_took(session, project_id: str, command: str, cwd: str) -> float | None:
    """How long, in seconds, the newest ended run of `command` in folder `cwd` of the project took
    that KOLONİ's own end check started (its call `PROOF_CALL…` - a model's own call id never
    starts so, `model_client.provider_call_id` - not run aside; never the related tests, a line of
    their own). Where KOLONİ has none of its own, the newest run of the line on the work by anyone
    that started (an agent's run_command in a project's first turn), read as `proof.too_slow`
    reads. A failure counts as its time all the same. None: none on record, or the newest did not
    end by itself (stopped, timed out, taken over by a newer run: its time says nothing of the
    suite's). A record planted by an agent does little: one that reads short costs at most
    SHORT_SUITE_SECONDS + SHORT_MARGIN_SECONDS more wait, one that reads long is today's way."""
    wanted, anyone = proof._folded(command), None
    for one, call in session.execute(
        select(Command, ToolCall.provider_call_id)
        .outerjoin(ToolCall, ToolCall.id == Command.tool_call_id)
        .join(Run, Run.id == Command.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            Command.cwd == cwd,
            Command.origin == "koloni",
            Command.ended_at.is_not(None),
            ledger.on_the_work(),
        )
        .order_by(Command.ended_at.desc(), literal_column("commands.rowid").desc())
    ):
        if proof._known_as(session, one) != wanted:  # (a coverage line: by what it was built from)
            continue
        if (call or "").startswith(proof.PROOF_CALL):
            return _took(one)
        if anyone is None and one.started_at is not None:
            anyone = one
    return None if anyone is None else _took(anyone)


def _took(one: Command) -> float | None:
    """How long a run took; None where it did not end by itself."""
    if one.status != "exited" or one.started_at is None or one.ended_at is None:
        return None
    return (one.ended_at - one.started_at).total_seconds()


def late_failed(command: str, ended: Row) -> str:
    """KOLONİ's line in the chat for a whole suite that failed after the answer: the command it
    ran, and the counts its own parser read ("12 passed, 3 failed"; none where it read none)."""
    counts = ended.get("counts")
    said = proof._counted(test_found.Counts(**counts)) if counts else None
    return LATE_FAILED.format(command=ledger._short(command), counts=f" - {said}" if said else "")


class Slots:
    """KOLONİ's own test runs at once: at most `limit` (Settings), the ones going counted
    across a change of it - a lower limit holds new runs until enough of those going end."""

    def __init__(self, limit: int = 1) -> None:
        self.limit, self.taken, self._freed = limit, 0, asyncio.Event()

    async def acquire(self) -> bool:
        """Wait until a place is free, take it and return True."""
        while self.taken >= self.limit:
            self._freed.clear()
            await self._freed.wait()
        self.taken += 1
        return True

    def release(self) -> None:
        """Give a taken place back and wake those waiting."""
        self.taken -= 1
        self._freed.set()

    def locked(self) -> bool:
        """Whether no place is free."""
        return self.taken >= self.limit


@dataclass
class Check:
    """One of KOLONİ's test runs at a turn's end, while it runs: whose (`run_id`, `cid`,
    `project_id`), what it is called in its row (`what`), the command and folder it runs (what it
    waits and is given of its pass's wait: `Proof.left`, `ProofMixin._run_tests_now`),
    `started` (set once it is past its card), `going` (set once it has the machine, with when),
    its call (`call_id`), whether it went on after the answer (`later`), why it was stopped
    (`why`), and `on_card` (set once its run ended and waits on the user's answer on a file it
    wrote)."""

    run_id: str
    cid: str
    project_id: str
    what: str
    command: str
    cwd: str
    started: asyncio.Future = field(default_factory=lambda: _future())
    going: asyncio.Future = field(default_factory=lambda: _future())
    call_id: str | None = None
    later: bool = False
    why: str | None = None
    on_card: asyncio.Future = field(default_factory=lambda: _future())
    # Rows of its own said under its row once it ends (a file it changed).
    after: list = field(default_factory=list)


class ProofLaterMixin:
    """A turn's whole test suite as a check of its own that may go on after the answer."""

    @staticmethod
    def _still_failing(session, run_id: str) -> list[Row]:
        """The failing rows of an earlier turn, said again at the end of a turn that changed
        nothing - all Fix it reads -, so the turn does not end with nothing to press. They are
        the rows the chat's previous turn said; the turn they come from is found back through the
        turns that said them again. Empty where the chat's checks are off now, where work kept
        out ("not_taken") has not been taken in, or where the turn they come from is undone.
        shortcut: back through at most 50 turns; past them nothing is carried."""
        mine = session.get_one(Run, run_id)
        if not proof.checks_of(session, session.get_one(Conversation, mine.conversation_id)).on:
            return []
        rows: list[Row] | None = None
        origin = None
        for one in session.scalars(
            select(Run.id)
            .where(
                Run.conversation_id == mine.conversation_id,
                Run.id != run_id,
                Run.created_at <= mine.created_at,
            )
            .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
            .limit(50)
        ).all():
            said = (
                session.scalar(
                    select(Message.blocks).where(Message.run_id == one, Message.role == "checked")
                )
                or {}
            ).get("rows") or []
            rows = said if rows is None else rows  # (the turn right before's)
            if not said[:1] or said[0]["kind"] != "unchanged":
                origin = one
                break
        kept = [one.get("merge_id") for one in rows or [] if one["kind"] == "not_taken"]
        taken = set(session.scalars(select(Merge.status).where(Merge.id.in_(kept))))
        undone = session.scalar(
            select(FileChange.id)
            .where(FileChange.run_id == origin, FileChange.status == "reverted")
            .limit(1)
        )
        if (
            origin is None
            or (undone is not None and proof.last_change(session, origin) is None)
            or (kept and taken != {"applied"})
        ):
            return []
        failing = [
            one
            for one in rows or []
            if one["kind"] != "not_taken"
            and (
                one["state"] == "failed"
                or (one["kind"] == "finding" and one["text"].startswith("Blocking: "))
            )
        ]
        return [proof.row("unchanged", "note", proof.UNCHANGED), *failing] if failing else []

    def _may_go_on(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this turn's whole suite may go on after its answer: somebody waits for the
        answer, and the work is in the project itself - not a copy taken in or set aside under
        the run."""
        return self._answer_waits(ctx) and self._works_in(ctx) is None

    async def _all_tests(
        self: "AgentRunner", ctx: Ctx, held: "Proof", runs: list[TestRun]
    ) -> list[tuple[TestRun, str]]:
        """Run the end check's test commands: each one's row goes into `held.rows`, and the
        failed runs come back with their output. Where the suite may not go on after the answer,
        the turn waits for it to its end (within its pass's wait, where it has one). Where it may
        (`_may_go_on`, and nothing in the turn waits for the check's own result: a hand-off waits
        for its verdict, run_checks for its answer), an earlier run of the same command in the
        project that went on over an older state of the project is ended first, and the related
        tests run first (`_related_first`): where one fails, only those come back and a row says
        the whole suite is held; else the whole suite runs, and it stops holding the answer at
        once after related tests that passed - unless it is known short (`_short_until`) - else
        after DETACH_SECONDS. Where the user stopped the check, each run is a row of "not run"."""
        # (a hand-off waits for its verdict; run_checks, for its answer)
        later = self._may_go_on(ctx) and not (held.judging or held.asked_call)
        project_id, mine = self._project_id(ctx), {(run.command, run.cwd) for run in runs}
        if later:  # (the same suite gone on over an earlier state of the project: void, as CI's)
            self._end_checks(
                lambda one: (
                    one.later and one.project_id == project_id and (one.command, one.cwd) in mine
                ),
                proof.SUPERSEDED,
            )
        failed, quick = await self._related_first(ctx, held, runs) if later else ([], False)
        if failed:
            held.rows.append(proof.row("tests", "note", proof.FULL_HELD))
            return failed
        until = time.monotonic() + (0 if quick else DETACH_SECONDS) if later else None
        for run in runs:
            made, output = (
                self._unrun(run)
                if held.stopped
                else await self._covered_tests(
                    ctx, run, held, self._short_until(ctx, held, run) if quick else until
                )
            )  # (coverage on the whole suite only)
            held.rows.append(made)
            held.rows += self._coverage_rows(held, run)
            if made["state"] == "failed":
                failed.append((run, output))
        return failed

    def _short_until(self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun) -> float:
        """When the answer stops waiting for a whole suite after related tests that passed
        (`time.monotonic()`): where its last whole run on record here took at most
        SHORT_SUITE_SECONDS (`last_whole_took`), that and SHORT_MARGIN_SECONDS from now - never
        past what is left of the pass's own wait (`held.left`); else now: it goes on after the
        answer at once."""
        project_id = self._project_id(ctx)
        with self._factory() as session:
            took = last_whole_took(session, project_id, run.command, run.cwd)
        wait = SHORT_SUITE_SECONDS + SHORT_MARGIN_SECONDS
        until = time.monotonic() + (wait if took is not None and took <= SHORT_SUITE_SECONDS else 0)
        left = held.left()
        return until if left is None else min(until, time.monotonic() + left)

    async def _related_first(
        self: "AgentRunner", ctx: Ctx, held: "Proof", runs: list[TestRun]
    ) -> tuple[list[tuple[TestRun, str]], bool]:
        """The tests related to the turn's changes, for each command that can name them - not for
        a whole run that stands on record, nor one that would ask on a card of its own at this
        level (the related tests run unasked only where the run may: `_full_auto`,
        `_runs_unasked`; one card a command). The failed ones; and whether any passed."""
        failed, passed = [], False
        paths = [one.path for one in held.changes if one.in_project]
        root = self._ws(ctx).root
        for run in runs:
            if (
                held.stopped
                or not (self._full_auto(ctx) or self._runs_unasked(ctx, run))
                or (self._fresh_of(ctx, run) is not None)
            ):
                continue
            narrowed = await asyncio.to_thread(proof_related.related, run, paths, root)
            if narrowed is None:
                continue
            made, output = await self._tests_of(ctx, narrowed, held)
            made["text"] = proof.related_said(made["text"])
            held.rows.append(made)
            passed = passed or made["state"] == "passed"
            if made["state"] == "failed":
                failed.append((narrowed, output))
        return failed, passed

    @staticmethod
    def _unrun(run: TestRun) -> tuple[Row, str]:
        """The row, and empty output, of a run left unrun because the user stopped the check."""
        return proof.row("tests", "not_run", proof.NOT_RUN.format(why=YOU_STOPPED), run.command), ""

    async def _go_on_tests(
        self: "AgentRunner", ctx: Ctx, run: TestRun, held: "Proof", until: float
    ) -> tuple[Row, str]:
        """A whole suite that may go on after the answer: it is never cut when the answer stops
        waiting - it has no limit unless the app's Longest command is set - nor left unrun for
        being slow, as a run the turn waits on is. `until` is when the answer stops waiting for
        it (`time.monotonic()`); a suite that was too slow before (`proof.too_slow`) goes on at
        once. Where the run may not happen (`_may_run_tests`) the row says why."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            slow = project is not None and proof.too_slow(session, project.id, run, DETACH_SECONDS)
        how = self._may_run_tests(ctx, run)
        if how not in ("run", "ask"):
            return proof.row("tests", "not_run", proof.NOT_RUN.format(why=how), run.command), ""
        return await self._run_tests(
            ctx, run, how, held, None, 0.0 if slow else max(0.0, until - time.monotonic())
        )

    def _project_id(self: "AgentRunner", ctx: Ctx) -> str:
        """The id of the chat's project; "" for a chat with none."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            return project.id if project is not None else ""

    def _slot(self: "AgentRunner", runs: int) -> Slots:
        """The app-wide slots KOLONİ's test runs take, `runs` at once as Settings say now."""
        self._test_slot.limit = runs
        return self._test_slot

    def _written_since(
        self: "AgentRunner", ctx: Ctx, at: datetime, since: float
    ) -> dict[str, Written]:
        """What others wrote in the project after a test run of KOLONİ's started there (`at`;
        `since`, monotonic): recorded changes of any turn (written, taken in, taken back) and
        KOLONİ's own writes (`seen_in_project`), by path (casefolded), as `Written`: the digest
        of what each left and, where known, the bytes the last of them left. A path that holds
        what one of them left is never the run's to take back; one the tests wrote over is put
        back to what the last of them left.
        shortcut: a file the user edits by hand meanwhile is on no record: taken back, kept aside
        (`_keep_aside`); look at the files' times if that is ever met."""
        folder = str(Path(ctx.folder).resolve())
        found: dict[str, list[tuple[datetime, bytes | None, bool]]] = {}
        for (where, rel), (when, made, held, known) in self._seen_writes.items():
            if where == folder and when >= since:
                found.setdefault(rel.casefold(), []).append((made, held, known))
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            for rel, left in (
                proof.written_since(session, project.id, at) if project else {}
            ).items():
                found.setdefault(rel.casefold(), []).extend(
                    (made, None if text is None else text.encode("utf-8"), True)
                    for made, text in left
                )
        return {
            rel: Written(
                frozenset(_digest(held) for _made, held, known in writes if known),
                *max(writes, key=lambda one: one[0])[1:],
            )
            for rel, writes in found.items()
        }

    def _on_file_card(self: "AgentRunner", call_id: str) -> None:
        """Mark the check of call `call_id` as waiting on the user's answer: its run ended, and a
        file it wrote is on a card. Its row then says so and its clock stops (`_go_on_later`)."""
        for check in list(self._checks.values()):
            if check.call_id == call_id and not check.on_card.done():
                check.on_card.set_result(None)

    def checking(self: "AgentRunner", run_id: str) -> bool:
        """Whether a test run of the turn's end check still runs (or waits for the machine)."""
        return any(
            one.run_id == run_id and not task.done() for task, one in list(self._checks.items())
        )

    def checks_in(self: "AgentRunner", project_id: str) -> str | None:
        """Why a project is not deleted now: a test run of KOLONİ's in it runs, or waits for the
        machine - it would start later in a folder no longer KOLONİ's. None: none does."""
        return (
            BUSY_HERE
            if any(
                one.project_id == project_id and not task.done()
                for task, one in self._checks.items()
            )
            else None
        )

    async def _as_check(
        self: "AgentRunner",
        ctx: Ctx,
        held: "Proof",
        run: TestRun,
        later: float | None,
        start: Callable[[Check], Awaitable[tuple[Row, str]]],
    ) -> tuple[Row, str]:
        """Run `start` as a check of its own, and return its row and output. Where `later` is
        None the turn waits for it to its end; else it waits until the run is past its card, then
        `later` more seconds, and a run still going then goes on after the answer
        (`_go_on_later`: its row, no output). Where the user stopped it meanwhile, the row says
        so and the turn goes on."""
        check = Check(
            ctx.run_id,
            ctx.cid,
            self._project_id(ctx),
            "Tests" if later is None else "Full tests",
            run.command,
            run.cwd,
        )
        task = asyncio.ensure_future(start(check))
        self._checks[task] = check
        task.add_done_callback(lambda done: self._checks.pop(done, None))
        if not await self._waited(task, check.started, later):
            return self._go_on_later(task, check, run, ctx, held), ""
        if task.cancelled():
            return self._stopped_row(check, run.command), ""
        return task.result()

    @staticmethod
    async def _waited(task: asyncio.Future, started: asyncio.Future, later: float | None) -> bool:
        """Whether `task` ended while its turn waited for it: with `later` None, to its end; else
        until it is past its card (`started`) - a card of a turn that is over would set the turn
        waiting again - and then `later` more seconds. If the turn is cancelled meanwhile, the
        task is cancelled too."""
        try:
            if later is None:
                await asyncio.wait({task})
            else:
                await asyncio.wait({task, started}, return_when=asyncio.FIRST_COMPLETED)
                await asyncio.wait({task}, timeout=later)
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.wait({task})
            raise
        return task.done()

    @staticmethod
    def _stopped_row(check: Check, command: str | None) -> Row:
        """The row of a stopped check, saying why (`check.why`, else `proof.STOPPED`). Stopped by
        the user: how long it had run from its start (as its row's clock counts), or that it had
        not started."""
        went = check.going.result() if check.going.done() else None
        why = check.why or proof.STOPPED
        why = BY_YOU_EARLY if why == BY_YOU and went is None else why
        took = int((now() - went).total_seconds()) if went is not None else 0
        return proof.row(
            "tests",
            "not_run",
            why.format(what=check.what, clock=proof.clock(took)),
            command,
        )

    def _go_on_later(
        self: "AgentRunner",
        task: asyncio.Future,
        check: Check,
        run: TestRun,
        ctx: Ctx,
        held: "Proof",
    ) -> Row:
        """The row of a whole suite that goes on after the answer: waiting for the machine, then
        running (its clock from when it started), then as it ended, each written where the row is
        (`_checked_update`). Kept in `_telling`: KOLONİ closing ends it. From here on its turn is
        over for it (`check.later`, read by `_run_in_copy`'s `over`): what it changes of the
        project's standing files (those that tell later turns what they may do, as AGENTS.md
        does, or that run by themselves, as git's hooks do) is put back when it ends, with no
        card and nothing waited for - the turn that ended is not set waiting again."""
        check.later = True  # (from here on its look at standing files asks nothing: `over`)
        self._telling.add(task)
        task.add_done_callback(self._telling.discard)
        made = proof.row(
            "tests",
            "running",
            proof.FULL_QUEUED.format(command=run.command),
            run.command,
        )

        def going(at: asyncio.Future) -> None:
            if not check.on_card.done():
                self._checked_update(
                    check,
                    made,
                    {
                        **made,
                        "text": proof.FULL_RUNNING.format(command=run.command),
                        "started_at": at.result().isoformat(),
                    },
                )

        def on_card(_at: asyncio.Future) -> None:  # (no clock while it waits on you)
            self._checked_update(
                check,
                made,
                {
                    **made,
                    "text": proof.FULL_ON_CARD.format(command=run.command),
                    "started_at": None,
                },
            )

        if check.going.done():
            going(check.going)
        else:
            check.going.add_done_callback(going)
        check.on_card.add_done_callback(on_card)
        task.add_done_callback(lambda done: self._ended_later(check, made, done, ctx, held, run))
        return made

    def _ended_later(
        self: "AgentRunner",
        check: Check,
        made: Row,
        done: asyncio.Future,
        ctx: Ctx,
        held: "Proof",
        run: TestRun,
    ) -> None:
        """A suite gone on after its answer is over: its row is written as it ended
        (`_later_row`), with the rows of the comparison to the last green run (`_green_later`),
        of its coverage report (`_coverage_later`) and those the check collected itself
        (`check.after`). Ended by KOLONİ closing: nothing is written - the next start says so
        (`proof.settle_running`). A row that cannot be written is logged and fails nothing.
        shortcut: a lint line gone on after the answer that fails only where it failed before is
        not told apart (`_lint_before` runs in the turn only): its row offers Fix it, nothing
        starts by itself; run `_lint_before` here too if that is seen to mislead."""
        if done.cancelled() and self._closing:
            return
        try:
            ended = self._later_row(check, made, done)
        except Exception as exc:  # (a row of KOLONİ's fails nothing)
            log.warning("run %s: the tests gone on after it not said: %r", check.run_id, exc)
            return
        try:
            green = self._green_later(ctx, held, run, ended)
        except Exception as exc:  # (a comparison that broke keeps the run's own row said)
            log.warning("run %s: the suite gone on not held to green: %r", check.run_id, exc)
            green = []

        told: list[bool] = []  # (said once, whatever fails after: `_coverage_later` below)

        def said(more: list[Row]) -> None:
            if told:
                return
            told.append(True)
            more = [*green, *more, *check.after]
            try:
                held.rows.extend(more)  # (its Checked section not yet written: there)
                self._checked_update(check, made, ended, *more)
                self._say_late(check, ended)
            except Exception as exc:  # (a row of KOLONİ's fails nothing)
                log.warning("run %s: the tests gone on after it not said: %r", check.run_id, exc)

        # (its coverage report, read as it ends - off the loop, said with it)
        try:
            reading = self._coverage_later(ctx, held, run, said, ended)
        except Exception as exc:  # (its look at the folder failed: the run's own row is said)
            log.warning(
                "run %s: the suite gone on had its coverage not read: %r", check.run_id, exc
            )
            reading = False
        if not reading:
            said([])  # (where it was said already, nothing again)

    def _say_late(self: "AgentRunner", check: Check, ended: Row) -> None:
        """KOLONİ's line in the chat for a suite gone on after the answer that failed
        (`late_failed`; stopped, taken over or timed out is not "failed"), said once. While its
        turn still runs, a later check of the pass may send work back and the next pass take the
        suite up: then it waits for the turn's end, and is said only where the suite's row still
        stands in the turn's Checked section."""
        if ended["state"] != "failed":
            return
        line = late_failed(check.command, ended)
        turn = self._tasks.get(check.run_id)
        if turn is None or turn.done():
            self._koloni_line(check.cid, check.run_id, line)
            return

        def over(_turn: asyncio.Future) -> None:
            try:
                with self._factory() as session:
                    blocks = session.scalar(
                        select(Message.blocks).where(
                            Message.run_id == check.run_id, Message.role == "checked"
                        )
                    )
                if ended in ((blocks or {}).get("rows") or []):  # (no later pass took it up)
                    self._koloni_line(check.cid, check.run_id, line)
            except Exception as exc:  # (a line of KOLONİ's fails nothing)
                log.warning("run %s: the late failure not said: %r", check.run_id, exc)

        turn.add_done_callback(over)

    def _green_later(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, ended: Row
    ) -> list[Row]:
        """Hold a whole suite gone on after the answer, if it passed, to the project's last green
        run as one in the turn is (`_green`), and return what that says: it goes under the
        suite's row on the turn's Checked (a drop that is the turn's: a failed row offering Fix
        it, the green state left where it was). A pass on what changed while it ran (a note) is
        held to nothing."""
        if ended["state"] != "passed" or not ended.get("counts"):
            return []
        before = len(held.rows)
        self._green(ctx, held, run, dict(ended["counts"] or {}))
        said, held.rows[before:] = held.rows[before:], []
        return said

    def _later_row(self: "AgentRunner", check: Check, made: Row, done: asyncio.Future) -> Row:
        """The row of a suite gone on after the answer, as it ended: stopped, not started (with
        the error), or its own row - where the project changed while it ran, with a note of that,
        and a pass becomes a note."""
        if done.cancelled():
            return self._stopped_row(check, made["command"])
        if (exc := done.exception()) is not None:
            return proof.row(
                "tests",
                "not_run",
                proof.NOT_STARTED.format(first=str(exc) or type(exc).__name__),
                made["command"],
            )
        row, _output = done.result()
        if not check.going.done():  # (never started: nothing ran beneath a change)
            return row
        with self._factory() as session:
            ran = (
                session.scalar(select(Command).where(Command.tool_call_id == check.call_id))
                if check.call_id
                else None
            )
            # (From its start - its row's clock may be gone: it waited on your answer.)
            changed = proof.changed_since(session, check.project_id, check.going.result(), ran)
        # (A pass on what is no longer the work is no pass.)
        return (
            {
                **row,
                "text": row["text"] + proof.CHANGED_WHILE,
                "state": "note" if row["state"] == "passed" else row["state"],
            }
            if changed
            else row
        )

    def _checked_update(self: "AgentRunner", check: Check, row: Row, new: Row, *after: Row) -> None:
        """`row` of the turn's Checked section is now `new` (and `after` follows it in the
        written one): in the turn's rows still to be written, and in its "checked" message where
        that is written - sent again under the same id, which the page puts in place of the
        first."""
        was = dict(row)
        row.update(new)  # (every key of a row: none of the old is left)
        try:
            with self._factory() as session:
                note = session.scalar(
                    select(Message).where(Message.run_id == check.run_id, Message.role == "checked")
                )
                rows = list((note.blocks or {}).get("rows", [])) if note is not None else []
                if note is None or was not in rows:
                    return
                at = rows.index(was)
                rows[at : at + 1] = [dict(new), *map(dict, after)]
                note.blocks = {**(note.blocks or {}), "rows": rows}  # (its passes kept)
                note.content = proof.checked_text(rows)
                session.commit()
                payload = message_out(note)
        except Exception as exc:  # (a row of KOLONİ's fails nothing)
            log.warning("run %s: its Checked row not written again: %r", check.run_id, exc)
            return
        self.bus.emit(check.cid, check.run_id, "message.completed", payload)

    def _end_checks(self: "AgentRunner", which: Callable[[Check], bool], why: str) -> bool:
        """End the checks `which` picks that still run, with `why` as their reason; whether any
        did."""
        found = [task for task, one in self._checks.items() if which(one) and not task.done()]
        for task in found:
            self._checks[task].why = why
            task.cancel()
        return bool(found)

    def stop_check(self: "AgentRunner", run_id: str) -> bool:
        """The user's "Stop this check": the turn's test runs that run now - its related tests
        while the answer waits, or its whole suite gone on after it - are stopped; what finished
        stays, and the rest of the turn's runs are not started. KOLONİ's own looks that run now
        are stopped too (`_stop_looks`). False: none ran."""
        stopped = self._end_checks(lambda one: one.run_id == run_id, BY_YOU)
        # (try_changes_together's pass while it runs - a Proof of its own: `TogetherMixin` - and
        # then that one alone: the turn's, of an earlier run_checks, goes on to its end gate)
        held = self._together_held.get(run_id) or self._proofs.get(run_id)
        if stopped and held is not None:
            held.stopped = True
        return self._stop_looks(run_id) or stopped  # (KOLONİ's looks that run now too)

    def stop_later(self: "AgentRunner", cid: str | None = None) -> None:
        """Stop the suites gone on after their turns: those of chat `cid`, or every one (None):
        Stop everything, a chat put away."""
        self._end_checks(lambda one: one.later and cid in (None, one.cid), proof.STOPPED)

    def _copy_lock(self: "AgentRunner", copy: "copies.Copy") -> asyncio.Lock:
        """One window of snapshot, run and put back at a time in a copy - the end gate's own run
        and each command of KOLONİ's looks: two that overlapped would each put back, or keep as
        work, what the other wrote. (A look's command waits for a run still going there.)
        shortcut: a lock a copy, kept for the app's life (a few bytes); drop it with its copy if
        that is ever felt."""
        key = os.path.normcase(os.path.realpath(copy.root))  # (one copy, however it is named)
        return self._copy_locks.setdefault(key, asyncio.Lock())

    async def _window_open(
        self: "AgentRunner",
        copy: "copies.Copy | None",
        look: dict,
        wait: float | None,
        taken: list[bool],
    ) -> None:
        """A run's window in its copy (`_copy_lock`): the copy as it is, for `_window_close`.
        Taken once the run has the machine - a run waiting for it holds up no look's command -
        waiting `wait` seconds at most (its caller's: the app's longest command, where the run
        has no wait of its own; None: no limit - the run that holds it has none either), then
        SLOT_BUSY (`taken` says so: the run's row
        is not run). The lock it took is kept in `look`: the one `_window_close` lets go, whatever
        the copy's path reads as by then."""
        if copy is None:
            return
        lock = self._copy_lock(copy)
        asked = time.monotonic()
        try:
            await asyncio.wait_for(lock.acquire(), wait)
        except TimeoutError:
            taken.append(False)
            raise ToolError(SLOT_BUSY) from None
        finally:  # (held by other work: off the run's wait)
            look["other"] = look.get("other", 0.0) + time.monotonic() - asked
        look["lock"] = lock
        try:
            look["was"], look["kept"] = await asyncio.to_thread(
                lambda: copy.snapshot([path for path, _kind, _state in copy.changes()])
            )
        except BaseException:
            del look["lock"]
            lock.release()
            raise

    async def _window_close(self: "AgentRunner", copy: "copies.Copy | None", look: dict) -> None:
        """What the run wrote in the copy put back (`_tests_put_back`), then its window let go."""
        lock = look.pop("lock", None)
        if copy is None or lock is None:
            return
        try:
            await self._tests_put_back(copy, look["was"], look["kept"])
        finally:
            lock.release()
