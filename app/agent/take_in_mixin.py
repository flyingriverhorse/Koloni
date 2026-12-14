"""The Orchestrator takes an agent's finished work into the project, not KOLONİ (0.1.14):
`TakeInMixin`, for every Orchestrator in a plain chat turn the user started (`_takes_in`).

No lifecycle of its own: a piece that waits for the Orchestrator IS a card of 0.1.13's.
- A plain copy is kept live at once, as a stopped agent's is (`_keep_live`): a kept card, its
  check run first as Take in runs it; told to go on, its agent gets the copy back and the card is
  withdrawn (`_give_back`). Its card is marked (`Merge.taken`'s "waits"): later turns list it.
- A finished branch, where the project's work goes by merge, is committed and kept on the SAME
  card (`_branch_waits`): it holds nothing open - the turn ends, the card waits, a restart keeps
  it. Its Merge, and take_in, are one step at the tip as it is then (`_merge_waiting`, through
  `decide_kept`); told to go on, its agent gets its branch back (`_give_back`, `_free_waiting`).
- take_in (`_take_in_call`) resolves ONE card (`_card`) and calls what the card's own button
  calls (`decide_kept`) only where 0.1.13 would have taken it in with nobody asked - work whose
  own tests do not vouch for it with the Orchestrator's reason (`although`); else WAITS, with
  why. Only the decision and its record run to their end whatever Stop comes (`to_its_end`); the
  record says the Orchestrator did it, which files it brought in, the words it quoted and its
  reason, and the turn's Checked row says so as after the user's own click.
A recipe's work is its team lead's branch, on one card (T2). To-do and story turns keep 0.1.13's
way in until their slices."""

import asyncio
import contextlib
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import func, or_, select

