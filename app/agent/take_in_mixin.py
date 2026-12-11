"""The Orchestrator takes an agent's finished work into the project, not KOLONİ (0.1.14):
`TakeInMixin`, for every Orchestrator in a plain chat turn the user started (`_takes_in`).

- An agent's finished work waits where it is - its copy live, its branch unmerged - and its opener
  gets the facts under its report (`_waits_aside`: the turn's way into the project, `_into_project`,
  stops there). The program's own take-in is off for it, at every level.
- take_in (`_take_in_call`) puts one named piece in through the existing mechanics -
  `_into_project` in the turn it began to wait at Full auto, the card's own `decide_kept` else -
  where `take_in_gates.ceiling` lets it and nothing of it would wait on a card; else WAITS, with
  why. The take-in and its record are one step a Stop does not split (`to_its_end`); the record
  says the Orchestrator did it, with the words it quoted (`Merge.taken`), on the card and in
  Decided for you.
- At the turn's end, on every way out, each piece not taken in is kept as a kept copy is
  (`_keep_copy`), and waits on its card; the turn ends. Each later turn's instructions list what
  still waits, each piece with its handle ("Coder #3f2a91": `_waiting_told`).
Recipe, To-do, story and ☾ Away turns keep 0.1.13's way in until their slices."""

