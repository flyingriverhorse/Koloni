"""try_changes_together (0.1.11): before the user's Take in, the Orchestrator tries whether the work
two or more of its agents left waiting - each in its own working copy, on its Take in card or kept
for the user - also works together. Their changes go into a temporary copy of the project in the
order it gives (`together.tried`), the project's own test commands run there as run_checks runs them
(the user's, or the one KOLONİ saved: never a guess), one check of the turn's at a time
(`_readying`) and one run of KOLONİ's at a time on the machine (`_run_tests`' slot), and the copy
is removed whatever happens - a failure, the turn's Stop. Nothing of the project or of an agent's
copy is written. `TogetherMixin`, offered and called beside the Orchestrator's other tools
(`LeadToolsMixin`).

Offered to the Orchestrator of an API model only while two or more of its agents' work waits and
the project has a test command of its own: unlike run_checks it comes and goes within a turn, and
the tools a step is sent change with it (the prompt cache's prefix too) - as asked (28 Nov).
A CLI's tools are fixed at its start: none is offered it.

shortcut: a branch agent's work on its "Merge into" card goes in by the branch's merge, not file by
file, and a branch opened again is checked out at its tip - what it committed before is not in its
files: such an agent is refused, plainly. A branch agent's copy kept for the user is taken in file
by file, and is meant to be tried so (loaded as its Take in loads it - not tried by a test yet).
Work left on a branch alone, with no copy, is no work waiting here. Try a branch by its merge if
that is asked for.
"""

import asyncio
import contextlib
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import and_, distinct, func, or_, select

from app.agent import together
from app.agent.ctx import Ctx, _through_stops
from app.agent.merge import _as_branch, _kept_as, _kept_branch
from app.agent.proof_mixin import TESTS_TAIL_CHARS, Proof
from app.agent.words import AGENT_TERMINAL, TESTS_TAIL_LINES
from app.checked import checks_now, failures, proof, test_found
from app.checked.proof import Row, TestRun
from app.db.models import Agent, Conversation, Merge, Project
from app.shell.commands import rules_here
from app.teams.team import quoted
from app.toolbox.tools import ToolError
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# An agent's work waiting for Take in: on its card, or kept in its copy (as `status_now._kept`).
WAITING = or_(
    Merge.status == "pending", and_(Merge.status == "interrupted", Merge.kept_in.is_not(None))
)
NOT_HERE = (
    "try_changes_together is the Orchestrator's, at its own work in a project with a test command "
    "of its own, while the work of two or more of its agents waits for Take in"
)
AGENTS = (
    "agents: two or more of this turn's agents whose work waits for Take in, each once, by name"
)
UNKNOWN = "{name} is not an agent of this turn: name one you opened, as spawn_agent's answer did"
AT_WORK = "{name} is still at work: try its work once it has ended"
NOTHING = "{name} has no work waiting for Take in: none on its card, nor kept in its copy"
ON_A_BRANCH = (
    "{name}'s work is on its branch {branch}, which goes in by the branch's merge, not file by "
    "file: it is not tried here"
)
UNREAD = "{name}'s kept copy could not be read: {why}"
TWO_WAY = "{name}'s kept copy does not say what it was made from: none of it can be merged"
CHECKS_GOING = (
    "KOLONİ's checks run in this turn now (run_checks, or Ready for you's): call "
    "try_changes_together again once they end"
)
TOO_BIG = "the project is too big for a copy"


