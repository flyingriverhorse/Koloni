"""The Orchestrator takes an agent's finished work into the project, not KOLONİ (0.2.0):
`TakeInMixin`, for every Orchestrator but a plan turn's (`_takes_in`).

No lifecycle of its own: a piece that waits for the Orchestrator IS a card of 0.1.13's.
- A finished branch is committed and kept on a card, as a stopped agent's copy is (`_branch_waits`,
  `_keep_live`): it holds nothing open - the turn ends, the card waits, a restart keeps it. Its card
  is marked (`Merge.taken`'s "waits"): later turns list it. KOLONİ runs no test before it goes in
  (0.2.0): its agent's report says what it ran, and the Orchestrator runs the project's tests
  itself once it is in. Its Merge, and take_in, are one step at the tip as it is then
  (`_merge_waiting`, through `decide_kept`); told to go on, its agent gets its branch back
  (`_give_back`, `_free_waiting`).
- take_in (`_take_in_call`) resolves ONE card (`_card`) and calls what the card's own button
  calls (`decide_kept`) only where 0.1.13 would have taken it in with nobody asked; else WAITS,
  with why. Only the decision and its record run to their end whatever Stop comes (`to_its_end`);
  the record says the Orchestrator did it, which files it brought in and the words it quoted. Its
  `way` (0.2.1) does what the card's Merge, Open pull request or Discard does: a pull request past
  the git tool's own asking of its push (`_pr_asked`: the push question), a discard that destroys
  nothing holding work (`_left_waiting`)."""

import asyncio
import contextlib
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

