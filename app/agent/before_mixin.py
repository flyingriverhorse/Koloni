"""What is not this turn's in a failed run_checks pass, and the project's last green state -
`BeforeMixin`.
Where run_checks finds a test run failed, KOLONİ first tells what is not this turn's: a test that
fails in the full run and passes alone once is flaky (noted in the project's memory); one that
fails on the code as it was before the turn too was failing before (said as such). After a whole
suite passes it holds the project's last passing run of it (a drop in tests, a rise in skipped
ones: said as a fact, the run stays green - and it is the last passing run from then on). "Before"
is a throwaway copy of the work with each changed file written back as it was, dropped through
the copies' own removal path. Only `_proof_before` calls `flaky` and `failing_before`."""

import asyncio
import logging
import re
import uuid
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app import memory
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.checked import ci_commands, ledger, proof, proof_before, test_found
from app.checked.proof import TestRun
from app.db.models import (
    Command,
    Memory,
    Run,
    ToolCall,
    now,
)
from app.shell.commands import only_reads
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.proof_mixin import Proof

log = logging.getLogger(__name__)

FLAKY = "Flaky: {id} failed in the full run and passed alone (noted in this project's memory)"
FLAKY_NOTE = "Failed in a full run and passed alone ({date}); seen {n} times"
BEFORE = "{n} {were} failing before this turn, {m} new"  # ("1 was")
# A lint, format or type check failing only on files the turn did not change, each of
# its findings there on the old code too.
LINT_BEFORE = "Were failing before this turn: {files} ({command})"
AT_LAST = "{n} {were} failing at the last run ({when}), {m} now"
NO_BEFORE = "Not checked against the old code: {why}"
CHANGED_BY_COMMAND = "a command changed the project this turn, and what it changed is not on record"
ASKS_AGAIN = "not re-run alone or on the old code: it would ask again"
REGRESSION = "Regression: {id} passed at the last green run and fails now{by}"
UNUSUAL = "Not re-run alone or on the old code: an unusual test name ({ids})"
# How many chains' first counts are kept (`_chain_counts`), as their starts are (`_chain_git`).
KEPT_CHAINS = 64
NOT_YOURS = " These were failing before this turn and are not yours to fix: {ids}."
_SEEN = re.compile(r"seen (\d+) times")


def _named(command: str):
    """The condition (for a query of `Command`) that picks KOLONİ's runs that may be known by
    `command`: its line, or one with coverage's report flags - `proof._known_as` tells."""
    return or_(Command.command == command, Command.command.contains("coverage-"))


def _green_key(green: dict, run: TestRun) -> str:
    """The key of `run`'s last green run (`Project.tests_green`, "<folder> <command>"): as its
    folder is written now, else another spelling of that folder where the disk is one in any case
    (`test_found.folder_key`); the first where none is kept."""
    key, want = f"{run.cwd} {run.command}", test_found.folder_key(run.cwd)
    return (
        key
        if key in green
        else next(
            (
                at
                for at in green
                if at.endswith(f" {run.command}")
                and test_found.folder_key(at[: -len(run.command) - 1]) == want
            ),
            key,
        )
    )


