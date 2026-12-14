"""run_checks' test runs as checks of their own - `CheckRunsMixin`. Every one of KOLONİ's test runs
for run_checks is a task of its own (`Check`), waited for to its end: the user may stop it ("Stop
this check", `stop_check`); KOLONİ closing ends it. Settings › When the work is done says how many
go at once and how many test processes each may start (`proof.load_of`). A run in a working copy
holds that copy's one window (`_copy_lock`): what it writes there is put back after it."""

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.agent.merge import Written, _digest
from app.checked import proof
from app.checked.proof import Row, TestRun
from app.db.models import now
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof
    from app.workspace import copies

# A run that waited for the machine, or for its copy, past what its pass had left of the wait.
SLOT_BUSY = "another of KOLONİ's test runs held the machine past the wait"
YOU_STOPPED = "you stopped the check"
BY_YOU = "{what} stopped by you at {clock} - not checked"
BY_YOU_EARLY = "{what} stopped by you before they started - not checked"
BUSY_HERE = (
    "its tests run, or wait for the machine: stop them first (Stop this check, under the answer)"
)
# What KOLONİ's own test runs are given besides the environment an agent's command gets.
# shortcut: only pytest-xdist's `-n auto` reads it; vitest's / jest's workers are not set - set
# theirs once measured.
WORKERS_ENV = "PYTEST_XDIST_AUTO_NUM_WORKERS"


def _future() -> asyncio.Future:
    """A new future on the running loop."""
    return asyncio.get_running_loop().create_future()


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
    """One of KOLONİ's test runs for run_checks, while it runs: whose (`run_id`, `cid`,
    `project_id`), what it is called in its row (`what`), the command and folder it runs,
    `started` (set once it is past its card), `going` (set once it has the machine, with when),
    its call (`call_id`) and why it was stopped (`why`)."""

    run_id: str
    cid: str
    project_id: str
    what: str
    command: str
    cwd: str
    started: asyncio.Future = field(default_factory=lambda: _future())
    going: asyncio.Future = field(default_factory=lambda: _future())
    call_id: str | None = None
    why: str | None = None


class CheckRunsMixin:
    """run_checks' test runs, each a check of its own the user may stop."""

    async def _all_tests(
        self: "AgentRunner", ctx: Ctx, held: "Proof", runs: list[TestRun]
    ) -> list[tuple[TestRun, str]]:
        """Run the pass's test commands, each to its end: each one's row goes into `held.rows`,
        and the failed runs come back with their output. Where the user stopped the check, each
        run left is a row of "not run"."""
        failed = []
        for run in runs:
            made, output = (
                self._unrun(run) if held.stopped else await self._covered_tests(ctx, run, held)
            )
            held.rows.append(made)
            held.rows += self._coverage_rows(held, run)
            if made["state"] == "failed":
                failed.append((run, output))
        return failed

    @staticmethod
    def _unrun(run: TestRun) -> tuple[Row, str]:
        """The row, and empty output, of a run left unrun because the user stopped the check."""
        return proof.row("tests", "not_run", proof.NOT_RUN.format(why=YOU_STOPPED), run.command), ""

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

    def checking(self: "AgentRunner", run_id: str) -> bool:
        """Whether a test run of the turn's checks still runs (or waits for the machine)."""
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
        run: TestRun,
        start: Callable[[Check], Awaitable[tuple[Row, str]]],
    ) -> tuple[Row, str]:
        """Run `start` as a check of its own, waited for to its end, and return its row and
        output. Where the user stopped it meanwhile, the row says so and the turn goes on."""
        check = Check(ctx.run_id, ctx.cid, self._project_id(ctx), "Tests", run.command, run.cwd)
        task = asyncio.ensure_future(start(check))
        self._checks[task] = check
        task.add_done_callback(lambda done: self._checks.pop(done, None))
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            task.cancel()
            await asyncio.wait({task})
            raise
        if task.cancelled():
            return self._stopped_row(check, run.command), ""
        return task.result()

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

    def _end_checks(self: "AgentRunner", which: Callable[[Check], bool], why: str) -> bool:
        """End the checks `which` picks that still run, with `why` as their reason; whether any
        did."""
        found = [task for task, one in self._checks.items() if which(one) and not task.done()]
        for task in found:
            self._checks[task].why = why
            task.cancel()
        return bool(found)

    def stop_check(self: "AgentRunner", run_id: str) -> bool:
        """The user's "Stop this check": the turn's test runs that run now are stopped; what
        finished stays, and the rest of the turn's runs are not started. False: none ran."""
        stopped = self._end_checks(lambda one: one.run_id == run_id, BY_YOU)
        # (try_changes_together's pass while it runs - a Proof of its own: `TogetherMixin` - and
        # then that one alone)
        held = self._together_held.get(run_id) or self._proofs.get(run_id)
        if stopped and held is not None:
            held.stopped = True
        return stopped

    def _copy_lock(self: "AgentRunner", copy: "copies.Copy") -> asyncio.Lock:
        """One window of snapshot, run and put back at a time in a copy: two that overlapped would
        each put back, or keep as work, what the other wrote.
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
        Taken once the run has the machine, waiting `wait` seconds at most (the app's longest
        command; None: no limit), then SLOT_BUSY (`taken` says so: the run's row is not run). The
        lock it took is kept in `look`: the one `_window_close` lets go, whatever the copy's path
        reads as by then."""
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