from app import git
from app.agent import branch_rows, card_closed, on_top, waiting
from app.agent.bring_mixin import HELD_BROUGHT, brought_back
from app.agent.chain import chain_of
from app.agent.ctx import Ctx, to_its_end
from app.agent.merge import _as_branch, _branch_files, _kept_as, _secret_forms, waiting_branch
from app.agent.take_in_texts import (
    AT_WORK,
    BRANCH_THEIRS,
    COMMIT_FIRST,
    CONFIG_UNSAID,
    CONFLICTED,
    DISCARD_HOLDS,
    FROM_HEAD_FACT,
    HELD_BACK,
    HELD_CARD,
    HELD_NAMED,
    HELD_THEIRS,
    KEPT_TITLE,
    LOOK_FIRST,
    MARKED,
    MERGED,
    MERGED_NOTHING,
    MOVED_HOLDS,
    NAMED_CARD,
    NAMES_EARLIER,
    NAMES_MORE,
    NO_FILE,
    NOT_ALONE,
    NOT_ON_GITHUB,
    OWN_ENV,
    SECRET_CARD,
    SECRET_THEIRS,
    SENT,
    SENT_STAYS,
    STAYS_HERE,
    TAKE_IN_SCHEMA,
    TOP_IN,
    WAITS,
    WENT_BEFORE,
)
from app.agent.take_in_ways import (
    NOT_SENT,
    WAYS,
    TakeInWaysMixin,
    _by_lead,
    _measured,
    _message,
    _told_once,
    already,
    pr_shown,
)
from app.agent.waiting import NO_START, NOTHING_TO_MERGE
from app.agent.waiting import _unsaved_names as _unsaved_names
from app.agent.waiting import held_name as held_name
from app.agent.waiting import paths_said as paths_said
from app.agent.words import AGENT_TERMINAL, STOPPED_BY
from app.db.models import Agent, Conversation, Merge, Project, Run, ToolCall, now
from app.git import pr_words
from app.shapes.serialize import merge_out
from app.teams.roles import WRITE, can_change_things, find_role, title_of
from app.teams.team import only_in_project
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_branch, secret_in_push

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_live`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or for you"
HANDLE_LEN = 6
# "Coder #3f2a91": a card's handle - its id's first `HANDLE_LEN` characters, whole or not at all.
HANDLE = re.compile(r"^(.*?)\s*#([0-9a-f]{6})$")
WORDS = ("said",)  # (take_in's own text arguments: data, kept masked and cut)


# Where git holds no branch for an agent the Orchestrator opens, it works in the project itself (the
# owner, 12 Dec 2026: as their own Claude Code session does in such a folder) - the Orchestrator is
# told the fact with its report (`_no_place_told`), no more: what to make of it is its judgement.
NO_PLACE_WHY = {
    "too_big": "the project is too big for a branch of its own",
    "failed": "making its branch failed",
}
NO_PLACE_TOLD = (
    "No git branch here ({why}): {name} works in the project itself - its changes are in the "
    "project as it writes them, nothing waits on a card."
)
# On an on_branch the Orchestrator names where the turn began with git holding none.
NO_BRANCH_ASK = "leave on_branch out"


class TakeInMixin(TakeInWaysMixin):
    """The Orchestrator's take_in, of `AgentRunner`."""

    def _take_in_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part for take_in."""
        # Whether each turn's Orchestrator takes work in (`_takes_in`), decided once a turn.
        self._take_in_turns: dict[str, bool] = {}
        self._users_turns: set[str] = set()  # (of them, the user's message's or click's chain)
        # The agents the Orchestrator opened on a branch (`_branch_unasked`); and, of them, why git
        # holds none for one (`_branch_refused`): it works in the project itself - or what its
        # opener is told of one that went on on a new branch.
        self._branch_only: set[str] = set()
        self._no_place: dict[str, str] = {}
        self._new_branch: dict[str, str] = {}
        # One take_in at a time in a turn (a CLI may call twice at once); each turn's list.
        self._take_in_locks: dict[str, asyncio.Lock] = {}
        self._waiting_lists: dict[str, str] = {}

    def _held_before(
        self: "AgentRunner", branch: str, project_id: str
    ) -> tuple[dict[str, str], int]:
        """What the cards of `branch` in this project held back, by path and why
        (`state["held"]`), and how many secrets were given while its agents worked
        (`state["secrets"]`), since it was last merged or turned down there: a go-on withdraws a
        card, never what it held or knew - but a file of the project's own (`BRANCH_THEIRS`): git
        may track it by now, and each look asks anew (`_commit_line`). Never another project's
        branch of that name."""
        with self._factory() as session:
            rows = session.scalars(
                select(Merge)
                .join(Run, Run.id == Merge.run_id)
                .join(Conversation, Conversation.id == Run.conversation_id)
                .where(
                    Conversation.project_id == project_id,
                    Merge.branch["name"].as_string() == branch,
                )
                .order_by(Merge.created_at)
            ).all()
            held: dict[str, str] = {}
            secrets = 0
            for merge in rows:
                if merge.status in ("applied", "rejected"):
                    held, secrets = {}, 0
                was = (merge.branch or {}).get("held") or {}
                held.update({path: why for path, why in was.items() if why != BRANCH_THEIRS})
                secrets = max(secrets, int((merge.branch or {}).get("secrets") or 0))
            return held, secrets

    @staticmethod
    def _gone_said(state: dict, unasked: bool) -> str | None:
        """Why a card is not merged or sent on this word where it held anything back
        (`state["held"]`), or a secret was given while its agent worked (`state["secrets"]`, a
        count - never a value): a secret's value lives only in the turn it was given in, as in
        0.1.13, so such a card is the user's. Never on take_in's (`_users_why`); on the user's,
        said once on the card ("gone_shown") - their next click goes on."""
        if not (why := _users_why(state)):
            return None
        if unasked:
            return why
        if state.get("gone_shown") or not (state.get("held") or state.get("secrets")):
            return None  # (named commits: said on the card before the Merge - `NAMED_CARD`)
        state["gone_shown"] = True
        held = state.get("held") or {}
        return HELD_CARD.format(n=len(held)) if held else SECRET_CARD

    def _take_in_forget(self: "AgentRunner", run_id: str) -> None:
        """`_lead_tools_forget`'s part: the turn is over."""
        for one in (self._take_in_turns, self._take_in_locks, self._waiting_lists):
            one.pop(run_id, None)
        self._users_turns.discard(run_id)

    def _takes_in(self: "AgentRunner", run_id: str) -> bool:
        """Whether this turn's Orchestrator takes work in itself (take_in, the facts, the list) -
        every turn's, whatever its provider, but a plan turn's (`chain_of`'s head: it changes
        nothing, and its candidates are waited for in its answer: `candidates_plans`). KOLONİ takes
        no work in by itself (K1, 15 Dec 2026): a Change or Allow click's turn, one not sent from
        the app's own page, an old To-do task's, take in as the user's own message's does. Where
        its chain is the user's message or click (`Run.by_user`, `Run.users_click`), it is in
        `_users_turns` too (`_users_chain`). Decided once a turn, as its tools are first built."""
        if (held := self._take_in_turns.get(run_id)) is not None:
            return held
        held = False
        with self._factory() as session:
            head = session.get(Run, chain_of(session, run_id)[0])
            if head is not None and not head.plan_turn:
                held = True
                if head.by_user or head.users_click:
                    self._users_turns.add(run_id)
        self._take_in_turns[run_id] = held
        return held

    def _gets_branch(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether an agent the Orchestrator opens works on a git branch of its own unasked (step
        6): one that may change things, opened by the Orchestrator of a turn that takes work in
        itself (`_takes_in`: any but a plan turn) - an agent of one part too: its branch holds the
        whole project, its commands run in its part (K2) - not a CLI that works in the project
        itself (`only_in_project`: waited for), nor a Reviewer (`_review_commands`: it looks at the
        work where it is, `_copy_owner`)."""
        return (
            ctx.depth == 1
            and can_change_things(ctx.tools)
            and ctx.agent_id not in self._review_commands
            and not only_in_project(ctx.model, ctx.tools)
            and self._takes_in(ctx.run_id)
            and self._opened_by_lead(ctx)  # (not one KOLONİ opened itself before 0.2.0)
        )

    def _git_holds(self: "AgentRunner", run_id: str) -> bool:
        """Whether git could hold a branch as the turn began (`_git_start`), or as read since
        (`_git_seen`): a repository's top folder with a commit, on a branch."""
        seen = self._git_seen(run_id)
        return bool(seen and seen["branch"] and seen["head"])

    def _branch_unasked(self: "AgentRunner", ctx: Ctx, named: str | None = None) -> None:
        """An agent the Orchestrator opens on a branch: the one it `named`, else its role and 6
        characters of its id (`koloni/coder-3f2a91`), made with its first change (`_make_copy`)
        - never a plain copy (`_branch_only`)."""
        self._on_branch[ctx.agent_id] = named or own_branch(ctx.name or ctx.role, ctx.agent_id)
        self._branch_only.add(ctx.agent_id)

    def _goes_on_branch(self: "AgentRunner", target: Ctx, earlier: str) -> None:
        """An agent told to go on (`_branch_again`): on its branch again, or its waiting one's
        worktree - and, one the Orchestrator opens with none of those, on a new branch, as any it
        opens (`_branch_unasked`): never a plain copy."""
        self._branch_only.discard(target.agent_id)  # (a holdout's go-on: its copy, as before)
        self._branch_again(target, earlier)
        if target.agent_id not in self._copies and self._gets_branch(target):
            self._branch_unasked(target, self._on_branch.get(target.agent_id))

    def _no_place_told(self: "AgentRunner", ctx: Ctx, owner: Ctx | None, keep: bool = False) -> str:
        """What its opener is told besides its report of an agent the Orchestrator opened that
        worked in the project itself, git holding no branch for it, or went on on a new branch
        (`_branch_refused`); "" for any other. `keep`: said again with its report (a spawn its
        opener waits for is answered with the report, not with what it was told at its start)."""
        if owner is None or owner.agent_id != ctx.agent_id:
            return ""
        moved = (self._new_branch.get if keep else self._new_branch.pop)(owner.agent_id, None)
        if moved:
            return moved
        if owner.agent_id not in self._branch_only:
            return ""
        with self._factory() as session:  # (why its copy is none, as its record says)
            agent = session.get(Agent, owner.agent_id)
            state = str(((agent.copy if agent else None) or {}).get("state") or "")
        if state not in ("no_branch", *NO_PLACE_WHY):
            return ""
        why = self._no_place.get(owner.agent_id) or NO_PLACE_WHY.get(state, state)
        return NO_PLACE_TOLD.format(name=ctx.name, why=why)

    def _held_for_lead(self: "AgentRunner", owner: Ctx, copy: copies.Copy) -> bool:
        """Whether a sub-agent's copy waits for its Orchestrator's take_in: in a turn that takes
        work in (`_takes_in`), its copy of the project itself - whoever opened it (K3b-1: one an
        agent opened too - its card is in the Orchestrator's list, take_in finds it by name)."""
        return (
            bool(owner.depth)
            and self._takes_in(owner.run_id)
            and owner.root is not None
            and _project_key(copy.project) == _project_key(owner.root)
        )

    def _opened_by_lead(self: "AgentRunner", owner: Ctx) -> bool:
        """Whether an agent was opened by its turn's Orchestrator's own call - spawn_agent, or
        message_agent going on with an earlier turn's agent: its facts go to the Orchestrator,
        which can take its work in. Not one a sub-agent opened (its opener hears its facts): no
        branch at its spawn - its line's first write makes one (`_line_on_branch`)."""
        with self._factory() as session:
            agent = session.get(Agent, owner.agent_id)
            above = agent and agent.parent_agent_id and session.get(Agent, agent.parent_agent_id)
            call = agent and agent.tool_call_id and session.get(ToolCall, agent.tool_call_id)
            return bool(above and above.depth == 0 and call)

    async def _waits_aside(
        self: "AgentRunner",
        owner: Ctx,
        copy: copies.Copy,
        status: str,
        ended,
    ) -> str | None:
        """`_into_project`'s step where a branch's work waits for the Orchestrator: as
        `_branch_waits` keeps it - a branch's agent that went on from its card ends on a card
        again, finished or not (its held files and its worktree stay: `_waiting_back`); one that
        outlived its answer, stopped, or was ended by an error, too. None: no branch of a turn that
        takes work in (`_held_for_lead`) - since K3b-2 no plain copy waits on a card."""
        if not (copy.branch and self._held_for_lead(owner, copy)):
            return None
        said = await self._branch_waits(owner, copy, ended, status)
        # (G110: after its answer - where it said none, its first write came after it ended)
        self._say_landed(owner.cid, owner.run_id, True, again=True, late=True)
        return said

    def _kept_for_lead(
        self: "AgentRunner",
        owner: Ctx,
        copy: copies.Copy,
        why: str | None,
        branch: tuple[dict, dict] | None = None,
    ) -> str:
        """A finished copy kept live on its card, as a stopped agent's is (`_keep_live`), marked as
        waiting for the Orchestrator (with `why` where it is the user's alone); its facts.
        `branch`: a branch's files as its card shows them, and the card's branch (`_branch_waits`)
        - the commit it is at goes on its agent's record too, for a go-on (`_branch_again`)."""
        if branch and copy.brought:
            files, state = branch
            state.update(brought=list(copy.brought), brought_sha=copy.brought_sha)
            state.setdefault("held", {}).update(
                {waiting.held_key(path): HELD_BROUGHT for path in files if copy.is_brought(path)}
            )
        self._keep_live(owner.agent_id, copy, WAITS_KEPT, branch and branch[0])
        with self._factory() as session:
            merge = session.scalar(
                select(Merge).where(
                    Merge.agent_id == owner.agent_id, Merge.kept_in == str(copy.root)
                )
            )
            if merge is None:  # (nothing kept: nothing changed after all)
                return ""
            merge.taken = {"waits": True, "why": why, **_measured(merge)}
            merge.branch = branch[1] if branch else merge.branch
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            files = list(merge.files)
            named = f"{owner.name} #{merge.id[:HANDLE_LEN]}"
            record = session.get_one(Agent, owner.agent_id).copy or {}
        self.bus.emit(owner.cid, run_id, "merge.updated", payload)
        if branch:
            self._set_agent(owner.cid, owner.agent_id, copy={**record, "tip": branch[1]["tip"]})
        state = branch[1] if branch else {}
        may = waiting.clause_of(files, copy.project, why, state)
        at = str(copy.root) if state.get("in_folder") else None
        says = (named, files, state.get("name"), may, state.get("conflicts"))  # (named by its card)
        facts = waiting.facts_line(*says, waiting.stopped(state), at)
        # (Where it began from the last commit, not the user's folder, as its card says: F11.)
        if branch and copy.from_head:
            facts += " " + FROM_HEAD_FACT.format(branch=copy.branch, why=copy.from_head)
        return " ".join(filter(None, [facts, waiting.unopened(copy)]))

    def _cut_short(self: "AgentRunner", owner: Ctx, status: str) -> dict:
        """How a waiting branch's agent did not finish, for its card's branch - a fact in its
        facts, not a lock: the user's own Stop, or the one of an agent it works for, or Stop
        everything said as theirs (`by_user`); KOLONİ's end (`cut_off`); any other - the answer's
        Stop, an error, a limit, KOLONİ's - as its agent's stop (`unfinished`). {} where it
        finished its work."""
        if status == "completed":
            return {}
        stops = (self._stopped_one.get(owner.agent_id), self._halt_why.get(owner.agent_id))
        if STOPPED_BY.format(who="the user") in stops:
            return {"by_user": True}
        return {"cut_off" if status == "interrupted" else "unfinished": True}

    async def _branch_waits(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, ended, status: str = "completed"
    ) -> str | None:
        """`_waits_aside`'s step for a finished branch: committed, looked at, and - a secret given
        this turn on it - dropped (`_branch_ready`, one step a Stop does not split); then kept on a
        card (`_kept_for_lead`), its branch on it - no test runs first (0.2.0): where the user
        stopped its agent or the one it worked for, its card says so (`by_user`, in its facts) -
        and, its agent stopped otherwise before it finished, that (`unfinished`; "interrupted", by
        KOLONİ's end: `cut_off`). Nothing waits on that card: the
        turn ends. A Stop that came during the finish lands once it is done, on every way out
        (`_landed`). Git refused the commit, or no start is on record: a waiting
        branch card all the same
        (`_refused_card`, C19); its worktree not read: kept whole as 0.1.13 kept it, taken only by
        the user's click (`_branch_unread`). Nothing to merge and nothing unsaved: the branch goes
        as 0.1.13's did - never merged by KOLONİ (K3b-1)."""
        short = self._cut_short(owner, status)
        try:
            ready = await to_its_end(self._branch_ready(owner, copy))
        except git.Refused as exc:  # (KOLONİ's commit refused: a waiting branch card all the same)
            ended()
            why = f"its branch {copy.branch} could not be committed: {exc}"
            return await _landed(await to_its_end(self._refused_card(owner, copy, why, short)))
        except Exception as exc:  # (its worktree not read, or else: kept whole, for a click alone)
            ended()
            why = f"its branch {copy.branch} could not be read: {exc}"
            return await _landed(self._branch_unread(owner, copy, why))
        if not isinstance(ready, tuple):  # (no start, nothing to merge, a secret given this turn)
            ended()
            if ready is None:
                refused = self._refused_card(owner, copy, NO_START, short)
                return await _landed(await to_its_end(refused))
            if ready.startswith(NOTHING_TO_MERGE):  # (nothing on it, nor in its worktree)
                self._drop_copy(owner.agent_id, "merged")
                left = ready.removeprefix(NOTHING_TO_MERGE).strip()  # (its own .env, said)
                return await _landed(" ".join(filter(None, [waiting.gone_but(copy), left])))
            return await _landed(ready)
        files, state, why = ready
        cut = await _stopped_here()  # (a Stop during its finish: the card is kept, then it stops)
        state.update(short)
        ended()
        if not cut:
            self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        facts = self._kept_for_lead(owner, copy, why, (files, state))
        if cut:
            raise asyncio.CancelledError
        return facts

    async def _branch_ready(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy
    ) -> tuple[dict, dict, str | None] | str | None:
        """`_branch_waits`'s part a Stop does not split: the branch committed (`_commit_line`) and
        looked at; a secret given this turn on it drops it (`_secret_branch_gone`: what its opener
        is told). Else its files as its card shows them; the card's branch - the commit it is at
        ("tip"), where it began ("start", "snapshot"), the line its commit is named by, what it
        says (`_branch_stands`), whether it offers Open pull request (origin on GitHub, as git's
        config says - no gh, no network: the click asks, `_pr_now`) and git's config as its work
        first began (`Copy.config_at`: a pull request's push asks where it changed); and why
        take_in leaves it to the user. None: no start on record; `NOTHING_TO_MERGE` where it holds
        nothing."""
        with self._factory() as session:
            conversation = session.get_one(Conversation, owner.cid)
            project_id = conversation.project_id
            role = find_role(session, owner.role)
        if copy.start is None:
            return None
        first = self._first_line(owner, copy)
        branch = copy.branch or ""
        # (What its earlier cards held back stays held: KOLONİ's commit never takes it.)
        carried, secrets = self._held_before(branch, project_id)
        secrets = max(secrets, len(self._secrets_given.get(owner.run_id, {})))  # (never lowered)
        copy.secret_held = tuple(dict.fromkeys((*copy.secret_held, *carried)))
        held = await self._commit_line(owner, copy, first)
        stays = sorted(path for path, why in held.items() if why == OWN_ENV)
        look = await self._branch_look(copy)
        made = await asyncio.to_thread(waiting.ignored_made, copy, set(held))
        ignored = waiting.ignored_said(copy, made, look["files"])
        held = {path: why for path, why in held.items() if why != OWN_ENV}
        if gone := await self._secret_branch_gone(owner, copy, look):
            return gone
        # (Named as a secret in its agent's own commits: the card says so - not held back, which
        # would refuse the user's Merge too.)
        named = _named_in(look["files"])
        held = {
            path: carried.get(waiting.held_key(path), why)
            for path, why in held.items()
            if copy.is_brought(path) or not held_name(path, named)
        }
        # (Nothing to merge and nothing in its worktree: 0.1.13's own end, the branch goes. Where
        # git could not look, or the worktree holds what is not committed, it ends on a card:
        # nothing is removed that was not looked at, nor what git ignores (`ignored_said`), but
        # of a Check role that writes no files, a Tester: its report is its work. KOLONİ's own links
        # in it are no work.)
        looks = role is not None and role.kind == "check" and not {*WRITE} & {*role.tools}
        holds = look["note"] or (
            None
            if look["files"]
            else await asyncio.to_thread(waiting.unsaved_work, copy) or (not looks and ignored)
        )
        if not look["files"] and not holds:
            return " ".join([NOTHING_TO_MERGE, *waiting.left_said({"stays": stays})])
        files = await asyncio.to_thread(_branch_files, copy, look, held)
        _merged, _secret, blocked, noted, _asks, said_too = await self._branch_stands(
            copy, look, files, project_id
        )
        marks = await self._marked(copy, look)
        state = {
            **{key: look[key] for key in ("name", "conflicts", "dirty", "tip")},
            "into": copy.start[0],
            "note": _named_first(named, holds or marks or blocked or noted),
            "special": look.get("special") or [],  # (never merged unasked: its facts say so)
            "start": list(copy.start),
            "snapshot": copy.snapshot_sha,
            "line": first,
            "pr_offered": await asyncio.to_thread(git.github_remote, copy.project),
            "config": copy.config_at,
            # (What `_commit_line` held back, by path and why - never a secret's value: it stays
            # held at every later look of this card, whatever the branch holds then.)
            "held": {**carried, **{waiting.held_key(path): why for path, why in held.items()}},
            "theirs": sorted(path for path, why in held.items() if why == BRANCH_THEIRS),
            "secrets": secrets,
            "named": named,
            "stays": stays,
            "ignored": ignored,
            # (The card's own: the first of them, by name.)
            "made_ignored": [waiting.cleaned(path, waiting.NAME_MOST) for path in made[:20]],
            **said_too,
        }
        state["on_top"] = None if holds or marks or blocked else await self._top_look(copy, look)
        # (A card that held anything back is the user's: never take_in's - `_gone_said`.)
        return files, state, _users_why(state)

    async def _branch_stands(
        self: "AgentRunner", copy: copies.Copy, look: dict, files: dict, project_id: str
    ) -> tuple[str | None, list[str], str | None, str | None, bool, dict]:
        """What a branch's merge would bring in - of one that began from the user's folder, its
        agents' work alone (`look`'s "share") -, a secret KOLONİ knows in it (`git.holding`),
        and `_merge_asks` of it."""
        merged = look.get("share") if copy.snapshot_sha else look["tip"]
        changed = [path for path, letter in look["files"].items() if letter != "D"]
        secret = (
            await asyncio.to_thread(git.holding, copy.project, merged, changed, _secret_forms(copy))
            if merged
            else []
        )
        return merged, secret, *self._merge_asks(copy, look, files, secret, project_id)

    async def _marked(self: "AgentRunner", copy: copies.Copy, look: dict) -> str | None:
        """Why a branch is not merged at any word: a file it changes holds a line of git's
        conflict marks at what would be merged (a clash brought in, `_bring_up`, and left as it
        was - over a Stop, a restart or a later go-on too: read from git, never from memory).
        shortcut: a file whose own text has such a line is held the same; merge it with git."""
        merged = look.get("share") if copy.snapshot_sha else look["tip"]
        changed = [path for path, letter in look["files"].items() if letter != "D"]
        if not merged or not changed:
            return None
        marks = [b"\n" + mark for mark in git.MARKS]
        found = await asyncio.to_thread(git.holding, copy.project, merged, changed, marks)
        return MARKED.format(files=waiting.paths_said(found)) if found else None

    async def _merge_waiting(
        self: "AgentRunner", ctx: Ctx, merge_id: str, copy: copies.Copy, said: dict
    ) -> bool:
        """A waiting branch's one step, its Merge's or take_in's (`decide_kept`, whose guard holds
        one decision of a card at a time): under the one way in (`_way_in`), the branch looked at
        NOW and squash-merged at its tip as it is then - 0.1.13's own git call
        (`git.merge_branch`: one commit by KOLONİ, no hook) - into the branch the card was made
        for, only while its agent is not at work; or, by the user's click of Open pull request or
        take_in's way past its push's asking (`_way_now`), sent as one (`_pr_waiting`). Not merged -
        `git.Refused` with why,
        the card shown again as the branch is now: a tip not the one it showed
        (`card_closed.MOVED`: the next word merges what it shows now), its agent at work, what
        blocks it at any word (`_merge_asks`), the project off that branch, a clash, the user's
        files in the way - and, of take_in's, what a merge with nobody asked waits for. Done:
        `_branch_in`."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            state = dict(merge.branch or {})
            held = {one["path"]: one["note"] for one in merge.files if one["state"] == "refused"}
            kept = {**held, **(state.get("held") or {})}  # (and what its cards held back)
            conversation = session.get_one(Conversation, ctx.cid)
            project_id = conversation.project_id
            busy = session.get_one(Agent, ctx.agent_id).status not in AGENT_TERMINAL
        way = self._way_now(said)
        # (The card's own turn's secrets, and those of every turn at work now - the one take_in is
        # called in, the one running beside the user's click.)
        copy.secrets = lambda run_id=ctx.run_id: [
            *self.given_spellings(run_id),
            *self.given_spellings(),
        ]
        unasked = not said.get("click")
        # (take_in's look before its asks: nothing that reaches out - `_pr_way`)
        look_only = said.get("look_only")
        pr = (
            await self._pr_now(copy, state, look_only is not None)
            if way == "pull_request"
            else None
        )  # (outside the lock)
        sha, line, lead = None, _merge_line(ctx, copy, state, said.get("message")), None
        put: dict | None = None
        async with self._way_in(copy.project):
            look = await self._branch_look(copy)
            if look["tip"] is None:  # (git could not look - a detached HEAD: the card stays as is)
                raise git.Refused(look["note"] or NOT_ALONE)
            look, lead, top = await self._looked_how(ctx, merge_id, copy, look, way, unasked)
            files = await asyncio.to_thread(_branch_files, copy, look, held)
            keeps = said.get("keep_branch")
            brought = await asyncio.to_thread(brought_back, copy, look, way, keeps)
            held_back = _held_back(files, kept)  # (always: it hides what the card held before too)
            back = brought or held_back
            seen = await asyncio.to_thread(waiting.unheld, files, said.get("steer"), copy.project)
            state["named"] = _named_in(look["files"])
            merged, secret, blocked, noted, asks, said_too = await self._branch_stands(
                copy, look, seen, project_id
            )
            if secret:  # (a secret is on the branch: its card is the user's from now on)
                state["secrets"] = max(int(state.get("secrets") or 0), 1)
            moved = look["tip"] != state.get("tip")
            why = (
                card_closed.MOVED.format(
                    branch=copy.branch, old=str(state.get("tip"))[:7], new=str(look["tip"])[:7]
                )
                + await _moved_now(copy.project, state, look["tip"])
                if moved
                else AT_WORK.format(name=ctx.name)
                if busy or ctx.agent_id in self._copies
                else back or await self._marked(copy, look)  # (git's marks: never merged)
            )
            # (Nothing to merge, and its worktree would go with what git ignores there.)
            why = why or (None if look["files"] else (state.get("ignored") or "").rstrip("."))
            why = why or self._gone_said(state, unasked)
            before = state.get("named_told")
            if pr is None and unasked and not why:  # (names told once, with its edits)
                named = _told_once(state, state["named"], look["tip"], said.get("step"))
                why = waiting.and_lead(named, lead)
            if pr is not None:  # (take_in's: never off the branch the card was made for)
                drift = look["drift"] if unasked else None
                why = why or drift or _pr_held(state, pr, look, secret, said.get("step"), unasked)
            elif way == on_top.UNCOMMITTED:
                why = why or blocked or look["drift"]
                asked = unasked and asks and (noted or waiting.held_why(list(seen.values())))
                put, why = await self._top_way(ctx, merge_id, copy, look, why or asked or None)
            elif not (
                why
                or (why := blocked or look["drift"])
                or look["conflicts"]
                or look["dirty"]
                or not merged
                or unasked
                and asks
            ):
                try:
                    sha = await to_its_end(
                        asyncio.to_thread(
                            git.merge_branch,
                            copy.project,
                            merged,
                            line,
                            self.settings.runtime_root / "no-hooks",
                            state.get("into") or "",
                            copy.start[1] if unasked and copy.start else None,
                        )
                    )
                except git.Refused as exc:
                    why = str(exc)
        # (the names told to take_in are the Orchestrator's words: the card says them its own way)
        fact = state.get("named_told") != before
        state.update(
            {key: look.get(key) for key in ("conflicts", "dirty", "tip", "own_over")},
            note=None if why and why == top else noted if fact else why or noted,
            on_top=None if blocked or look["drift"] else top,
            # (How it began is the card's: a copy loaded from disk knows neither - F11, F13.)
            **{
                **said_too,
                **{key: state[key] for key in ("started", "not_taken") if state.get(key)},
            },
        )
        state.pop("moved_shown", None)  # (its files are of its tip now)
        if look_only is not None and not why:  # (what its asks show; nothing done)
            first = state.get("line") or copy.branch or ""
            words = self._pr_words(ctx, copy, look, first, said.get("message"))
            look_only.update(await asyncio.to_thread(pr_shown, copy.project, look, state, words))
            # (G73: a hold said before is gone - but a push that went at this tip with no pull
            # request opened still holds: the card says that, as it was said)
            sent = state.get("sent") or {}
            if sent.get("tip") == look["tip"] and sent.get("note"):
                state["note"] = sent["note"]
            self._shown_again(ctx, merge_id, None, state)
            return True
        if pr is not None and not why:
            return await self._pr_waiting(ctx, merge_id, copy, look, files, state, said, pr)
        if put is not None or sha is not None:
            done = put or {"state": "committed", "message": line, "sha": sha or None}
            self.others_looked_at(merge_id, project_id, copy.project)
            return await self._branch_in(ctx, merge_id, copy, look, seen, state, said, done)
        self._shown_again(ctx, merge_id, files, state)
        clash = look["conflicts"] and CONFLICTED.format(
            files=waiting.paths_said(look["conflicts"]), name=ctx.name, into=state.get("into")
        )
        dirty = await self._dirty_said(ctx.cid if unasked else None, copy, look, top)
        # (S1: the card says the user's hold in their words, take_in is told it in its own)
        told = pr and why and why == pr.get("asks") and pr.get("told")
        raise git.Refused(
            told
            or why
            or (noted if lead is None else lead or None)  # ("": a card's note not take_in's)
            or clash
            or dirty
            or waiting.held_why(list(files.values()))
            or NOT_ALONE
        )

    async def _pr_now(self: "AgentRunner", copy: copies.Copy, state: dict, here: bool) -> dict:
        """What a pull request's click asks of git and gh now, as 0.1.13's card does before its
        push: git's config, the repository and why none can be opened (`git.pr_ready`), and why
        it waits for a click (`_pr_asks`, which asks origin). Nothing that reaches out runs on a
        click whose config hold `_pr_held` says first (git's config changed since the card's
        look, not said yet: the next click is the user's yes to it), nor gh and origin for an
        origin not on GitHub, nor origin where no pull request can be opened. `here`: take_in's
        look before its asks - neither gh nor origin: what this repository last fetched of it."""
        from app.judge.push_judge import config_digest

        config = await asyncio.to_thread(config_digest, copy.project)
        pr: dict[str, str | None] = {"repo": None, "off": None, "config": config, "asks": None}
        pr["told"] = None  # (what take_in is told of `asks`, which the card says - S1)
        if not await asyncio.to_thread(git.github_remote, copy.project):
            pr["off"] = NOT_ON_GITHUB
        elif config is None:  # (else None matched a card that stored none: fail-open)
            pr["off"] = CONFIG_UNSAID
        elif config in (state.get("config"), state.get("config_shown")):
            if not here:
                pr["repo"], pr["off"] = await asyncio.to_thread(git.pr_ready, copy.project)
            asks = None if pr["off"] else await self._pr_asks(copy, here)
            pr["asks"], pr["told"] = asks or (None, None)
        return pr

    async def _pr_waiting(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        copy: copies.Copy,
        look: dict,
        files: dict,
        state: dict,
        said: dict,
        pr: dict,
    ) -> bool:
        """A waiting branch sent as a pull request on the user's click - 0.1.13's own push and
        `gh pr create` (`_pull_request`), git's config looked at again right before it;
        `git.Refused` with why, the card shown again, where it is not opened."""
        sent = state.setdefault("sent", {})  # (pushed, `gh pr create` failed: the next only opens)
        line = state.get("line") or copy.branch or ""  # (a refused commit's card has none)
        try:
            opened = await self._pull_request(
                ctx, copy, look, pr["repo"] or "", line, sent, pr["config"], said.get("words")
            )
        except git.Refused as exc:
            state["note"] = f"no pull request was opened: {exc}"
            if sent.get("tip") == look["tip"]:  # (pushed: the fact stays with what it is of)
                sent["note"] = state["note"]
            self._shown_again(ctx, merge_id, files, state)
            raise git.Refused(state["note"]) from None
        return await self._branch_in(ctx, merge_id, copy, look, files, state, said, opened)

    async def _branch_in(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        copy: copies.Copy,
        look: dict,
        files: dict,
        state: dict,
        said: dict,
        done: dict,
    ) -> bool:
        """`_merge_waiting`'s end where git merged the branch or sent it as a pull request (`done`:
        the card's commit step - a merge's its message and commit), or it was put in with no
        commit (`_put_on_top`: its branch stays, for Undo), as 0.1.13's merge ended (but
        for its agent's copy, which is never touched: it may be at work again): the card closed as
        applied with its commit, its line's records "merged" (`_kept_closed`), the worktree
        removed - by its name - and the branch deleted, unless the user ticked "Keep this branch"
        (`_keep_branch`). Nothing written after the card is lost: the worktree stays where it
        holds what git did not commit (`git.unsaved` - a file held back, one written later), said
        on the card; the branch stays where its tip is not what was merged."""
        runtime, here = self.settings.runtime_root, done["state"] != "pull_request"
        if done["state"] == "committed":
            await self._seen_by_watchers(ctx, set(look["files"]))
            try:
                done["holds"] = await asyncio.to_thread(
                    git.summary, copy.project, done["sha"] or ""
                )
            except git.Refused:
                done["holds"] = None  # (the merge stands: only what it holds goes unsaid)
        if here:
            for one in files.values():
                if one["state"] == "ready":
                    one["state"], one["note"] = "applied", None
        done["notes"] = done.get("notes") or await self._keep_branch(copy, said, look["tip"])
        if here and (state.get("sent") or {}).get("sha"):
            done["notes"] = [*(done["notes"] or []), SENT_STAYS.format(branch=copy.branch)]
        holds = (  # (None: nothing but commits - or no worktree at all, C18's)
            await asyncio.to_thread(git.unsaved, copy.root) if copy.root.exists() else None
        )
        if left := await asyncio.to_thread(waiting.left_out, copy.root, files, holds):
            done["notes"] = [*(done["notes"] or []), *left]
        held = copies.place(runtime, copy.name)
        if holds:  # (no card at the next start, which looks whether it is over: `_left_there`)
            done["left"] = str(held / copies.TREE)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            # (merged: what its note said before it went in holds no more - G108's own edits)
            merge.branch = {**state, "note": None} if here else state
            merge.commit = done
            session.commit()
        if here and (made := done.get("sha") or done.get("since") and look["tip"]):
            # (a command's file too)
            sides = (done.get("since") or f"{made}^", str(made))
            await branch_rows.written(self, ctx, copy.project, sides, look["files"])
        async with self._way_in(copy.project):  # (no reopen of the branch between)
            if not holds:  # (one kept keeps its note)
                copies.forget(runtime, copy.name)
                with contextlib.suppress(OSError, ValueError):
                    copies.remove(runtime, copy.name)
            # (Deleted only at the tip merged, in one step - `drop_branch`'s `at` - and only with
            # its worktree gone; else left to git.)
            record = {"branch": copy.branch or "", "tip": look["tip"], "shown": look["tip"]}
            await self._kept_branch_gone(
                ctx, copy.project, held, record, "kept" if holds else "merged"
            )
        if not holds and copies.shut_in(copy.root):
            self._worktree_stays(merge_id, copy.root)
        how = "merged" if here else "sent"
        _applied, payloads = self._kept_closed(
            ctx, merge_id, how, files, list(files), False, look["files"]
        )
        self._kept_said(ctx, payloads)
        return True

    def _shown_again(
        self: "AgentRunner", ctx: Ctx, merge_id: str, files: dict | None, state: dict
    ) -> None:
        """A waiting branch's card, not merged, as the branch is now (`_merge_waiting`): its files
        and what it says (a check a 0.1.13 card stored stays as it was)."""
        state["note"] = _named_first(state.get("named") or [], state.get("note"))
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.branch = state
            if files is not None:
                merge.files = list(files.values())
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)

    def _bring_up(self: "AgentRunner", owner: str, copy: copies.Copy, card: dict) -> None:
        """An agent told to go on whose waiting branch does not merge cleanly gets its branch up to
        date first (the owner, 12 Dec 2026: the branch goes back to its writer): KOLONİ merges the
        branch its card (`card`: `Merge.branch`) was made for into its worktree, as a resolve does
        (`git.merge_in`), and where files are left marked the agent is told which
        (`RESOLVE_WORDS`, after its last message); its commit at its end concludes the merge
        (`git.commit_branch`). Over changes not committed nothing is merged: it is told to do both
        (`COMMIT_FIRST`). Where git will not, nothing is done: the next card says it still clashes.
        shortcut: git runs on the event loop, as a go-on's other steps do; a thread if felt."""
        from app.agent import RESOLVE_WORDS  # (it imports this)

        into = card.get("into")
        if not into or not copy.branch or not waiting.clashes_now(copy, card):
            return
        try:
            _before, _sha, marked = git.merge_in(
                copy.root, copy.branch, into, self.settings.runtime_root / "no-hooks"
            )
            said = RESOLVE_WORDS if marked else ""
        except git.NotCommitted:
            said, marked = COMMIT_FIRST, []
        except git.Refused:
            return
        words = said.format(into=into, branch=copy.branch, files=waiting.paths_said(marked))
        if words and owner in self._ctxs:
            self._nudge(self._ctxs[owner], words)
        elif words:
            self._nudges.setdefault(owner, []).append((None, words))

    def _waiting_back(self: "AgentRunner", target: Ctx, earlier: str) -> bool:
        """An agent told to go on in a later turn (`_branch_again`: itself, or one going on from
        `earlier`) goes on IN its waiting branch's worktree, as the same turn's `_give_back` gives
        a copy back: nothing written there is touched. Its card is withdrawn - not turned down: no
        files, no card -, the folder's links made again, the copy its own (and, of a new agent,
        the record of where it is). Where its branch does not merge cleanly, it is brought up to
        date first (`_bring_up`). False where there is none: not a card being decided
        (`_deciding`), nor one whose folder cannot be read - where it is gone, git's record of the
        worktree goes too, so that the branch opens again at its tip (`_branch_again`)."""
        from app.judge.push_judge import at_start  # (as `config_digest` is, below: not at import)

        runtime = self.settings.runtime_root
        with self._factory() as session:
            kept = session.scalars(
                select(Merge).where(
                    Merge.agent_id == earlier,
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                )
            ).all()
            for merge in kept:
                record = waiting_branch(merge)
                if record is None or merge.id in self._deciding:
                    continue
                run = session.get_one(Run, merge.run_id)
                root = session.get_one(
                    Project, session.get_one(Conversation, run.conversation_id).project_id
                ).root_path
                try:
                    name = copies.named(runtime, merge.kept_in or "")
                    held = copies.place(runtime, name)
                    tree, recorded, part = _kept_as(session, earlier, held)
                    copy = _as_branch(
                        copies.kept(Path(root), runtime, name, tree, recorded, part), record
                    )
                except (OSError, ValueError):
                    self._waiting_gone(session, merge, Path(root), record)
                    continue
                card = merge.branch or {}
                merge.status, merge.files, merge.kept_in = "discarded", [], None
                was = run.conversation_id, run.id
                if run.id != target.run_id:  # (its own answer's line says so: `landed`)
                    merge.branch = {**card, "went_on": True}
                merge.decided_at = now()
                where: dict[str, Any] = session.get_one(Agent, earlier).copy or {}
                where |= {"brought": [*copy.brought]} if copy.brought else {}
                # (git's settings as its work FIRST began, not as this turn found them: `_pr_held`;
                # its card's, else its agent's record of them)
                copy.config_at = card.get("config") or where.get("config") or None
                # (what a push from it goes by, read in it as a new copy's is - k-push-4 G119: none
                # read it as "a copy of the files, not a git worktree", `_push_held`)
                copy.push_at = at_start(copy.root)
                session.commit()
                self.bus.emit(run.conversation_id, run.id, "merge.updated", merge_out(merge))
                break
            else:
                return False
        self._say_landed(*was, True, again=True)
        if target.agent_id != earlier:
            self._set_agent(target.cid, target.agent_id, copy={**where, "state": "own"})
        copy.secrets = lambda run_id=target.run_id: self.given_spellings(run_id)
        copies.relink(copy)  # (last: a raise before this leaves a waiting card's folder without)
        self._copies[target.agent_id] = copy
        # (Its end, finished or stopped, keeps its work on a card again: `_waits_aside`.)
        self._given_back.add(target.agent_id)
        self._bring_up(target.agent_id, copy, card)
        return True

    async def _waiting_decided(
        self: "AgentRunner", ctx: Ctx, merge_id: str, decision: str, said: dict, kept: tuple
    ) -> bool | None:
        """`_decide_kept` of a waiting branch: Merge (the user's click, `said["click"]`) or take_in
        (`said["take_in"]`, past `_take_kept`) is its one step (`_merge_waiting`) - any other caller
        decides nothing here (False). Discard of a branch whose tip is not the one its
        card showed: not discarded - the card shown again as it is now (`git.Refused`, MOVED); the
        next Discard deletes what it shows. None: Discard goes on as any kept card's. `kept`: the
        copy as `_decide_kept` found it on record (its project, name, tree, paths, part, branch).
        False too where its folder cannot be read: such a copy is only to discard. take_in's
        discard, of any card: `_left_waiting`. `said["unseen"]`: Discard all, whose user has not
        seen the card: what the card does not show is never deleted, however often it is pressed
        (LOOK_FIRST), and the card is left as it was."""
        root, name, tree, recorded, part, record = kept
        runtime = self.settings.runtime_root
        if decision != "approve" and said.get("take_in"):
            return await self._left_waiting(ctx, merge_id, kept)
        if record is None:
            return None  # (not a waiting branch's card)
        try:
            copy = _as_branch(copies.kept(root, runtime, name, tree, recorded, part), record)
        except (OSError, ValueError):  # (its folder unread: the branch is still compared)
            if decision != "approve":
                await self._discard_unread(ctx, merge_id, root, record, bool(said.get("unseen")))
                return None
            held = tree or copies.place(runtime, name) / copies.TREE
            if (copy := waiting.from_ref(root, held, record)) is None:  # (C18: from its branch)
                return self._gone_now(ctx, merge_id, root)  # (F3b-4b: closed, both gone)
        if decision == "approve":
            if not (said.get("click") or said.get("take_in")):
                return False
            return await self._merge_waiting(ctx, merge_id, copy, said)
        return await self._discard_waiting(ctx, merge_id, copy, bool(said.get("unseen")))

    async def _discard_unread(
        self: "AgentRunner", ctx: Ctx, merge_id: str, root: Path, record: dict, unseen: bool
    ) -> None:
        """Discard of a waiting branch whose worktree cannot be read (gone): what it held is
        not to be looked at, but its branch is - not where git does not say where it is, nor
        where it moved from the tip its card shows: the card says so (`git.Refused`) and the next
        Discard deletes it. Its files are not looked at here, so its tip stays the one they are
        of: its Merge or take_in still refuses as moved, and shows them; the tip said is kept
        (`moved_shown`), where the next Discard deletes the branch (`waiting_branch`'s "shown")."""
        branch = record["branch"]
        tip, known = await asyncio.to_thread(_tip_known, root, branch)
        if not known:
            raise git.Refused(f"git does not say what {branch} holds now: nothing was discarded")
        if unseen and tip not in (None, record["tip"]):
            raise git.Refused(LOOK_FIRST)
        with self._factory() as session:
            state = dict(session.get_one(Merge, merge_id).branch or {})
        if tip is not None and tip == record["tip"] and self._back_at_tip(merge_id, state):
            record["shown"] = tip  # (moved, and back at its card's tip: deleted at that tip)
        if tip in (None, record["tip"], state.get("moved_shown")):
            return
        why = card_closed.MOVED.format(branch=branch, old=str(record["tip"])[:7], new=str(tip)[:7])
        state.update(moved_shown=tip, note=why)
        self._shown_again(ctx, merge_id, None, state)
        raise git.Refused(why)

    async def _discard_waiting(
        self: "AgentRunner", ctx: Ctx, merge_id: str, copy: copies.Copy, unseen: bool
    ) -> bool | None:
        """Discard of a waiting branch: deleted only as its card shows it. Where its
        tip moved since (read from the ref, whatever branch the project is on), or its worktree
        holds what the card does not show (`git.unsaved`: a file written after it, said once
        - "unsaved_shown"), not discarded: the card is shown again (`git.Refused`) and the next
        Discard deletes what it shows. Where git cannot say where the branch is, refused. None:
        Discard goes on as any kept card's (the branch, at the tip the card names)."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            state = dict(merge.branch or {})
            held = {one["path"]: one["note"] for one in merge.files if one["state"] == "refused"}
            kept = {**held, **(state.get("held") or {})}
        branch = copy.branch or ""
        tip, known = await asyncio.to_thread(_tip_known, copy.project, branch)
        holds = await asyncio.to_thread(_unsaved_names, copy.root)  # (by name: never a count)
        if not known or holds == ["?"]:  # ("cannot look" never matches "looked, the same")
            raise git.Refused(f"git does not say what {branch} holds now: nothing was discarded")
        if unseen and (holds or tip not in (None, state.get("tip"))):
            raise git.Refused(LOOK_FIRST)
        if tip is not None and tip == state.get("tip"):
            self._back_at_tip(merge_id, state)
        seen = (
            None,
            state.get("tip"),
            state.get("moved_shown"),
        )  # (a move said once: `moved_shown`)
        if tip in seen and (not holds or holds == state.get("unsaved_shown")):
            return None
        moved = tip not in seen  # (before the card's tip is set anew)
        if moved:
            why = card_closed.MOVED.format(
                branch=branch, old=str(state.get("tip"))[:7], new=str(tip)[:7]
            ) + await _moved_now(copy.project, state, str(tip))  # (moved: never None)
            async with self._way_in(copy.project):
                look = await self._branch_look(copy)
            if look["tip"] == tip:  # (else git could not look: the card's files stay as they are)
                files = await asyncio.to_thread(_branch_files, copy, look, held)
                _held_back(files, kept)
                state.update({key: look[key] for key in ("conflicts", "dirty")})
                with self._factory() as session:
                    session.get_one(Merge, merge_id).files = list(files.values())
                    session.commit()
                state["tip"] = tip  # (its files are of this tip now)
                state.pop("moved_shown", None)
            else:  # (its files not refreshed: the tip stays theirs - a Merge refuses as moved)
                state["moved_shown"] = tip
            state["note"] = why
        else:
            state["unsaved_shown"] = holds
            why = DISCARD_HOLDS.format(folder=copy.root) + f": {waiting.paths_said(holds)}"
            state["note"] = why
        self._shown_again(ctx, merge_id, None, state)
        raise git.Refused(why)

    async def _keep_given_back(self: "AgentRunner", run_id: str) -> None:
        """The turn ends with a copy given back still at work: its branch kept on its card again,
        with what was done since, as a Stop keeps one (`_stopped_in_copy`), before its copies go
        (`_release_run`)."""
        for owner in [
            a
            for a in self._given_back
            if a in self._ctxs and self._ctxs[a].run_id == run_id and not self._lives_on(a)
        ]:
            if owner in self._copies:
                await self._stopped_in_copy(self._ctxs[owner])

    # --- the tool ---------------------------------------------------------------------

    def _take_in_here(self: "AgentRunner", ctx: Ctx) -> bool:
        return (
            ctx.root is not None and self._takes_in(ctx.run_id) and "spawn_agent" in self._now(ctx)
        )

    def _take_in_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part: take_in, where the turn takes work in (`_takes_in`)."""
        if self._take_in_here(ctx):
            schemas.append(TAKE_IN_SCHEMA)

    async def _take_in_call(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """The take_in tool: the ONE card `agent` names (`_card`) decided by what its button calls -
        one call of a turn at a time - its `way` (`WAYS`: merge, the default; pull_request;
        discard), and its first line MERGED <sha>, PULL REQUEST <url>, DISCARDED, WAITS: <why> or
        ALREADY IN. `said`: the words it quotes, kept where they are the user's (`_said_theirs`); no
        other argument is read. ToolError where not offered, no `agent`, or a `way` that is none."""
        if not self._take_in_here(ctx):
            raise ToolError("take_in is not available here")
        name = args.get("agent")
        if not isinstance(name, str) or not name.strip():
            raise ToolError("missing required argument: agent")
        way = args.get("way") or "merge"
        if way not in WAYS:
            raise ToolError(f"way: one of {', '.join(WAYS)}")
        said = args.get("said") if isinstance(args.get("said"), str) else None
        message = _message(args.get("message"), way)
        async with self._take_in_locks.setdefault(ctx.run_id, asyncio.Lock()):
            merge_id, answer = self._card(ctx, " ".join(name.split()))
            if merge_id is None:
                return answer
            said, told = self._said_theirs(ctx, said)
            answer = await self._take_kept(ctx, merge_id, said, way, call_id, message)
            return answer if answer.startswith("WAITS") else answer + told  # (WAITS: no record)

    def _card(self: "AgentRunner", ctx: Ctx, named: str) -> tuple[str | None, str]:
        """The one card a take_in names, or none and the answer: by its handle ("Coder #3f2a91",
        whole); else by its agent's name where that name fits one takeable card of the chat and no
        later agent of this turn's chain (`chain_of`) bears it (an earlier one may be itself, before
        it went on in an answer a report woke) - ALREADY IN where the chain's agent of that name
        went in by take_in and has no newer work (`_told_done`; its newer card, where only that one
        waits, is taken), a refusal that lists the handles where it fits more than one or an earlier
        namesake's alone, else nothing waits by that name. Names are compared casefolded, in
        Python."""
        match = HANDLE.match(named)
        name, handle = (match.group(1), match.group(2)) if match else (named, None)
        key = name.casefold()
        with self._factory() as session:
            chain = chain_of(session, ctx.run_id)
            self._gone_closed(session, ctx)  # (F3b-4b: a card of nothing stands in no one's way)
            cards = [(m, a) for m, a in _waiting(session, ctx.cid) if _is(a, key)]
            if handle is not None:
                one = [m.id for m, _a in cards if m.id[:HANDLE_LEN] == handle]
                if len(one) == 1:
                    return one[0], ""
                done = waiting.went_in(session, chain, key, handle)
                return None, self._told_done(session, ctx, named, key, handle, chain, done)
            mine = [
                a
                for a in session.scalars(
                    select(Agent).where(Agent.run_id.in_(chain), Agent.depth > 0)
                )
                if _is(a, key)
            ]
            others = [a for a in mine if a.id not in {card.agent_id for card, _a in cards}]
            if len(cards) == 1:
                others = [a for a in others if a.created_at > cards[0][1].created_at]
            if len(cards) == 1 and not others:
                return cards[0][0].id, ""
            if (others or not cards) and (done := waiting.went_in(session, chain, key)):
                since = done.decided_at or done.created_at
                if not any(card.created_at > since for card, _a in cards):
                    return None, self._told_done(session, ctx, named, key, None, chain, done)
                if len(cards) == 1:  # (the newest piece of that name: it went on since)
                    return cards[0][0].id, ""
            if cards:
                listed = ", ".join(_handle_of(m, a) for m, a in cards)
                why = NAMES_EARLIER if len(cards) == 1 else NAMES_MORE
                return None, WAITS.format(why=why.format(name=named, handles=listed))
            return None, self._nothing_named(session, ctx, named, key, None, chain)

    def _told_done(
        self: "AgentRunner", session, ctx: Ctx, named, key, handle, chain, done: Merge | None
    ) -> str:
        """The answer where nothing by that name is to be taken: `already` of the piece decided
        (`done`) where its agent did no work since, else `_nothing_named`."""
        at = (chain, self._living_in(ctx.cid))
        if done and not waiting.newer_than(session, ctx.cid, key, done, at):
            return already(done, named) or ""
        said = self._nothing_named(session, ctx, named, key, handle, chain)
        sent = done and (done.commit or {}).get("state") == "pull_request"
        return said + (WENT_BEFORE if done and done.status == "applied" and not sent else "")

    def _nothing_named(self: "AgentRunner", session, ctx: Ctx, named, key, handle, chain) -> str:
        """`waiting.nothing_in` (G25), with the chat's agents past their answer and what waits."""
        handles = [_handle_of(m, a) for m, a in _waiting(session, ctx.cid)]
        at = (chain, self._living_in(ctx.cid))
        return waiting.nothing_in(session, ctx.cid, (named, key, handle), at, handles)

    async def _take_kept(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        said: str | None,
        way: str = "merge",
        call_id: str = "",
        message: str | None = None,
    ) -> str:
        """take_in of a waiting branch's card: what its Merge button calls (`decide_kept`) - or, by
        its `way`, its Open pull request, past the push's own asking (`_pr_asked`) - where nothing
        kept it for the user (`why` on its record) and every file would go in with nobody asked.
        Any other card with "waits" (a plain copy's, made by a build before K3b-2) is the user's to
        take in: `waiting.users_card`. A discard, of any card but one that is the user's alone,
        destroys nothing that holds work (`_left_kept`). No test runs, and none is asked about:
        the Orchestrator's judgement (0.2.0). The decision and its record one step a Stop does
        not split."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            name = session.get_one(Agent, merge.agent_id).name
            files, kept_why = list(merge.files), (merge.taken or {}).get("why")
            branch, state, folder = waiting_branch(merge), dict(merge.branch or {}), merge.kept_in
        # (a discard is refused only where its card is the only place that says a secret is on
        # the branch - `_users_why`; any other kept reason holds nothing a discard destroys)
        if way == "discard" and not _users_why(state):
            return await to_its_end(self._left_kept(ctx, merge_id, name, said, branch, folder))
        if branch is None:
            return WAITS.format(why=waiting.users_card(name, files, folder))
        # (A waiting branch's files: what its merge asks, its step says - `_merge_waiting`; what
        # its card held back is said here already, as that step would. Its instruction files and
        # files under .github go in as any file, on the Orchestrator's judgement: `steering`.)
        steer, others = await asyncio.to_thread(waiting.steer_holds, files, ctx.root)
        # (a pull request brings nothing into the project: only the secret kinds hold it)
        held = _users_why(state) or (others if steer and way != "pull_request" else None)
        if why := kept_why or held:
            return WAITS.format(why=why)
        if way == "pull_request":  # (asked before the step: a card waits outside `to_its_end`)
            if not state.get("pr_offered"):
                return WAITS.format(why=f"a pull request cannot be opened: {NOT_ON_GITHUB}")
            line = (branch["branch"], state.get("into"))
            return await self._pr_way(ctx, merge_id, name, said, steer, line, call_id, message)
        told = {"message": message, "step": self._step_of(call_id), "way": way}
        return await to_its_end(self._taken_kept(ctx, merge_id, name, said, steer, [], told))

    async def _taken_kept(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        steer: list[str],
        asked: list[tuple[str, str]],
        told: dict,
    ) -> str:
        """`_take_kept`'s decision and its record: what its Take in button calls, then what the
        user's click is followed by (`_taken_said`). Stamped only with what this call brought in -
        a click of the user's on its way is theirs (`decide_kept` answers False). `steer`: its
        instruction files and files under .github, which go in as any file (`waiting.unheld`).
        `asked`: a pull request's commands, allowed (`_pr_asked`) - none: a merge. Its branch
        stays here after it is sent (`keep_branch`: origin holds one squash commit of it).
        `told`: take_in's `message`, and the pull request's words its card showed ("words")."""
        with self._factory() as session:
            before = _applied(session.get_one(Merge, merge_id))
        way = {"way": "pull_request", "keep_branch": True} if asked else {}
        try:
            decided = await self.decide_kept(
                merge_id, "approve", said={"take_in": True, "steer": steer, **way, **told}
            )
        except git.Refused as exc:  # (a waiting branch not merged, and why)
            if pushed := self._pr_failed(ctx, merge_id, asked, str(exc)):
                return pushed
            self._asked_ended(ctx, asked, 1, str(exc))
            return WAITS.format(why=self._whose_told(merge_id, str(exc)))
        if not decided:
            self._asked_ended(ctx, asked, 1, NOT_SENT)
            return self._not_decided(merge_id, name)
        answer = self._taken_said(ctx, merge_id, name, said, before)
        self._asked_ended(ctx, asked, 0, answer)
        return answer

    def _taken_said(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        before: set[str],
    ) -> str:
        """take_in's answer and record, by the card it decided: what this call brought in (applied
        now, not before) - or sent as a pull request - is on record as the Orchestrator's, with the
        words it quoted (`Merge.taken`'s "files"). The answer: MERGED <sha> (`MERGED_NOTHING` where
        the squash brought nothing new), PULL REQUEST <url>, or WAITS - nothing went in."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            ours = sorted(_applied(merge) - before)
            branch, commit = merge.branch or {}, merge.commit or {}
            sent = merge.status == "applied" and commit.get("state") == "pull_request"
            notes = waiting.stays_said(commit) + waiting.tell_shut(merge.files)
            if ours or sent:
                merge.taken = _by_lead(session, ctx, merge, said, ours, merged=bool(ours))
                session.commit()
            payload = merge_out(merge)
            left = [one for one in waiting.counted(merge.files) if one["state"] != "applied"]
            why = waiting.held_why(left) or NOT_ALONE  # (a closed card never comes this far)
        self.bus.emit(ctx.cid, merge.run_id, "merge.updated", payload)
        if sent:
            told = SENT.format(
                url=commit.get("url"), branch=branch.get("name"), into=branch.get("into")
            )
            if commit.get("pushed_title"):  # (a retry: the commit pushed the first time stays)
                told += " " + KEPT_TITLE.format(title=commit["pushed_title"])
            stays = git.branch_tip(Path(ctx.root or ""), str(branch.get("name")))[0] is not None
            return " ".join([told, *([STAYS_HERE] if stays else []), *notes])
        if not ours:
            return WAITS.format(why=why)
        # (merged by `_merge_waiting`: no sha - the squash brought nothing new, and no commit is
        # the work's to revert)
        sha, into = commit.get("sha") or "", branch.get("into")
        if commit.get("state") == on_top.PUT_IN:
            told = TOP_IN.format(files=waiting.paths_said(ours))
        else:
            merged = MERGED if sha else MERGED_NOTHING
            told = merged.format(sha=sha[:12], branch=branch.get("name"), into=into)
        if sha and (over := branch.get("own_over")):  # (a hold let go on KOLONİ's record: said)
            self._koloni_line(ctx.cid, ctx.run_id, waiting.merged_over(name, over, sha))
        facts = waiting.merged_facts(ours, ctx.root)
        return " ".join([told, *([facts] if facts else []), *notes])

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
        lines = []
        for merge, agent in _waiting(session, ctx.cid):
            if merge.run_id == ctx.run_id:
                continue
            why, state = (merge.taken or {}).get("why"), merge.branch or {}
            may = waiting.clause_of(merge.files, ctx.root, why, state)
            line = waiting.waiting_line(
                _handle_of(merge, agent),
                agent.task,
                merge.files,
                state.get("name"),
                may,
                state.get("conflicts"),
                waiting.stopped(state),
                merge.kept_in if state.get("in_folder") else None,
            )
            lines.append(line)
        made = self._waiting_lists[ctx.run_id] = waiting.waiting_block(lines)
        return made


async def _stopped_here() -> bool:
    """Whether a Stop is pending (`to_its_end` hands one on to the next wait): taken here, at one
    wait of our own, so that the caller ends as stopped once its card is kept."""
    try:
        await asyncio.sleep(0)
    except asyncio.CancelledError:
        return True
    return False


async def _landed[T](result: T) -> T:
    """`result` - or, a Stop pending (`_stopped_here`), that Stop, raised now that it is done."""
    if await _stopped_here():
        raise asyncio.CancelledError
    return result


def _pr_held(
    state: dict, pr: dict, look: dict, secret: list[str], step: str | None, unasked: bool
) -> str | None:
    """Why a waiting branch's pull request is not opened on this click, as 0.1.13's card holds
    one: git did not say, a secret KOLONİ knows in what it would push, gh cannot open one - or,
    said once on the card and opened on the next click (the card keeps what it said:
    "asks_shown", "config_shown"), what `_pr_asks` says, or git's config changed since its work
    first began, or no record of it then. None: it may be opened. A file of it named as a secret
    for a push (`secret_in_push`: credentials.py, never a deletion) is said once too, by its
    names (F12); to take_in once by its tip, then the Orchestrator's to decide (`_told_once`).
    `unasked`: take_in's - each other is said at every call: its next call is not the user's yes."""
    from app.agent import (  # (it imports this)
        BRANCH_SECRET,
        PR_CONFIG,
        PR_CONFIG_UNKNOWN,
        PR_NAMED_SECRET,
    )

    if why := (
        look["note"]
        or (BRANCH_SECRET.format(files=waiting.paths_said(secret)) if secret else None)
        or (pr["off"] and f"a pull request cannot be opened: {pr['off']}")
    ):
        return why
    named = sorted(
        path for path, one in look["files"].items() if one != "D" and secret_in_push(path)
    )
    if unasked:  # (take_in's: told once, then the Orchestrator's to decide - `_told_once`)
        if told := _told_once(state, named, look["tip"], step):
            return told
    elif named and named != state.get("named_shown"):
        state["named_shown"] = named
        return PR_NAMED_SECRET.format(files=waiting.paths_said(named))
    shown = {} if unasked else state  # (take_in's: nothing said counts as said to the user)
    if pr["asks"] and pr["asks"] != shown.get("asks_shown"):
        shown["asks_shown"] = pr["asks"]
        return pr["asks"]
    if pr["config"] != state.get("config") and pr["config"] != shown.get("config_shown"):
        shown["config_shown"] = pr["config"]
        return PR_CONFIG if state.get("config") else PR_CONFIG_UNKNOWN
    return None


def _merge_line(ctx: Ctx, copy: copies.Copy, state: dict, message: str | None = None) -> str:
    """The squash's commit message: take_in's `message`, masked (`pr_words.masked`) - else its
    task line, looked for with the values its files are (`_secret_forms`: a secret given since its
    card was made too); holding one, the plain form."""
    if message:
        return pr_words.masked(message, copy.every_secret())
    line = state.get("line") or copy.branch or ""
    if any(form in line.encode("utf-8") for form in _secret_forms(copy)):
        line = f"Take in {title_of(ctx.name)}'s work"
    return f"Merge {copy.branch}: {line}"


def own_branch(name: str, agent_id: str) -> str:
    """An agent's own branch's short name: its role's, cut so that 6 characters of its id always
    end it (`koloni/coder-3f2a91`) - a long role's name would lose them to git's 40 characters."""
    return git.branch_name(f"{name[: git.BRANCH_CHARS - 7]} {agent_id[:6]}")


def _users_why(state: dict) -> str | None:
    """Why a waiting branch's card is the user's alone, never take_in's (`_gone_said`)."""
    if held := state.get("held") or {}:
        theirs = state.get("theirs")
        named = HELD_NAMED.format(files=waiting.paths_said(theirs)) if theirs else ""
        return HELD_THEIRS.format(n=len(held), files=named)
    return SECRET_THEIRS if state.get("secrets") else None


def _named_in(files: dict[str, str]) -> list[str]:
    """What a branch's own commits hold that is named as a secret (`secret_in_branch`), by path,
    from its diff against its base (`look["files"]`: path -> git's letter) - its deletion is no
    such file. Names only: no value is read."""
    return sorted(path for path, one in files.items() if one != "D" and secret_in_branch(path))


def _named_first(named: list[str], note: str | None) -> str | None:
    """A card's note with its word on `_named_in` first, whatever else it says (a card that
    holds a file named as a secret always says so, before the user's Merge)."""
    first = NAMED_CARD.format(files=waiting.paths_said(named)) if named else ""
    if not first or (note or "").startswith(first):
        return note or first or None
    return f"{first} {note}" if note else first


async def _moved_now(project: Path, state: dict, tip: str) -> str:
    """A waiting branch found moved since its card (`state["tip"]` to `tip`): what it holds now
    that the card did not show - the files changed since, by name, and how many commits -, kept on
    the card (`state["moved"]`, added to any earlier move) and said after `card_closed.MOVED`
    (`MOVED_HOLDS`); "" where git does not say."""
    by = await asyncio.to_thread(_moved_by, project, str(state.get("tip")), tip)
    if by is None:
        return ""
    was = state.get("moved") or {}
    files = sorted({*(was.get("files") or []), *by[0]})
    state["moved"] = {"files": files, "commits": int(was.get("commits") or 0) + by[1]}
    return MOVED_HOLDS.format(**_moved_parts(state["moved"]))


def _moved_parts(moved: dict) -> dict:
    files, n = moved.get("files") or [], int(moved.get("commits") or 0)
    commits = "1 new commit" if n == 1 else f"{n} new commits"
    return {"files": waiting.paths_said(files) if files else NO_FILE, "commits": commits}


def _moved_by(project: Path, old: str, new: str) -> tuple[list[str], int] | None:
    """The files a branch changed from `old` to `new`, by name, and how many commits; None where
    git does not say (no diff driver, no textconv: names only)."""
    try:
        exe, _folder = git.repository(project)
        asks = (*git.UNASKED, "diff", "--name-only", "-z", "--no-renames", "--no-ext-diff")
        short, env = git.SHORT_SECONDS, git.UNASKED_ENV
        code, out, _said = git._in(project, exe, *asks, old, new, seconds=short, **env)
        count = (*git.UNASKED, "rev-list", "--count", f"{old}..{new}")
        counted, n, _said = git._in(project, exe, *count, seconds=short, **env)
    except (git.Refused, OSError):
        return None
    if code or counted or not n.strip().isdigit():
        return None
    return sorted(one for one in out.decode("utf-8", "surrogateescape").split("\0") if one), int(n)


def _held_back(files: dict[str, dict], held: dict[str, str]) -> str | None:
    """Why a waiting branch is not merged or sent at any word: a path its card held back when it
    was made (`held`: a secret given in its turn, the project's own file there) that the branch
    holds now - shown refused on the card, with why it was held."""
    keys = {waiting.held_key(path): why for path, why in held.items()}
    back = sorted(
        path
        for path, one in files.items()
        if waiting.held_key(path) in keys and one["state"] != "refused"
    )
    for path in back:
        files[path].update(state="refused", note=keys[waiting.held_key(path)], diff=None)
    return HELD_BACK.format(files=waiting.paths_said(back)) if back else None


def _tip_known(project: Path, branch: str) -> tuple[str | None, bool]:
    """`git.branch_tip`: the commit a branch is at now, and whether git said."""
    return git.branch_tip(project, branch)


def _project_key(project: Path | str) -> str:
    """A folder as one key however it was spelt (`AgentRunner`'s own, for a copy's project)."""
    return os.path.normcase(str(Path(project).resolve()))


def _handle_of(merge: Merge, agent: Agent) -> str:
    """A card's name in the list and in a take_in: its agent's, and its id's first characters."""
    return f"{title_of(agent.name)} #{merge.id[:HANDLE_LEN]}"


def _applied(merge: Merge) -> set[str]:
    """The paths of a card that are in the project."""
    return {one["path"] for one in merge.files if one["state"] == "applied"}


def _is(agent: Agent, key: str) -> bool:
    """Whether an agent bears a name (`key`, casefolded): compared in Python, never in SQL."""
    return key in (agent.name.casefold(), title_of(agent.name).casefold())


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