class BeforeMixin:
    """What is not this turn's in a failed run_checks pass, and the project's last green state."""

    async def _proof_before(
        self: "AgentRunner", ctx: Ctx, held: "Proof", failed: list[tuple[TestRun, str]]
    ) -> list[tuple[TestRun, str]]:
        """Of the failed runs, those that are this turn's, with their output. A lint, format or
        type check is dropped where it was failing before (`_lint_before`). For a test run, the
        tests that pass alone are flaky and those that fail on the old code too were failing
        before - neither is the turn's; a regression (passed at the last green run) is named. Only
        plain test names are re-run, and only where the run may go again without a card
        (`_may_rerun`); a run that cannot be, or has an unusual name, stays. A run whose failing
        tests are all one or the other drops out."""
        kept = []
        for run, output in failed:
            if ci_commands.checks_files(run.command):  # (its findings name files)
                if not await self._lint_before(ctx, held, run, output):
                    kept.append((run, output))
                continue
            named = proof_before.failed_ids(run.command, output)
            self._regressions(ctx, held, run, named)
            # (An id is what the run PRINTED - only a plain one goes on a line run unasked.)
            ids = [one for one in named if proof_before.plain_id(one)]
            odd = self._unusual(held, run.command, named)
            if not ids or not self._may_rerun(ctx, held, run):
                if ids:
                    self._said_once(
                        held, proof.row("before", "note", NO_BEFORE.format(why=ASKS_AGAIN))
                    )
                kept.append((run, output))
                continue
            still = await self.flaky(ctx, held, run, ids)
            new = await self.failing_before(ctx, held, run, still) if still else []
            if new or odd:
                kept.append((run, output))
        return kept

    async def _lint_before(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, output: str
    ) -> bool:
        """Whether a failed lint, format or type check was failing before - said, not sent back:
        no file the turn changed is in its output, and each finding is there on the old code too,
        as often (a type error in a file the turn did not touch may be the turn's; a config error
        of the turn's names no file). Not where none is named, nor without the old code: the
        turn's."""
        root = self._ws(ctx).root
        now_found = proof_before.lint_findings(
            output, root, run.cwd, [one.path for one in held.changes]
        )
        if now_found is None:
            return False
        why = (
            CHANGED_BY_COMMAND
            if self._changed_by_command(ctx)
            else None
            if (self._may_rerun(ctx, held, run))
            else ASKS_AGAIN
        )
        if why:
            self._said_once(held, proof.row("before", "note", NO_BEFORE.format(why=why)))
            return False
        async with self._throwaway_copy(ctx) as place:
            made = None if place is None else await self._run_aside(ctx, held, run, place)
            then = (
                proof_before.lint_findings(made[1], place.root, run.cwd)
                if (made and place)
                else None
            )
        if then is None or not now_found[1] <= then[1]:
            return False
        files = sorted(now_found[0])
        more = (
            f" +{len(files) - proof.MOST_TOUCHED} more" if len(files) > proof.MOST_TOUCHED else ""
        )
        self._said_once(
            held,
            proof.row(
                "before",
                "note",
                LINT_BEFORE.format(
                    files=", ".join(files[: proof.MOST_TOUCHED]) + more,
                    command=f"from CI: {run.command}" if run.ci else run.command,
                ),
                run.command,
            ),
        )
        return True

    async def flaky(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, ids: list[str]
    ) -> list[str]:
        """`ids` of `run` run alone once - those that pass are flaky (said, noted in the
        project's memory); the ones still failing. All of them where it cannot tell."""
        line = proof_before.alone(run.command, ids)
        made = await self._run_aside(ctx, held, TestRun(line, run.cwd, run.yours)) if line else None
        if made is None:
            return ids
        row, output = made
        counted = test_found.counts(output, line or "")
        if not (counted and counted.ran):
            return ids  # (it ran none - collected only, say - or did not end: no word on any)
        failing = (
            set() if row["state"] == "passed" else set(proof_before.failed_ids(line or "", output))
        )
        if row["state"] != "passed" and not failing:
            return ids
        for one in (one for one in ids if one not in failing):
            self._said_once(held, proof.row("before", "note", FLAKY.format(id=one), run.command))
            self._note_flaky(ctx, one)
        return [one for one in ids if one in failing]

    async def failing_before(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, ids: list[str]
    ) -> list[str]:
        """`ids` of `run` on the code as it was before the turn (a throwaway copy) - those
        failing there too were failing before (said, not sent back); the new ones. All of them
        where the old code cannot be rebuilt."""
        if self._changed_by_command(ctx):
            self._said_once(
                held, proof.row("before", "note", NO_BEFORE.format(why=CHANGED_BY_COMMAND))
            )
            return ids
        line = proof_before.alone(run.command, ids) or run.command
        async with self._throwaway_copy(ctx) as place:
            made = (
                None
                if place is None
                else await self._run_aside(ctx, held, TestRun(line, run.cwd, run.yours), place)
            )
        if made is None:
            return ids
        row, output = made
        there = set(proof_before.failed_ids(line, output)) if row["state"] == "failed" else set()
        before = [one for one in ids if one in there]
        new = [one for one in ids if one not in there]
        if before:
            self._said_once(
                held,
                proof.row(
                    "before",
                    "note",
                    BEFORE.format(
                        n=len(before), were="was" if len(before) == 1 else "were", m=len(new)
                    ),
                    run.command,
                ),
            )
            held.before_ids += before
        return new

    async def _after_pass(
        self: "AgentRunner", ctx: Ctx, held: "Proof", runs: list[TestRun]
    ) -> None:
        """The tests passed: for each whole-suite run that passed, what the last failing run of
        the same command said is said (`_at_last_run`) and the project's last passing run is
        held to and kept anew (`_green`)."""
        for row in [
            one
            for one in held.rows
            if one["kind"] == "tests"
            and one["state"] == "passed"
            and one["command"]
            and one["counts"]
            and not one["text"].startswith("Related")
        ]:
            run = next((one for one in runs if one.command == row["command"]), None)
            if run is not None:
                self._at_last_run(ctx, held, run)
                self._green(ctx, held, run, dict(row["counts"] or {}))

    def _green(self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, counts: dict) -> None:
        """A whole suite that passed, against the project's last passing run of it
        (`Project.tests_green`): fewer tests, or more skipped, is said as a fact - a "count" note
        (`proof_before.green_drops`), its numbers and key on the row ("count": the record the push
        question reads, `JudgeMixin._drops_on_record`), never a failure: the Orchestrator and the
        user judge it (the owner, 16 Dec 2026). This run is the last passing one from now on. Each
        pass of the chain is held to the first count of it the chain met (`_chain_counts`): a
        later run_checks - a woken answer's too - says the drop again. Its key, "<folder>
        <command>", as it is written there - its folder in any case where the disk has one (a run
        carried there may have been named in another)."""
        ran, skipped = counts["passed"] + counts["failed"], counts["skipped"]
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return
            key = _green_key(project.tests_green or {}, run)
            first = self._chain_counts(session, ctx.run_id)
            if first.get(key) is None:  # (the first count of it the chain met)
                first[key] = (project.tests_green or {}).get(key)
            at = now().isoformat()  # (the pass's own time: what a push's range is read by)
            for one in proof_before.green_drops(first[key], ran, skipped):
                row = proof.row("count", "note", proof_before.drop_said(one), run.command)
                self._said_once(held, {**row, "count": {"key": key, "at": at, **one}})
            project.tests_green = {
                **(project.tests_green or {}),
                key: {
                    "ran": ran,
                    "skipped": skipped,
                    "at": at,
                    "ids": self._passed_now(session, ctx, run),
                },
            }
            session.commit()

    def _chain_counts(self: "AgentRunner", session, run_id: str) -> dict:
        """The first count of each suite (by key) a chain of answers met - its head's: a woken
        answer is held to what its chain began with. The newest `KEPT_CHAINS` chains are kept."""
        chains = vars(self).setdefault("_counts_of_chains", {})  # (the runner's own, made here)
        head = chain_of(session, run_id)[0]
        kept = chains.setdefault(head, {})
        while len(chains) > KEPT_CHAINS:
            chains.pop(next(iter(chains)))
        return kept

    def carry_count(self: "AgentRunner", session, run_id: str, old: str, new: str) -> None:
        """A renamed command's first count, as its chain met it, carried to its new key
        (`FoundMixin._name_one`): a second rename says the drop from where the chain began."""
        first = self._chain_counts(session, run_id)
        if first.get(old) is not None:
            first[new] = first[old]

    @staticmethod
    def _passed_now(session, ctx: Ctx, run: TestRun) -> list[str] | None:
        """The tests the turn's last passing run of `run` by KOLONİ lists as passed; None: its
        output lists none. (Its run by the command it is known by - a coverage line has report
        flags: `proof._known_as`.)"""
        wanted = proof._folded(run.command)
        output = next(
            (
                one.output
                for one in session.scalars(
                    select(Command)
                    .join(ToolCall, ToolCall.id == Command.tool_call_id)
                    .where(
                        Command.run_id == ctx.run_id,
                        _named(run.command),
                        ToolCall.provider_call_id.startswith(proof.PROOF_CALL, autoescape=True),
                        Command.exit_code == 0,
                        ledger.on_the_work(),  # (never the old code's, nor work tried aside)
                    )
                    .order_by(Command.started_at.desc(), literal_column("commands.rowid").desc())
                )
                if proof._known_as(session, one) == wanted
            ),
            None,
        )
        return proof_before.passed_ids(run.command, output or "")

    def _regressions(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, ids: list[str]
    ) -> None:
        """Name a regression: a failing test of a run whose suite was green before - not one this
        turn wrote - that passed then."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            green = (project.tests_green or {}) if project is not None else {}
            mine = set(self._new_tests(session, ctx))
        was = green.get(f"{run.cwd} {run.command}")
        if was is None:
            return
        held.rows += [
            proof.row(
                "tests",
                "failed",
                REGRESSION.format(id=one, by=" (by file)" if by_file else ""),
                run.command,
            )
            for one, by_file in proof_before.regressions(ids, was, mine)
        ]

    def _at_last_run(self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun) -> None:
        """A command whose last run by KOLONİ in this project (an earlier turn's) failed and
        passes now: how many were failing then, said."""
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            wanted = proof._folded(run.command)
            last = (
                next(
                    (
                        one
                        for one in session.scalars(
                            select(Command)
                            .join(ToolCall, ToolCall.id == Command.tool_call_id)
                            .join(Run, Run.id == Command.run_id)
                            .where(
                                ToolCall.provider_call_id.startswith(
                                    proof.PROOF_CALL, autoescape=True
                                ),
                                _named(run.command),
                                Command.run_id != ctx.run_id,
                                Command.status == "exited",
                                ledger.on_the_work(),
                                Run.conversation_id.in_(self._chats_of(session, project)),
                            )
                            .order_by(
                                Command.started_at.desc(), literal_column("commands.rowid").desc()
                            )
                        )
                        if proof._known_as(session, one) == wanted
                    ),
                    None,
                )
                if project is not None
                else None
            )
        if last is not None and last.exit_code not in (0, None):
            n = len(proof_before.failed_ids(last.command, last.output)) or 1
            when = last.started_at.strftime("%d %b %H:%M") if last.started_at else "earlier"
            self._said_once(
                held,
                proof.row(
                    "before",
                    "note",
                    AT_LAST.format(n=n, were="was" if n == 1 else "were", when=when, m=0),
                    run.command,
                ),
            )

    def _unusual(self: "AgentRunner", held: "Proof", command: str, ids: list[str]) -> list[str]:
        """Of test ids a run printed (or test files written), those that are no plain name
        (`proof_before.plain_id`): never put on a line KOLONİ runs unasked - said once."""
        odd = [one for one in ids if not proof_before.plain_id(one)]
        if odd:
            self._said_once(
                held,
                proof.row(
                    "before",
                    "note",
                    UNUSUAL.format(ids=", ".join(one[:80] for one in odd[:3])),
                    command,
                ),
            )
        return odd

    @staticmethod
    def _said_once(held: "Proof", row: proof.Row) -> None:
        """A row of what is not this turn's: kept through the passes, said once."""
        if all(one["text"] != row["text"] for one in held.rows):
            held.rows.append(row)

    def _may_rerun(self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun) -> bool:
        """Whether `run` may be run again - alone, or on the old code - with no card: at Full
        auto in a turn the user watches, or where it goes unasked (`_runs_unasked`: the user's
        own command; while the user is away, any but a line the Orchestrator named that is no
        ordinary work). A named line whose card was said yes to is not: no second card is raised
        for it."""
        how = self._may_run_tests(ctx, run)
        return (
            how == "run" or how == "ask" and (self._full_auto(ctx) or self._runs_unasked(ctx, run))
        )

    async def _run_aside(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, place=None
    ) -> tuple[proof.Row, str] | None:
        """One more of KOLONİ's runs - alone, or on the old code (`place`) - on the leave its whole
        run had (`_may_rerun`: no card); None where it may not run."""
        how = self._may_run_tests(ctx, run)
        if how not in ("run", "ask"):
            return None
        held.yes.setdefault(run.cwd, set()).add(run.command.strip())
        held.place = place
        try:
            return await self._run_tests(ctx, run, how, held, None)
        finally:
            held.place = None

    @asynccontextmanager
    async def _throwaway_copy(self: "AgentRunner", ctx: Ctx):
        """The work as it was before the turn: a copy of where the Orchestrator works, made as a
        sub-agent's is, each file the turn changed written back to its first `before` (none:
        removed). Yields its workspace (None: none could be made); dropped after,
        whatever happens, through the copies' own removal path (its links let go of first)."""
        name = f"before-{uuid.uuid4().hex[:12]}"
        root = self.settings.runtime_root
        made = None
        try:
            made = await asyncio.to_thread(copies.make, self._ws(ctx).root, root, name)
            with self._factory() as session:  # (run_checks' scope too: work taken in, S2)
                kept = proof._kept(session, ctx.run_id, self._scope_of(ctx))
            for path, rows in kept.items():
                if (place := made.here(path)) is None:
                    continue
                before = rows[0].before_content
                if before is None:
                    place.unlink(missing_ok=True)
                else:  # (its bytes as on record: no newline of the platform's put in)
                    # shortcut: only text is on record - a binary file changed off it stays as
                    # it is now (by a command: `failing_before` says no old code; by a CLI's own
                    # file tool: not seen). Keep the look's
                    # `made` per turn if one is met.
                    place.parent.mkdir(parents=True, exist_ok=True)
                    place.write_bytes(before.encode("utf-8"))
        except Exception as exc:  # (no old code to run on: said as no "before")
            log.warning("run %s: no copy of the old code: %r", ctx.run_id, exc)
            if made is not None:
                await self._drop_throwaway(name)
            yield None
            return
        try:
            yield made.workspace()
        finally:
            await self._drop_throwaway(name)

    async def _drop_throwaway(self: "AgentRunner", name: str) -> None:
        """Forget a throwaway copy and remove it from the disk (a failure to remove it is
        ignored)."""
        root = self.settings.runtime_root
        copies.forget(root, name)
        with suppress(OSError):
            await asyncio.to_thread(copies.remove, root, name)

    def _changed_by_command(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether a command of this turn (not a test run, not a mere read, not KOLONİ's) may
        have changed the project: what it changed is not on record - no "before"."""
        with self._factory() as session:
            mine = ledger.calls_named(proof.PROOF_CALL)
            lines = session.scalars(
                select(Command.command).where(
                    Command.run_id == ctx.run_id,
                    Command.status == "exited",
                    Command.tool_call_id.not_in(mine),
                )
            ).all()
        return any(ledger.read_test(line) is None and not only_reads(line) for line in lines)

    def _new_tests(self: "AgentRunner", session, ctx: Ctx) -> list[str]:
        """The test files the turn made new and did not delete again."""
        made = [
            path
            for path, rows in proof._kept(session, ctx.run_id, self._scope_of(ctx)).items()
            if rows[0].before_content is None and rows[-1].kind != "delete"
        ]
        return proof_before.new_tests(made)

    def _scope_of(self: "AgentRunner", ctx: Ctx) -> tuple[str, ...]:
        """The other turns whose work this pass checks (`Proof.also`: run_checks' scope)."""
        held = self._proofs.get(ctx.run_id)
        return held.also if held is not None else ()

    @staticmethod
    def _chats_of(session, project):
        """A query for the ids of the project's chats."""
        from app.db.models import Conversation

        return select(Conversation.id).where(Conversation.project_id == project.id)

    def _note_flaky(self: "AgentRunner", ctx: Ctx, test: str) -> None:
        """A flaky test in the project's memory, KOLONİ's note: how often it was seen so."""
        subject = f"flaky test: {test}"[:80]
        try:
            with self._factory() as session:
                project = self._project(session, ctx.cid)
                if project is None:
                    return
                about, key = memory.check_about(subject)
                older = session.scalar(
                    select(Memory.text).where(
                        Memory.project_id == project.id,
                        Memory.about_key == key,
                        Memory.status == "active",
                    )
                )
                seen = int(found.group(1)) + 1 if older and (found := _SEEN.search(older)) else 1
                memory.keep_note(
                    session,
                    project.id,
                    memory.Asked(
                        FLAKY_NOTE.format(date=now().strftime("%d %b %Y"), n=seen),
                        about,
                        key,
                        None,
                        None,
                        None,
                        False,
                    ),
                    agent_id=None,
                    run_id=ctx.run_id,
                    conversation_id=ctx.cid,
                    source=None,
                    checked_how=None,
                    noted_by={"provider_name": "KOLONİ", "model_id": None},
                )
                session.commit()
        except Exception as exc:  # (a note of KOLONİ's fails nothing)
            log.warning("run %s: the flaky test not noted: %r", ctx.run_id, exc)
