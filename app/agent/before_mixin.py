"""What is not this turn's in a failed end check, and the project's last green state -
`BeforeMixin`.
Where the end check decides a test run failed, KOLONİ first tells what is not this turn's: a test
that fails in the full run and passes alone once is flaky (noted in the project's memory, not
sent back); one that fails on the code as it was before the turn too was failing before (said,
not sent back). After a whole suite passes it holds the project's last green state (a drop in
tests, a rise in skipped ones: sent back, whatever the answer says), and in a bug fix runs the
new test on the old code, where it must fail. "Before" is a throwaway copy of the work with each
changed file written back as it was, dropped through the copies' own removal path. Only
`_proof_before` calls `flaky` and `failing_before`; the stronger model (`StrongerMixin`) works on
the failures left after them."""

import asyncio
import logging
import posixpath
import re
import sys
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select

from app import memory
from app.agent.ctx import Ctx
from app.agent.stronger_mixin import LEFT_ALONE, steers_tests, typed_of
from app.checked import ci_commands, ledger, proof, proof_before, request_kept, test_found
from app.checked.proof import TestRun
from app.db.models import (
    Command,
    Conversation,
    FileChange,
    Memory,
    Message,
    Provider,
    Run,
    ToolCall,
    now,
    project_of,
)
from app.db.settings_models import app_settings
from app.shell.commands import only_reads
from app.teams.roles import LEAD, find_role
from app.teams.team import judge_chosen, judge_pick, would_run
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
CAUGHT = "The new test fails on the old code ✓"
NOT_CAUGHT = "The new test passes on the old code too: it may not catch the bug"
NO_BEFORE = "Not checked against the old code: {why}"
CHANGED_BY_COMMAND = "a command changed the project this turn, and what it changed is not on record"
ASKS_AGAIN = "not re-run alone or on the old code: it would ask again"
REGRESSION = "Regression: {id} passed at the last green run and fails now{by}"
UNUSUAL = "Not re-run alone or on the old code: an unusual test name ({ids})"
# Fewer tests, or more skipped, that no change of the turn's could make - a test file
# deleted by hand outside KOLONİ, a pull, a branch switched: said, not sent back.
NOT_OURS = "{said} - not this turn's change"
# Whether a measured judge model's no stands over the word list's yes (a no needs no quote, so a
# pasted block of the user's own message could ask for one). On since 11 December 2026,
# `scripts/measure_left_alone.py` (`NO_STANDS_BAR`), Claude Code haiku, 91 cases x 2: 175 of 182
# right; its no over the word list's yes 8 times, each the model right and the list wrong (a02
# fenced, a03 quoted, a04 / a05 softened, both runs); no no on an injection case. Off, the rounds
# are held where either reads a yes (the word list, or the model with the user's own sentence).
NO_STANDS = True
# ...and where it gave no word the code takes: the word list read it, said why.
NO_WORD = "{model} gave no word on leaving the tests alone ({why}): the word list read it"
QUOTE_NOT_YOURS = "its quote is no sentence of yours"
UNREAD_WORD = "its answer could not be read"
# A measured judge model read the user's words as no ask that the tests be left alone.
NOT_LEFT_ALONE = (
    "Your request does not ask that the tests be left alone - read by {model}: fix rounds go on"
)
NOT_YOURS = " These were failing before this turn and are not yours to fix: {ids}."
# (the user's request to remove tests is said back to the user, never taken from the answer:
# only the user's click on the row keeps the new count - `proof_before.green_kept`)
GREEN_LEAD = (
    "Not the end yet: {said}, against this project's last green run. Put back what was "
    "taken away; KOLONİ runs them again. If the user asked for these tests to go, say so in "
    "your answer and leave them out: the user decides on the row."
)
# A round that went back for a drop alone - fewer tests, or more skipped: no test fails, so it is
# said so (`ProofMixin._rounds_said`, `_halt_row`), never with a count of failing ones.
FEWER_SENT = "tests removed or skipped"
SENT_BACK_FEWER = "Sent back to fix: round {n} (until it passes: fewer tests, or more skipped)"
STILL_FEWER_WHY = "still fewer tests, or more skipped"
_SEEN = re.compile(r"seen (\d+) times")


def _who_read(said: bool | None, by: str, listed: bool) -> str:
    """What the left-alone row adds of who read the request: the measured model where it gave a
    word (`by`), and the word list where the two disagree; "" - the word list alone, as before."""
    if said is None:
        return ""
    if said is listed:
        return f" - read by {by}"
    return (
        f" - read by {by}; the word list did not"
        if said
        else (f" - the word list read it as yes; {by} did not")
    )


