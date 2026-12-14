"""A Reviewer's commands - `ReviewMixin`. A built-in Reviewer or Security reviewer an agent opens
(`_runs_held`: its role has no tool that writes a file) gets run_command held to what only reads and
the project's approved test commands exactly as set (`_review_runs`): any other command is refused,
said to it, and never put on a card. Where it works in a working copy (a team lead's worktree),
what such a command writes there is put back after it (`_look_kept`)."""

import asyncio
import contextlib
import json
import logging
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.checked import ledger, proof, test_found
from app.db.models import Command, Run
from app.shell.commands import (
    is_exactly,
    names_secret,
    search_reason,
    standing_asked,
    with_cwd,
)
from app.shell.git_looks import git_held_back
from app.shell.review_reads import RG_REFUSED, reviewer_reads, rg_refused
from app.teams.roles import DIAGRAM, WRITE, builtin_name, effective_tools
from app.toolbox.tools import PlannedCommand, ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

REVIEWERS = ("Reviewer", "Security reviewer")
# What a Reviewer's command wrote in the copy that could not be put back (`_look_untrace`).
LEFT_IN_COPY = "\n\nKOLONİ could not put back what this command wrote in the copy: {paths}"
# (how long a Reviewer's command waits for KOLONİ's own test run in its copy to end - `_look_kept`)
LOOK_WAIT = 30.0
COPY_BUSY = (
    "not run: the copy is busy with KOLONİ's own test run - read the files, or run it again "
    "in a while"
)
# Its command: one that only reads, or the project's approved test command exactly; any other is
# refused, said to it, and never put on a card.
REVIEW_RUNS = "run_command"
NOT_RUN_FOR_REVIEW = (
    "{command} is not available: a Reviewer runs only a command that only reads, or a test "
    "command of the project's exactly as approved or as run_checks ran it in this chat, in its "
    "folder - {tests}. To look for text or files, use your search, read_file and list_dir tools"
)
# ...and a git read beside a secret (`git_looks.git_secret`: tracked, in history, or in a folder
# with no .git of its own): said why, by the file's name only.
GIT_SECRET = "{command} is not available: {why} - git would print its lines. {hint}"
# Its way out (G19): where the line names a branch whose work waits in a worktree in the project,
# that folder - read_file reads its files there (a Reviewer's read_file reads the project's tree,
# where the work is not); else the project's files.
READ_THERE = "{branch}'s files are in its worktree: read them with read_file under {folder}/."
READ_HERE = "Read the changed files with read_file instead."
GIT_UNSAID = (
    "{command} is not available: git could not say which files it tracks here, and a git read "
    "could print a secret's lines. {hint}"
)
ASKED_FOR_REVIEW = "{command} is not available: a Reviewer is never asked about ({why})"


