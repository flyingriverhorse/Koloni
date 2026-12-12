"""What `AgentRunner` does for a night's job while the user is away (`app.nights.away`): the
commands and questions a job parks for the morning, the places it is refused, its deadline, the
offer to go away, and the morning's Run of what the user decided - `AwayMixin`. Also
`branch_held`, which says whose work a switch of the project's branch would go under.
"""

import asyncio
import contextlib
import os
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.agent.away_branch_mixin import AwayBranchMixin
from app.agent.chain import STOP_IT_FIRST, busy_runs, outliving
from app.agent.ctx import Ctx, announce, to_its_end
from app.agent.risk_judge_mixin import (
    _agents,
    _digest,
    _no_local_code,
    named_files,
)
from app.agent.take_in_mixin import waiting_branch
from app.agent.words import AGENT_TERMINAL
from app.api.usage import over_budget
from app.db.away_models import Parked
from app.db.models import (
    Agent,
    AwayRun,
    BacklogTask,
    Command,
    Conversation,
    Merge,
    Message,
    Project,
    Run,
    ToolCall,
    now,
)
from app.llm.model_agy import AgyClient
from app.llm.model_cli import CliStepClient
from app.llm.model_native import ClaudeNativeClient, CopilotNativeClient
from app.llm.model_session import ClaudeSessionClient, CopilotSessionClient
from app.nights import away, away_branch, parked
from app.shapes.serialize import command_out, message_out, run_out
from app.shell.command_runner import HELD_BACK
from app.shell.commands import (
    harms,
    installs,
    reaches_shared_git,
    runs_another,
    switches_branch,
    with_cwd,
)
from app.shell.scratch_delete import scratch_delete_only
from app.teams.roles import LEAD, title_of
from app.todo import backlog
from app.toolbox.tools import ToolError
from app.workspace import Workspace, copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Go away, to the away chat's Lead at work (`away_now`).
AWAY_TOLD = (
    "KOLONİ: the user has gone away (Away): finish this turn deciding what you can "
    "yourself; a question of yours to them waits for their return, so ask none you can "
    "do without. Their To-do list is worked through after this turn."
)


def branch_held(
    session: Session,
    project_id: str,
    but_run: str | None = None,
    copies: bool = False,
    but_agent: str | None = None,
) -> tuple[str, str] | None:
    """Whose work a switch of the project's branch would go under: (who, why), the why a
    sentence saying what to wait for or do - an agent at work in a turn of the project that is
    not over (the deepest one; "a turn" where a turn is running with no agent at work), a Take in
    that waits, or a kept copy. None for none. `but_run`: a turn left out, the asking agent's
    own; there, with `copies`, an agent at work in a working copy of its own counts, and with
    `but_agent`, any agent but that one."""
    runs = (
        select(Run.id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project_id)
    )
    busy = runs.where(busy_runs(), Run.id != (but_run or ""))
    if late := outliving(session, Run.id.in_(busy)):  # (its answer ended: its Stop ends it)
        return late, STOP_IT_FIRST.format(name=late)
    whose_work = Agent.run_id.in_(busy)
    if copies:
        whose_work = or_(
            whose_work,
            and_(Agent.run_id == (but_run or ""), Agent.copy["state"].as_string() == "own"),
        )
    if but_agent:
        whose_work = or_(whose_work, and_(Agent.run_id == (but_run or ""), Agent.id != but_agent))
    found = session.execute(
        select(Agent.name, Agent.role_name)
        .where(whose_work, Agent.status.not_in(AGENT_TERMINAL))
        .order_by(Agent.depth.desc())
        .limit(1)
    ).first()
    if found or session.scalar(busy.limit(1)):
        whose = title_of(found.name or found.role_name) if found else "a turn"
        return whose, (
            f"{whose} is at work — wait for the turn to end"
            if found
            else "a turn of the project is running — wait for it to end"
        )
    # (Not a finished branch waiting on its card: its merge goes only into the branch it names
    # and says so - it holds nothing, the project's branch neither: `waiting_branch`.)
    merge = next(
        (
            (one, agent)
            for one, agent in session.execute(
                select(Merge, Agent)
                .join(Agent, Agent.id == Merge.agent_id)
                .where(
                    Merge.run_id.in_(runs),
                    or_(
                        Merge.status == "pending",
                        and_(Merge.status == "interrupted", Merge.kept_in.is_not(None)),
                    ),
                )
                .order_by(Merge.created_at.desc())
            ).tuples()
            if waiting_branch(one) is None
        ),
        None,
    )
    if merge:
        whose = title_of(merge[1].name or merge[1].role_name)
        held = "finished work waits" if merge[0].status == "pending" else "work is kept in its copy"
        return whose, f"{whose}'s {held} — Take in or Discard it first"
    return None


def _tells_own_sub_agents(ctx: Ctx) -> bool:
    """Whether KOLONİ can tell the Orchestrator's own calls of its tools from those of a
    sub-agent of its CLI's own, so that `away.offer` can name the To-do tasks the Orchestrator
    added itself in this turn. True for a model KOLONİ steps (it has no sub-agents of its own);
    for Claude Code run natively as `claude`, whose hook names them (`USED_INSIDE`); for
    Copilot run natively as `copilot`, whose sub-agents' events and requests carry their agentId
    and which may use none
    of KOLONİ's tools (`copilot_own_agents`); and for Claude Code and Copilot run as a session,
    whose own tools are all switched off (`ClaudeSessionClient`, `CopilotSessionClient`): they
    have no sub-agents of their own. False for any other CLI.
    shortcut: Codex's own sub-agents are switched off, not told apart (`CodexCliClient.NO_AGENTS`):
    its Go away line takes no task (nor agy's); add it here if they are ever let run."""
    model = ctx.model
    if not isinstance(model, CliStepClient):
        return True
    return (
        isinstance(model, ClaudeNativeClient)
        and model.command == "claude"
        or isinstance(model, CopilotNativeClient)
        and model.command == "copilot"
        or isinstance(model, ClaudeSessionClient | CopilotSessionClient)
    )


