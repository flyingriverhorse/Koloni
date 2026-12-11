"""The Orchestrator takes an agent's finished work into the project, not KOLONİ (0.1.14):
`TakeInMixin`, for every Orchestrator in a plain chat turn the user started (`_takes_in`).

No lifecycle of its own: a piece that waits for the Orchestrator IS a card of 0.1.13's.
- A plain copy is kept live at once, as a stopped agent's is (`_keep_live`): a kept card, its
  check run first as Take in runs it; told to go on, its agent gets the copy back and the card is
  withdrawn (`_give_back`). Its card is marked (`Merge.taken`'s "waits"): later turns list it.
- A branch goes as 0.1.13's does - merged by itself at Full auto where nothing asks, else on its
  "Merge into" card: KOLONİ has no card of a branch that stays answerable after its turn, and
  builds none; take_in answers WAITS for it (`BRANCH_WAITS`).
- take_in (`_take_in_call`) resolves ONE card (`_card`), asks `take_in_gates.ceiling`, and calls
  what the card's own button calls (`decide_kept`) only where 0.1.13 would have taken it in with
  nobody asked; else WAITS, with why. Only the decision and its record run to their end whatever
  Stop comes (`to_its_end`); the record says the Orchestrator did it, which files it brought in
  and the words it quoted, and the turn's Checked row says so as after the user's own click.
Recipe, To-do, story and ☾ Away turns keep 0.1.13's way in until their slices."""