from app import git
from app.agent import card_closed, take_in_gates, waiting
from app.agent.chain import chain_of
from app.agent.ctx import Ctx, to_its_end
from app.agent.merge import _as_branch, _branch_files, _kept_as, _secret_forms, unchosen
from app.agent.take_in_texts import (
    ALREADY_IN,
    AT_WORK,
    CONFLICTED,
    DISCARD_HOLDS,
    HELD_BACK,
    HELD_CARD,
    HELD_THEIRS,
    IN_THE_WAY,
    MARKED,
    MERGED,
    MERGED_NOTHING,
    MOVED_HOLDS,
    NAMED_CARD,
    NAMED_THEIRS,
    NAMES_MORE,
    NEEDS_WHY,
    NO_FILE,
    NOT_ALONE,
    NOT_ON_THIS_TIP,
    NOTHING_WAITS,
    PR_THEIRS,
    ROOT_OF_PART,
    SECRET_CARD,
    SECRET_THEIRS,
    STOPPED_BEFORE_TESTS,
    TAKE_IN_SCHEMA,
    TAKEN,
    TAKEN_EARLIER,
    TAKEN_ON_REASON,
    TAKEN_PART,
    WAITS,
    WAY_THEIRS,
    WORKTREE_KEPT,
)
from app.agent.waiting import held_name as held_name
from app.agent.waiting import paths_said as paths_said
from app.agent.words import (
    AGENT_TERMINAL,
    OPEN,
    SECRET_IN_COPY,
    SECRET_NOT_SHOWN,
    STOPPED_BY,
    TEAM_STOPPED,
)
from app.checked import proof_before
from app.db.models import Agent, Conversation, Merge, Project, Run, ToolCall, now
from app.shapes.serialize import merge_out, message_out
from app.teams.roles import can_change_things
from app.teams.team import only_in_project
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_branch

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_live`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or your Take in"
HANDLE_LEN = 6
# "Coder #3f2a91": a card's handle - its id's first `HANDLE_LEN` characters, whole or not at all.
HANDLE = re.compile(r"^(.*?)\s*#([0-9a-f]{6})$")
WORDS = ("said", "although")  # (take_in's own text arguments: data, kept masked and cut)
# take_in of a name no waiting card bears (G25, live: "WAITS: nothing named ... Nothing was taken
# in: tell the user it waits on its card" five times - no reason, and a card it named had been
# withdrawn as its agent went on): so, plainly, and what does wait, by the handle take_in wants.
NOTHING_NAMED = "WAITS: {why}, so nothing was taken in. {now}"
WENT_ON = (
    "{name}'s card was withdrawn when its agent went on with new work (message_agent): that "
    "work waits under a new handle once it is done"
)
STILL_AT_WORK = "{name} is still at work: its work waits once it is done."
WAITS_NOW = "What waits now, each by the name take_in wants: {handles}."
NONE_WAITS = "No work waits to be taken in now."
# Turns whose way in is not this slice's (`_takes_in`): a task's turn.
NOT_HERE = ("_todo_turns",)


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


class TakeInMixin:
    """The Orchestrator's take_in, of `AgentRunner`."""

    def _take_in_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part for take_in."""
        # Whether each turn's Orchestrator takes work in (`_takes_in`), decided once a turn.
        self._take_in_turns: dict[str, bool] = {}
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
        card, never what it held or knew. Never another project's branch of that name."""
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
                held.update((merge.branch or {}).get("held") or {})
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

    def _takes_in(self: "AgentRunner", run_id: str) -> bool:
        """Whether this turn's Orchestrator takes work in itself (take_in, the facts, the list): a
        plain chat turn the user started from the app's own page (`Run.by_user`) or by their click
        there with no words of theirs - an approved plan's work, Change and redo's
        (`Run.users_click`: the click is theirs, the plan's text the model's, so never their word)
        -, or an answer its work woke after it (`chain_of`) - whatever its provider - not a To-do
        task's or a story's, nor one on a branch of its own (`NOT_HERE`), nor a plan turn (it
        changes nothing, and its candidates are waited for in its answer: `candidates_plans`).
        Decided once a turn, as its tools are first built."""
        if (held := self._take_in_turns.get(run_id)) is not None:
            return held
        if not take_in_gates.ON or any(run_id in getattr(self, one) for one in NOT_HERE):
            held = False
        else:
            with self._factory() as session:
                head = session.get(Run, chain_of(session, run_id)[0])
                held = (
                    head is not None and (head.by_user or head.users_click) and not head.plan_turn
                )
        self._take_in_turns[run_id] = held
        return held

    def _gets_branch(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether an agent the Orchestrator opens works on a git branch of its own unasked (step
        6): one that may change things - or a team's lead, whatever its tools (T2): its helpers,
        a recipe's steps' agents, write in its worktree -, opened by the Orchestrator of a turn
        that takes work in itself (`_takes_in`: a plain chat answer of the user's or a woken one) -
        not a candidate's, a job's or a story's turn's nor Fix it's (each still has a copy of its
        kind), nor a CLI that works in the project itself (`only_in_project`: waited for), nor a
        Reviewer whose commands only read (`_review_commands`: it runs where it reads)."""
        lead = ctx.agent_id in self._leads
        return (
            ctx.depth == 1
            # shortcut: a part's agent keeps its part's copy; S2c starts it in its part of one.
            and not ctx.part
            and (lead or can_change_things(ctx.tools))
            and ctx.agent_id not in self._review_commands
            and not only_in_project(ctx.model, ctx.tools)
            and ctx.agent_id not in self._candidates
            and (lead or ctx.agent_id not in self._in_recipe)
            and ctx.run_id not in self._resumed
            and self._takes_in(ctx.run_id)
            and self._opened_by_lead(ctx)  # (not KOLONİ's own fix ladder's: 0.1.13's way in)
        )

    def _git_holds(self: "AgentRunner", run_id: str) -> bool:
        """Whether git could hold a branch as the turn began (`_git_start`): a repository's top
        folder with a commit, on a branch."""
        seen = self._git_at.get(run_id)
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

    def _no_place_told(self: "AgentRunner", ctx: Ctx, owner: Ctx | None) -> str:
        """What its opener is told besides its report of an agent the Orchestrator opened that
        worked in the project itself, git holding no branch for it, or went on on a new branch
        (`_branch_refused`); "" for any other."""
        if owner is None or owner.agent_id != ctx.agent_id:
            return ""
        if moved := self._new_branch.pop(owner.agent_id, None):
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
        work in (`_takes_in`), not a candidate's, its copy of the project itself - of an agent
        whose facts go to the one who can call take_in (`_opened_by_lead`): a recipe's lead's
        branch too, one card a team."""
        return (
            bool(owner.depth)
            and self._takes_in(owner.run_id)
            and owner.agent_id not in self._candidates
            and owner.root is not None
            and _project_key(copy.project) == _project_key(owner.root)
            and self._opened_by_lead(owner)
        )

    def _opened_by_lead(self: "AgentRunner", owner: Ctx) -> bool:
        """Whether an agent was opened by its turn's Orchestrator's own call - spawn_agent, or
        message_agent going on with an earlier turn's agent: its facts go to the Orchestrator,
        which can take its work in. Not an agent KOLONİ opens by
        itself (`PROOF_CALL`: its fix ladder, a reviewer's fixer - the Orchestrator's answer is
        over by then), nor one a sub-agent opened (a team's lead hears its facts): their work
        goes in as 0.1.13's does (the fourth review, 12 Dec 2026)."""
        from app.checked.proof import PROOF_CALL

        with self._factory() as session:
            agent = session.get(Agent, owner.agent_id)
            above = agent and agent.parent_agent_id and session.get(Agent, agent.parent_agent_id)
            call = agent and agent.tool_call_id and session.get(ToolCall, agent.tool_call_id)
            return bool(
                above
                and above.depth == 0
                and call
                and not call.provider_call_id.startswith(PROOF_CALL)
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
        (`_keep_copy`, as `_into_project` does) - the work ends on a card. A branch's: as
        `_branch_waits` keeps it. None: on its way in, as before - where it changed nothing a card
        would offer or could not be read."""
        if asked or not self._held_for_lead(owner, copy):
            return None
        # (A branch's agent that went on from its card ends on a card again, finished or not: its
        # held files and its worktree stay - `_waiting_back`.)
        # (and one that outlived its answer, stopped: nobody else would show its branch)
        # (and one stopped with its answer, or ended by an error: its work on its card all the same)
        if copy.branch:
            return await self._branch_waits(owner, copy, ended, status == "completed")
        if status != "completed" or copy.branch:
            return None
        check, root = _stopped_check(), False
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
        said = self._kept_for_lead(owner, copy, check, ROOT_OF_PART if root else None)
        if why := self._no_branch.pop(owner.agent_id, None):  # (as `_into_project` says it)
            from app.agent import NO_BRANCH  # (it imports this)

            said = NO_BRANCH.format(name=owner.name, why=why) + said
        return said

    def _kept_for_lead(
        self: "AgentRunner",
        owner: Ctx,
        copy: copies.Copy,
        check: dict | None,
        why: str | None,
        branch: tuple[dict, dict] | None = None,
    ) -> str:
        """A finished plain copy kept live on its card, as a stopped agent's is (`_keep_live`),
        marked as waiting for the Orchestrator (with `why` where 0.1.13 would have asked the user
        for a reason the kept card does not show: a part copy's root file); its facts. `branch`:
        a branch's files as its card shows them, and the card's branch (`_branch_waits`) - the
        commit it is at goes on its agent's record too, for a go-on (`_branch_again`)."""
        self._keep_live(owner.agent_id, copy, WAITS_KEPT, branch and branch[0], check)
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
            files, check = list(merge.files), merge.check
            named = f"{owner.name} #{merge.id[:HANDLE_LEN]}"
            record = session.get_one(Agent, owner.agent_id).copy or {}
        self.bus.emit(owner.cid, run_id, "merge.updated", payload)
        if branch:
            self._set_agent(owner.cid, owner.agent_id, copy={**record, "tip": branch[1]["tip"]})
        may = take_in_gates.clause(self._take_in_level(owner), True, waiting.tests_of(check), why)
        state = branch[1] if branch else {}
        return waiting.facts_line(  # (named by its card)
            named, files, state.get("name"), check, may, state.get("conflicts")
        )

    async def _branch_waits(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, ended, finished: bool = True
    ) -> str | None:
        """`_waits_aside`'s step for a finished branch: committed, looked at, and - a secret given
        this turn on it - dropped (`_branch_ready`, one step a Stop does not split); its tests run
        as `_merge_branch` runs them; then kept on the same card a plain copy gets
        (`_kept_for_lead`), its branch on it. Nothing waits on that card: the turn ends; a Stop
        meanwhile keeps it with its check cut short, an error as `_waits_aside` keeps a copy. None:
        0.1.13's way in (`_merge_branch`) - a pull request's project, no start on record, git
        refused the commit, nothing to merge, git did not say."""
        try:
            ready = await to_its_end(self._branch_ready(owner, copy))
        except git.Refused as exc:  # (KOLONİ's commit refused: on a card, as 0.1.13 kept it -
            from app.agent import KEPT  # never its turn-end merge or push tried again unasked)

            ended()
            why = f"its branch {copy.branch} could not be committed: {exc}"
            # (Its card records the tip it shows - a refusal may come after the commit: its
            # Discard deletes the branch only at that tip, never a commit made since.)
            # shortcut: read on the event loop - an await here would let a Stop (held by
            # `to_its_end`) land before the card is made; one quick rev-parse.
            tip = tip_now(copy.project, copy.branch or "")
            with self._factory() as session:
                record = session.get_one(Agent, owner.agent_id).copy or {}
            self._set_agent(owner.cid, owner.agent_id, copy={**record, "shown": tip})
            self._keep_copy(owner.agent_id, why)
            return KEPT.format(name=owner.name, why=why, folder=copy.root)
        if not isinstance(ready, tuple):  # (None, or dropped with a secret given this turn)
            if ready is not None:
                ended()
            return ready
        files, state, why = ready
        check = self._users_mark(owner, _stopped_check(), finished)
        try:
            owns, check = await self._own_check(owner, copy, None) if finished else ([], check)
            if check and owns:
                await self._check(owner, copy, {}, check, {}, None, owns)
        except asyncio.CancelledError:  # (Stop: kept as it stands, its check cut short)
            ended()
            check = self._users_mark(owner, check, False)
            self._kept_for_lead(owner, copy, _of_commit(check), why, (files, state))
            raise
        except Exception as exc:
            ended()
            self._keep_copy(owner.agent_id, f"interrupted by an error ({exc!r})")
            raise
        ended()
        self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        return self._kept_for_lead(owner, copy, _of_commit(check), why, (files, state))

    def _users_mark(
        self: "AgentRunner", owner: Ctx, check: dict | None, finished: bool
    ) -> dict | None:
        """A stopped branch's check, marked `by_user` where the user stopped its agent or its team -
        its own Stop, its team's, Stop everything - never KOLONİ, the Orchestrator or a limit: its
        facts say so beside its tests (`waiting.tests_said`), on its card for later turns too."""
        users = STOPPED_BY.format(who="the user")
        if (
            check is not None
            and not finished
            and (
                self._stopped_one.get(owner.agent_id) == users
                or self._halt_why.get(owner.agent_id) in (users, TEAM_STOPPED)
            )
        ):
            check["by_user"] = True
        return check

    async def _branch_ready(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy
    ) -> tuple[dict, dict, str | None] | str | None:
        """`_branch_waits`'s part a Stop does not split: the branch committed (`_commit_line`) and
        looked at; a secret given this turn on it drops it (`_secret_branch_gone`: what its opener
        is told). Else its files as its card shows them; the card's branch - the commit it is at
        ("tip"), where it began ("start", "snapshot"), the line its commit is named by, what it
        says (`_branch_stands`), which way it goes (`finish_way`: a pull request's, or asked where
        none is chosen and origin is on GitHub, as 0.1.13's card asks) and git's config as the
        turn's first worktree found it (a pull request's push asks where it changed); and why
        take_in leaves it to the user where it does not go by merge. None: 0.1.13's way in."""
        with self._factory() as session:
            conversation = session.get_one(Conversation, owner.cid)
            mode, project_id = conversation.permission_mode, conversation.project_id
            way = session.get_one(Project, project_id).finish_way
        if copy.start is None:
            return None
        ask_way = way is None and await asyncio.to_thread(git.github_remote, copy.project)
        # (gh asks GitHub: never as KOLONİ closes - a click asks again, `_pr_now`)
        pr_off = (
            (await asyncio.to_thread(git.pr_ready, copy.project))[1]
            if (ask_way or way == "pull_request") and not self._closing
            else None
        )
        first = self._first_line(owner, copy)
        branch = copy.branch or ""
        # (What its earlier cards held back stays held: KOLONİ's commit never takes it.)
        carried, secrets = self._held_before(branch, project_id)
        secrets = max(secrets, len(self._secrets_given.get(owner.run_id, {})))  # (never lowered)
        copy.secret_held = tuple(dict.fromkeys((*copy.secret_held, *carried)))
        held = await self._commit_line(owner, copy, first)
        look = await self._branch_look(copy)
        if gone := await self._secret_branch_gone(owner, copy, look):
            return gone
        # (Named as a secret in its agent's own commits: the card says so - not held back, which
        # would refuse the user's Merge too.)
        named = _named_in(look["files"])
        held = {
            path: carried.get(waiting.held_key(path), why)
            for path, why in held.items()
            if not held_name(path, named)
        }
        # (Nothing to merge and nothing in its worktree: 0.1.13's own end, the branch goes. Where
        # git could not look, or the worktree holds what is not committed, it ends on a card:
        # nothing is removed that was not looked at.)
        holds = look["note"] or (
            None if look["files"] else await asyncio.to_thread(git.unsaved, copy.root)
        )
        if not look["files"] and not holds:
            return None
        files = await asyncio.to_thread(_branch_files, copy, look, mode, held)
        _merged, _secret, blocked, noted, _asks, said_too = await self._branch_stands(
            copy, look, files, project_id
        )
        marks = await self._marked(copy, look)
        state = {
            **{key: look[key] for key in ("name", "conflicts", "dirty", "tip")},
            "into": copy.start[0],
            "note": _named_first(named, holds or marks or blocked or noted),
            "start": list(copy.start),
            "snapshot": copy.snapshot_sha,
            "line": first,
            "way": "pull_request" if way == "pull_request" else None,
            "ask_way": ask_way,
            "pr_off": pr_off,
            "config": (self._git_at_start.get(owner.run_id) or {}).get("all"),
            # (What `_commit_line` held back, by path and why - never a secret's value: it stays
            # held at every later look of this card, whatever the branch holds then.)
            "held": {**carried, **{waiting.held_key(path): why for path, why in held.items()}},
            "secrets": secrets,
            "named": named,
            **said_too,
        }
        # (A card that held anything back is the user's: never take_in's - `_gone_said`.)
        why = PR_THEIRS if way == "pull_request" else WAY_THEIRS if ask_way else _users_why(state)
        return files, state, why

    async def _branch_stands(
        self: "AgentRunner", copy: copies.Copy, look: dict, files: dict, project_id: str
    ) -> tuple[str | None, list[str], str | None, str | None, bool, dict]:
        """What a branch's merge would bring in - of one that began from the user's folder, its
        agents' work alone (`look`'s "share") -, a secret KOLONİ knows in it, as `_merge_branch`
        looks for one, and `_merge_asks` of it."""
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
        for, only while its agent is not at work; or, by the user's click alone (`said["click"]`,
        the API's), sent as a pull request (`_pr_waiting`). Not merged - `git.Refused` with why,
        the card shown again as the branch is now: a tip not the one it showed
        (`card_closed.MOVED`: the next word merges what it shows now), its agent at work, what
        blocks it at any word (`_merge_asks`), the project off that branch, a clash, the user's
        files in the way - and, of take_in's, what a merge with nobody asked waits for, and a
        card whose way is not a merge (`_way_now`). Done: `_branch_in`."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            state = dict(merge.branch or {})
            held = {one["path"]: one["note"] for one in merge.files if one["state"] == "refused"}
            kept = {**held, **(state.get("held") or {})}  # (and what its cards held back)
            conversation = session.get_one(Conversation, ctx.cid)
            mode, project_id = conversation.permission_mode, conversation.project_id
            busy = session.get_one(Agent, ctx.agent_id).status not in AGENT_TERMINAL
        way = self._way_now(state, said)
        # (The card's own turn's secrets, and those of every turn at work now - the one take_in is
        # called in, the one running beside the user's click.)
        copy.secrets = lambda run_id=ctx.run_id: [
            *self.given_spellings(run_id),
            *self.given_spellings(),
        ]
        unasked = not said.get("click")
        pr = await self._pr_now(copy) if way == "pull_request" else None  # (outside the lock)
        # (take_in leaves a steering file to the user at every level, as `waiting.held_why` does
        # a copy's: its files are looked at as below Full auto)
        level = "ask" if unasked else mode
        sha = None
        async with self._way_in(copy.project):
            look = await self._branch_look(copy)
            if (
                look["tip"] is None
            ):  # (git could not look - a detached HEAD: the card stays as it is)
                raise git.Refused(look["note"] or NOT_ALONE)
            files = await asyncio.to_thread(_branch_files, copy, look, level, held)
            back = _held_back(files, kept)
            state["named"] = _named_in(look["files"])
            merged, secret, blocked, noted, asks, said_too = await self._branch_stands(
                copy, look, files, project_id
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
            why = why or self._gone_said(state, unasked)
            if pr is not None:
                why = why or _pr_held(state, pr, look, secret)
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
                            _merge_line(ctx, copy, state),
                            self.settings.runtime_root / "no-hooks",
                            state.get("into") or "",
                            copy.start[1] if unasked and copy.start else None,
                        )
                    )
                except git.Refused as exc:
                    why = str(exc)
                else:
                    self._into_copies(copy.project, look["files"], copy)
        if not moved and not busy and ctx.agent_id not in self._copies:
            self._way_saved(state, said, way, project_id)
        state.update(
            {key: look[key] for key in ("conflicts", "dirty", "tip")},
            note=why or noted,
            **said_too,
        )
        if pr is not None and not why:
            return await self._pr_waiting(ctx, merge_id, copy, look, files, state, said, pr)
        if sha is not None:
            return await self._branch_in(ctx, merge_id, copy, look, files, state, said, sha)
        self._shown_again(ctx, merge_id, files, state, moved)
        clash = look["conflicts"] and CONFLICTED.format(
            files=waiting.paths_said(look["conflicts"]), name=ctx.name, into=state.get("into")
        )
        dirty = look["dirty"] and IN_THE_WAY.format(files=waiting.paths_said(look["dirty"]))
        raise git.Refused(
            why or noted or clash or dirty or waiting.held_why(list(files.values())) or NOT_ALONE
        )

    @staticmethod
    def _way_now(state: dict, said: dict) -> str:
        """Which way a waiting branch goes on this word: a merge, or a pull request - the card's
        (`_branch_ready`), or the user's choice on a card that asks (`_way_saved`). `git.Refused`
        for take_in where it is not a merge: a push, and the way, are the user's."""
        if not said.get("click"):
            if state.get("way") == "pull_request" or state.get("ask_way"):
                raise git.Refused(PR_THEIRS if state.get("way") else WAY_THEIRS)
            return "merge"
        if not state.get("ask_way"):
            return "pull_request" if state.get("way") == "pull_request" else "merge"
        return "pull_request" if said.get("way") == "pull_request" else "merge"

    def _way_saved(self: "AgentRunner", state: dict, said: dict, way: str, project_id: str) -> None:
        """The way the user chose on a card that asks, the project's from now on, as 0.1.13's card
        saves it (a pull request: only where one can be opened) - only on a word that stands: not
        where the branch moved, nor while its agent is at work (`_merge_waiting`)."""
        chosen = way == "merge" or not state.get("pr_off")
        if said.get("click") and state.get("ask_way") and chosen:
            with self._factory() as session:
                session.get_one(Project, project_id).finish_way = way
                session.commit()

    async def _pr_now(self: "AgentRunner", copy: copies.Copy) -> dict:
        """What a pull request's click asks of git and gh now, as 0.1.13's card does before its
        push: the repository and why none can be opened (`git.pr_ready`), git's config, and
        why it waits for a click (`_pr_asks`)."""
        from app.judge.push_judge import config_digest

        repo, pr_off = await asyncio.to_thread(git.pr_ready, copy.project)
        config = await asyncio.to_thread(config_digest, copy.project)
        return {"repo": repo, "off": pr_off, "config": config, "asks": await self._pr_asks(copy)}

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
        `gh pr create` (`_pull_request`), the project's way and git's config looked at again right
        before it; `git.Refused` with why, the card shown again, where it is not opened."""
        with self._factory() as session:
            check = session.get_one(Merge, merge_id).check
            way = session.get_one(Project, session.get_one(Conversation, ctx.cid).project_id)
            seen = (pr["config"], None if said.get("way") else way.finish_way)
        try:
            opened = await self._pull_request(
                ctx, copy, look, pr["repo"] or "", state.get("line") or "", check, {}, seen
            )
        except git.Refused as exc:
            state["note"] = f"no pull request was opened: {exc}"
            self._shown_again(ctx, merge_id, files, state, False)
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
        done: str | dict,
    ) -> bool:
        """`_merge_waiting`'s end where git merged the branch (`done`: its commit's id) or sent it
        as a pull request (`done`: the card's commit step), as `_branch_went_in` ends 0.1.13's (but
        for its agent's copy, which is never touched: it may be at work again): the card closed as
        applied with its commit, its line's records "merged" (`_kept_closed`), the worktree
        removed - by its name - and the branch deleted, unless the user ticked "Keep this branch"
        (`_keep_branch`). Nothing written after the card is lost: the worktree stays where it
        holds what git did not commit (`git.unsaved` - a file held back, one written later), said
        on the card; the branch stays where its tip is not what was merged."""
        runtime = self.settings.runtime_root
        if isinstance(done, str):
            await self._seen_by_watchers(ctx, set(look["files"]))
            try:
                holds = await asyncio.to_thread(git.summary, copy.project, done)
            except git.Refused:
                holds = None  # (the merge stands: only what it holds goes unsaid)
            for one in files.values():
                if one["state"] == "ready":
                    one["state"], one["note"] = "applied", None
            line = _merge_line(ctx, copy, state)
            done = {"state": "committed", "message": line, "sha": done or None, "holds": holds}
        done["notes"] = await self._keep_branch(copy, said, look["tip"])
        holds = await asyncio.to_thread(git.unsaved, copy.root)  # (None: nothing but commits)
        if holds:
            done["notes"] = [*(done["notes"] or []), WORKTREE_KEPT.format(folder=copy.root)]
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.branch, merge.commit = state, done
            session.commit()
        held = copies.place(runtime, copy.name)
        copies.forget(runtime, copy.name)  # (a folder kept is no card at the next start)
        if not holds:
            with contextlib.suppress(OSError, ValueError):
                copies.remove(runtime, copy.name)
        # (Deleted only at the tip that was merged, in one step - `drop_branch`'s `at` - and only
        # with its worktree gone; else left to git.)
        record = {"branch": copy.branch or "", "tip": look["tip"], "shown": look["tip"]}
        self._kept_branch_gone(ctx, copy.project, held, record, "kept" if holds else "merged")
        how = "merged" if done["state"] == "committed" else "sent"
        _applied, payloads = self._kept_closed(ctx, merge_id, how, files, list(files), False)
        self._kept_said(ctx, payloads)
        return True

    def _shown_again(
        self: "AgentRunner", ctx: Ctx, merge_id: str, files: dict | None, state: dict, moved: bool
    ) -> None:
        """A waiting branch's card, not merged, as the branch is now (`_merge_waiting`): its files,
        what it says, and - its tip moved - its check marked of an earlier state."""
        state["note"] = _named_first(state.get("named") or [], state.get("note"))
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.branch = state
            if files is not None:
                merge.files = list(files.values())
            if moved:  # (its tests were not of what it holds now: take_in wants a reason)
                merge.check = _not_known(NOT_ON_THIS_TIP)
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)

    def _bring_up(
        self: "AgentRunner", owner: str, copy: copies.Copy, into: str | None, at: str | None = None
    ) -> None:
        """An agent told to go on whose waiting branch did not merge cleanly gets its branch up to
        date first (the owner, 12 Dec 2026: the branch goes back to its writer): KOLONİ merges
        `into` - the branch its card was made for - into its worktree, as a resolve does
        (`git.merge_in`), and where files are left marked the agent is told which
        (`RESOLVE_WORDS`, after its message `at`, else its last); its commit at its end concludes
        the merge (`git.commit_branch`). Where git will not, nothing is done: the next card says
        it still clashes.
        shortcut: git runs on the event loop, as a go-on's other steps do; a thread if felt."""
        from app.agent import RESOLVE_WORDS  # (it imports this)

        if not into or not copy.branch:
            return
        try:
            _before, _sha, marked = git.merge_in(
                copy.root, copy.branch, into, self.settings.runtime_root / "no-hooks"
            )
        except git.Refused:
            return
        if marked:
            words = RESOLVE_WORDS.format(
                into=into, branch=copy.branch, files=waiting.paths_said(marked)
            )
            if at is None and owner in self._ctxs:
                self._nudge(self._ctxs[owner], words)
            else:
                self._nudges.setdefault(owner, []).append((at, words))

    def _waiting_back(self: "AgentRunner", target: Ctx, earlier: str) -> bool:
        """An agent told to go on in a later turn (`_branch_again`: itself, or one going on from
        `earlier`) goes on IN its waiting branch's worktree, as the same turn's `_give_back` gives
        a copy back: nothing written there is touched. Its card is withdrawn - not turned down: no
        files, no card -, the folder's links made again, the copy its own (and, of a new agent,
        the record of where it is). Where its branch did not merge cleanly, it is brought up to
        date first (`_bring_up`). False where there is none: not a card being decided
        (`_deciding`), nor one whose folder cannot be read - where it is gone, git's record of the
        worktree goes too, so that the branch opens again at its tip (`_branch_again`)."""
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
                    copies.relink(copy)
                except (OSError, ValueError):
                    self._waiting_gone(session, merge, Path(root), record)
                    continue
                into = (merge.branch or {}).get("conflicts") and merge.branch["into"]
                merge.status, merge.files, merge.kept_in = "discarded", [], None
                merge.check, merge.decided_at = None, now()
                where = session.get_one(Agent, earlier).copy or {}
                session.commit()
                self.bus.emit(run.conversation_id, run.id, "merge.updated", merge_out(merge))
                break
            else:
                return False
        if target.agent_id != earlier:
            self._set_agent(target.cid, target.agent_id, copy={**where, "state": "own"})
        copy.secrets = lambda run_id=target.run_id: self.given_spellings(run_id)
        self._copies[target.agent_id] = copy
        # (Its end, finished or stopped, keeps its work on a card again: `_waits_aside`.)
        self._given_back.add(target.agent_id)
        self._bring_up(target.agent_id, copy, into)
        return True

    def _waiting_gone(
        self: "AgentRunner", session, merge: Merge, project: Path, record: dict
    ) -> None:
        """A waiting branch whose worktree folder is gone (deleted by hand): its card is withdrawn
        and git's record of the worktree dropped, the branch kept - it is the work."""
        if os.path.lexists(merge.kept_in or ""):
            return  # (there, but not to be read: left as it is, only to discard)
        with contextlib.suppress(git.Refused, OSError):
            git.drop_branch(
                project,
                Path(merge.kept_in or ""),
                record["branch"],
                self.settings.runtime_root / "no-hooks",
                keep=True,
            )
        merge.status, merge.kept_in, merge.decided_at = "discarded", None, now()

    async def _waiting_decided(
        self: "AgentRunner", ctx: Ctx, merge_id: str, decision: str, said: dict, kept: tuple
    ) -> bool | None:
        """`_decide_kept` of a waiting branch: Merge (the user's click, `said["click"]`) or take_in
        (`said["take_in"]`, past `_take_kept`) is its one step (`_merge_waiting`) - any other caller
        decides nothing here (False). Discard of a branch whose tip is not the one its
        card showed: not discarded - the card shown again as it is now (`git.Refused`, MOVED); the
        next Discard deletes what it shows. None: Discard goes on as any kept card's. `kept`: the
        copy as `_decide_kept` found it on record (its project, name, tree, paths, part, branch).
        False too where its folder cannot be read: such a copy is only to discard."""
        root, name, tree, recorded, part, record = kept
        runtime = self.settings.runtime_root
        if record is None:
            return None  # (not a waiting branch's card)
        try:
            copy = _as_branch(copies.kept(root, runtime, name, tree, recorded, part), record)
        except (OSError, ValueError):  # (its folder unread: the branch is still compared)
            if decision != "approve":
                await self._discard_unread(ctx, merge_id, root, record)
            return None if decision != "approve" else False
        if decision == "approve":
            if not (said.get("click") or said.get("take_in")):
                return False
            return await self._merge_waiting(ctx, merge_id, copy, said)
        return await self._discard_waiting(ctx, merge_id, copy)

    async def _discard_unread(
        self: "AgentRunner", ctx: Ctx, merge_id: str, root: Path, record: dict
    ) -> None:
        """Discard of a waiting branch whose worktree cannot be read (gone): what it held is
        not to be looked at, but its branch is - not where git does not say where it is, nor
        where it moved from the tip its card shows: the card is shown again (`git.Refused`)."""
        branch = record["branch"]
        tip, known = await asyncio.to_thread(_tip_known, root, branch)
        if not known:
            raise git.Refused(f"git does not say what {branch} holds now: nothing was discarded")
        if tip in (None, record["tip"]):
            return
        with self._factory() as session:
            state = dict(session.get_one(Merge, merge_id).branch or {})
        why = card_closed.MOVED.format(branch=branch, old=str(record["tip"])[:7], new=str(tip)[:7])
        state.update(tip=tip, note=why)
        self._shown_again(ctx, merge_id, None, state, True)
        raise git.Refused(why)

    async def _discard_waiting(
        self: "AgentRunner", ctx: Ctx, merge_id: str, copy: copies.Copy
    ) -> bool | None:
        """Discard of a waiting branch: deleted only as its card shows it. Where its
        tip moved since (read from the ref, whatever branch the project is on), or its worktree
        holds what the card does not show (`git.unsaved`: a file written after it, said once
        - "unsaved_shown"), not discarded: the card is shown again (`git.Refused`) and the next
        Discard deletes what it shows. Where git cannot say where the branch is, refused. None:
        Discard goes on as any kept card's (the branch, at the tip the card names)."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            state, mode = dict(merge.branch or {}), session.get_one(Conversation, ctx.cid)
            held = {one["path"]: one["note"] for one in merge.files if one["state"] == "refused"}
            kept = {**held, **(state.get("held") or {})}
        branch = copy.branch or ""
        tip, known = await asyncio.to_thread(_tip_known, copy.project, branch)
        holds = await asyncio.to_thread(_unsaved_names, copy.root)  # (by name: never a count)
        if not known or holds == ["?"]:  # ("cannot look" never matches "looked, the same")
            raise git.Refused(f"git does not say what {branch} holds now: nothing was discarded")
        if tip in (None, state.get("tip")) and (not holds or holds == state.get("unsaved_shown")):
            return None
        moved = tip not in (None, state.get("tip"))  # (before the card's tip is set anew)
        if moved:
            why = card_closed.MOVED.format(
                branch=branch, old=str(state.get("tip"))[:7], new=str(tip)[:7]
            ) + await _moved_now(copy.project, state, str(tip))  # (moved: never None)
            async with self._way_in(copy.project):
                look = await self._branch_look(copy)
            if look["tip"] == tip:  # (else git could not look: the card's files stay as they are)
                files = await asyncio.to_thread(
                    _branch_files, copy, look, mode.permission_mode, held
                )
                _held_back(files, kept)
                state.update({key: look[key] for key in ("conflicts", "dirty")})
                with self._factory() as session:
                    session.get_one(Merge, merge_id).files = list(files.values())
                    session.commit()
            state.update(tip=tip, note=why)
        else:
            state["unsaved_shown"] = holds
            why = DISCARD_HOLDS.format(folder=copy.root) + f": {waiting.paths_said(holds)}"
            state["note"] = why
        self._shown_again(ctx, merge_id, None, state, moved)  # (moved: "not run on this tip")
        raise git.Refused(why)

    def _take_in_level(self: "AgentRunner", ctx: Ctx) -> str:
        with self._factory() as session:
            return session.get_one(Conversation, ctx.cid).permission_mode

    async def _keep_given_back(self: "AgentRunner", run_id: str) -> None:
        """The turn ends with a copy given back still at work: kept for the user again, with what
        was done since, as `_keep_stopped` keeps one, before its copies go (`_release_run`).
        (0.1.13's, moved here unchanged: `app/agent/__init__.py` has no room.)"""
        for owner in [
            a
            for a in self._given_back
            if a in self._ctxs and self._ctxs[a].run_id == run_id and not self._lives_on(a)
        ]:
            copy = self._copies.get(owner)
            if copy is not None:
                await self._keep_stopped(owner, copy)

    # --- the tool ---------------------------------------------------------------------

    def _take_in_here(self: "AgentRunner", ctx: Ctx) -> bool:
        return ctx.root is not None and self._takes_in(ctx.run_id)

    def _take_in_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part: take_in, where the turn takes work in (`_takes_in`)."""
        if self._take_in_here(ctx):
            schemas.append(TAKE_IN_SCHEMA)

    async def _take_in_call(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The take_in tool: the ONE card `agent` names (`_card`) decided by what its button calls -
        one call of a turn at a time - and its first line TAKEN, MERGED <sha>, WAITS: <why> or
        ALREADY IN. `said`: the words it quotes, recorded as given (masked, cut), not checked;
        `although`: its reason for work whose tests do not vouch for it, kept the same way.
        ToolError where it is not offered - not in a recipe's turn either - or no `agent`."""
        if not self._take_in_here(ctx):
            raise ToolError("take_in is not available here")
        name = args.get("agent")
        if not isinstance(name, str) or not name.strip():
            raise ToolError("missing required argument: agent")
        said, although = (one if isinstance(one := args.get(key), str) else None for key in WORDS)
        async with self._take_in_locks.setdefault(ctx.run_id, asyncio.Lock()):
            merge_id, answer = self._card(ctx, " ".join(name.split()))
            if merge_id is None:
                return answer
            return await self._take_kept(ctx, merge_id, said, waiting.said_kept(although))

    def _card(self: "AgentRunner", ctx: Ctx, named: str) -> tuple[str | None, str]:
        """The one card a take_in names, or none and the answer: by its handle ("Coder #3f2a91",
        whole); else by its agent's name where that name fits one takeable card of the chat and no
        other agent of this turn's chain (`chain_of`) bears it - ALREADY IN where the chain's agent
        of that name went in by take_in, a refusal that lists the handles where it fits more than
        one, else nothing waits by that name. Names are compared casefolded, in Python."""
        match = HANDLE.match(named)
        name, handle = (match.group(1), match.group(2)) if match else (named, None)
        key = name.casefold()
        with self._factory() as session:
            chain = chain_of(session, ctx.run_id)
            cards = [(m, a) for m, a in _waiting(session, ctx.cid) if _is(a, key)]
            if handle is not None:
                one = [m.id for m, _a in cards if m.id[:HANDLE_LEN] == handle]
                if len(one) == 1:
                    return one[0], ""
                if _went_in(session, chain, key, handle):
                    return None, ALREADY_IN.format(name=named)
                return None, self._nothing_named(session, ctx, named, key, handle, chain)
            mine = [
                a
                for a in session.scalars(
                    select(Agent).where(Agent.run_id.in_(chain), Agent.depth > 0)
                )
                if _is(a, key)
            ]
            others = [a for a in mine if a.id not in {card.agent_id for card, _a in cards}]
            if len(cards) == 1 and not others:
                return cards[0][0].id, ""
            if (others or not cards) and _went_in(session, chain, key):
                return None, ALREADY_IN.format(name=named)
            if cards:
                listed = ", ".join(_handle_of(m, a) for m, a in cards)
                return None, WAITS.format(why=NAMES_MORE.format(name=named, handles=listed))
            return None, self._nothing_named(session, ctx, named, key, None, chain)

    def _nothing_named(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        named: str,
        key: str,
        handle: str | None,
        chain: list[str],
    ) -> str:
        """take_in's answer where no waiting card is `named` (G25): so, plainly - a `handle` whose
        card was withdrawn as its agent went on with new work (message_agent) says so; an agent of
        that name still at work says its work waits once it is done - and what does wait, each by
        the handle take_in wants."""
        why = NOTHING_WAITS.format(name=named)
        if handle is not None and any(
            # (withdrawn by a go-on: no files, no folder - `_waiting_back`, `_give_back`)
            old.status == "discarded"
            and not old.files
            and old.kept_in is None
            and (old.taken or {}).get("waits")
            for old in session.scalars(
                select(Merge)
                .join(Run, Run.id == Merge.run_id)
                .where(Run.conversation_id == ctx.cid, Merge.id.startswith(handle))
            )
        ):
            why = WENT_ON.format(name=named)
        busy = session.scalars(
            select(Agent.name).where(
                or_(Agent.run_id.in_(chain), Agent.id.in_(self._living_in(ctx.cid))),
                Agent.depth > 0,
                Agent.status.not_in(AGENT_TERMINAL),
            )
        ).all()
        handles = [_handle_of(m, a) for m, a in _waiting(session, ctx.cid)]
        now = [
            STILL_AT_WORK.format(name=one) for one in dict.fromkeys(busy) if one.casefold() == key
        ]
        now.append(WAITS_NOW.format(handles=", ".join(handles)) if handles else NONE_WAITS)
        return NOTHING_NAMED.format(why=why, now=" ".join(now))

    async def _take_kept(
        self: "AgentRunner", ctx: Ctx, merge_id: str, said: str | None, although: str | None
    ) -> str:
        """take_in of a kept copy's card: what its Take in button calls (`decide_kept`), where
        nothing kept it for the user (`why` on its record, but a part copy's root file) and every
        file would go in with nobody asked - those first: no reason is asked for a card that
        cannot go in. Where its tests do not vouch for it (`take_in_gates.unvouched`), only with
        the Orchestrator's reason (`although`, as kept: masked, cut - none, `NEEDS_WHY`: the fact,
        nothing taken; KOLONİ keeps no memory of that call). The decision and its record one step
        a Stop does not split."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            name = session.get_one(Agent, merge.agent_id).name
            tests = waiting.tests_of(merge.check)
            files, kept_why = list(merge.files), (merge.taken or {}).get("why")
            branch, state = waiting_branch(merge), dict(merge.branch or {})
        # (A waiting branch's files: what its merge asks, its step says - `_merge_waiting`; what
        # its card held back is said here already, as that step would.)
        held = _users_why(state) if branch is not None else waiting.held_why(files)
        if why := (kept_why if kept_why != ROOT_OF_PART else None) or held:
            return WAITS.format(why=why)
        fact = take_in_gates.unvouched(tests, kept_why)
        if fact and not although:
            return NEEDS_WHY.format(tests=fact)
        red = _red(tests, kept_why, although, state) if fact else None
        return await to_its_end(self._taken_kept(ctx, merge_id, name, said, red))

    async def _taken_kept(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        red: dict | None,
    ) -> str:
        """`_take_kept`'s decision and its record: what its Take in button calls, then what the
        user's click is followed by (`_taken_said`). Stamped only with what this call brought in -
        a click of the user's on its way is theirs (`decide_kept` answers False). `red`: its
        reason and what its tests did, where they did not vouch for it."""
        with self._factory() as session:
            before = _applied(session.get_one(Merge, merge_id))
        try:
            decided = await self.decide_kept(merge_id, "approve", said={"take_in": True})
        except git.Refused as exc:  # (a waiting branch not merged, and why)
            return WAITS.format(why=str(exc))
        if decided:
            return self._taken_said(ctx, merge_id, name, said, before, red)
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
        red: dict | None,
    ) -> str:
        """take_in's answer and record, by the card it decided, file by file: what this call
        brought in (applied now, not before) is on record as the Orchestrator's, with the words it
        quoted (`Merge.taken`'s "files") and, of work its tests did not vouch for, its reason and
        what they did (`red`) - and, as after the user's own Take in, the card held for a drop in
        tests moves the last green state (`proof_before.green_taken_in`), never on such a reason:
        red work taken in stays red. The answer: TAKEN (`TAKEN_EARLIER` where the work was made in
        an earlier turn), TAKEN IN PART (what went in, what waits and why),
        or WAITS - nothing went in."""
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
                    **(red or {}),
                    **_measured(merge),
                }
                note = proof_before.green_taken_in(session, merge) if whole and not red else None
                session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
            left = [one for one in waiting.counted(merge.files) if one["state"] != "applied"]
            why = waiting.held_why(left) or NOT_ALONE  # (a closed card never comes this far)
            told = message_out(note) if note is not None else None
            branch, commit = merge.branch or {}, merge.commit or {}
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)
        if told is not None:
            self.bus.emit(told["conversation_id"], told["run_id"], "message.completed", told)
        if not ours:
            return WAITS.format(why=why)
        fact = TAKEN_ON_REASON.format(fact=waiting.red_said(red)) if red else ""  # (rev-k1)
        if branch and commit.get("state") == "committed":  # (merged: `_merge_waiting`)
            # (no sha: the squash brought nothing new, and no commit is the work's to revert)
            sha, into = commit.get("sha") or "", branch.get("into")
            merged = MERGED if sha else MERGED_NOTHING
            return merged.format(sha=sha[:12], branch=branch.get("name"), into=into) + fact
        if left:
            paths = ", ".join(one["path"] for one in left if one.get("note") != SECRET_IN_COPY)
            return (
                TAKEN_PART.format(
                    taken=", ".join(ours), name=name, left=paths or SECRET_NOT_SHOWN, why=why
                )
                + fact
            )
        said_as = TAKEN if run_id == ctx.run_id else TAKEN_EARLIER
        return said_as.format(name=name, files=waiting.files_said(merge.files)) + fact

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
        lines, chain = [], chain_of(session, ctx.run_id)
        for merge, agent in _waiting(session, ctx.cid):
            if merge.run_id == ctx.run_id:
                continue
            # (an earlier answer of this message's chain: the message's clause, not a later turn's)
            same = merge.run_id in chain
            tests, why = waiting.tests_of(merge.check), (merge.taken or {}).get("why")
            may = take_in_gates.clause(level, same, tests, why)
            state = merge.branch or {}
            line = waiting.waiting_line(
                _handle_of(merge, agent),
                agent.task,
                merge.files,
                state.get("name"),
                merge.check,
                may,
                state.get("conflicts"),
            )
            lines.append(line)
        made = self._waiting_lists[ctx.run_id] = waiting.waiting_block(lines)
        return made


def _measured(merge: Merge) -> dict:
    """KOLONİ's measure of a chat's candidate kept on its card (`chat_candidates._on_card`): it
    stays as the card's record is written again."""
    measured = (merge.taken or {}).get("measured")
    return {"measured": measured} if measured else {}


def waiting_branch(merge: Merge) -> dict | None:
    """A waiting branch's record on its card (`_kept_for_lead`), as `_kept_branch` gives a kept
    copy's - {"branch", "start", "snapshot", "tip"}. None for any other card, and for one whose
    record is not of KOLONİ's own shape: no branch of `git.BRANCH_PREFIX`'s, no start."""
    state, start = merge.branch or {}, (merge.branch or {}).get("start")
    name, snapshot = state.get("name"), state.get("snapshot")
    if (
        not (merge.taken or {}).get("waits")
        or not isinstance(name, str)
        or not name.startswith(git.BRANCH_PREFIX)
        or not isinstance(start, list)
        or len(start) != 2
        or not all(isinstance(one, str) for one in start)
    ):
        return None
    return {
        "branch": name,
        "start": (start[0], start[1]),
        "tip": state.get("tip"),
        "snapshot": snapshot if isinstance(snapshot, str) else None,
        "card": True,  # (its Discard deletes the branch only at the tip its card shows)
        "shown": state.get("tip"),
    }


def _pr_held(state: dict, pr: dict, look: dict, secret: list[str]) -> str | None:
    """Why a waiting branch's pull request is not opened on this click, as 0.1.13's card holds
    one: git did not say, a secret KOLONİ knows in what it would push, gh cannot open one - or,
    said once on the card and opened on the next click (the card keeps what it said:
    "asks_shown", "config_shown"), what `_pr_asks` says, or git's config changed since the turn's
    first worktree. None: it may be opened."""
    from app.agent import BRANCH_SECRET, PR_CONFIG  # (it imports this)

    if why := (
        look["note"]
        or (BRANCH_SECRET.format(files=waiting.paths_said(secret)) if secret else None)
        or (pr["off"] and f"a pull request cannot be opened: {pr['off']}")
    ):
        return why
    if pr["asks"] and pr["asks"] != state.get("asks_shown"):
        state["asks_shown"] = pr["asks"]
        return pr["asks"]
    if pr["config"] != state.get("config") and pr["config"] != state.get("config_shown"):
        state["config_shown"] = pr["config"]
        return PR_CONFIG
    return None


def _merge_line(ctx: Ctx, copy: copies.Copy, state: dict) -> str:
    """The squash's commit message: its task line - looked for, with the values its files are
    (`_secret_forms`: a secret given since its card was made too); holding one, the plain form."""
    line = state.get("line") or copy.branch or ""
    if any(form in line.encode("utf-8") for form in _secret_forms(copy)):
        line = f"Take in {ctx.name}'s work"
    return f"Merge {copy.branch}: {line}"


def own_branch(name: str, agent_id: str) -> str:
    """An agent's own branch's short name: its role's, cut so that 6 characters of its id always
    end it (`koloni/coder-3f2a91`) - a long role's name would lose them to git's 40 characters."""
    return git.branch_name(f"{name[: git.BRANCH_CHARS - 7]} {agent_id[:6]}")


def _users_why(state: dict) -> str | None:
    """Why a waiting branch's card is the user's alone, never take_in's (`_gone_said`)."""
    if held := state.get("held") or {}:
        return HELD_THEIRS.format(n=len(held))
    if named := state.get("named"):
        return NAMED_THEIRS.format(files=waiting.paths_said(named))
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


def _red(tests: str, why: str | None, although: str | None, state: dict) -> dict:
    """A take-in's record of work its tests did not vouch for (`Merge.taken`): its reason, and the
    fact in its own word (`RED_SAID`) - "failed"; "moved" (its branch moved since its card: what
    it holds that the card did not show, `_moved_now`); "stale"; "root" (a part copy's root file,
    its tests passed or none); else "not_run" (stopped, declined, refused, cut short)."""
    word = (
        "failed"
        if tests == "failed"
        else "moved"
        if tests == NOT_ON_THIS_TIP
        else "stale"
        if tests == waiting.STALE
        else "root"
        if tests in take_in_gates.VOUCHED and why == ROOT_OF_PART
        else "not_run"
    )
    moved = _moved_said(state.get("moved")) if word == "moved" else None
    return {"although": although, "tests": word, **({"moved": moved} if moved else {})}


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


def _moved_said(moved: dict | None) -> str | None:
    """`state["moved"]` as a take-in's record says it: "a.py, b.py (2 new commits)"."""
    if not moved:
        return None
    parts = _moved_parts(moved)
    return f"{parts['files']} ({parts['commits']})"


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


def _stopped_check() -> dict:
    """A card's check where a Stop came before its agent's tests were known."""
    return _not_known(STOPPED_BEFORE_TESTS)


def _not_known(why: str) -> dict:
    """A card's check where its agent's tests are not known for what it holds (`why`): not run -
    never "none", which is only for work with no tests of its own (`waiting.tests_of`)."""
    return {
        "command": "",
        "state": "not_run",
        "exit_code": None,
        "output": None,
        "note": why,
        "said": [why],
        "not_known": True,
    }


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


def _of_commit(check: dict | None) -> dict | None:
    """A branch's check, of its commit, which does not move (as `_merge_branch` marks it)."""
    if check:
        check["checked"] = None
    return check


def tip_now(project: Path, branch: str) -> str | None:
    """The commit a branch of KOLONİ's is at now; None where it is gone or git does not say."""
    return _tip_known(project, branch)[0]


def _tip_known(project: Path, branch: str) -> tuple[str | None, bool]:
    """`git.branch_tip`: the commit a branch is at now, and whether git said."""
    return git.branch_tip(project, branch)


def _unsaved_names(tree: Path) -> list[str]:
    """What a worktree holds that is not committed, by name (`git status`, no filter run): a
    file changed, or new. ["?"] where git does not say: it counts as holding."""
    try:
        exe, _folder = git.repository(tree)
        code, out, _said = git._in(
            tree,
            exe,
            *git.UNASKED,
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
            "--no-renames",
            seconds=git.SHORT_SECONDS,
            **git.UNASKED_ENV,
            **git._no_filters(tree, exe, git.SHORT_SECONDS),
        )
    except (git.Refused, OSError):
        return ["?"]
    if code != 0:
        return ["?"]
    found = out.decode("utf-8", "surrogateescape").split("\0")
    return sorted(entry[3:] for entry in found if len(entry) > 3)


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


def _went_in(session, chain: list[str], key: str, handle: str | None = None) -> bool:
    """Whether the Orchestrator took in, earlier in this turn's chain, the work of an agent of
    that name (casefolded) - of that card, where a handle names it."""
    found = session.execute(
        select(Merge.id, Merge.taken, Agent)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(func.json_type(Merge.taken) == "object", Merge.status == "applied")
    ).all()
    return any(
        (taken or {}).get("run") in chain
        and _is(agent, key)
        and (handle is None or merge_id[:HANDLE_LEN] == handle)
        for merge_id, taken, agent in found
    )