class ReviewMixin:
    """What keeps a Reviewer's commands to reading and the approved tests."""

    @contextlib.asynccontextmanager
    async def _look_kept(self: "AgentRunner", ctx: Ctx, review: bool):
        """Around a command: for a Reviewer's (`review`) in the copy of the work it reads (its
        opener's, `_ws`), what it writes there is put back after it, in that copy's one window at a
        time (`_copy_lock`: another such command, KOLONİ's own test run); yields the list that
        what could not be put back is said into. The window is waited for at most `LOOK_WAIT`
        seconds, and a command that cannot have it is refused (`COPY_BUSY`). In the project (no
        copy) what it writes stays, as any agent's command's."""
        opener = self._ctxs.get(ctx.parent_id or "") if review else None
        copy = self._copies.get(self._works_in(opener) or "") if opener is not None else None
        said: list[str] = []
        if copy is None:
            yield said
            return
        lock = self._copy_lock(copy)
        try:
            await asyncio.wait_for(lock.acquire(), LOOK_WAIT)
        except TimeoutError:
            raise ToolError(COPY_BUSY) from None
        try:
            trace = await self._look_trace(copy)
            try:
                yield said
            finally:
                said.append(await self._look_untrace(ctx, trace))
        finally:
            lock.release()

    @staticmethod
    async def _look_trace(copy) -> tuple:
        """The copy as it is before a Reviewer's command, for `_look_untrace`. A copy that cannot
        be read first: the command is not run (ToolError) - never one whose writes could not be
        put back."""
        try:
            was, kept = await asyncio.to_thread(
                lambda: copy.snapshot([path for path, _kind, _state in copy.changes()])
            )
        except OSError as exc:
            raise ToolError(
                f"not run: KOLONİ could not read the copy it runs in first ({exc})"
            ) from None
        return copy, was, kept

    async def _look_untrace(self: "AgentRunner", ctx: Ctx, trace: tuple) -> str:
        """Put back what one command of a Reviewer wrote in the copy (a report, a cache): it is
        not the work, and is never taken in. Returns a sentence naming at most five paths that
        could not be put back, "" where all were."""
        copy, was, kept = trace
        try:
            touched = await asyncio.to_thread(copy.moved_since, was)
            failed = copy.put_back(touched, was, kept)
            if touched:
                copy.save()
        except OSError as exc:
            failed = [str(exc)]
        if not failed:
            return ""
        log.warning("run %s: a Reviewer's command left in the copy: %s", ctx.run_id, failed)
        return LEFT_IN_COPY.format(paths=", ".join(failed[:5]))

    def _unheld_for(self: "AgentRunner", agent_id: str, provider) -> bool:
        """Whether a Reviewer whose commands are held (`_review_commands`) would land, moved on, on
        a provider that works with tools of its own - one it is never moved onto."""
        return agent_id in self._review_commands and self._cannot_be_held(None, provider)

    def _runs_held(self: "AgentRunner", role, model, provider) -> bool:
        """Whether a spawn of `role` is a built-in Reviewer or Security reviewer (never a role of
        the user's own of that name) on a model KOLONİ holds to its tools (`_cannot_be_held`): then
        its commands are judged by `_review_runs`. Not where the user gave the role a tool that
        writes a file: it is then an agent that writes, as any."""
        return (
            role.builtin
            and builtin_name(role) in REVIEWERS
            and not any(tool in role.tools for tool in (*WRITE, *DIAGRAM))
            and not self._cannot_be_held(model, provider)
        )

    def _review_refuses(self: "AgentRunner", ctx: Ctx, tool: str) -> None:
        """A plan's candidate calls only what it may (`candidates_plans.refuses`): any other tool
        is refused by raising ToolError. Calls of any other agent pass."""
        if refused := candidates_plans.refuses(self, ctx, tool):  # (a plan's candidate)
            raise ToolError(refused)

    async def _review_runs(
        self: "AgentRunner", ctx: Ctx, root: Path, planned: PlannedCommand
    ) -> bool:
        """A command of a Reviewer (`_review_commands`): True where it runs, unasked; else refused
        by raising. It runs only where it only reads (`reviewer_reads`: `reads_here` - git's only at
        the folder's root, where git tracks no secret, else said so, `_tracked_refused` -, a search
        kept to the folder, a read piped into stages that only pick from its text) or is one of the
        project's test commands to the letter, in its folder (`_approved_tests`) - and stops by
        itself and is asked at no level (`_asked_anyway`). The refusal names the approved test
        commands, so it can run one. Neither the check of the user's own words nor Full auto's judge
        is asked: neither a read nor such a test line looks harmful."""
        command, cwd = planned.command, planned.cwd_rel
        if planned.keep_running:
            raise ToolError(ASKED_FOR_REVIEW.format(command=command, why="it would keep running"))
        if not await asyncio.to_thread(reviewer_reads, command, root, cwd):
            # (only a line `is_exactly` lets through is named: another would be refused again)
            approved = [
                (line, folder)
                for line, folder in await self._approved_tests(ctx)
                if is_exactly(line, line)
            ]
            key = test_found.folder_key(cwd)
            if not any(
                command == line and test_found.folder_key(folder) == key
                for line, folder in approved
            ):
                await self._tracked_refused(root, command, cwd)
                if why := await asyncio.to_thread(rg_refused, command, root, cwd):
                    raise ToolError(RG_REFUSED.format(command=command, why=why))
                tests = (
                    "; ".join(
                        f"{json.dumps(line, ensure_ascii=False)} in {folder}"
                        for line, folder in approved
                    )
                    or "none is set"
                )
                raise ToolError(
                    NOT_RUN_FOR_REVIEW.format(command=command, tests=f"approved: {tests}")
                )
        # What `CommandRunner.run` asks at every level is never asked for it: refused.
        self._never_asked(True, command, await self._asked_anyway(root, command, cwd))
        return True

    @staticmethod
    async def _tracked_refused(root: Path, command: str, cwd: str) -> None:
        """A git read refused only for a secret git tracks there (`git_looks.git_held_back`):
        refused saying so, and where the files it wants are (`_read_where`), by raising ToolError.
        Nothing for any other line."""
        held = await asyncio.to_thread(git_held_back, command, root, cwd == ".", cwd)
        if held is not None:
            hint = await asyncio.to_thread(_read_where, root, command)
            raise ToolError(
                (GIT_SECRET if held else GIT_UNSAID).format(command=command, why=held, hint=hint)
            )

    @staticmethod
    async def _asked_anyway(root: Path, command: str, cwd: str) -> str:
        """Why `CommandRunner.run` asks this command at every level, judged with its folder: a
        secret file named, a standing file (AGENTS.md, .koloni/: read_file reads them), or a search
        of a folder that holds a secret - "" for none."""
        judged = with_cwd(command, cwd)
        standing = standing_asked(judged)
        return (
            "it names a secret file"
            if names_secret(judged)
            else f"it names {standing} - read it with read_file"
            if standing
            else await asyncio.to_thread(search_reason, command, root, cwd)
        )

    @staticmethod
    def _never_asked(review: bool, command: str, why: str) -> None:
        """A Reviewer is never put on a card: where `review` is set, one of its commands that
        would be asked at every level (`why`: web off, a branch's, a shared install's or a night's
        reason, or what `_asked_anyway` finds) is refused by raising ToolError. Nothing where `why`
        is empty."""
        if review and why:
            raise ToolError(ASKED_FOR_REVIEW.format(command=command, why=why))

    async def _approved_tests(self: "AgentRunner", ctx: Ctx) -> list[tuple[str, str]]:
        """The project's test commands a Reviewer may run, as (line, folder): of its one list
        (`proof.test_runs`, "own"), the user's own - their part tests on the map, and the CI lines
        they approved beside them - and one the Orchestrator named that run_checks ran in this
        chat (its card passed, or Full auto's judge: `_checks_ran`)."""
        runs = await asyncio.to_thread(self._test_runs, ctx, None, None, "own")
        ran = await asyncio.to_thread(self._checks_ran, ctx.cid)
        return [
            (run.command, run.cwd)
            for run in runs
            if run.yours or (run.command, test_found.folder_key(run.cwd)) in ran
        ]

    def _checks_ran(self: "AgentRunner", cid: str) -> set[tuple[str, str]]:
        """The test lines KOLONİ's checks ran in a chat (`proof.PROOF_CALL`'s commands that ran),
        each with its folder's key."""
        with self._factory() as session:
            rows = session.execute(
                select(Command.command, Command.cwd)
                .join(Run, Run.id == Command.run_id)
                .where(
                    Run.conversation_id == cid,
                    Command.status == "exited",
                    Command.tool_call_id.in_(ledger.calls_named(proof.PROOF_CALL)),
                )
            ).all()
        return {(line, test_found.folder_key(cwd or ".")) for line, cwd in rows}

    def _read_only(
        self: "AgentRunner",
        tools: list[str],
        caps: tuple[str, ...] | None,
        held: bool = False,
    ) -> list[str]:
        """The tools of a spawn. Where it is `held` (`_runs_held`: its role has no tool that writes
        a file): its role's tools and run_command (held to commands that only read and the
        approved tests, `_review_runs`), capped by `caps`. Any other spawn keeps `tools`."""
        if held:
            return effective_tools([*tools, REVIEW_RUNS], caps)
        return tools


def _read_where(root: Path, command: str) -> str:
    """`GIT_SECRET`'s way out: `READ_THERE` for the first branch the line names whose worktree is
    in the project (`git.where`'s, past the project's own), its folder from the project; else
    `READ_HERE`. Blocking."""
    from app import git

    seen = git.where(root) or {}
    top = Path(os.path.realpath(root))
    for one in (seen.get("worktrees") or [])[1:]:
        branch, path = one.get("branch"), str(one["path"])
        named = branch and re.search(rf"(?<![\w/-]){re.escape(branch)}(?![\w/-])", command)
        if not named or path.startswith(("\\\\", "//")):  # (a share is never looked up)
            continue
        place = Path(os.path.realpath(path))
        if place.is_relative_to(top) and place != top:
            return READ_THERE.format(branch=branch, folder=place.relative_to(top).as_posix())
    return READ_HERE