class TogetherMixin:
    def _together_offered(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether try_changes_together is this agent's now: the Orchestrator of an API model at its
        own work in a project, with commands, not a side of a comparison - while two or more of its
        turn's agents' work waits for Take in and the project has a test command of its own (its
        records alone are read: no map is made, no model asked)."""
        if not (
            self._background_offered(ctx)
            and ctx.root
            and "run_command" in ctx.tools
            and ctx.run_id not in self._sides
        ):
            return False
        with self._factory() as session:
            waiting = session.scalar(
                select(func.count(distinct(Merge.agent_id)))
                .join(Agent, Agent.id == Merge.agent_id)
                .where(Merge.run_id == ctx.run_id, Agent.depth > 0, WAITING)
            )
            project = self._project(session, ctx.cid)
            return (waiting or 0) >= 2 and project is not None and _has_tests(project)

    async def _try_together(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """try_changes_together: the named agents' work tried together, and its answer. Refused
        with why: where it is not offered, for fewer than two agents or one named twice, one not of
        this turn, still at work, with no work waiting, or on a branch's card - and while KOLONİ's
        checks of the turn run (none starts inside this one)."""
        if not self._together_offered(ctx):
            raise ToolError(NOT_HERE)
        named = args.get("agents")
        if not isinstance(named, list) or not all(isinstance(one, str) for one in named):
            raise ToolError(AGENTS)
        named = [" ".join(one.split()) for one in named]
        if len(named) < 2 or len(set(named)) != len(named) or "" in named:
            raise ToolError(AGENTS)
        line = await self._together_line(ctx, named)
        if ctx.run_id in self._readying:  # (nothing awaited from here to the add)
            raise ToolError(CHECKS_GOING)
        self._readying.add(ctx.run_id)
        try:
            return await self._together_tried(ctx, line)
        finally:
            self._readying.discard(ctx.run_id)

    async def _together_line(
        self: "AgentRunner", ctx: Ctx, named: list[str]
    ) -> list[tuple[str, copies.Copy]]:
        """Each named agent of this turn, by its name or id, with the copy its waiting work is in:
        the live one on its Take in card (`_copies`), or the one kept for the user, loaded as Take
        in loads it (`_decide_kept`) - in the order given. ToolError: as `_try_together` says."""
        runtime, found, seen = self.settings.runtime_root, [], set()
        with self._factory() as session:
            for name in named:
                agent = session.scalar(
                    select(Agent)
                    .where(
                        Agent.run_id == ctx.run_id,
                        Agent.depth > 0,
                        or_(Agent.name == name, Agent.id == name),
                    )
                    .limit(1)
                )
                if agent is None:
                    raise ToolError(UNKNOWN.format(name=quoted(name)))
                if agent.id in seen:  # (one agent named twice: by its name and its id)
                    raise ToolError(AGENTS)
                seen.add(agent.id)
                shown = agent.name or name
                if agent.status not in AGENT_TERMINAL:
                    raise ToolError(AT_WORK.format(name=shown))
                merge = session.scalar(
                    select(Merge)
                    .where(Merge.run_id == ctx.run_id, Merge.agent_id == agent.id, WAITING)
                    .order_by(Merge.created_at.desc())
                    .limit(1)
                )
                if merge is None:
                    raise ToolError(NOTHING.format(name=shown))
                if merge.status == "pending":
                    found.append((shown, self._copies.get(agent.id), None))
                    continue
                try:
                    held = copies.named(runtime, merge.kept_in or "")
                    place = copies.place(runtime, held)
                except ValueError:
                    raise ToolError(NOTHING.format(name=shown)) from None
                tree, recorded, part = _kept_as(session, agent.id, place)
                branch = _kept_branch(session, agent.id, place)
                found.append((shown, None, (held, tree, recorded, part, branch)))
        line = []
        for shown, live, kept in found:
            copy = live if kept is None else await self._together_kept(ctx, shown, kept)
            if copy is None:
                raise ToolError(NOTHING.format(name=shown))
            if live is not None and live.branch:
                raise ToolError(ON_A_BRANCH.format(name=shown, branch=live.branch))
            if copy.two_way:
                raise ToolError(TWO_WAY.format(name=shown))
            line.append((shown, copy))
        return line

    async def _together_kept(self: "AgentRunner", ctx: Ctx, shown: str, kept: tuple) -> copies.Copy:
        """An agent's copy kept for the user, read from disk in a thread as its Take in reads it."""
        held, tree, recorded, part, on_branch = kept
        runtime, root = self.settings.runtime_root, Path(ctx.root or "")
        try:
            loaded = await asyncio.to_thread(copies.kept, root, runtime, held, tree, recorded, part)
        except (OSError, ValueError) as exc:
            raise ToolError(UNREAD.format(name=shown, why=exc)) from None
        return _as_branch(loaded, on_branch)

    async def _together_tried(
        self: "AgentRunner", ctx: Ctx, line: list[tuple[str, copies.Copy]]
    ) -> str:
        """The temporary copy made and their work brought in, in a thread (`together.tried`); where
        nothing clashes, the project's tests run in it; and it removed in any case - after the
        thread is over, also on the turn's Stop (nothing is written after it is gone), and after
        what was killed in it is gone (`_together_gone`) - however many Stops come meanwhile."""
        name = f"together-{uuid.uuid4().hex[:12]}"
        job = asyncio.ensure_future(
            asyncio.to_thread(
                together.tried, line[0][1].project, self.settings.runtime_root, name, line
            )
        )
        try:
            try:
                made, brought = await asyncio.shield(job)
            except copies.TooBig:
                return together.answer(
                    checks_now.NOT_COMPLETE, [], [], note=together.NOT_TRIED.format(why=TOO_BIG)
                )
            except OSError as exc:
                why = together.NOT_TRIED.format(why=exc.strerror or exc)
                return together.answer(checks_now.NOT_COMPLETE, [], [], note=why)
            said = [(agent, got) for (agent, _copy), got in zip(line, brought, strict=True)]
            if any(got.clashes for got in brought):
                return together.answer(together.CONFLICT, said, [], note=together.NO_RUN)
            if none := together.unbrought(said):  # (its pass would say nothing of them)
                why = together.NONE_BROUGHT.format(names=" and ".join(none))
                return together.answer(checks_now.NOT_COMPLETE, said, [], note=why)
            rows, failed = await self._together_checks(ctx, made)
            if not rows:
                return together.answer(checks_now.NOT_COMPLETE, said, [], note=together.NO_TESTS)
            verdict = checks_now.verdict(
                rows, None, review=None, gone_tests=[], loosened=[], halted=None
            )
            if verdict != checks_now.RED:
                return together.answer(verdict, said, rows)
            # (as the end gate sends a failure back: what KOLONİ read of it, then its output's end)
            tail = "\n\n".join(
                "\n".join(output.rstrip().splitlines()[-TESTS_TAIL_LINES:]) for _c, output in failed
            ).replace("```", "'''")[-TESTS_TAIL_CHARS:]
            return together.answer(verdict, said, rows, tail, read=failures.said(failed))
        finally:
            await _through_stops(job)
            copies.forget(self.settings.runtime_root, name)  # (never taken for work kept, from now)
            made = None if job.cancelled() or job.exception() else job.result()[0]
            if await _through_stops(asyncio.ensure_future(self._together_gone(name, made))):
                raise asyncio.CancelledError  # (a Stop came while it went: the turn stops)

    async def _together_gone(self: "AgentRunner", name: str, made: copies.Copy | None) -> None:
        """The temporary copy deleted once what was killed in it is gone, as `_drop_copy` deletes a
        working copy: where a kill failed a process may still be at work there - it is left for
        the next start (`copies.clear`), forgotten already."""
        if made is not None:
            ending = self.commands.ending(made.workspace().root)
            over = await asyncio.gather(*ending, return_exceptions=True)
            if any(isinstance(one, BaseException) for one in over):
                return
        with contextlib.suppress(OSError, ValueError):
            await asyncio.to_thread(copies.remove, self.settings.runtime_root, name)

    async def _together_checks(
        self: "AgentRunner", ctx: Ctx, made: copies.Copy
    ) -> tuple[list[Row], list[tuple[str, str]]]:
        """The project's own test commands (`_together_runs`) run in the temporary copy, each as
        run_checks runs it (`_tests_of`'s way, no run on record standing for it: the work is
        another's): to its own limit, a saved command no Always rule covers on its card below Full
        auto, none while the user is away (`_runs_unasked`) - on a pass of its own (`Proof.place`:
        its runs on record aside, `ledger.ASIDE_CALL`), none of the turn's. Its user's "Stop this
        check" stops the run going and starts no more (`_together_held`). Their rows, and each
        failed run's command and output."""
        held, rows, failed = Proof(place=made.workspace()), [], []
        self._together_held[ctx.run_id] = held
        try:
            for run in await self._together_runs(ctx):
                how = self._may_run_tests(ctx, run)
                if held.stopped:
                    row, output = self._unrun(run)
                elif how in ("run", "ask"):
                    row, output = await self._run_tests(ctx, run, how, held, None)
                else:
                    why = proof.NOT_RUN.format(why=how)
                    row, output = proof.row("tests", "not_run", why, run.command, run.guessed), ""
                rows.append(row)
                if row["state"] == "failed":
                    failed.append((run.command, output))
        finally:
            self._together_held.pop(ctx.run_id, None)
        return rows, failed

    async def _together_runs(self: "AgentRunner", ctx: Ctx) -> list[TestRun]:
        """The project's own test commands, as `_runs_found` has them first: the one the user set
        for each part of the map, else the one KOLONİ saved for that folder - the user's own where
        an Always rule covers it. Never a guess, nor a model's look, nor the CI's lines."""
        found = await self._map_made(ctx, ctx.root or "")
        with self._factory() as session:
            project = self._project(session, ctx.cid)
            if project is None:
                return []
            off = proof.root_off(project)
            saved = {
                test_found.folder_key(folder): one
                for folder, one in (project.tests_found or {}).items()
                if not (off and test_found.folder_key(folder) == ".")
            }
            rules = [
                rule.prefix
                for rule in session.scalars(rules_here(session.get_one(Conversation, ctx.cid)))
            ]
            yours = [run for run in proof.test_runs(project, found) if run.yours]
        ran = {test_found.folder_key(run.cwd) for run in yours}
        return yours + [
            TestRun(one["command"], folder, test_found.saved_yours(one, rules), saved=True)
            for folder, one in saved.items()
            if folder not in ran and one.get("command")  # (slice 3a: not a "no tests")
        ]


def _has_tests(project: Project) -> bool:
    """Whether the project has a test command of its own on record: one the user set on its map,
    or one KOLONİ saved - not where the user said the whole project has none, nor the
    Orchestrator's "no tests" (slice 3a)."""
    off = proof.root_off(project)
    return any((project.test_commands or {}).values()) or any(
        one.get("command") and not (off and test_found.folder_key(folder) == ".")
        for folder, one in (project.tests_found or {}).items()
    )
