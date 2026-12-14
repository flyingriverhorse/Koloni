"""Coverage of the work's changed lines, measured with run_checks' whole-suite test run.
Where the project already measures coverage, that run gets report flags only, its report written
under the project's scratch; what share of the changed lines the tests ran is said under the
answer. The run keeps its own leave and
its own name (rows, reuse and the green state know it by its command without the flags); flags
its runner does not know are dropped and the run runs once more without them - as where the
run with them timed out at the app's Longest command (a limit only where one is set).
`CoverageMixin` holds it."""

import asyncio
import hashlib
import logging
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from app.agent.check_runs_mixin import SLOT_BUSY
from app.agent.ctx import Ctx
from app.checked import coverage, proof
from app.checked.proof import Row, TestRun
from app.workspace import SCRATCH

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

MEASURED = "Coverage: {p}% of the changed lines are run by tests ({tool})"
NOT_MEASURED = "Coverage: not measured ({why})"
NOT_COUNTED = "Coverage: not counted - too large to compare: {paths}"
FLAGS_FAILED = "the flags failed"
FLAGS_SLOW = "the run with its report did not finish in the time a command may take"
FAILED_BEFORE = (
    "the flags failed or were too slow before; tried again once the coverage settings change"
)
NO_REPORT = "no report"
BAD_REPORT = "its report could not be read"

log = logging.getLogger(__name__)
TIMED_OUT = proof.TIMED_OUT.split("{", 1)[0]  # ("Tests timed out after")


