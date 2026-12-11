"""The Orchestrator takes an agent's finished work into the project, not KOLONİ (0.1.14):
`TakeInMixin`, for an Orchestrator whose family is measured for it (`take_in_gates`).

- An agent's finished work waits where it is - its copy live, its branch unmerged - and its opener
  gets the facts under its report (`_waits_aside`: the turn's way into the project, `_into_project`,
  stops there). The program's own take-in is off for it, at every level.
- take_in (`_take_in_call`) puts a piece in through the existing mechanics - `_into_project` in the
  turn it began to wait, the card's own `decide_kept` after - where the gates let it and nothing of
  it would wait on a card; else WAITS, with why. It records who did and on which words
  (`Merge.taken`), shown on the card and in Decided for you.
- At the turn's end each piece not taken in is kept as a kept copy is (`_keep_copy`), and waits on
  its card; the turn ends. Each later turn's instructions list what still waits (`_waiting_told`).
An unmeasured family's Orchestrator gets none of this: no tool, no facts, 0.1.13's way in."""

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, select

from app import git
from app.agent import take_in_gates, waiting
from app.agent.ctx import Ctx
from app.agent.merge import unchosen
from app.agent.take_in_texts import (
    ALREADY_IN,
    MERGED,
    NOT_ALONE,
    NOT_SAID,
    NOTHING_WAITS,
    PR_WAITS,
    RED,
    TAKE_IN_SCHEMA,
    TAKEN,
    WAITS,
    WAY_WAITS,
)
from app.db.models import Agent, Conversation, Merge, Project, Provider, Run
from app.shapes.serialize import merge_out
from app.toolbox.tools import ToolError
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_copy`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or your Take in"


class TakeInMixin:
    """The Orchestrator's take_in and the work that waits for it, of `AgentRunner`."""

    def _take_in_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part for take_in."""
        # The gates of each turn's Orchestrator, as its tools were first built (`_gates_of`).
        self._take_in_gates: dict[str, frozenset[str]] = {}
        # A finished agent's live copy that waits for take_in: its owner, and its check.
        self._lead_waits: dict[str, dict | None] = {}
        # The owners a take_in is putting in now: no card of theirs waits (`card_closed.word`).
        self._taking: set[str] = set()
        # One take_in at a time in a turn (a CLI may call twice at once); each turn's list.
        self._take_in_locks: dict[str, asyncio.Lock] = {}
        self._waiting_lists: dict[str, str] = {}

    def _take_in_forget(self: "AgentRunner", run_id: str) -> None:
        """`_lead_tools_forget`'s part: the turn is over."""
        for one in (self._take_in_gates, self._take_in_locks, self._waiting_lists):
            one.pop(run_id, None)

    def _gates_of(self: "AgentRunner", run_id: str) -> frozenset[str]:
        """The gates of the turn's Orchestrator (`take_in_gates.gates`) - decided once, as its tools
        are first built, by its provider and model then: a CLI's tools are fixed when it starts.
        A model chosen for the chat later counts from its next turn. None while it is not open."""
        if (held := self._take_in_gates.get(run_id)) is not None:
            return held
        lead = next((c for c in self._ctxs.values() if c.run_id == run_id and not c.depth), None)
        if lead is None:
            return frozenset()
        with self._factory() as session:
            provider = session.get(Provider, lead.provider_id) if lead.provider_id else None
            held = take_in_gates.gates(provider, lead.model_name)
        self._take_in_gates[run_id] = held
        return held

    def _held_for_lead(self: "AgentRunner", owner: Ctx, copy: copies.Copy) -> bool:
        """Whether a sub-agent's copy waits for its Orchestrator's take_in: a measured family's, in
        a chat's own turn, its copy of the project itself. Not a recipe's, a To-do task's, a story's
        or a ☾ Away job's turn, nor one whose Orchestrator works on a branch of its own (theirs are
        the next slices'), nor a candidate's."""
        run = owner.run_id
        return (
            bool(owner.depth)
            and bool(self._gates_of(run))
            and owner.agent_id not in self._candidates
            and not any(
                run in held
                for held in (
                    self._away_jobs,
                    self._recipe_copy,
                    self._todo_turns,
                    self._branch_runs,
                    self._story_runs,
                    self._closes_story,
                )
            )
            and owner.root is not None
            and _project_key(copy.project) == _project_key(owner.root)
        )

    async def _waits_aside(
        self: "AgentRunner",
        owner: Ctx,
        copy: copies.Copy,
        status: str,
        asked: bool,
        ended,
    ) -> str | None:
        """`_into_project`'s step where finished work waits for the Orchestrator's take_in, its
        copy as it is: what its opener is told - its facts, its own tests run first as Take in runs
        them (`_own_check`, `_check`; not on a clash), its clause the gates'
        (`take_in_gates.ceiling`). None: on its way in, as before - also where it changed nothing
        take_in could take, or could not be read."""
        if asked or status != "completed" or not self._held_for_lead(owner, copy):
            return None
        files: dict[str, dict] = {}
        if await self._copy_changes(owner, copy, files) or not [
            one for one in waiting.counted(list(files.values())) if one["state"] != "refused"
        ]:
            return None
        owns, check = await self._own_check(owner, copy, list(files))
        if check and owns and not unchosen(list(files.values()), {}):
            await self._check(owner, copy, {} if copy.branch else files, check, {}, None, owns)
            if copy.branch:
                check["checked"] = None  # (of the branch's commit, as `_merge_branch` has it)
        ended()
        self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        self._lead_waits[owner.agent_id] = check
        _open, may = take_in_gates.ceiling(
            self._gates_of(owner.run_id), self._take_in_level(owner), True, waiting.tests_of(check)
        )
        return waiting.facts_line(owner.name, list(files.values()), copy.branch, check, may)

    def _take_in_level(self: "AgentRunner", ctx: Ctx) -> str:
        with self._factory() as session:
            return session.get_one(Conversation, ctx.cid).permission_mode

    def _wait_for_lead(self: "AgentRunner", owner: str) -> str | None:
        """A piece that waits is kept on its card, as a kept copy is (`_keep_copy`), marked as the
        Orchestrator's to take in (`Merge.taken`): later turns list it. A branch's comes in file by
        file then, as any kept branch's (`decide_kept`). Its card's id; None: nothing kept.
        shortcut: a piece kept as the app closes (`_drop_copy` while closing) or found at the next
        start (`recover_copies`) is kept unmarked - on its card for Take in or Discard, nothing
        lost, but not in the Orchestrator's list; mark it there if that is missed."""
        check = self._lead_waits.pop(owner, None)
        copy = self._copies.get(owner)
        if copy is None:
            return None
        self._keep_copy(owner, WAITS_KEPT, None, check)
        with self._factory() as session:
            merge = session.scalar(
                select(Merge).where(Merge.agent_id == owner, Merge.kept_in == str(copy.root))
            )
            if merge is None:
                return None
            merge.taken, merge.branch = {"waits": True}, None
            session.commit()
            merge_id, run_id, payload = merge.id, merge.run_id, merge_out(merge)
            cid = session.get_one(Run, run_id).conversation_id
        self.bus.emit(cid, run_id, "merge.updated", payload)
        return merge_id

    async def _keep_given_back(self: "AgentRunner", run_id: str) -> None:
        """The turn ends: a copy given back still at work is kept for the user again, with what was
        done since, as `_keep_stopped` keeps one; and each piece still waiting for take_in is kept
        on its card (`_wait_for_lead`) - before its copies go (`_release_run`)."""
        for owner in [
            a for a in self._given_back if a in self._ctxs and self._ctxs[a].run_id == run_id
        ]:
            copy = self._copies.get(owner)
            if copy is not None:
                await self._keep_stopped(owner, copy)
        for owner in [
            a for a in self._lead_waits if a in self._ctxs and self._ctxs[a].run_id == run_id
        ]:
            self._wait_for_lead(owner)

    # --- the tool ---------------------------------------------------------------------

    def _take_in_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part: take_in, to a measured family's Orchestrator of a project."""
        if ctx.root is not None and self._gates_of(ctx.run_id):
            schemas.append(TAKE_IN_SCHEMA)

    async def _take_in_call(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The take_in tool: `agent`'s work that waits put into the project - one call of a turn at
        a time - and its first line TAKEN, MERGED <sha>, WAITS: <why> or ALREADY IN. `said`: the
        user's words it relies on, recorded as given (masked, cut), not checked. ToolError where it
        is not offered or `agent` is missing."""
        if ctx.root is None or not self._gates_of(ctx.run_id):
            raise ToolError("take_in is not available here")
        name = args.get("agent")
        if not isinstance(name, str) or not name.strip():
            raise ToolError("missing required argument: agent")
        said = args.get("said") if isinstance(args.get("said"), str) else None
        async with self._take_in_locks.setdefault(ctx.run_id, asyncio.Lock()):
            key = name.strip().casefold()
            live = next(
                (
                    a
                    for a in self._lead_waits
                    if (c := self._ctxs.get(a)) is not None
                    and c.run_id == ctx.run_id
                    and c.name.casefold() == key
                    and a in self._copies
                ),
                None,
            )
            if live is not None:
                return await self._take_live(ctx, live, said)
            with self._factory() as session:
                merge_id = _waiting_named(session, ctx.cid, key)
                gone = merge_id is None and _went_in(session, ctx.run_id, key)
            if gone:
                return ALREADY_IN.format(name=name.strip())
            if merge_id is None:
                return WAITS.format(why=NOTHING_WAITS.format(name=name.strip() or '""'))
            return await self._take_kept(ctx, merge_id, said)

    def _closed_why(self: "AgentRunner", ctx: Ctx, same_turn: bool, tests: str) -> str | None:
        """Why the gates leave a piece to the user's card (`RED`, `NOT_SAID`); None: they let it."""
        level = self._take_in_level(ctx)
        held = take_in_gates.ceiling(self._gates_of(ctx.run_id), level, same_turn, tests)
        if held[0]:
            return None
        return RED if tests == "failed" else NOT_SAID

    async def _way_why(self: "AgentRunner", ctx: Ctx, project: str) -> str | None:
        """Why a branch's work waits whatever take_in says: its project's way is a pull request,
        or not chosen where it could be one (the card asks it)."""
        with self._factory() as session:
            way = session.get_one(
                Project, session.get_one(Conversation, ctx.cid).project_id
            ).finish_way
        if way == "pull_request":
            return PR_WAITS
        if way is None and await asyncio.to_thread(git.github_remote, Path(project)):
            return WAY_WAITS
        return None

    async def _take_live(self: "AgentRunner", ctx: Ctx, owner_id: str, said: str | None) -> str:
        """take_in of a piece of this turn, its copy live: through `_into_project` as the user's
        yes on Ready for you goes (`asked`), only where nothing of it would wait on a card - else
        WAITS, all of it left (a branch's: what a card would ask is found as it would ask it, and
        kept: `card_closed.word`)."""
        owner, copy = self._ctxs[owner_id], self._copies.get(owner_id)
        if copy is None:  # (looked for live a moment ago, under the turn's take_in lock)
            return WAITS.format(why=NOT_ALONE)
        tests = waiting.tests_of(self._lead_waits[owner_id])
        if why := self._closed_why(ctx, True, tests):
            return WAITS.format(why=why)
        if take_in_gates.gate(self._take_in_level(ctx), True, tests) != "A":
            # The user's up-front word (C): below Full auto, or red, the way in by itself would
            # card it - kept now, its card's own Take in takes it, as in a later turn.
            kept = self._wait_for_lead(owner_id)
            return await self._take_kept(ctx, kept, said) if kept else WAITS.format(why=NOT_ALONE)
        if copy.branch:
            why = await self._way_why(ctx, str(copy.project))
        else:
            files: dict[str, dict] = {}
            why = await self._copy_changes(owner, copy, files)
            why = why or waiting.held_why(list(files.values()))
        if why:
            return WAITS.format(why=why)
        self._taking.add(owner_id)
        self._lead_waits.pop(owner_id, None)  # (on its way in: dropped once in, as any copy)
        try:
            told = await self._into_project(owner, copy, "completed", lambda: None, asked=True)
        finally:
            self._taking.discard(owner_id)
        return self._taken_said(ctx, owner_id, owner.name, said, told)

    async def _take_kept(self: "AgentRunner", ctx: Ctx, merge_id: str, said: str | None) -> str:
        """take_in of a piece kept on its card (an earlier turn's): the card's own Take in
        (`decide_kept`), where the gates let it and every file would go in with nobody asked."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            agent = session.get_one(Agent, merge.agent_id)
            same, tests = merge.run_id == ctx.run_id, waiting.tests_of(merge.check)
            files, branch = list(merge.files), (agent.copy or {}).get("on_branch")
            name, folder = agent.name, merge.kept_in or ""
        if why := self._closed_why(ctx, same, tests):
            return WAITS.format(why=why)
        why = await self._way_why(ctx, ctx.root or folder) if branch else None
        if why := why or waiting.held_why(files):
            return WAITS.format(why=why)
        await self.decide_kept(merge_id, "approve")
        return self._taken_said(ctx, agent.id, name, said, "")

    def _taken_said(
        self: "AgentRunner", ctx: Ctx, owner_id: str, name: str, said: str | None, told: str
    ) -> str:
        """take_in's answer, by the agent's newest card as it stands now: taken whole - on record
        as the Orchestrator's, on `said` - TAKEN or MERGED <sha>; else WAITS (kept on its card,
        marked as waiting still), with `told` beside where it says more."""
        with self._factory() as session:
            merge = session.scalar(
                select(Merge)
                .where(Merge.agent_id == owner_id)
                .order_by(Merge.created_at.desc(), literal_column("merges.rowid").desc())
                .limit(1)
            )
            if merge is None:
                return WAITS.format(why=NOTHING_WAITS.format(name=name))
            whole = merge.status == "applied" and all(
                one["state"] == "applied" for one in waiting.counted(merge.files)
            )
            if whole:
                words = waiting.said_kept(said)
                merge.taken = {"by": "orchestrator", "said": words, "run": ctx.run_id}
            elif merge.status == "interrupted" and merge.kept_in:
                merge.taken, merge.branch = {"waits": True}, None
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            sha, state = (merge.commit or {}).get("sha"), merge.branch or {}
            why = waiting.held_why(merge.files)
            count = waiting.files_said(merge.files)
            red = waiting.tests_of(merge.check) == "failed"
            partly = merge.status == "applied"  # (some of it in: a file moved at the last look)
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)
        if whole and sha and state.get("name"):
            answer = MERGED.format(sha=sha[:7], branch=state["name"], into=state.get("into"))
        elif whole:
            answer = TAKEN.format(name=name, files=count)
        else:
            answer = WAITS.format(why=RED if red else why or NOT_ALONE)
        return f"{answer}\n\n{told}" if partly and not whole and told else answer

    # --- each turn's list -------------------------------------------------------------

    def _waiting_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The Orchestrator's list of earlier turns' work still waiting for it in this chat
        (`waiting.waiting_block`), made once a turn - its instructions stay the same at each step,
        and a summary cannot lose it: it is read from the cards. "" where there is none, or the
        Orchestrator takes nothing in."""
        if ctx.depth or ctx.answering or ctx.discussion or not self._gates_of(ctx.run_id):
            return ""
        if (made := self._waiting_lists.get(ctx.run_id)) is not None:
            return made
        level = session.get_one(Conversation, ctx.cid).permission_mode
        lines = []
        for merge, agent in _waiting(session, ctx.cid):
            if merge.run_id == ctx.run_id:
                continue
            tests = waiting.tests_of(merge.check)
            _open, may = take_in_gates.ceiling(self._gates_of(ctx.run_id), level, False, tests)
            branch, check = (agent.copy or {}).get("on_branch"), merge.check
            line = waiting.waiting_line(agent.name, agent.task, merge.files, branch, check, may)
            lines.append(line)
        made = self._waiting_lists[ctx.run_id] = waiting.waiting_block(lines)
        return made


def _project_key(project: Path | str) -> str:
    """A folder as one key however it was spelt (`AgentRunner`'s own, for a copy's project)."""
    return os.path.normcase(str(Path(project).resolve()))


def _waiting(session, cid: str) -> list[tuple[Merge, Agent]]:
    """The chat's pieces kept for the Orchestrator's take_in and not decided, oldest first."""
    found = session.execute(
        select(Merge, Agent)
        .join(Run, Run.id == Merge.run_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(
            Run.conversation_id == cid,
            Merge.status == "interrupted",
            Merge.kept_in.is_not(None),
            func.json_type(Merge.taken) == "object",
        )
        .order_by(Merge.created_at)
    ).all()
    return [(merge, agent) for merge, agent in found if (merge.taken or {}).get("waits")]


def _waiting_named(session, cid: str, key: str) -> str | None:
    """The newest piece of the chat waiting for take_in by its agent's name (casefolded).
    shortcut: two of one name in two turns - the newest; name them apart if that is seen."""
    named = [merge.id for merge, agent in _waiting(session, cid) if agent.name.casefold() == key]
    return named[-1] if named else None


def _went_in(session, run_id: str, key: str) -> bool:
    """Whether the Orchestrator took that agent's work in earlier in this turn."""
    found = session.execute(
        select(Merge.taken, Agent.name)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(func.json_type(Merge.taken) == "object", Merge.status == "applied")
    ).all()
    return any(
        (taken or {}).get("run") == run_id and name.casefold() == key for taken, name in found
    )