# The folders a copy leaves out of its changes (`copies.NOT_COPIED`) where code may still be
# read from - a Python's `__pycache__`, `build`, `dist` - and the agents' scratch; and those that
# hold nothing that runs, never gone into (nor a link: the dependency folders are the project's).
_LEFT_OUT = frozenset({"__pycache__", "build", "dist"})
_SCRATCH = frozenset({".koloni/tmp", ".koloni/shared"})
_NEVER = frozenset({".git", ".pytest_cache", ".ruff_cache", ".mypy_cache"}) | copies.LINKED


def _left_out_work(root: Path) -> dict[str, str]:
    """The files of `root` that lie in a folder a copy's changes leave out (`_LEFT_OUT`,
    `_SCRATCH`), as {path: digest}. Links are never followed, and the folders in `_NEVER` are
    never entered. Blocking: a walk of the folders, the files in those read whole."""
    found: dict[str, str] = {}
    todo = [("", False)]
    while todo:
        inside, held = todo.pop()
        try:
            with os.scandir(root / inside) as entries:
                listed = list(entries)
        except OSError:
            continue
        for entry in listed:
            rel, path = f"{inside}{entry.name}", Path(entry.path)
            if copies._is_link(path):
                continue
            if entry.is_dir(follow_symlinks=False):
                name = entry.name.casefold()
                if name not in _NEVER:
                    keep = held or name in _LEFT_OUT or rel.casefold() in _SCRATCH
                    todo.append((f"{rel}/", keep))
            elif held and entry.is_file(follow_symlinks=False):
                found[rel] = _digest(path)
    return found