class CoverageMixin:
    """Coverage measuring of `AgentRunner`'s whole-suite test runs and its reading of reports."""

    async def _covered_tests(
        self: "AgentRunner", ctx: Ctx, run: TestRun, held: "Proof"
    ) -> tuple[Row, str]:
        """`_tests_of` for a whole suite - with report flags where the project has the tool, and
        the run is not one already on record that stands for it. The result is that run's row and
        output. Without the tool the run is plain; where a run on record stands, what this turn
        measured on the same work stands with it; where the flags failed before for the same
        coverage settings (`_coverage_off`) a note says so and the run is plain. A run with the
        flags that failed for them, or was cut at the app's Longest command (where one is set),
        is run once more without them and noted as not measured; else its report is read now
        (`_coverage_read`)."""
        place = Path(self._ws(ctx).root)
        tool = coverage.tool_of(place / run.cwd, run.command)
        key = (run.command, run.cwd)
        if tool is None:
            return await self._tests_of(ctx, run, held)
        if self._fresh_of(ctx, run) is not None:
            # (a run on record stands: what this turn measured on the same work stands with it)
            seen, rows = held.measured.get(key, (None, []))
            if rows and seen == held.seen:
                held.covered[key] = rows
            return await self._tests_of(ctx, run, held)
        off, config = (self._project_id(ctx), *key), coverage.config_mark(place / run.cwd)
        if self._coverage_off.get(off) == config:  # (they failed it before: once is enough)
            held.covered[key] = [
                proof.row("coverage", "note", NOT_MEASURED.format(why=FAILED_BEFORE), run.command)
            ]
            return await self._tests_of(ctx, run, held)
        # (the same folder each pass of the turn: a run again is the same line on the canvas)
        out = (
            place
            / SCRATCH
            / f"coverage-{
                hashlib.sha256(f'{ctx.run_id}|{run.cwd}|{run.command}'.encode()).hexdigest()[:12]
            }"
        )
        shutil.rmtree(out, ignore_errors=True)  # (an earlier pass's, if left)
        # (relative at the root - a path naming the project is asked about in a copy; whole in a
        # part: `../.koloni` climbs out of the scratch, asked about at every level)
        line = coverage.with_coverage(
            run.command, tool, (out.relative_to(place) if run.cwd == "." else out).as_posix()
        )
        held.lines[(run.command, run.cwd)] = line
        if self._runs_unasked(ctx, run) or run.command.strip() in held.yes.get(run.cwd, set()):
            held.yes.setdefault(run.cwd, set()).add(line.strip())  # (its own leave: no card more)
        try:
            made, output = await self._tests_of(ctx, run, held)
        finally:
            held.lines.pop((run.command, run.cwd), None)
        # (a run with them cut at the app's Longest command - not at a turn's own wait,
        # "not waited for" - may have been cut for them: once again without, at the same limit)
        slow = self._cut_at_limit(made)
        if slow or self._flags_to_blame(made, output):
            shutil.rmtree(out, ignore_errors=True)
            self._coverage_off[off] = config
            made, output = await self._tests_of(ctx, run, held, fresh=False)
            if made["state"] != "not_run":
                why = FLAGS_SLOW if slow else FLAGS_FAILED
                held.covered[key] = [
                    proof.row("coverage", "note", NOT_MEASURED.format(why=why), run.command)
                ]
        elif made["state"] == "not_run":
            shutil.rmtree(out, ignore_errors=True)  # (declined, stopped: nothing to say)
        else:
            held.covered[key] = await self._coverage_read(ctx, held, run, tool, out)
        return made, output

    @staticmethod
    def _cut_at_limit(made: Row) -> bool:
        """Whether a test run timed out at the app's Longest command (where one is set), not at
        a turn's own wait ("not waited for"): with KOLONİ's report flags, they may have made it
        too slow."""
        return made["state"] == "timed_out" and made["text"].startswith(TIMED_OUT)

    @staticmethod
    def _flags_to_blame(made: Row, output: str) -> bool:
        """Whether the run with report flags may have failed, or not run, for them: its runner
        did not know them or a threshold of the project's failed (`coverage.FLAGS_FAILED`), or
        it did not run for a reason other than the user's no ("declined on its card"), a Stop
        ("stopped"), a busy slot (`SLOT_BUSY`) or a run "not finished" - any other reason may
        come of the flags: a check that refuses the line with them but not the plain line, or a
        runner that reads them as a test filter and so runs no test."""
        if made["state"] == "failed":
            return bool(coverage.FLAGS_FAILED.search(output))
        return made["state"] == "not_run" and not any(
            why in made["text"]
            for why in ("declined on its card", SLOT_BUSY, "not finished", "stopped")
        )

    def _coverage_rows(self: "AgentRunner", held: "Proof", run: TestRun) -> list[Row]:
        """The coverage rows kept for a run, taken out of `held.covered`; [] where none."""
        return held.covered.pop((run.command, run.cwd), [])

    async def _coverage_read(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, tool: str, out: Path
    ) -> list[Row]:
        """The report's word on the turn's added lines: the share run, its row. The report is read
        only under the scratch, size-capped (`coverage.report`), in a thread (a report up to 20 MB,
        the turn's diffs), and deleted after. Files too large to compare get a row of their own and
        are never counted as run, nor as not run. Where no report is there or it cannot be read,
        the row says coverage was not measured, and why."""
        place, sharing = Path(self._ws(ctx).root), self._sharing(ctx)

        def read() -> tuple[coverage.Covered, list[str]] | str:
            data = coverage.report(place, out, tool)
            shutil.rmtree(out, ignore_errors=True)
            if data is None:
                return NO_REPORT
            with self._factory() as session:
                added = proof.added_lines(session, ctx.run_id, ctx.agent_id, sharing)
            compared = {path: lines for path, lines in added.items() if lines is not None}
            try:
                covered = coverage.changed_lines_covered(place, data, tool, compared, run.cwd)
            except (ValueError, TypeError, AttributeError, RecursionError, MemoryError):
                return BAD_REPORT
            return covered, sorted(added.keys() - compared.keys())

        read_out = await asyncio.to_thread(read)
        if isinstance(read_out, str):
            return [proof.row("coverage", "note", NOT_MEASURED.format(why=read_out), run.command)]
        said, too_large = read_out
        rows = (
            []
            if said.percent is None
            else [
                proof.row(
                    "coverage", "note", MEASURED.format(p=said.percent, tool=tool), run.command
                )
            ]
        )
        if too_large:  # (never counted as run, nor as not run)
            more = f" +{len(too_large) - 5} more" if len(too_large) > 5 else ""
            paths = ", ".join(too_large[:5]) + more
            rows.append(proof.row("coverage", "note", NOT_COUNTED.format(paths=paths), run.command))
        held.measured[(run.command, run.cwd)] = (held.seen, rows)
        return rows