import asyncio
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app.agent import take_in_gates, waiting
from app.agent.ctx import Ctx, to_its_end
from app.agent.merge import unchosen
from app.agent.take_in_texts import (
    ALREADY_IN,
    BRANCH_WAITS,
    NAMES_MORE,
    NOT_ALONE,
    NOTHING_WAITS,
    ROOT_OF_PART,
    TAKE_IN_SCHEMA,
    TAKEN,
    TAKEN_EARLIER,
    TAKEN_PART,
    UNCHECKED,
    WAITS,
)
from app.agent.words import OPEN, SECRET_IN_COPY, SECRET_NOT_SHOWN
from app.checked import proof_before
from app.db.models import Agent, Conversation, Merge, Run
from app.shapes.serialize import merge_out, message_out
from app.toolbox.tools import ToolError
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_live`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or your Take in"
HANDLE_LEN = 6
# "Coder #3f2a91": a card's handle - its id's first `HANDLE_LEN` characters, whole or not at all.
HANDLE = re.compile(r"^(.*?)\s*#([0-9a-f]{6})$")
# Turns whose way in is not this slice's (`_takes_in`): ☾ Away jobs, To-do and story turns, an
# Orchestrator on a branch of its own.
NOT_HERE = ("_away_jobs", "_todo_turns", "_branch_runs", "_story_runs", "_closes_story")


class TakeInMixin:
    """The Orchestrator's take_in, of `AgentRunner`."""

    def _take_in_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part for take_in."""
        # Whether each turn's Orchestrator takes work in (`_takes_in`), decided once a turn.
        self._take_in_turns: dict[str, bool] = {}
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
        """`_into_project`'s step where a plain copy's finished work waits for the Orchestrator:
        kept live on its card (`_kept_for_lead`), its tests run first as Take in runs them (not on a
        clash), and what its opener is told, the facts. Under the protection `_into_project` gives
        its own way in: a Stop keeps the copy on its card as it stands, an error keeps it too
        (`_keep_copy`, as `_into_project` does) - the work ends on a card. None: on its way in, as
        before - a branch's (0.1.13's own, `take_in` answers WAITS), and where it changed nothing a
        card would offer or could not be read."""
        if asked or status != "completed" or copy.branch or not self._held_for_lead(owner, copy):
            return None
        check, root = None, False
        try:
            files: dict[str, dict] = {}
            if await self._copy_changes(owner, copy, files) or not [
                one for one in waiting.counted(list(files.values())) if one["state"] != "refused"
            ]:
                return None
            owns, check = await self._own_check(owner, copy, list(files))
            root = copy.part is not None and any(
                "/" not in path for path, one in files.items() if one["state"] in OPEN
            )
            if check and owns and not unchosen(list(files.values()), {}):
                await self._check(owner, copy, files, check, {}, None, owns)
        except asyncio.CancelledError:  # (Stop: kept as it stands, its check cut short)
            ended()
            self._kept_for_lead(owner, copy, check, ROOT_OF_PART if root else None)
            raise
        except Exception as exc:
            ended()
            self._keep_copy(owner.agent_id, f"interrupted by an error ({exc!r})")
            raise
        ended()
        self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        return self._kept_for_lead(owner, copy, check, ROOT_OF_PART if root else None)

    def _kept_for_lead(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, check: dict | None, why: str | None
    ) -> str:
        """A finished plain copy kept live on its card, as a stopped agent's is (`_keep_live`),
        marked as waiting for the Orchestrator (with `why` where 0.1.13 would have asked the user
        for a reason the kept card does not show: a part copy's root file); its facts."""
        self._keep_live(owner.agent_id, copy, WAITS_KEPT, None, check)
        with self._factory() as session:
            merge = session.scalar(
                select(Merge).where(
                    Merge.agent_id == owner.agent_id, Merge.kept_in == str(copy.root)
                )
            )
            if merge is None:  # (nothing kept: nothing changed after all)
                return ""
            merge.taken = {"waits": True, "why": why}
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            files, check = list(merge.files), merge.check
            named = f"{owner.name} #{merge.id[:HANDLE_LEN]}"
        self.bus.emit(owner.cid, run_id, "merge.updated", payload)
        tests = waiting.tests_of(check)
        _open, may = take_in_gates.ceiling(self._take_in_level(owner), True, tests)
        if why:
            may = take_in_gates.WAITS_FOR_USER
        return waiting.facts_line(named, files, None, check, may)  # (named by its card)

    def _take_in_level(self: "AgentRunner", ctx: Ctx) -> str:
        with self._factory() as session:
            return session.get_one(Conversation, ctx.cid).permission_mode

    async def _keep_given_back(self: "AgentRunner", run_id: str) -> None:
        """The turn ends with a copy given back still at work: kept for the user again, with what
        was done since, as `_keep_stopped` keeps one, before its copies go (`_release_run`).
        (0.1.13's, moved here unchanged: `app/agent/__init__.py` has no room.)"""
        for owner in [
            a for a in self._given_back if a in self._ctxs and self._ctxs[a].run_id == run_id
        ]:
            copy = self._copies.get(owner)
            if copy is not None:
                await self._keep_stopped(owner, copy)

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
        """The take_in tool: the ONE card `agent` names (`_card`) decided by what its button calls -
        one call of a turn at a time - and its first line TAKEN, MERGED <sha>, WAITS: <why> or
        ALREADY IN. `said`: the words it quotes, recorded as given (masked, cut), not checked.
        ToolError where it is not offered - not in a recipe's turn either - or no `agent`."""
        if not self._take_in_here(ctx):
            raise ToolError("take_in is not available here")
        name = args.get("agent")
        if not isinstance(name, str) or not name.strip():
            raise ToolError("missing required argument: agent")
        said = args.get("said") if isinstance(args.get("said"), str) else None
        async with self._take_in_locks.setdefault(ctx.run_id, asyncio.Lock()):
            merge_id, answer = self._card(ctx, " ".join(name.split()))
            if merge_id is None:
                return answer
            return await self._take_kept(ctx, merge_id, said)

    def _card(self: "AgentRunner", ctx: Ctx, named: str) -> tuple[str | None, str]:
        """The one card a take_in names, or none and the answer: by its handle ("Coder #3f2a91",
        whole); else by its agent's name where that name fits one takeable card of the chat and no
        other agent of this turn bears it - ALREADY IN where this turn's agent of that name went in
        by take_in, a refusal that lists the handles where it fits more than one, else nothing
        waits by that name. Names are compared casefolded, in Python."""
        match = HANDLE.match(named)
        name, handle = (match.group(1), match.group(2)) if match else (named, None)
        key = name.casefold()
        nothing = None, WAITS.format(why=NOTHING_WAITS.format(name=named))
        with self._factory() as session:
            cards = [(m, a) for m, a in _waiting(session, ctx.cid) if _is(a, key)]
            if handle is not None:
                one = [m.id for m, _a in cards if m.id[:HANDLE_LEN] == handle]
                if len(one) == 1:
                    return one[0], ""
                went = _went_in(session, ctx.run_id, key, handle)
                return (None, ALREADY_IN.format(name=named)) if went else nothing
            mine = [
                a
                for a in session.scalars(
                    select(Agent).where(Agent.run_id == ctx.run_id, Agent.depth > 0)
                )
                if _is(a, key)
            ]
            others = [a for a in mine if a.id not in {card.agent_id for card, _a in cards}]
            if len(cards) == 1 and not others:
                return cards[0][0].id, ""
            if (others or not cards) and _went_in(session, ctx.run_id, key):
                return None, ALREADY_IN.format(name=named)
            if not cards and any((a.copy or {}).get("on_branch") for a in others):
                return None, WAITS.format(why=BRANCH_WAITS)  # (a branch goes as in 0.1.13)
            if cards:
                listed = ", ".join(_handle_of(m, a) for m, a in cards)
                return None, WAITS.format(why=NAMES_MORE.format(name=named, handles=listed))
        return nothing

    def _closed_why(self: "AgentRunner", ctx: Ctx, same_turn: bool, tests: str) -> str | None:
        """Why KOLONİ leaves a piece to the user's card whatever the model reads: its tests did
        not vouch for it (`UNCHECKED`); None: `take_in_gates.ceiling` lets it."""
        if take_in_gates.ceiling(self._take_in_level(ctx), same_turn, tests)[0]:
            return None
        return UNCHECKED.format(tests=tests)

    async def _take_kept(self: "AgentRunner", ctx: Ctx, merge_id: str, said: str | None) -> str:
        """take_in of a kept copy's card: what its Take in button calls (`decide_kept`), where
        `take_in_gates.ceiling` lets it, nothing kept it for the user (`why` on its record) and
        every file would go in with nobody asked - the decision and its record one step a Stop
        does not split."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            agent = session.get_one(Agent, merge.agent_id)
            same, tests = merge.run_id == ctx.run_id, waiting.tests_of(merge.check)
            files, name, kept_why = list(merge.files), agent.name, (merge.taken or {}).get("why")
        if why := self._closed_why(ctx, same, tests):
            return WAITS.format(why=why)
        if why := kept_why or waiting.held_why(files):
            return WAITS.format(why=why)
        return await to_its_end(self._taken_kept(ctx, merge_id, name, said))

    async def _taken_kept(
        self: "AgentRunner", ctx: Ctx, merge_id: str, name: str, said: str | None
    ) -> str:
        """`_take_kept`'s decision and its record: what its Take in button calls, then what the
        user's click is followed by (`_taken_said`). Stamped only with what this call brought in -
        a click of the user's on its way is theirs (`decide_kept` answers False)."""
        with self._factory() as session:
            before = _applied(session.get_one(Merge, merge_id))
        if await self.decide_kept(merge_id, "approve"):
            return self._taken_said(ctx, merge_id, name, said, before)
        with self._factory() as session:
            done = session.get_one(Merge, merge_id).status == "applied"
        return ALREADY_IN.format(name=name) if done else WAITS.format(why=NOT_ALONE)

    def _taken_said(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        before: set[str],
    ) -> str:
        """take_in's answer and record, by the card it decided, file by file: what this call
        brought in (applied now, not before) is on record as the Orchestrator's, with the words it
        quoted (`Merge.taken`'s "files") - and, as after the user's own Take in, the card held for a
        drop in tests moves the last green state (`proof_before.green_taken_in`). The answer: TAKEN
        (`TAKEN_EARLIER` where the work was made in an earlier turn: Undo is that turn's), TAKEN IN
        PART (what went in, what waits and why), or WAITS - nothing went in."""
        note = None
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            ours = sorted(_applied(merge) - before)
            whole = merge.status == "applied" and all(
                one["state"] == "applied" for one in waiting.counted(merge.files)
            )
            if ours:
                words = waiting.said_kept(said)
                merge.taken = {
                    "by": "orchestrator",
                    "said": words,
                    "run": ctx.run_id,
                    "files": ours,
                }
                note = proof_before.green_taken_in(session, merge) if whole else None
                session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            left = [one for one in waiting.counted(merge.files) if one["state"] != "applied"]
            why = (merge.taken or {}).get("why") or waiting.held_why(left) or NOT_ALONE
            told = message_out(note) if note is not None else None
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)
        if told is not None:
            self.bus.emit(told["conversation_id"], told["run_id"], "message.completed", told)
        if not ours:
            return WAITS.format(why=why)
        if left:
            paths = ", ".join(one["path"] for one in left if one.get("note") != SECRET_IN_COPY)
            return TAKEN_PART.format(
                taken=", ".join(ours), name=name, left=paths or SECRET_NOT_SHOWN, why=why
            )
        said_as = TAKEN if run_id == ctx.run_id else TAKEN_EARLIER
        return said_as.format(name=name, files=waiting.files_said(merge.files))

    # --- each turn's list -------------------------------------------------------------

    def _waiting_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The Orchestrator's list of earlier turns' work still waiting for it in this chat
        (`waiting.waiting_block`), each piece named with its card's handle ("Coder #3f2a91"), made
        once a turn - its instructions stay the same at each step, and a summary cannot lose it:
        it is read from the cards. "" where there is none, or the turn takes nothing in."""
        if ctx.depth or ctx.answering or ctx.discussion or not self._take_in_here(ctx):
            return ""
        if (made := self._waiting_lists.get(ctx.run_id)) is not None:
            return made
        level = session.get_one(Conversation, ctx.cid).permission_mode
        lines = []
        for merge, agent in _waiting(session, ctx.cid):
            if merge.run_id == ctx.run_id:
                continue
            _open, may = take_in_gates.ceiling(level, False, waiting.tests_of(merge.check))
            if (merge.taken or {}).get("why"):
                may = take_in_gates.WAITS_FOR_USER
            line = waiting.waiting_line(
                _handle_of(merge, agent), agent.task, merge.files, None, merge.check, may
            )
            lines.append(line)
        made = self._waiting_lists[ctx.run_id] = waiting.waiting_block(lines)
        return made


def _project_key(project: Path | str) -> str:
    """A folder as one key however it was spelt (`AgentRunner`'s own, for a copy's project)."""
    return os.path.normcase(str(Path(project).resolve()))


def _handle_of(merge: Merge, agent: Agent) -> str:
    """A card's name in the list and in a take_in: its agent's, and its id's first characters."""
    return f"{agent.name} #{merge.id[:HANDLE_LEN]}"


def _applied(merge: Merge) -> set[str]:
    """The paths of a card that are in the project."""
    return {one["path"] for one in merge.files if one["state"] == "applied"}


def _is(agent: Agent, key: str) -> bool:
    """Whether an agent bears a name (`key`, casefolded): compared in Python, never in SQL."""
    return agent.name.casefold() == key


def _waiting(session, cid: str) -> list[tuple[Merge, Agent]]:
    """The chat's kept cards waiting for the Orchestrator's take_in, undecided, oldest first."""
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
        select(Merge.id, Merge.taken, Agent)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(func.json_type(Merge.taken) == "object", Merge.status == "applied")
    ).all()
    return any(
        (taken or {}).get("run") == run_id
        and _is(agent, key)
        and (handle is None or merge_id[:HANDLE_LEN] == handle)
        for merge_id, taken, agent in found
    )