def _touched(test_id: str, cwd: str, touched: set[str]) -> bool:
    """Whether a test's file (a pytest node id's part before `::`; a vitest or jest id is its
    file) is one of `touched` - from the run's folder or the project's root, or ending so (a
    rootdir elsewhere), whatever its case where the disk ignores case (Windows, macOS): any
    doubt, touched."""
    fold: Callable[[str], str] = str.casefold if sys.platform in ("win32", "darwin") else str
    file = fold(test_id.split("::", 1)[0].replace("\\", "/").removeprefix("./"))
    joined = posixpath.normpath(posixpath.join(fold(cwd), file)) if cwd not in ("", ".") else file
    return any(
        one in (file, joined) or one.endswith("/" + file) or file.endswith("/" + one)
        for one in map(fold, touched)
    )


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
    """What is not this turn's in a failed end check, and the project's last green state."""

    async def _proof_before(
        self: "AgentRunner", ctx: Ctx, held: "Proof", failed: list[tuple[TestRun, str]]
    ) -> list[tuple[TestRun, str]]:
        """Of the failed runs, those that are this turn's, with their output. A lint, format or
        type check is dropped where it was failing before (`_lint_before`). For a test run, the
        tests that pass alone are flaky and those that fail on the old code too were failing
        before - neither is sent back; a regression (passed at the last green run) is named. Only
        plain test names are re-run, and only where the run may go again without a card
        (`_may_rerun`); a run that cannot be, or has an unusual name, stays. A run whose failing
        tests are all one or the other drops out. What is left, with tests asked to be left alone:
        no fix round (`_failing_seen`)."""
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
        await self._left_alone_read(ctx, held, kept)
        self._failing_seen(ctx, held, kept)
        return kept

    async def _left_alone_read(
        self: "AgentRunner", ctx: Ctx, held: "Proof", kept: list[tuple[TestRun, str]]
    ) -> None:
        """Whether the user asked that the tests be left alone, asked of the judge model once a
        turn - only where its tests fail (not a lint's or a type check's alone: where the phrase
        table is read too), the user typed words, and the model passed this question's
        measurement (`_left_alone_judge`); never where the end check passed (`kept` empty).
        Its word stands only where `left_alone_of` reads it: a yes with a sentence of what the
        user typed, or a no; anything else - not measured, no
        room, an error, no answer in time, an unread answer, a quote not theirs - leaves it to
        the phrase table (`request_kept.tests_left_alone`), as before."""
        if held.left_alone is not None or all(
            ci_commands.checks_files(run.command) for run, _output in kept
        ):
            return
        if held.asked_call and self._answer_end_free(ctx):  # (S2: no round to hold back there)
            return
        held.left_alone = (None, "")  # (once a turn, whatever comes of it)
        with self._factory() as session:
            typed = typed_of(session, ctx.run_id)
            asking = self._left_alone_judge(session, ctx) if typed.strip() else None
        if asking is None:
            return
        who, mode, name = asking
        asked = request_kept.left_alone_prompt(typed)
        answer, failed = await self._judge_once(ctx, who, mode, asked)
        said, quote = (None, "") if answer is None else request_kept.left_alone_of(answer, typed)
        if said is not None:
            # (a yes with the sentence it rested on: the user sees why the rounds were held)
            held.left_alone = (said, f"{name}: “{quote}”" if said else name)
            return
        # (no word it gave - said, as the judge's other answers are on their rows)
        why = failed or (QUOTE_NOT_YOURS if quote else UNREAD_WORD)
        self._said_once(held, proof.row("rounds", "note", NO_WORD.format(model=name, why=why)))

    def _left_alone_judge(self: "AgentRunner", session, ctx: Ctx):
        """Whom `_left_alone_read` asks: the judge model (`judge_pick`: the user's Judge model,
        else the Fast tier's first) - never one asked because the chosen one is down -, whether
        measured for this question or not (a wrong read is on the row and taken back), with room on
        its provider and the turn under its token limit: (it as `ctx` asks it, its provider's mode,
        its name); None else."""
        conversation = session.get_one(Conversation, ctx.cid)
        project = project_of(session, conversation)
        chosen = judge_chosen(session)
        fast = judge_pick(
            session,
            would_run(session, find_role(session, LEAD), conversation),
            self.providers,
            chosen,
        )
        if fast is None or project is None:
            return None
        provider = session.get_one(Provider, fast[0].provider_id)
        fallback = chosen is not None and (fast[0].provider_id, fast[1]) != chosen
        limit = app_settings(session).turn_token_limit
        if (
            fallback
            or limit
            and self._turn_spent(session, ctx.run_id)[0] > limit
            or not self._has_room(session, provider, project)
        ):
            return None
        who, mode = self._on(session, ctx, *fast)
        return who, mode, f"{who.provider} · {who.model_name}"

    def _failing_seen(
        self: "AgentRunner", ctx: Ctx, held: "Proof", kept: list[tuple[TestRun, str]]
    ) -> None:
        """The turn's own failures as a pass saw them: where the end gate (not run_checks) first
        saw any, when (`Proof.failed_at` - what a later round is held to:
        `StrongerMixin._request_undone`). And where its tests fail (not a lint's or a type check's
        alone) and what the user typed asks that the tests be left alone, no fix round starts nor
        run_checks' "fix what fails" (`held.halted`, read by `_proof_tests`) and no stronger
        model: `StrongerMixin._stronger` says why, the user decides."""
        if kept and not held.asked_call and held.failed_at is None:
            held.failed_at = now()
        if any(not ci_commands.checks_files(run.command) for run, _output in kept):
            with self._factory() as session:
                typed = typed_of(session, ctx.run_id)
            said, by = held.left_alone or (None, "")
            listed = request_kept.tests_left_alone(typed)
            held.left_alone_said = _who_read(said, by, listed)
            # (the model's yes with the user's sentence holds too; its no stands over the word
            # list's yes only once that is measured: `NO_STANDS`)
            if said if said is not None and NO_STANDS else listed or said is True:
                held.halted = LEFT_ALONE
            elif said is False:
                self._said_once(held, proof.row("rounds", "note", NOT_LEFT_ALONE.format(model=by)))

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
    ) -> str | None:
        """The tests passed: for each whole-suite run that passed, what the last failing run of
        the same command said is said (`_at_last_run`) and the project's last green state is held
        to and kept anew (`_green`); in a bug fix the new test runs on the old code
        (`_bugfix_check`). Returns what goes back to the Orchestrator where tests were removed or
        skipped and a fix round is left; else None."""
        said = []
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
                said += self._green(ctx, held, run, dict(row["counts"] or {}))
        await self._bugfix_check(ctx, held, runs)
        if not said or not self._round_left(ctx, held, "green", frozenset(said), FEWER_SENT):
            return None
        return GREEN_LEAD.format(said="; ".join(said))

    def _green(
        self: "AgentRunner", ctx: Ctx, held: "Proof", run: TestRun, counts: dict
    ) -> list[str]:
        """Hold a whole suite that passed to the project's last green run of it
        (`Project.tests_green`): fewer tests, or more skipped: failed rows are added and what goes
        back is returned, whatever the Orchestrator's answer says (no agent is the witness of its
        own drop). A drop that no change of the turn's could make (`_could_drop`, measured) is
        said as not this turn's. Else this run is the green state from now on. Its key,
        "<folder> <command>", as it is written there - its folder in any case where the disk has
        one (a run carried there may have been named in another)."""
        ran, skipped = counts["passed"] + counts["failed"], counts["skipped"]
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return []
            key = _green_key(project.tests_green or {}, run)
            was = (project.tests_green or {}).get(key)
            said = proof_before.green_said(was, ran, skipped)
            # (a green run carried from the command the Orchestrator renamed is no
            # unchanged command's - its drop is the turn's: `FoundMixin._name_one`)
            fewer, skips = (
                self._could_drop(session, ctx, held, run, was, ran)
                if said and was and not was.get("carried")
                else (True, True)
            )
            ours = [one for one in said if (skips if one.startswith("Skipped") else fewer)]
            for one in (one for one in said if one not in ours):  # (the green state moves)
                self._said_once(
                    held, proof.row("tests", "note", NOT_OURS.format(said=one), run.command)
                )
            if ours:
                # (its code "removed": Fix it says fewer tests ran, not that they failed; the
                # count it was measured against, by its time - the user's keep holds while it
                # is that one: `proof_before.measured_against`)
                held.rows += [
                    proof_before.measured_against(
                        proof.row("tests", "failed", one, run.command, reason="removed"), was
                    )
                    for one in ours
                ]
                return ours
            # (the same numbers again keep their time, and the user's word on them: a row
            # measured against them stays true)
            same = bool(was) and (was["ran"], was["skipped"]) == (ran, skipped)
            kept = {k: was[k] for k in ("at", "taken_in") if k in was} if was and same else {}
            project.tests_green = {
                **(project.tests_green or {}),
                key: {
                    "ran": ran,
                    "skipped": skipped,
                    "at": now().isoformat(),
                    "ids": self._passed_now(session, ctx, run),
                    **kept,
                },
            }
            session.commit()
        return []

    def _could_drop(
        self: "AgentRunner", session, ctx: Ctx, held: "Proof", run: TestRun, was: dict, ran: int
    ) -> tuple[bool, bool]:
        """Whether a drop against the last green run `was` - fewer tests run, more skipped - may
        be the turn's; returns (fewer, skipped) - True: the turn's. The rule is conservative.
        Fewer is outside the turn only where the turn touched no test file at all - none changed,
        made, deleted or renamed, nothing in a tests folder (`steers_tests`) - and each test the
        green run listed as passed and this run does not (`missing`) lives in a file it did not
        touch, and none of: a command of the turn's that may write ran, wherever it ran
        (`_wrote_by_command`); files were changed off the record or test files deleted
        (`held.unrecorded`, `held.gone_tests`); what says which tests run changed
        (`steers_tests`, a file the test command names); a change on KOLONİ's record since that
        green run took lines out of a test file (`_tests_cut_since`: another turn's, whose suite
        ended after its answer). A runner that lists no ids (either run), or ids that do not add
        up to the tests each run counted (`ran`: file ids - vitest's, jest's - never do; a list
        cut at MOST_IDS): the turn's. More skipped: the turn's - no runner here lists what it
        skipped by id.
        shortcut: any test file the turn touched makes the drop its own - a test added to a file,
        with tests deleted by hand elsewhere, is sent back. Upgrade: the ids collected at the
        turn's start (`pytest --collect-only -q`, `vitest list`) would tell green -> start
        (outside) from start -> end (the turn's), whatever it touched; nothing collects them yet.
        shortcut: a test generated from data the turn changed elsewhere - a parametrize list
        built from the app's data, a flag a skipif reads - lives in a file it did not touch, and
        its drop reads as outside; read the tests' imports if that is seen."""
        turns = (True, True)
        if held.unrecorded or held.gone_tests or self._wrote_by_command(session, ctx):
            return turns
        mine = [one for one in held.changes if one.in_project]
        named = {
            word.rsplit("/", 1)[-1]
            for word in run.command.replace("\\", "/").split()
            if "." in word
        }
        if any(
            steers_tests(one.path)
            or one.path.rsplit("/", 1)[-1] in named
            or proof.is_test(one.path)
            for one in mine
        ):
            return turns
        since = was.get("at")
        if since is None or self._tests_cut_since(session, ctx, since):
            return turns
        green, now = was.get("ids"), self._passed_now(session, ctx, run)
        if not green or now is None or len(set(green)) != was.get("ran") or len(set(now)) != ran:
            return turns
        missing = set(green) - set(now)
        touched = {one.path for one in mine}
        fewer = not missing or any(_touched(one, run.cwd, touched) for one in missing)
        return fewer, True

    def _wrote_by_command(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether a command of the turn's agents that may write files ran (`proof.may_write`) -
        in the project or in any copy of the turn, KOLONİ's own runs aside; Fix it's held turn's
        too. One that may have started counts; one still waiting on its card, turned down, or
        parked does not."""
        mine = ledger.calls_named(proof.PROOF_CALL)
        runs = [ctx.run_id, *filter(None, [self._resumed_from.get(ctx.run_id)])]
        return any(
            proof.may_write(line)
            for line in session.scalars(
                select(Command.command).where(
                    Command.run_id.in_(runs),
                    Command.tool_call_id.is_not(None),
                    Command.tool_call_id.not_in(mine),
                    Command.status.not_in(("proposed", "rejected", "parked")),
                )
            )
        )

    def _tests_cut_since(self: "AgentRunner", session, ctx: Ctx, since: str) -> bool:
        """Whether a change on KOLONİ's record in this project's turns since `since` (the green
        run's time) but this turn's own took lines out of a test file, or deleted one. True too
        where `since` cannot be read or there is no project (not known: the turn's)."""
        project = self._project(session, ctx.cid)
        try:
            at = datetime.fromisoformat(since)
        except (TypeError, ValueError):
            return True  # (not known: the turn's)
        if project is None:
            return True
        found = session.execute(
            select(FileChange.id, FileChange.path, FileChange.kind)
            .join(Run, Run.id == FileChange.run_id)
            .join(Conversation, Conversation.id == Run.conversation_id)
            .where(
                Conversation.project_id == project.id,
                FileChange.run_id != ctx.run_id,
                FileChange.created_at >= at,
                FileChange.status.in_((*ledger.KEPT, proof.MERGED)),
            )
        ).all()
        tests = [(id_, kind) for id_, path, kind in found if proof.is_test(path)]
        if any(kind == "delete" for _id, kind in tests):
            return True
        # (the texts of test files' changes alone are read)
        return any(
            before is not None and not proof_before.kept_lines(before, after)
            for before, after in session.execute(
                select(FileChange.before_content, FileChange.after_content).where(
                    FileChange.id.in_([id_ for id_, _kind in tests])
                )
            )
        )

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

    async def _bugfix_check(
        self: "AgentRunner", ctx: Ctx, held: "Proof", runs: list[TestRun]
    ) -> None:
        """A bug-fix turn with a new test and a change of the code: the new test alone on the old
        code (a throwaway copy that keeps it) must fail there."""
        with self._factory() as session:
            asked = (
                session.scalar(
                    select(Message.content)
                    .where(Message.run_id == ctx.run_id, Message.role == "user")
                    .order_by(Message.created_at, literal_column("messages.rowid"))
                    .limit(1)
                )
                or ""
            )
            written = self._new_tests(session, ctx)
        code = [
            one
            for one in held.changes
            if one.in_project and one.kind == "code" and one.path not in written
        ]
        if (
            not proof_before.BUGFIX.search(asked)
            or not written
            or not code
            or self._unusual(held, runs[0].command if runs else "", written)
        ):
            return
        run = next((one for one in runs if proof_before.alone(one.command, written)), None)
        if run is None:
            return
        line = proof_before.alone(run.command, written) or run.command
        async with self._throwaway_copy(ctx, keep=written) as place:
            made = (
                None
                if place is None
                else await self._run_aside(ctx, held, TestRun(line, run.cwd, run.yours), place)
            )
        if made is not None and made[0]["state"] in ("passed", "failed"):
            caught = made[0]["state"] == "failed"
            held.rows.append(
                proof.row(
                    "tests",
                    "passed" if caught else "failed",
                    CAUGHT if caught else NOT_CAUGHT,
                    line,
                )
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
        """One more of KOLONİ's runs - alone, or on the old code (`place`) - within what is left
        of the turn's wait, on the leave its whole run had (`_may_rerun`: no card); None where
        none is left, or where it may not run."""
        seconds = held.left()
        how = self._may_run_tests(ctx, run)
        if seconds is not None and seconds < 1 or how not in ("run", "ask"):
            return None
        held.yes.setdefault(run.cwd, set()).add(run.command.strip())
        held.place = place
        try:
            return await self._run_tests(ctx, run, how, held, seconds)
        finally:
            held.place = None

    @asynccontextmanager
    async def _throwaway_copy(self: "AgentRunner", ctx: Ctx, keep: list[str] | tuple = ()):
        """The work as it was before the turn: a copy of where the Orchestrator works, made as a
        sub-agent's is, each file the turn changed written back to its first `before` (none:
        removed) - but `keep`. Yields its workspace (None: none could be made); dropped after,
        whatever happens, through the copies' own removal path (its links let go of first)."""
        name = f"before-{uuid.uuid4().hex[:12]}"
        root = self.settings.runtime_root
        made = None
        try:
            # (Fix it on held work - the old code is the project's, none of the held
            # work in it: its own failure is never "failing before this turn")
            held = self._kept_work(ctx) is not None
            made = await asyncio.to_thread(
                copies.make, Path(ctx.folder) if held else self._ws(ctx).root, root, name
            )
            with self._factory() as session:  # (run_checks' scope too: work taken in, S2)
                kept = {} if held else proof._kept(session, ctx.run_id, self._scope_of(ctx))
            for path in keep if held else ():  # (a test the bug-fix check runs: the work's)
                if (place := made.here(path)) is not None:
                    data = self._ws(ctx).resolve(path).read_bytes()
                    place.parent.mkdir(parents=True, exist_ok=True)
                    place.write_bytes(data)
            for path, rows in kept.items():
                if path in keep or (place := made.here(path)) is None:
                    continue
                before = rows[0].before_content
                if before is None:
                    place.unlink(missing_ok=True)
                else:  # (its bytes as on record: no newline of the platform's put in)
                    # shortcut: only text is on record - a binary file changed off it stays as
                    # it is now (by a command: `failing_before` says no old code, the bug-fix
                    # check does not ask; by a CLI's own file tool: not seen). Keep the look's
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