import asyncio
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app import git
from app.agent import take_in_gates, waiting
from app.agent.ctx import Ctx, to_its_end
from app.agent.merge import unchosen
from app.agent.take_in_texts import (
    ALREADY_IN,
    BRANCH_WAITS,
    MERGED,
    NAMES_MORE,
    NOT_ALONE,
    NOT_SAID,
    NOTHING_WAITS,
    PR_WAITS,
    RED,
    ROOT_OF_PART,
    TAKE_IN_SCHEMA,
    TAKEN,
    TAKEN_EARLIER,
    UNCHECKED,
    WAITS,
    WAY_WAITS,
)
from app.agent.words import OPEN
from app.db.models import Agent, Conversation, Merge, Project, Run
from app.shapes.serialize import merge_out
from app.toolbox.tools import ToolError
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_copy`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or your Take in"
HANDLE = re.compile(r"^(.*?)\s*#([0-9a-f]{4,32})$")  # "Coder #3f2a91": a waiting piece's handle
HANDLE_LEN = 6
# Turns whose way in is not this slice's (`_takes_in`): ☾ Away jobs, To-do and story turns, an
# Orchestrator on a branch of its own.
NOT_HERE = ("_away_jobs", "_todo_turns", "_branch_runs", "_story_runs", "_closes_story")


class TakeInMixin:
    """The Orchestrator's take_in and the work that waits for it, of `AgentRunner`."""

    def _take_in_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part for take_in."""
        # Whether each turn's Orchestrator takes work in (`_takes_in`), decided once a turn.
        self._take_in_turns: dict[str, bool] = {}
        # A finished agent's live copy that waits for take_in: its owner, and its check.
        self._lead_waits: dict[str, dict | None] = {}
        # The owners a take_in is putting in now: no card of theirs waits (`card_closed.word`).
        self._taking: set[str] = set()
        # One take_in at a time in a turn (a CLI may call twice at once); each turn's list.
        self._take_in_locks: dict[str, asyncio.Lock] = {}
        self._waiting_lists: dict[str, str] = {}

    def _take_in_forget(self: "AgentRunner", run_id: str) -> None:
        """`_lead_tools_forget`'s part: the turn is over."""
        for one in (self._take_in_turns, self._take_in_locks, self._waiting_lists):
            one.pop(run_id, None)

    def _takes_in(self: "AgentRunner", run_id: str) -> bool:
        """Whether this turn's Orchestrator takes work in itself (take_in, the facts, the list): a
        plain chat turn the user started from the app's own page (`Run.by_user`) - whatever its
        provider - not a ☾ Away job's, a To-do task's or a story's, nor one on a branch of its own
        (`NOT_HERE`); a recipe's is held apart where it runs (`_recipe_copy`). Decided once a turn,
        as its tools are first built."""
        if (held := self._take_in_turns.get(run_id)) is not None:
            return held
        if not take_in_gates.ON or any(run_id in getattr(self, one) for one in NOT_HERE):
            held = False
        else:
            with self._factory() as session:
                run = session.get(Run, run_id)
                held = run is not None and run.by_user
        self._take_in_turns[run_id] = held
        return held

    def _held_for_lead(self: "AgentRunner", owner: Ctx, copy: copies.Copy) -> bool:
        """Whether a sub-agent's copy waits for its Orchestrator's take_in: in a turn that takes
        work in (`_takes_in`), not a recipe's copy or one beside it, nor a candidate's, its copy of
        the project itself."""
        return (
            bool(owner.depth)
            and self._takes_in(owner.run_id)
            and owner.run_id not in self._recipe_copy
            and owner.agent_id not in self._candidates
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
        them (`_own_check`, `_check`; not on a clash), its clause `take_in_gates.ceiling`'s. None:
        on its way in, as before - also where it changed nothing take_in could take, or could not
        be read."""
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
        tests = waiting.tests_of(check)
        _open, may = take_in_gates.ceiling(
            self._take_in_level(owner), True, tests, bool(copy.branch)
        )
        return waiting.facts_line(owner.name, list(files.values()), copy.branch, check, may)

    def _take_in_level(self: "AgentRunner", ctx: Ctx) -> str:
        with self._factory() as session:
            return session.get_one(Conversation, ctx.cid).permission_mode

    def _wait_for_lead(self: "AgentRunner", owner: str) -> str | None:
        """A piece that waits is kept on its card, as a kept copy is (`_keep_copy`), marked as the
        Orchestrator's to take in (`Merge.taken`) - with what 0.1.13 would have asked the user for
        that the kept card no longer shows (a branch's card's note, a part copy's root file):
        take_in answers WAITS with it. Its card's id; None: nothing kept.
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
            root = copy.part is not None and any(
                "/" not in one["path"] for one in merge.files if one["state"] in OPEN
            )
            why = (merge.branch or {}).get("note") or (ROOT_OF_PART if root else None)
            merge.taken, merge.branch = {"waits": True, "why": why}, None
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

    def _take_in_here(self: "AgentRunner", ctx: Ctx) -> bool:
        return (
            ctx.root is not None
            and self._takes_in(ctx.run_id)
            and ctx.run_id not in self._recipe_copy
        )

    def _take_in_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part: take_in, where the turn takes work in (`_takes_in`)."""
        if self._take_in_here(ctx):
            schemas.append(TAKE_IN_SCHEMA)

    async def _take_in_call(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The take_in tool: the ONE piece `agent` names put into the project - one call of a turn
        at a time - and its first line TAKEN, MERGED <sha>, WAITS: <why> or ALREADY IN (`_piece`
        says which piece). `said`: the words it quotes, recorded as given (masked, cut), not
        checked. ToolError where it is not offered - not in a recipe's turn either - or `agent` is
        missing."""
        if not self._take_in_here(ctx):
            raise ToolError("take_in is not available here")
        name = args.get("agent")
        if not isinstance(name, str) or not name.strip():
            raise ToolError("missing required argument: agent")
        said = args.get("said") if isinstance(args.get("said"), str) else None
        async with self._take_in_locks.setdefault(ctx.run_id, asyncio.Lock()):
            kind, found = self._piece(ctx, name.strip())
            if kind == "live":
                return await self._take_live(ctx, found, said)
            if kind == "kept":
                return await self._take_kept(ctx, found, said)
            return found

    def _piece(self: "AgentRunner", ctx: Ctx, named: str) -> tuple[str, str]:
        """Which piece a take_in names: ("live", owner) - this turn's agent of that name, its copy
        waiting; ("kept", card) - a kept one, by its handle, or by a name only one waiting piece of
        this turn, else of the chat, has; ("said", answer) - none: ALREADY IN where that name's (or
        handle's) work went in this turn - never an older namesake -, a refusal that lists the
        handles where the name fits more than one, else nothing waits by that name."""
        match = HANDLE.match(named)
        name, handle = (match.group(1), match.group(2)) if match else (named, None)
        key = name.casefold()
        nothing = ("said", WAITS.format(why=NOTHING_WAITS.format(name=named)))
        with self._factory() as session:
            pieces = _waiting(session, ctx.cid)
            if handle:
                one = [
                    m.id for m, a in pieces if m.id.startswith(handle) and a.name.casefold() == key
                ]
                if one:
                    return "kept", one[0]
                went = _went_in(session, ctx.run_id, key, handle)
                return ("said", ALREADY_IN.format(name=named)) if went else nothing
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
                return "live", live
            here = [m.id for m, a in pieces if a.name.casefold() == key and m.run_id == ctx.run_id]
            if len(here) == 1:
                return "kept", here[0]
            if _went_in(session, ctx.run_id, key):
                return "said", ALREADY_IN.format(name=named)
            older = [(m, a) for m, a in pieces if a.name.casefold() == key]
            mine = session.scalar(
                select(func.count())
                .select_from(Agent)
                .where(Agent.run_id == ctx.run_id, Agent.depth > 0, func.lower(Agent.name) == key)
            )
            if len(older) == 1 and not mine:
                return "kept", older[0][0].id
            if older:
                listed = ", ".join(_handle_of(m, a) for m, a in older)
                return "said", WAITS.format(why=NAMES_MORE.format(name=named, handles=listed))
        return nothing

    def _closed_why(
        self: "AgentRunner", ctx: Ctx, same_turn: bool, tests: str, branch: bool = False
    ) -> str | None:
        """Why KOLONİ leaves a piece to the user's card whatever the model reads (`UNCHECKED`,
        `BRANCH_WAITS`); None: `take_in_gates.ceiling` lets it."""
        level = self._take_in_level(ctx)
        if take_in_gates.ceiling(level, same_turn, tests, branch)[0]:
            return None
        if tests not in take_in_gates.VOUCHED:
            return UNCHECKED.format(tests=tests)
        return BRANCH_WAITS if branch else NOT_SAID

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
        """take_in of a piece of this turn, its copy live. At Full auto, its tests not failed:
        through `_into_project` as the user's yes on Ready for you goes (`asked`), only where
        nothing of it would wait on a card - a card raised all the same is kept at once
        (`card_closed.word`) and answered WAITS. Else (the user's up-front word): kept, and its
        card's own Take in decides it (`_take_kept`)."""
        owner, copy = self._ctxs[owner_id], self._copies.get(owner_id)
        if copy is None:  # (looked for live a moment ago, under the turn's take_in lock)
            return WAITS.format(why=NOT_ALONE)
        tests = waiting.tests_of(self._lead_waits[owner_id])
        if why := self._closed_why(ctx, True, tests, bool(copy.branch)):
            return WAITS.format(why=why)
        if take_in_gates.gate(self._take_in_level(ctx), True, tests) != "A":
            kept = self._wait_for_lead(owner_id)
            return await self._take_kept(ctx, kept, said) if kept else WAITS.format(why=NOT_ALONE)
        if copy.branch:
            why = await self._way_why(ctx, str(copy.project))
        else:
            files: dict[str, dict] = {}
            why = await self._copy_changes(owner, copy, files)
            root = copy.part is not None and any(
                "/" not in path for path, one in files.items() if one["state"] in OPEN
            )
            why = why or waiting.held_why(list(files.values())) or (ROOT_OF_PART if root else None)
        if why:
            return WAITS.format(why=why)
        return await to_its_end(self._taken_live(ctx, owner, copy, said))

    async def _taken_live(
        self: "AgentRunner", ctx: Ctx, owner: Ctx, copy: copies.Copy, said: str | None
    ) -> str:
        """`_take_live`'s way in and its record, run to their end whatever Stop comes: the card
        stamped is the one this way in made (not one of the user's)."""
        with self._factory() as session:
            before = set(session.scalars(select(Merge.id).where(Merge.agent_id == owner.agent_id)))
        self._taking.add(owner.agent_id)
        self._lead_waits.pop(owner.agent_id, None)  # (on its way in: dropped once in, as any copy)
        try:
            told = await self._into_project(owner, copy, "completed", lambda: None, asked=True)
        finally:
            self._taking.discard(owner.agent_id)
        with self._factory() as session:
            made = session.scalar(
                select(Merge.id)
                .where(Merge.agent_id == owner.agent_id, Merge.id.not_in(before))
                .order_by(Merge.created_at.desc())
                .limit(1)
            )
        if made is None:
            return WAITS.format(why=NOTHING_WAITS.format(name=owner.name))
        return self._taken_said(ctx, made, owner.name, said, told)

    async def _take_kept(self: "AgentRunner", ctx: Ctx, merge_id: str, said: str | None) -> str:
        """take_in of a piece kept on its card: the card's own Take in (`decide_kept`), where
        `take_in_gates.ceiling` lets it, it is no branch's, nothing kept it for the user (`why` on
        its record) and every file would go in with nobody asked - decided and recorded as one
        step a Stop does not split."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            agent = session.get_one(Agent, merge.agent_id)
            same, tests = merge.run_id == ctx.run_id, waiting.tests_of(merge.check)
            files, branch = list(merge.files), bool((agent.copy or {}).get("on_branch"))
            name, kept_why = agent.name, (merge.taken or {}).get("why")
        if why := self._closed_why(ctx, same, tests, branch) or (branch and BRANCH_WAITS):
            return WAITS.format(why=why)
        if why := kept_why or waiting.held_why(files):
            return WAITS.format(why=why)
        return await to_its_end(self._taken_kept(ctx, merge_id, name, said))

    async def _taken_kept(
        self: "AgentRunner", ctx: Ctx, merge_id: str, name: str, said: str | None
    ) -> str:
        """`_take_kept`'s decision and its record: stamped only where this call decided it - a
        click of the user's on its way is theirs (`decide_kept` answers False), never credited to
        the Orchestrator."""
        if await self.decide_kept(merge_id, "approve"):
            return self._taken_said(ctx, merge_id, name, said, "")
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            done = merge.status == "applied"
        return ALREADY_IN.format(name=name) if done else WAITS.format(why=NOT_ALONE)

    def _taken_said(
        self: "AgentRunner", ctx: Ctx, merge_id: str, name: str, said: str | None, told: str
    ) -> str:
        """take_in's answer, by the card this take-in decided (`merge_id`): taken whole - on record
        as the Orchestrator's, with the words it quoted - TAKEN (`TAKEN_EARLIER` where the work was
        made in an earlier turn: Undo is that turn's) or MERGED <sha>; else WAITS (kept on its
        card, marked as waiting still), with `told` beside where some of it went in."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            whole = merge.status == "applied" and all(
                one["state"] == "applied" for one in waiting.counted(merge.files)
            )
            if whole:
                words = waiting.said_kept(said)
                merge.taken = {"by": "orchestrator", "said": words, "run": ctx.run_id}
            elif merge.status == "interrupted" and merge.kept_in:
                merge.taken = {"waits": True, "why": (merge.taken or {}).get("why")}
                merge.branch = None
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            sha, state = (merge.commit or {}).get("sha"), merge.branch or {}
            why = (merge.taken or {}).get("why") or waiting.held_why(merge.files)
            count = waiting.files_said(merge.files)
            red = waiting.tests_of(merge.check) == "failed"
            partly = merge.status == "applied"  # (some of it in: a file moved at the last look)
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)
        if whole and sha and state.get("name"):
            answer = MERGED.format(sha=sha[:7], branch=state["name"], into=state.get("into"))
        elif whole:
            said_as = TAKEN if run_id == ctx.run_id else TAKEN_EARLIER
            answer = said_as.format(name=name, files=count)
        else:
            answer = WAITS.format(why=RED if red else why or NOT_ALONE)
        return f"{answer}\n\n{told}" if partly and not whole and told else answer

    # --- each turn's list -------------------------------------------------------------

    def _waiting_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The Orchestrator's list of earlier turns' work still waiting for it in this chat
        (`waiting.waiting_block`), each piece named with its handle ("Coder #3f2a91"), made once a
        turn - its instructions stay the same at each step, and a summary cannot lose it: it is
        read from the cards. "" where there is none, or the turn takes nothing in."""
        if ctx.depth or ctx.answering or ctx.discussion or not self._take_in_here(ctx):
            return ""
        if (made := self._waiting_lists.get(ctx.run_id)) is not None:
            return made
        level = session.get_one(Conversation, ctx.cid).permission_mode
        lines = []
        for merge, agent in _waiting(session, ctx.cid):
            if merge.run_id == ctx.run_id:
                continue
            tests, branch = waiting.tests_of(merge.check), (agent.copy or {}).get("on_branch")
            held, may = take_in_gates.ceiling(level, False, tests, bool(branch))
            if (merge.taken or {}).get("why"):
                may = take_in_gates.WAITS_FOR_USER
            line = waiting.waiting_line(
                _handle_of(merge, agent), agent.task, merge.files, branch, merge.check, may
            )
            lines.append(line)
        made = self._waiting_lists[ctx.run_id] = waiting.waiting_block(lines)
        return made


def _project_key(project: Path | str) -> str:
    """A folder as one key however it was spelt (`AgentRunner`'s own, for a copy's project)."""
    return os.path.normcase(str(Path(project).resolve()))


def _handle_of(merge: Merge, agent: Agent) -> str:
    """A waiting piece's name in the list and in a take_in: its agent's and its card's short id."""
    return f"{agent.name} #{merge.id[:HANDLE_LEN]}"


def _is(agent: Agent, key: str) -> bool:
    return agent.name.casefold() == key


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


def _went_in(session, run_id: str, key: str, handle: str | None = None) -> bool:
    """Whether the Orchestrator took in, earlier in this turn, the work of an agent of that name
    (casefolded) - of that card, where a handle names it."""
    found = session.execute(
        select(Merge.id, Merge.taken, Agent.name)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(func.json_type(Merge.taken) == "object", Merge.status == "applied")
    ).all()
    return any(
        (taken or {}).get("run") == run_id
        and name.casefold() == key
        and (handle is None or merge_id.startswith(handle))
        for merge_id, taken, name in found
    )