class AwayMixin(AwayBranchMixin):
    """The part of `AgentRunner` that holds a night's jobs to what the user left: what a job
    parks, is refused or is asked, its deadline, and the morning after (`app.nights.away`)."""

    # --- a job while the user is away (`app.nights.away`) ------------------------------

    def _job_waits(self: "AgentRunner", run_id: str, waiting: bool) -> None:
        """Sets whether a job's turn waits for the user's word (`waiting`) or goes on. Where it
        waits, the night may start the next job (`away.go_on`). Nothing changes while every
        question of the turn is one the Orchestrator itself answers first, nor for a turn that
        is no job's. Tells the page the To-do list changed."""
        if waiting and self._asking.get(run_id, 0) <= self._lead_asked.get(run_id, 0):
            return  # (all it waits for the Lead answers first; where it does not, called again)
        with contextlib.suppress(Exception), self._factory() as session:
            project_id = away.waits(session, run_id, waiting)
            if project_id is None:
                return
            if waiting and not self._closing:
                away.go_on(session, project_id, self)
            announce(self._factory, self.bus, project_id, "backlog.changed")

    def away_now(self: "AgentRunner", cid: str) -> None:
        """The user goes away from chat `cid`: every card of it that the Orchestrator may decide
        (`_decidable`) is decided at once, whatever its waiting time - not another chat's, whose
        own minutes hold. The Orchestrator at work in that chat is told the user went
        (`AWAY_TOLD`).
        shortcut: told at its next step (`_nudge`), not into a CLI's turn at once (`steer`);
        steer it if a CLI's Orchestrator is seen to ask after Go away."""
        for chat, now_go in list(self._decidable.values()):
            if chat == cid:
                now_go()
        for lead in [one for one in self._ctxs.values() if one.cid == cid and not one.depth]:
            self._nudge(lead, AWAY_TOLD)

    def _away_full_auto(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this turn is a job's - of a night that still runs, or the going-on turn after
        the user's decisions (`away.going_on`) - in a chat at Full auto. A job's chat starts at
        the level of the chat the user went away from. False for any other turn."""
        if ctx.run_id not in self._away_jobs:
            return False
        with self._factory() as session:
            return (
                away.night_of(session, ctx.cid) is not None
                or away.going_on(session, session.get_one(Run, ctx.run_id))
            ) and session.get_one(Conversation, ctx.cid).permission_mode == "full_auto"

    def _parker(
        self: "AgentRunner", ctx: Ctx, make: Callable[[], Awaitable[Workspace]] | None
    ) -> Callable[[str], Awaitable[str]] | None:
        """How a command's card in a job is parked for the morning while its night runs: the
        coroutine that parks it, given the command's id. It is None where the card is the
        user's: the turn is no job's (one the user watches, a To-do task's), or its night does
        not run (it ended, or the user is back). This is read at each card, so I'm back, Stop all
        or the night's end make the next card the user's again. KOLONİ's own run of a test line
        the Orchestrator named gets one too (`_tests_judged`: not the user's own line nor an
        approved CI line). Callers also take a parker as "this job's night runs".
        Parking makes the job's copy first where `make` is given (the command's own `where`; a
        CLI's command, the git tool's and a test line give none), which is kept for the morning
        (`_set_aside`),
        writes the record (`parked.park`) and returns what the agent is told (`parked.said`)."""
        if ctx.run_id not in self._away_jobs:
            return None
        with self._factory() as session:
            if away.night_of(session, ctx.cid) is None:
                return None

        async def park(command_id: str) -> str:
            if make is not None:
                with contextlib.suppress(ToolError):  # (its folder not in the copy: none to keep)
                    await make()
            copy = self._copies.get(self._works_in(ctx) or "")
            with self._factory() as session:
                line, cwd = (one := session.get_one(Command, command_id)).command, one.cwd
            # (the files it runs by their names, as they are now - in the copy it would run in)
            root = copy.root if copy is not None else Path(ctx.folder)
            program = await asyncio.to_thread(self._program_of, ctx.cid, root, line, cwd or ".")
            # (the copy's work as the line is parked - compared at Run: anything changed since,
            # and it does not run)
            work = await asyncio.to_thread(self._copy_work, copy) if copy is not None else None
            left = await asyncio.to_thread(_left_out_work, copy.root) if copy is not None else None
            # (a line that runs none of the project's code - curl, a file command - as the judge
            # reads it: no later write of the job's closes it)
            no_code = await asyncio.to_thread(_no_local_code, root, line, cwd or ".")
            with self._factory() as session:
                command = session.get_one(Command, command_id)
                call = session.get(ToolCall, command.tool_call_id or "")
                task = away.job_of(session, ctx.cid)
                if task is not None:
                    parked.park(
                        session,
                        task,
                        "command",
                        command.id,
                        command.command,
                        {
                            "cwd": command.cwd,
                            "copy": str(copy.root) if copy is not None else None,
                            "location": command.location,
                            "image": command.image,
                            "timeout": command.timeout_seconds,
                            "reason": command.asked_reason,
                            # (and the list's card its judge looked at and called risky)
                            "judge": call.why_asked
                            if call is not None
                            and (
                                command.asked_reason == "judge"
                                or (judged := command.judged or {}).get("looked")
                                and judged.get("verdict") == "risky"
                            )
                            else None,
                            # (in a job's worktree git is there: `git commit` runs in it)
                            "needs_project": parked.needs_project(
                                command.command, git=bool(copy is not None and copy.branch)
                            ),
                            "branch": copy.branch if copy is not None else None,
                            # (a CLI's own shell's line, a server, its card's words)
                            "origin": command.origin,
                            "server": command.keep_running,
                            "danger": command_out(command)["danger"] or None,
                            "file": program,
                            "no_code": no_code,
                            "work": work,
                            "left": left,
                        },
                    )
                    session.commit()
                return parked.said(command.command, command.cwd)

        return park

    def _program_of(self: "AgentRunner", cid: str, root: Path, line: str, cwd: str) -> dict | None:
        """The files a parked line runs by their names, in each part of it (`named_files`, as
        Full auto's judge finds them), that an agent wrote or that lie in the agents' scratch
        (`_agents`), for the list's "Runs a file an agent wrote": {"rel": their paths,
        "agents": True}. For a line not read whole, "rel" is `parked.UNREAD_FILES`. None: no
        such file that it can see. Blocking."""
        paths = named_files(root, line, cwd)
        if paths is None:
            return {"rel": parked.UNREAD_FILES, "agents": True}
        home = root.resolve()
        wrote = [
            path.relative_to(home).as_posix()
            for path in paths
            if _agents(self._factory, cid, root, path)
        ]
        return {"rel": ", ".join(wrote), "agents": True} if wrote else None

    @staticmethod
    def _copy_work(copy: copies.Copy, changed: list | None = None) -> dict[str, str]:
        """The copy's work: every file it changed from what it was made of (`changes`: new,
        changed, deleted), as {path: digest}, "" for a file that is gone. Compared at Run with
        what it was as a line was parked: any difference means the job changed files since.
        Blocking: it reads the copy (a walk of its files, and the changed ones read whole).
        `changed`: its changes, looked at already."""
        found = copy.changes(dict(copy.base), dict(copy.names)) if changed is None else changed
        return {path: _digest(copy.root / path) for path, *_rest in found}

    def _work_moved(
        self, row: Parked, root: Path, copy: copies.Copy | None, merge: Merge | None
    ) -> str | None:
        """Why the work a line was parked with is not what it is in the root it would run in
        now, or None: the same. In its copy (`copy`): the copy's own changes (`_copy_work`) and
        what is in the folders a copy leaves out (`_left_out_work`: `__pycache__`, `build`,
        `dist`, the agents' scratch) - `WROTE_SINCE`. Some of the copy taken in (no `copy`): the
        project's files at those paths, and nothing taken in besides them - `TAKEN_IN`. A row
        with no record of the work (or, for a copy, of the left-out folders) counts as moved,
        `WROTE_SINCE`: it fails closed. Blocking."""
        work, left = row.data.get("work"), row.data.get("left")
        if work is None or (copy is not None and left is None):
            return parked.WROTE_SINCE
        if copy is not None:
            same = self._copy_work(copy) == work and _left_out_work(copy.root) == left
            return None if same else parked.WROTE_SINCE
        taken = {
            one["path"] for one in (merge.files if merge else []) if one.get("state") == "applied"
        }
        moved = bool(taken - set(work)) or any(
            _digest(root / path) != digest for path, digest in work.items()
        )
        return parked.TAKEN_IN if moved else None

    async def _file_moved(
        self: "AgentRunner",
        row: Parked,
        root: Path,
        cwd: str,
        copy: copies.Copy | None,
        merge: Merge | None,
    ) -> str | None:
        """Why a parked line may not run now in `root`, just before it runs, or None: it may.
        Anything of the job's copy that changed since the line was parked - by an agent, a
        command, a line of this morning - closes it (`WROTE_SINCE`), and so, where some of the
        copy was taken in, does a change of the project's files at those paths (`TAKEN_IN`;
        `_work_moved`). A line
        recorded as running none of the project's code (`no_code`, as Full auto's judge reads
        it) is read again here - curl's file to send, say, may name the folder now - and where
        it still runs none, it may run."""
        if row.data.get("no_code") and await asyncio.to_thread(_no_local_code, root, row.what, cwd):
            return None
        return await asyncio.to_thread(self._work_moved, row, root, copy, merge)

    def _mark_moved(self: "AgentRunner", copy: copies.Copy, now: tuple[dict, dict]) -> None:
        """Marks as moved each row parked in `copy` that is not decided nor gone on and whose
        recorded work differs from `now` (its changes and its left-out folders, looked at off the
        loop by `_look_aside`), as the job's turn is over (`_set_aside`). The list then closes
        its Run with `WROTE_SINCE` before Run is clicked - not for a line that runs none of the
        project's code."""
        now_work, now_left = now
        with self._factory() as session:
            for row in session.scalars(
                select(Parked).where(
                    Parked.data["copy"].as_string() == str(copy.root),
                    Parked.decision.is_(None),
                    Parked.went_on.is_(None),
                )
            ):
                if row.data.get("work") != now_work or row.data.get("left") != now_left:
                    row.data = {**row.data, "moved": True}
            session.commit()

    def _parked_here(self: "AgentRunner", owner: str) -> bool:
        """Whether a row a job parked in this agent's copy is not yet gone on in a going-on
        turn, decided or not: the copy is kept for its Run, changed or not. Once gone on, an
        unchanged copy goes as any does - no empty card to take in. False where the agent has
        no copy."""
        copy = self._copies.get(owner)
        if copy is None:
            return False
        with self._factory() as session:
            return (
                session.scalar(
                    select(Parked.id)
                    .where(
                        Parked.data["copy"].as_string() == str(copy.root),
                        Parked.went_on.is_(None),
                    )
                    .limit(1)
                )
                is not None
            )

    def _set_aside(
        self: "AgentRunner",
        owner: str,
        why: str,
        found: tuple[copies.Copy, list, tuple[dict, dict] | None] | None = None,
    ) -> None:
        """Keeps what the agent `owner` changed in its working copy, where its work is over
        and nothing takes it in by itself (a job's turn, a recipe's
        work its turn ended before taking in, a candidate not picked): the copy stays, kept as
        a kept copy is (`_keep_copy`, `why` its reason), for the user's choice to take in or
        throw away (`decide_kept`). A copy that changed nothing (a new file git ignores alone
        is no change) is not kept - but one a job parked a command in is (`_parked_here`).
        Does nothing where `owner` has no copy. `found`: its changes, from a look made off the
        event loop (`_look_aside`), used only if that look was at this copy."""
        copy = self._copies.get(owner)
        if copy is None:
            return
        changed = found[1] if found is not None and found[0] is copy else copy.changes()
        if found is not None and found[0] is copy and found[2] is not None:
            self._mark_moved(copy, found[2])  # (what the list says of each, from now)
        if any(not copy.ignored(one[0]) for one in changed) or self._parked_here(owner):
            self._keep_copy(owner, why)  # (not for a new file git ignores alone)

    async def _look_aside(
        self: "AgentRunner", owner: str
    ) -> tuple[copies.Copy, list, tuple[dict, dict] | None] | None:
        """`_set_aside`'s look at an agent's copy, from a coroutine: a walk of every file of
        it, in a thread - the server goes on meanwhile - to its end (`to_its_end`: a Stop
        meanwhile does not cut it short). Where a job parked lines in it, also its work as
        `_mark_moved` compares it, in the same thread. Returns (the copy, its changes, that
        work or None), or None where `owner` has no copy."""
        copy = self._copies.get(owner)
        if copy is None:
            return None
        parks = self._parked_here(owner)

        def look() -> tuple[list, tuple[dict, dict] | None]:
            # (Against its records as they are now: a `refresh` meanwhile is no change of its own.)
            changed = copy.changes(dict(copy.base), dict(copy.names))
            work = (self._copy_work(copy, changed), _left_out_work(copy.root)) if parks else None
            return changed, work

        changed, work = await to_its_end(asyncio.to_thread(look))
        return copy, changed, work

    def typing(self: "AgentRunner", question_id: str) -> None:
        """The user types an answer to question `question_id`, which waits: the Orchestrator
        holds off answering it for `TYPING_HOLD_SECONDS`. Nothing is kept for a question
        nobody waits on."""
        if question_id in self._answers:
            self._typing_at[question_id] = asyncio.get_running_loop().time()

    def cut(self: "AgentRunner", run_id: str, why: str) -> None:
        """Stops turn `run_id` as Stop does, its copy kept (`execute`), with `why` on record as
        what ended it - its night stopped (`away.stop`) or its job's own time is up. Nothing
        where the turn is not running or was cut already."""
        task = self._tasks.get(run_id)
        if task is not None and run_id not in self._away_cut:
            self._away_cut[run_id] = why
            task.cancel()

    def _hold_to_away(self: "AgentRunner", ctx: Ctx) -> None:
        """Called before a model step, or a CLI, of a job's turn (`_away_jobs`). Where the
        night's time is past or its money spent (`away.over`), the night stops (`away.stop`),
        this job's turn with it; where the job has worked its ceiling's hours (`away.job_over`),
        in its night or in its going-on turn, only this job's turn is cut (`cut`). Either way
        the turn is cancelled here. Nothing for a turn that is no job's."""
        if ctx.run_id not in self._away_jobs:
            return
        with self._factory() as session:
            night = away.night_of(session, ctx.cid)
            why = away.over(session, night) if night is not None else None
            # (a going-on turn after the night is held to the job's ceiling alone)
            going = night is not None or away.going_on(session, session.get_one(Run, ctx.run_id))
            if night is not None and why:
                away.stop(session, night, why, self)
            elif going and (why := away.job_over(session, ctx.cid)):
                self.cut(ctx.run_id, why)  # (this job only: the next one goes on)
        if why:
            raise asyncio.CancelledError

    def _branch_asks(self: "AgentRunner", ctx: Ctx, command: str, in_copy: bool) -> str:
        """Why a command waits for the user at every level for the sake of git; "" for none.
        In a branch's worktree (made, or about to be: the first command makes it), where git is
        the user's own repository, what reaches its shared state (`reaches_shared_git`). Else,
        for an agent's own switch of the project's branch (`switches_branch`): another turn of
        the project is at work, or a copy of it is held (an agent of this turn at work in one,
        a Take in or a kept copy waits), so the switch would move the project under that work
        (`branch_held`). Alone it runs, and the turn's end says it (`git.turn_note`). "" too in
        a working copy (`in_copy`), where git is not there, and in a chat with no folder."""
        owner = self._works_in(ctx) or ""
        copy = self._copies.get(owner)
        # (Or about to be made: the first command makes it - `_working_copy`.)
        if (
            copy is not None
            and copy.branch
            or owner not in self._copies
            and (owner in self._on_branch)
        ):
            return reaches_shared_git(command, copy.branch if copy is not None else None)
        if in_copy or ctx.root is None or not switches_branch(command):
            return ""
        with self._factory() as session:
            project_id = session.scalar(
                select(Conversation.project_id).where(Conversation.id == ctx.cid)
            )
            held = project_id and branch_held(session, project_id, ctx.run_id, copies=True)
        return f"switches the branch under {held[0]}'s work" if held else ""

    def _night_asks(
        self: "AgentRunner", ctx: Ctx, plain: str, cwd: object = None, scratch_of: str | None = None
    ) -> str:
        """Why a command waits for the user at every level; "" for none. In a turn that is no
        job's (one the user watches, a To-do task's - by the level of its chat): its harm
        (`harms`: it deletes or overwrites, opens a secret file, names `.koloni` or another file
        that steers later turns, or sends something off this machine) - at Full auto too, by the
        user's rule that nothing else asks there, though there an instruction file alone is no
        harm; and a delete only in the project's scratch folder is none (`scratch_delete_only`).
        In a job while the user is away, that harm and, as nothing of a turn nobody watches goes
        unasked that cannot be taken back, one that runs what is not seen through a shell or a
        wrapper (`runs_another`), or - in a copy with the project's dependency folders linked
        in - one that installs into the project's own or downloads a package to run it
        (`installs`).
        `plain` runs in `cwd` (run_command's), as `with_cwd` judges it. `scratch_of`: the
        folder the command runs in, where a delete only in its scratch is no harm to ask about
        in a turn the user watches; None, not a copy's nor a CLI's own.
        In a job at Full auto not all of this waits. A delete in the folder may first be let
        run, or refused, by the check of the user's words (`JudgeMixin._judged`, `_away_holds`).
        Else, where the line is a plain single line that Full auto's judge takes
        (`RiskJudgeMixin._risk_takes`, `risk_judge.judges`) and runs in the job's own copy, it
        is put to that judge: "fine" runs where what it names is still where it was on the
        disk; "risky", no answer, or the judge off keeps its card. Any other reason
        (`runs_another`, `installs`, whatever neither takes) and a copy's reasons keep their
        card. A job's card is parked for the morning while its night runs (`_parker`); in its
        going-on turn it is the user's card."""
        command = with_cwd(plain, cwd)
        if ctx.run_id not in self._away_jobs:
            # (At Full auto an instruction file alone is no harm.)
            if scratch_delete_only(command, scratch_of):
                return ""
            return harms(command, not self._full_auto(ctx))
        copy = self._copies.get(self._away_jobs[ctx.run_id])
        # shortcut: a job's agent runs its tests with its own line, judged as any command (a
        # pipe into a filter does not ask) - KOLONİ's own run of the project's test command
        # goes with no card of the level's while the night runs (`_runs_unasked`); point
        # the agent at run_checks if its own test line is still seen to make a night's job wait.
        return (
            harms(command)
            or runs_another(command, blind=isinstance(ctx.model, AgyClient))
            or (installs(command) if copy is not None and copy.links else "")
        )

    def _arm_deadline(self: "AgentRunner", run_id: str, cid: str) -> None:
        """Sets the time limits of a job's turn on the loop's clock, so they hold also while no
        step of it is taken (a long command, a CLI): its ceiling's hours (`away.unattended`) or
        its night's stop time, whichever comes first (`_deadline`). No timer where there is
        neither. Also starts the turn's clock for minutes with nothing moving (`_progress`)."""
        with self._factory() as session:
            night = away.night_of(session, cid)
            hours = away.unattended(session)[1]
            ends = [hours * 3600.0] if hours else []
            if night is not None and night.until is not None:
                ends.append((night.until - now()).total_seconds())
        later = self.call_later or asyncio.get_running_loop().call_later
        if ends:  # (no ceiling and no stop time: none)
            self._away_timers[run_id] = later(max(0.0, min(ends)), self._deadline, run_id, cid)
        self._progress(run_id, arm=True)  # (and where nothing moves, sooner)

    def _deadline(self: "AgentRunner", run_id: str, cid: str) -> None:
        """The timer's call (`_arm_deadline`) at the time limit of a job's turn. Where the
        night's own time or money is spent (`away.over`), the night stops (`away.stop`); else
        this job's turn is cut (`cut`), its copy kept. Nothing for a job that waits for the
        user's word, for a turn that is no job's or no going-on turn after its night, nor on
        any failure."""
        with contextlib.suppress(Exception), self._factory() as session:
            night, task = away.night_of(session, cid), away.job_of(session, cid)
            run = session.get(Run, run_id)
            # (a going-on turn after the night has the job's ceiling alone)
            going = night is None and run is not None and away.going_on(session, run)
            if (night is None and not going) or task is None or task.away_state == "waits":
                return
            if night is not None and (why := away.over(session, night)):
                away.stop(session, night, why, self)
            else:
                self.cut(run_id, away.too_long(away.unattended(session)[1] or 0))

    def _keeps_out(
        self: "AgentRunner",
        ctx: Ctx,
        path: str | None = None,
        command: str | None = None,
        what: str = "",
        cwd: str | None = None,
    ) -> str | None:
        """Why a write of `path` (relative, or a full one in the project or the job's copy) or
        `command` (its words also from `cwd`, the folder it runs in) is refused in a job (a turn
        of `_away_jobs`): it touches a place the user kept out (`away.kept_out`) - also after
        the night, in a job that waited for the user or in its going-on turn. The answer is
        `away.KEPT_OUT`'s sentence with that place; each try is put on record for the morning
        (`away.tried`, worded with `what`). None elsewhere: for a turn that is no job's, and for
        what touches no kept-out place. And, in a job on its branch, an agent's own `git push`
        (`away_branch.pushes`) is refused with `away_branch.PUSH_REFUSED`, no card, and is not
        put on record: the branch's push waits for the morning's Run (`_push_row`), or KOLONİ
        pushes the branch itself as the turn ends where the Orchestrator asked for it and the
        user's own words ask for it (`_push_as_asked`)."""
        if ctx.run_id not in self._away_jobs:
            return None
        copy = self._copies.get(self._away_jobs[ctx.run_id])
        if command and copy is not None and copy.branch and away_branch.pushes(command):
            return away_branch.PUSH_REFUSED  # (KOLONİ pushes it on the user's Run or words)
        roots = (ctx.folder, *([str(copy.workspace().root)] if copy is not None else []))
        with self._factory() as session:
            task = away.job_of(session, ctx.cid)
            night = session.get(AwayRun, task.away_run_id) if task and task.away_run_id else None
            kept = away.kept_out(night, path, command, root=roots, cwd=cwd)
            if night is None or kept is None:
                return None
            who = self._title(session, ctx.cid, ctx.name or ctx.role)  # (as the screen names it)
            away.tried(session, night, task.id if task else None, f"{who}: {what}")
        return away.KEPT_OUT.format(path=kept)

    def _no_away(self: "AgentRunner", session, ctx: Ctx) -> str | None:
        """Why this agent may not offer the user to go away; None: it may. Only the
        Orchestrator (`LEAD`) with the `add_task` tool, not answering a question nor in a
        discussion, in a chat with a folder, in a turn that is no job's (`_away_jobs`), and no
        plan turn (`Run.plan_turn`). The answer is the sentence
        its `offer_away` call is refused with."""
        if (
            ctx.role != LEAD
            or ctx.depth
            or ctx.answering
            or ctx.discussion
            or ctx.root is None
            or "add_task" not in ctx.tools
            or ctx.run_id in self._away_jobs
        ):
            return "offer_away is the Orchestrator's, at a turn of the user's own"
        run = session.get_one(Run, ctx.run_id)
        return "offer_away is not for a plan turn" if run.plan_turn else None

    def _offer_away(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The `offer_away` tool: records the Orchestrator's offer to the user to go away
        (`away.offer`; nothing starts, Go away is the user's) and returns what the agent is
        told. The To-do tasks it added itself in this turn are named in the offer only where
        its calls can be told from a sub-agent's (`_tells_own_sub_agents`). Raises `ToolError`
        where `_no_away` or `away.offer` refuses. Tells the page the To-do list changed."""
        with self._factory() as session:
            if why := self._no_away(session, ctx):
                raise ToolError(why)
            try:
                said = away.offer(
                    session,
                    session.get_one(Conversation, ctx.cid),
                    ctx.run_id,
                    args,
                    ctx.agent_id if _tells_own_sub_agents(ctx) else None,
                )
            except away.Refused as exc:
                raise ToolError(str(exc)) from None
            session.commit()
            project_id = session.get_one(Conversation, ctx.cid).project_id
        announce(self._factory, self.bus, project_id, "backlog.changed")
        return said

    # --- what the user decided runs, and the same agent goes on -------------------------

    def go_on_parked(self: "AgentRunner", task_id: str) -> None:
        """Every decision of a task's parked rows is in: starts, in the background, what follows
        (`_go_on_parked`) - what was Run runs in the order parked, where it was recorded to,
        then one going-on turn of the job's chat. Not awaited: the click that gave the last
        decision is answered at once. Nothing once KOLONİ is closing."""
        if not self._closing:
            asyncio.get_running_loop().create_task(
                self._go_on_parked(task_id), name=f"parked-{task_id}"
            )

    async def _go_on_parked(self: "AgentRunner", task_id: str) -> str | None:
        """`go_on_parked`'s work: the going-on turn's run id, or None where it does not start -
        not every decision in, the user away again, its chat at work (looked at again here), a
        Stop meanwhile, or the month's budget spent. Its run is on record "queued" from the
        start - the job is at work, nothing else of it starts, a message in its chat waits behind
        it - and while what was Run runs, Stop of its chat or of the task cancels it here
        (`cancel`: it stands in `_tasks` under that run)."""
        with self._factory() as session:
            begun = parked.begin(session, task_id)
        if begun is None:
            return None
        run_id, cid, project_id = begun
        self.bus.emit(cid, run_id, "run.started", self._run_payload(run_id))
        announce(self._factory, self.bus, project_id, "backlog.changed")
        me = asyncio.current_task()
        if me is not None:
            self._tasks[run_id] = me
        try:
            merge_id = await self._morning(task_id, run_id, cid)
        except asyncio.CancelledError:
            self._morning_over(run_id, cid, project_id, "cancelled")
            raise
        finally:
            if self._tasks.get(run_id) is me:
                del self._tasks[run_id]
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            chat = session.get_one(Conversation, cid)
            why = over_budget(session, chat)
            if run.status != "queued" or why:
                self._morning_over(run_id, cid, project_id, "cancelled", why)
                return None
            rows = list(
                session.scalars(select(Parked).where(Parked.went_on == run_id).order_by(Parked.seq))
            )
            message = Message(
                conversation_id=cid, run_id=run_id, role="user", content=parked.told(rows)
            )
            session.add(message)
            run.status, run.started_at = "running", now()
            session.commit()
            said, payload = message_out(message), run_out(run)
        self.bus.emit(cid, run_id, "message.created", said)
        self.bus.emit(cid, run_id, "run.updated", payload)
        if merge_id is not None:
            self.resume_on(run_id, merge_id)
        self.start(run_id)
        return run_id

    def _run_payload(self: "AgentRunner", run_id: str) -> dict:
        """The run as the page gets it (`run_out`)."""
        with self._factory() as session:
            return run_out(session.get_one(Run, run_id))

    def _morning_over(
        self: "AgentRunner",
        run_id: str,
        cid: str,
        project_id: str,
        status: str,
        why: str | None = None,
    ) -> None:
        """The going-on turn does not start: its run is over (`status`; "interrupted" where
        KOLONİ is closing). Its job waits where the month's budget stopped it (`why`), else - a
        Stop, KOLONİ closing - it is stopped, with why (Try again works it in its chat; what
        was Run and did not run then is not run again). Its task is out of "doing" and a
        message queued behind the turn goes on, as after any turn (`_finish`)."""
        stopped = parked.CLOSED_MEANWHILE if self._closing else parked.STOPPED
        closed = False
        with contextlib.suppress(Exception), self._factory() as session:
            run = session.get_one(Run, run_id)
            if run.status in ("queued", "running"):
                run.status, run.ended_at = "interrupted" if self._closing else status, now()
            task = session.get(BacklogTask, run.task_id or "")
            if task is not None and task.away_state is None:
                task.away_state, task.away_why = (
                    ("waits", f"KOLONİ is {why}.") if why else ("stopped", stopped)
                )
            # (not `away.turn_ended`: the job's state is set above - it would say "failed")
            backlog.turn_ended(session, run, run.status)
            session.commit()
            closed = True
            payload = run_out(run)
            self.bus.emit(cid, run_id, "run.updated", payload)
        # (only once it is over: still queued, it would be the turn started; in `CancelledError`'s
        # handler nothing raises)
        if closed:
            with contextlib.suppress(Exception):
                self.start_next(cid)
        announce(self._factory, self.bus, project_id, "backlog.changed")

    async def _morning(self: "AgentRunner", task_id: str, run_id: str, cid: str) -> str | None:
        """Runs what the user said Run, in the order parked, as it was recorded - its line, its
        folder, its copy or (some of that copy taken in) the project, its time limit - with no
        card (`ask=False`: the user's Run is the leave; but a program an agent wrote is still
        refused, and a place kept out still is). The copies are held off Take in and Discard
        meanwhile (`_deciding`), and the links of the copies it opened are taken off again at
        the end (the folders stay, kept). Each row records its result and how it ended
        (`_run_parked`); the secrets held back from the results are said once. Returns the id
        of the kept copy the going-on turn goes on in - untouched - or None: a fresh one."""
        with self._factory() as session:
            task = session.get_one(BacklogTask, task_id)
            night = session.get(AwayRun, task.away_run_id or "")
            root = session.get_one(Project, task.project_id).root_path
            rows = list(
                session.scalars(
                    select(Parked)
                    .where(Parked.went_on == run_id, Parked.kind == "command")
                    .where(Parked.decision == "run")
                    .order_by(Parked.seq)
                )
            )
        held = await self._hold_merges(rows, cid)
        with self._factory() as session:
            # (untouched - its Take in held off by this morning itself - and its rows' own, by
            # their record: never the chat's newest of another turn)
            last = parked.gone_on_in(session, run_id)
            places = {row.id: parked.where(session, row) for row in rows}
        opened: dict[str, copies.Copy] = {}
        common: list[str] | None = None  # (the secrets held back, said once - `told`)
        try:
            for row in rows:
                if not self._still_queued(run_id):
                    break
                place, merge = places[row.id]
                names: list[str] = []
                said, ended = await self._run_parked(
                    row, place, merge, night, root, cid, opened, names
                )
                common = common or names or None
                same = bool(names) and names == common
                if names and not same:  # (a list of its own: in its own result, as any command's)
                    said += f"\n{HELD_BACK.format(names=', '.join(names))}"
                with self._factory() as session:
                    one = session.get_one(Parked, row.id)
                    kept = {"held": names} if same else {}
                    one.result, one.data = said, {**one.data, "ended": ended, **kept}
                    session.commit()
        finally:
            for copy in opened.values():
                with contextlib.suppress(OSError, ValueError):
                    copies.unlink(self.settings.runtime_root, copy.name)
            self._deciding -= held
        return last.id if last is not None else None

    async def _hold_merges(self: "AgentRunner", rows: list[Parked], cid: str) -> set[str]:
        """Holds the copies the morning's lines run in, and the chat's other kept copies
        (`away.kept_copies`), off Take in and Discard (`_deciding`) - once no Take in or Discard
        of them is under way: one is waited for, never run over. Returns the ids held."""
        while True:
            with self._factory() as session:
                ids = {merge.id for row in rows if (merge := parked.where(session, row)[1])}
                ids |= {merge.id for merge in away.kept_copies(session, cid)}
            if not ids & self._deciding:
                self._deciding |= ids
                return ids
            await asyncio.sleep(0.2)

    def _still_queued(self: "AgentRunner", run_id: str) -> bool:
        """Whether the going-on turn's run is still "queued": no Stop of its chat came meanwhile."""
        with self._factory() as session:
            return session.get_one(Run, run_id).status == "queued"

    async def _run_parked(
        self: "AgentRunner",
        row: Parked,
        place: str,
        merge: Merge | None,
        night: AwayRun | None,
        root: str,
        cid: str,
        opened: dict[str, copies.Copy],
        names: list[str],
    ) -> tuple[str, str]:
        """One Run of the morning: (what it said, how it ended). The end is "ran"; "timed_out"
        or "stopped" where the command was cut; or "not_run": its Run is closed now, or where
        it would run moved since (its copy gone, taken in or not openable), a place kept out,
        the job's work changed since it was parked (`_file_moved`: a file of its copy, or,
        where some of it was taken in, the project's file at that path), the command's record is
        gone, or the command was refused (a program an agent wrote) or failed to start. It runs
        in its kept copy where one is left, else in the project, with its recorded time limit
        held to the app's Longest command as it is now, where one is set. The secrets held back
        from it go into `names`, not into what it said."""
        cwd = row.data.get("cwd") or "."
        if place == "gone" or merge is None and place == "copy":
            return parked.GONE, "not_run"
        with self._factory() as session:
            one, task = session.get_one(Parked, row.id), session.get_one(BacklogTask, row.task_id)
            why = parked.stale(session, one, task)
        if why:
            return why, "not_run"
        if night is not None and (
            kept := away.kept_out(night, command=row.what, root=root, cwd=cwd)
        ):
            return away.KEPT_OUT.format(path=kept), "not_run"
        ws = Workspace(Path(root).resolve())
        if place == "copy" and merge is not None and merge.kept_in:
            if merge.kept_in not in opened:
                try:
                    copy = copies.load(
                        Path(root),
                        self.settings.runtime_root,
                        copies.named(self.settings.runtime_root, merge.kept_in),
                        at=merge.kept_in,  # (nowhere else of that name)
                    )
                    copies.relink(copy)
                except (OSError, ValueError) as exc:
                    return f"its copy could not be opened ({exc})", "not_run"
                self._no_push_if_away(merge, copy)  # (no push from it, after a restart too)
                opened[merge.kept_in] = copy
            ws = opened[merge.kept_in].workspace()
        held = opened.get(merge.kept_in or "") if merge is not None and place == "copy" else None
        if why := await self._file_moved(row, ws.root, cwd, held, merge):
            return why, "not_run"
        with self._factory() as session:
            command = session.get(Command, row.ref_id or "")
            if command is None or command.tool_call_id is None:
                return parked.GONE, "not_run"
            run_id, agent_id, call_id = command.run_id, command.agent_id, command.tool_call_id
        seconds, cap = row.data.get("timeout"), self.commands.longest(cid)
        args = {
            "command": row.what,
            "cwd": cwd,
            # (held to today's longest, where there is one: a row parked under a longer one runs)
            **(
                {"timeout_seconds": min(seconds, cap or seconds)}
                if isinstance(seconds, int) and seconds > 0
                else {}
            ),
        }
        try:
            # (a Python of the morning reads and writes no `__pycache__` of the copy's: one an agent
            # left there would be loaded in place of its source)
            with tempfile.TemporaryDirectory(
                prefix="koloni-pyc-", ignore_cleanup_errors=True
            ) as pyc:
                status, said = await self.commands.run(
                    run_id,
                    cid,
                    agent_id,
                    ws,
                    call_id,
                    args,
                    ask=False,
                    env={"PYTHONPYCACHEPREFIX": pyc},
                    held_into=names,
                )
        except ToolError as exc:
            return f"error: {exc}", "not_run"
        if status == "failed" and said.startswith("error: timed out"):  # (`CommandRunner._told`)
            return said, "timed_out"
        if status == "failed" and said.startswith("error: the command was stopped"):
            return said, "stopped"
        return said, "not_run" if status in ("denied", "failed") else "ran"
