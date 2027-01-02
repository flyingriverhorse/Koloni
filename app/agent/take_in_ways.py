"""take_in's ways besides a merge (k-take-in-way, 0.2.1): what a branch card's Open pull request
and Discard do, as the Orchestrator's decision - `TakeInWaysMixin`, of `TakeInMixin`. Its pull
request is looked at first, by every hold that reaches nothing outside (`_pr_way`), then goes on
the push question as the git tool's push and pull request do (`_pr_asked`: no rule of its own); its
discard destroys nothing that holds work (`_left_waiting`), and is taken back by its way `back`
(`_way_back`). The record of a card take_in decided (`_by_lead`)."""

import asyncio
import contextlib
import os
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app import git
from app.agent import best_way, push_words, tries, waiting
from app.agent.chain import busy_runs, plan_work
from app.agent.ctx import Ctx, to_its_end
from app.agent.on_top import UNCOMMITTED, OnTopMixin
from app.agent.take_in_texts import (
    ALREADY_DISCARDED,
    ALREADY_IN,
    ALREADY_SENT,
    AT_WORK,
    BACK,
    CHAT_AT_WORK,
    DECIDED,
    DECIDING,
    DISCARDED,
    HELD_NAMED,
    HELD_THEIRS,
    LEFT_BOTH,
    LEFT_IN_FOLDER,
    LEFT_OFF_BRANCH,
    LEFT_ON_BRANCH,
    LEFT_STAYS,
    MORE_LEFT,
    NAMED_TOLD,
    NONE_LEFT,
    NOT_ALONE,
    NOT_BACK,
    NOT_THEIRS,
    PR_SHOWN,
    PUSHED_ONLY,
    PUSHED_ROW,
    SECRET_THEIRS,
    STAYS_LEFT,
    WAITS,
    WAY_KEPT,
    WORKTREE_STAYS,
)
from app.agent.waiting import _unsaved_names
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent, Command, Conversation, FileChange, Merge, Run, ToolCall, now
from app.judge import masking
from app.shapes.serialize import file_change_out, merge_out
from app.teams.roles import title_of
from app.told.orchestrator import PLAN_GO
from app.toolbox.tools import ToolError
from app.workspace import copies, secret_in_push, standing_names

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Why a waiting piece's copy is kept (`_keep_live`'s `why`).
WAITS_KEPT = "it waits for the Orchestrator's take_in or for you"
HANDLE_LEN = 6
# "Coder #3f2a91": a card's handle - its id's first `HANDLE_LEN` characters, whole or not at all.
HANDLE = re.compile(r"^(.*?)\s*#([0-9a-f]{6})$")
# take_in's ways (its `way`): what the card's own buttons do.
WAYS = ("merge", "uncommitted", "pull_request", "discard", "back")
# A command of take_in's pull request that was allowed, closed where the step did not run it.
NOT_SENT = "not run: the pull request was not opened"
# GitHub's "owner/name" in origin's address, as git's config says it (no gh asked).
_ON_GITHUB = re.compile(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?/*$", re.IGNORECASE)


class TakeInWaysMixin(OnTopMixin):
    """take_in's pull request and discard, of `AgentRunner`."""

    @staticmethod
    def _way_now(said: dict) -> str:
        """Which way a waiting branch goes on this word: put in with no commit; or a pull request on
        the user's own click of Open pull request (`said["click"]`, set by the API alone) or
        take_in's way, past the push's own asking (`said["take_in"]`, `_pr_asked`) - it pushes;
        else a merge here. Nothing is read from the card or the project, nothing saved."""
        asked = said.get("click") or said.get("take_in")
        ways = ("pull_request", UNCOMMITTED)
        return said["way"] if asked and said.get("way") in ways else "merge"

    def _step_of(self: "AgentRunner", call_id: str) -> str | None:
        """The model step a tool call is of - its message's id (`_told_once`); None not known."""
        with self._factory() as session:
            call = session.get(ToolCall, call_id) if call_id else None
            return call.message_id if call is not None else None

    def _waiting_gone(
        self: "AgentRunner", session, owner: str, merge: Merge, project: Path, record: dict
    ) -> None:
        """A waiting branch whose worktree folder is gone (deleted by hand): its card is withdrawn
        and git's record of the worktree dropped, the branch kept - it is the work. One whose folder
        went as its work went in, which the user undid, may be back (`_still_left` of `owner`)."""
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
        if (merge.branch or {}).get("taken_out"):
            self._withdraw(owner, merge)
        merge.status, merge.kept_in, merge.decided_at = "discarded", None, now()
        cid = session.get_one(Run, merge.run_id).conversation_id
        session.commit()  # (`_waiting_back` goes on with no card of its own to save)
        self.bus.emit(cid, merge.run_id, "merge.updated", merge_out(merge))

    def _back_at_tip(self: "AgentRunner", merge_id: str, state: dict) -> bool:
        """A branch that moved and came back to the tip its card shows: the move said once
        (`moved_shown`) is over - taken off its card's record, so its Discard deletes it at that tip
        (`waiting_branch`'s "shown"). Whether there was one."""
        if state.pop("moved_shown", None) is None:
            return False
        with self._factory() as session:
            session.get_one(Merge, merge_id).branch = state
            session.commit()
        return True

    def _said_theirs(self: "AgentRunner", ctx: Ctx, said: str | None) -> tuple[str | None, str]:
        """The words take_in quoted (`said`), kept only where the user wrote them in this chat
        (`push_words.wrote`), and what the answer adds where they are dropped (`NOT_THEIRS`: a
        model gave this tool's own example as the user's words)."""
        if not waiting.said_kept(said):
            return said, ""
        with self._factory() as session:
            theirs = push_words.wrote(session, ctx.cid, said or "")
        return (said, "") if theirs else (None, f" {NOT_THEIRS}")

    async def _pr_way(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        steer: list[str],
        line: tuple[str, str | None],
        call_id: str,
        message: str | None = None,
    ) -> str:
        """take_in's pull request: first the step looked at with nothing that reaches out
        (`look_only`: the project off the branch the card was made for, a secret, the user's
        commits origin lacks as this repository last fetched it, a branch begun from their
        uncommitted work, git's config changed) - so nobody Runs a card for a call that then
        waits -, then its two asks (`_pr_asked`), then the step itself, every hold looked at
        again (`_taken_kept`). `line`: the card's branch and the branch it was made for. Its
        title and body are made once, by that look (`message`: take_in's), and sent as shown."""
        shows: dict = {}
        step = self._step_of(call_id)
        asks: dict = {"take_in": True, "steer": steer, "way": "pull_request", "look_only": shows}
        asks["step"] = step
        if message:  # (read with `said.get("message")`: none is no key)
            asks["message"] = message
        try:
            looked = await self.decide_kept(merge_id, "approve", said=asks)
        except git.Refused as exc:
            return WAITS.format(why=str(exc))
        if not looked:
            return self._not_decided(merge_id, name)
        why, asked = await self._pr_asked(ctx, call_id, line, shows)
        if why:
            return WAITS.format(why=why)
        told = {"message": message, "words": shows.get("words"), "step": step}
        return await to_its_end(self._taken_kept(ctx, merge_id, name, said, steer, asked, told))

    async def _pr_asked(
        self: "AgentRunner", ctx: Ctx, call_id: str, line: tuple[str, str | None], shows: dict
    ) -> tuple[str | None, list[tuple[str, str]]]:
        """take_in's pull request goes the git tool's own way (`_git_gate`): its push and its
        `gh pr create`, each a line KOLONİ writes - the request's repository, title and the length
        of its body as `_pull_request` sends them (`shows`) -, both on one answer of the push
        question (`_pr_judged`: a push of the branch to origin and a pull request of it, the one
        commit `git.push_one` makes titled as sent, the files under .github it sends named; gate
        (e) of 0.2.1 - never a pinned push of the line's branch, which is not what goes). gh's row
        shows its title and body whole (`PR_SHOWN`, beside its line: never judged as a command's
        words). No push where it went already at this tip (`shows["sent"]`).
        Why not, where either is refused or a Stop comes (the one allowed before it closed as not
        run); else each command's action and id, closed once the step is done (`_asked_ended`)."""
        from app.agent.git_tool_mixin import (
            _line,
            _subject,
        )  # (it imports this module's neighbours)

        branch, into = line
        repo = [f"--repo={shows['repo']}"] if shows.get("repo") else []
        title_said, body_said = shows.get("words") or (branch, "")
        body = f"--body=({len(body_said)} characters, shown below)"
        title = f"--title={_subject(title_said)}"
        lines = [] if shows.get("sent") else [("push", _line("git", "push", "origin", branch))]
        lines.append(
            (
                "pull_request",
                _line(
                    "gh", "pr", "create", *repo, "--head", branch, "--base", into or "", title, body
                ),
            )
        )
        asked: list[tuple[str, str]] = []
        shown = PR_SHOWN.format(title=title_said, body=body_said)
        # (the work in hand: the card's, which take_in sends - no need to name its branch)
        push = {"root": ctx.root or "", "tip": shows.get("tip") or "", "branch": branch}
        push |= {"to": branch, "pr": into or "", "commits": [title_said], "in_hand": True}
        # (the files named like secrets it sends, shown to the judge and on its record as a typed
        # push's: take_in was told them once before - `take_in_mixin._told_once`)
        push |= {"secrets": shows.get("secrets") or []}
        decided = await self._pr_judged(ctx, {**push, "github": shows.get("github") or []})
        try:
            for action, written in lines:
                words = shown if action == "pull_request" else ""
                allowed, command_id, told = await self._git_gate(
                    ctx, call_id, written, False, words, decided
                )
                if not allowed:
                    self._asked_ended(ctx, asked, 1, NOT_SENT)
                    return f"{written} was not run - {told.rstrip('.')}", []
                asked.append((action, command_id))
                # (G77: allowed, it runs only once the next is too - till then, approved; not run)
                self.commands._set(ctx.cid, command_id, status="approved", started_at=None)
        except asyncio.CancelledError:
            self._asked_ended(ctx, asked, 1, NOT_SENT)  # (allowed, never run)
            raise
        for _action, command_id in asked:  # (the step runs them now)
            self.commands._set(ctx.cid, command_id, status="running", started_at=now())
        return None, asked

    def _asked_ended(
        self: "AgentRunner", ctx: Ctx, asked: list[tuple[str, str]], code: int, said: str
    ) -> None:
        """`_pr_asked`'s commands on record as over, with what the step did."""
        for _action, command_id in asked:
            self._git_ended(ctx, command_id, code, said)

    def _pr_failed(
        self: "AgentRunner", ctx: Ctx, merge_id: str, asked: list[tuple[str, str]], why: str
    ) -> str | None:
        """A pull request refused after its asks: where the card's push went at its tip now (its
        "sent": this call's, or an earlier one's - then nothing asked a push now), its push's row
        closes as done and only gh's as failed, and the answer says it went (`PUSHED_ONLY`, the
        reason once). None where nothing was asked in this call (a merge's refusal is its own), or
        nothing was sent at this tip."""
        with self._factory() as session:
            state = session.get_one(Merge, merge_id).branch or {}
        sent = state.get("sent") or {}
        sha = str(sent.get("sha") or "")
        if not asked or not sha or sent.get("tip") != state.get("tip"):
            return None
        branch = state.get("name") or ""
        pushed = [one for one in asked if one[0] == "push"]
        self._asked_ended(ctx, pushed, 0, PUSHED_ROW.format(branch=branch, sha=sha[:12]))
        others = [one for one in asked if one[0] != "push"]
        for _action, command_id in others:  # (Decided for you says the branch reached origin)
            with self._factory() as session:
                judged = session.get_one(Command, command_id).judged
            if isinstance(judged, dict):
                self.commands._set(ctx.cid, command_id, judged={**judged, "pushed": sha})
        self._asked_ended(ctx, others, 1, why)
        # (`_pr_waiting`'s and `_pull_request`'s own lead-ins said once, in PUSHED_ONLY's words)
        why = why.removeprefix("no pull request was opened: ")
        why = why.removeprefix(f"{branch} was pushed to origin, but ")
        return PUSHED_ONLY.format(sha=sha[:12], branch=branch, why=why)

    def not_now(self: "AgentRunner", merge_id: str) -> str | None:
        """Why Discard all leaves a kept card as it is: a decision on it is being carried out; its
        agent, or one in its folder, is at work; or a turn of its chat is, whose Orchestrator may
        still take it in. None: it may be discarded."""
        if merge_id in self._deciding:
            return DECIDING
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            agent = session.get_one(Agent, merge.agent_id)
            busy = agent.status not in AGENT_TERMINAL or agent.id in self._copies
            if busy or any(c and str(c.root) == merge.kept_in for c in self._copies.values()):
                return AT_WORK.format(name=agent.name or agent.role_name)
            cid = session.get_one(Run, merge.run_id).conversation_id
            turns = select(Run.id).where(Run.conversation_id == cid, busy_runs())
            return CHAT_AT_WORK if session.scalar(turns.limit(1)) else None

    def _not_decided(self: "AgentRunner", merge_id: str, name: str) -> str:
        """take_in's answer where `decide_kept` decided nothing: the user's own click under way,
        what became of the card by take_in earlier in the turn (`already`), or by the user's own
        click on it meanwhile (`DECIDED`)."""
        if merge_id in self._deciding:
            return WAITS.format(why=DECIDING)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            if merge.status == "interrupted":
                return WAITS.format(why=NOT_ALONE)
            if (merge.taken or {}).get("by") == "orchestrator":
                return already(merge, name) or WAITS.format(why=NOT_ALONE)
            sent = (merge.commit or {}).get("state") == "pull_request"
            how = "sent as a pull request" if sent else "taken in"
            how = how if merge.status == "applied" else "discarded"
        return DECIDED.format(name=name, how=how)

    async def _left_waiting(self: "AgentRunner", ctx: Ctx, merge_id: str, kept: tuple) -> bool:
        """take_in's discard (k-take-in-way, 0.2.1): the card closed as "discarded", and nothing
        that holds work destroyed - its branch stays in git as it is; its worktree folder goes,
        with git's record of it, only where git holds all it has (`_unsaved_names`, once KOLONİ's
        own links in it are taken out) and its HEAD is the branch's tip (`_holds_work`: a commit
        on no branch is work too). A folder that holds what git does not - or any card with
        no branch: the folder is all there is - stays on disk, its links out, on its agent's record
        as "left" (`recover_copies` keeps it at a start, with no card) until its chat goes. A way of
        /best is copied to the project's tries first (`tries.keep_way`; "tries": where), to be
        looked at beside the one taken. The user's own Discard is `_discard_waiting`'s."""
        root, name, _tree, _recorded, _part, record = kept
        runtime = self.settings.runtime_root
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            folder, files = (
                Path(merge.kept_in or ""),
                {one["path"]: dict(one) for one in merge.files},
            )
            where = session.get_one(Agent, ctx.agent_id).copy or {}
            title = session.get_one(Conversation, ctx.cid).title
            tried = bool((merge.taken or {}).get("tried") and record)
        async with self._way_in(root):
            with contextlib.suppress(OSError, ValueError):
                copies.unlink(runtime, name)  # (its links are no work, and lead nowhere after)
            there = os.path.lexists(folder)
            if there and tried:
                copy = copies.Copy(Path(os.path.realpath(root)), folder.resolve(), {}, {}, {})
                copy.secrets = self.given_spellings
                made = [path for path, one in files.items() if one["state"] != "refused"]
                at = tries.way_at(title, record["branch"])
                if await asyncio.to_thread(tries.keep_way, copy, made, at):
                    with self._factory() as session:
                        merge = session.get_one(Merge, merge_id)
                        merge.taken = {**(merge.taken or {}), "tries": at}
                        session.commit()
            holds = (
                ["?"]
                if record is None
                else there and await asyncio.to_thread(_holds_work, root, folder, record["branch"])
            )
            if holds:
                with contextlib.suppress(ValueError):
                    left = str(copies.place(runtime, name) / copies.TREE)
                    self._set_agent(ctx.cid, ctx.agent_id, copy={**where, "left": left})
                with self._factory() as session:  # (what `_left_kept` says: the folder kept)
                    merge = session.get_one(Merge, merge_id)
                    off = {"left_off": True} if holds is True else {}  # (its HEAD: `_holds_work`)
                    merge.taken = {**(merge.taken or {}), "left": str(folder), **off}
                    session.commit()
            else:
                copies.forget(runtime, name)
                with contextlib.suppress(OSError, ValueError):
                    copies.remove(runtime, name)
                with contextlib.suppress(git.Refused, OSError):
                    git.drop_branch(root, folder, record["branch"], runtime / "no-hooks", keep=True)
        _applied, payloads = self._kept_closed(ctx, merge_id, "discard", files, [], False)
        self._kept_said(ctx, payloads)
        return True

    async def _left_kept(
        self: "AgentRunner",
        ctx: Ctx,
        merge_id: str,
        name: str,
        said: str | None,
        branch: dict | None,
        folder: str | None,
    ) -> str:
        """take_in's discard: what its Discard button would decide, past every hold but a card that
        is the user's alone (`_take_kept`) - it destroys nothing that holds work
        (`_left_waiting`) - and its record (`_by_lead`, the folder kept: "left"). DISCARDED, with
        where the work is now: its branch at its commit, its folder."""
        try:
            decided = await self.decide_kept(merge_id, "discard", said={"take_in": True})
        except git.Refused as exc:
            return WAITS.format(why=str(exc))
        if not decided:
            return self._not_decided(merge_id, name)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            kept = (merge.taken or {}).get("left")  # (as `_left_waiting` decided it)
            off = (merge.taken or {}).get("left_off")
            tried = (merge.taken or {}).get("tries")
            why = (merge.taken or {}).get("why")  # (what its card waited for: back's too)
            merge.taken = {**_by_lead(session, ctx, merge, said, []), "left": kept, "why": why}
            session.commit()
            payload = merge_out(merge)
        self.bus.emit(ctx.cid, merge.run_id, "merge.updated", payload)
        shown = masking.masked(kept or "")
        if branch is None:
            return DISCARDED.format(name=name, where=LEFT_IN_FOLDER.format(folder=shown))
        tip, _known = await asyncio.to_thread(
            git.branch_tip, Path(ctx.root or ""), branch["branch"]
        )
        on = {"branch": branch["branch"], "tip": (tip or "?")[:12], "folder": shown}
        said_where = (LEFT_OFF_BRANCH if off else LEFT_BOTH) if kept else LEFT_ON_BRANCH
        if not kept and folder and copies.shut_in(Path(folder)):
            said_where = LEFT_STAYS
            on["stays"] = WORKTREE_STAYS.format(folder=masking.masked(folder))
        also = WAY_KEPT.format(at=tried) if tried else ""
        return DISCARDED.format(name=name, where=said_where.format(**on)) + also

    def _withdraw(self: "AgentRunner", owner: str, merge: Merge) -> None:
        """A waiting card withdrawn as `owner` goes on with its work - not turned down: no files, no
        card. How it was is kept, for one that changes nothing (`_still_left`)."""
        row = ("status", "files", "kept_in", "branch", "decided_at")
        self._withdrawn[owner] = merge.id, {one: getattr(merge, one) for one in row}, None
        merge.status, merge.files, merge.kept_in = "discarded", [], None
        merge.decided_at = now()

    async def _same(
        self: "AgentRunner", me: str, copy: copies.Copy, tip: str | None
    ) -> tuple | None:
        """The worktree (`waiting.picture`) of an agent sent on that left it as it was: as its
        waiting work's was pictured (`_bring_up`), else with nothing beside its branch's `tip`.
        None: it changed something."""
        was = self._withdrawn.get(me, (None, {}, None))[2] or (tip, [], [], [])

        def same() -> tuple | None:
            off = _off_branch(copy.project, copy.root, copy.branch or "")
            return was if not off and waiting.picture(copy) == was else None

        with contextlib.suppress(git.Refused):
            return await to_its_end(asyncio.to_thread(same))
        return None

    async def _still_left(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, ended: Callable[[], None], status: str
    ) -> str | None:
        """An agent sent on that changed nothing - a question: that decides nothing, and leaves all
        as it was. Its waiting card is back (`_withdraw`), or the work take_in discarded stays so,
        its worktree gone and its branch not; its agent's, what was seen of it on it
        (`best_way.stands`). What its opener is told. None: it changed something, or has a new
        branch, which goes as any with nothing on it - or its card may not hold now: files lay there
        not committed (held back, or the user's since), its agent had not finished, or git refused
        KOLONİ's commit, which is tried again."""
        cid, me = owner.cid, owner.agent_id
        merge_id, row = self._withdrawn.get(me, (None, {}))[:2]
        with self._factory() as session:
            merge = session.get(Merge, merge_id) if merge_id else None
            if merge is None:
                merge, _agent = _discarded(session, cid).get(copy.branch or "", (None, None))
            whose = session.get_one(Agent, merge.agent_id) if merge is not None else None
            state = merge.branch or {} if merge is not None else {}
            why = (merge.taken or {}).get("why") if merge is not None else None
        # (The user's Undo stands whatever its agent says.)
        cut = status == "completed" and not state.get("taken_out") and waiting.stopped(state)
        past = merge_id and (cut or why != _users_why(state))
        tip = state.get("tip") or copy.snapshot_sha or (copy.start and copy.start[1])
        asked = merge is not None or me in best_way._again(self)
        same = await self._same(me, copy, tip) if asked else None
        left = same is not None and not past and same[:3] == (tip, [], [])
        gone = await to_its_end(self._secret_branch_gone(owner, copy)) if left else None
        if gone or left and merge is not None:  # (gone: a secret given since)
            ended()  # (raises where it was gone on with since: the card is that one's to put back)
        self._withdrawn.pop(me, None)
        if gone:
            return gone
        if left:
            best_way.stands(self, owner)
        if not left or merge is None or whose is None:
            return None
        if merge_id:
            self._given_back.discard(me)
            with self._factory() as session:
                merge = session.get_one(Merge, merge_id)
                for one, was in row.items():
                    setattr(merge, one, was)
                merge.kept_in = str(copy.root)  # (a new folder, where its own was gone)
                session.commit()
            self._keep_live(me, copy, WAITS_KEPT, {one["path"]: one for one in row["files"]})
            self._say_landed(cid, merge.run_id, True, again=True)
        else:
            self._keep_branches.add(copy.branch or "")
            self._drop_copy(me)
        if me != whose.id:  # (a later go-on finds the work with its own agent: `work_of`)
            # (Its tip: one stopped is gone on with only where its work is kept, `continuable`.)
            self._set_agent(cid, me, copy={"state": "own", "tip": tip})
        if merge_id:
            return await self._waits_again(owner, merge_id)
        return STAYS_LEFT.format(name=_handle_of(merge, whose))

    async def _waits_again(self: "AgentRunner", ctx: Ctx, merge_id: str) -> str:
        """The facts of a card that waits again, looked at as git has it now."""
        await self._card_look(merge_id, clear=True)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            whose = session.get_one(Agent, merge.agent_id)
            state, why = merge.branch or {}, (merge.taken or {}).get("why")
            may = waiting.clause_of(merge.files, ctx.root, why, state)
            says = (_handle_of(merge, whose), merge.files, state.get("name"), may)
            at = merge.kept_in if state.get("in_folder") else None
            return waiting.facts_line(*says, state.get("conflicts"), waiting.stopped(state), at)

    async def _way_back(self: "AgentRunner", ctx: Ctx, named: str) -> str:
        """take_in's back: the card of work it discarded waits again as it was, with its own agent,
        none opened - in its folder where that stayed, else in a new worktree of its branch."""
        runtime, match = self.settings.runtime_root, HANDLE.match(named)
        name, handle = match.groups() if match else (named, "")
        with self._factory() as session:
            found = [
                (merge, agent)
                for merge, agent in _discarded(session, ctx.cid).values()
                if _is(agent, name.casefold()) and merge.id.startswith(handle)
            ]
            if len(found) != 1:
                handles = ", ".join(_handle_of(*one) for one in found)
                why = MORE_LEFT if found else NONE_LEFT
                return NOT_BACK.format(why=why.format(name=named, handles=handles))
            ((merge, whose),) = found
            state, taken = merge.branch or {}, merge.taken or {}
            merge_id, agent_id, left = merge.id, whose.id, taken.get("left")
            on_it = {*self._on_branch.values()} | {
                copy.branch for copy in self._copies.values() if copy is not None
            }
            if state["name"] in on_it or whose.status not in AGENT_TERMINAL:
                return NOT_BACK.format(why=AT_WORK.format(name=whose.name))

        def opened_again() -> str:
            if left and os.path.lexists(left):
                return left
            at = copies.free(runtime, agent_id)
            on = (state["name"], state["start"], state["tip"], state.get("snapshot"))
            copy = copies.make_branch(Path(ctx.root or ""), runtime, at, *on)
            copies.unlink(runtime, at)  # (as every card's folder waits)
            copy.save()
            return str(copy.root)

        try:
            async with self._way_in(ctx.root or ""):
                folder = await asyncio.to_thread(opened_again)
        except (git.Refused, copies.TooBig, OSError, ValueError) as exc:
            return NOT_BACK.format(why=str(exc))
        with self._factory() as session:
            merge, whose = session.get_one(Merge, merge_id), session.get_one(Agent, agent_id)
            merge.status, merge.kept_in, merge.decided_at = "interrupted", folder, None
            merge.taken = {"waits": True, "why": taken.get("why"), **_measured(merge)}
            record = {key: said for key, said in (whose.copy or {}).items() if key != "left"}
            # (Its branch too: it may have gone on on a new one since, in the same answer.)
            record |= {"on_branch": state["name"], "start": state["start"]}
            record |= {"snapshot": state.get("snapshot"), "tip": state["tip"]}
            whose.copy = {**record, "state": "own", "tree": folder}
            its = select(FileChange).where(
                FileChange.agent_id == agent_id, FileChange.status == "discarded"
            )
            if merge.files:  # (none on the card of a commit git refused)
                its = its.where(FileChange.path.in_([one["path"] for one in merge.files]))
            changes = session.scalars(its).all()
            for change in changes:
                change.status, change.decided_at = "in_copy", None
            session.commit()
            payloads = [("merge.updated", merge_out(merge))] + [
                ("file_change.updated", file_change_out(change)) for change in changes
            ]
            on = (merge.run_id, ctx.cid, ctx.root, agent_id, whose.role_name, (), whose.depth)
        self._kept_said(Ctx(*on), payloads)
        return BACK.format(facts=await self._waits_again(ctx, merge_id))


def _handle_of(merge: Merge, agent: Agent) -> str:
    """A card's name in the list and in a take_in: its agent's, and its id's first characters."""
    return f"{title_of(agent.name)} #{merge.id[:HANDLE_LEN]}"


def _is(agent: Agent, key: str) -> bool:
    """Whether an agent bears a name (`key`, casefolded): compared in Python, never in SQL."""
    return key in (agent.name.casefold(), title_of(agent.name).casefold())


def _by_lead(
    session, ctx: Ctx, merge: Merge, said: str | None, files: list[str], merged: bool = False
) -> dict:
    """A card decided by take_in, as on record (`Merge.taken`): the Orchestrator's, with the words
    it quoted - none of an approved plan's own message (`PLAN_GO`) -, its run, and the paths it
    brought in (none of a pull request or a discard: the way is the card's status and commit).
    "plan" only of a merge (`merged`) in an approved plan's work: a plan names the work it takes
    in, never a push or a discard."""
    plan = plan_work(session, ctx.run_id)
    words = None if plan and (said or "").lstrip().startswith(PLAN_GO) else said
    kept = waiting.said_kept(words)
    return {
        "by": "orchestrator",
        "said": kept,
        # (each caller's words went through `_said_theirs`: a record from before it says nothing)
        **({"theirs": True} if kept else {}),
        **({"plan": True} if plan and merged else {}),
        "run": ctx.run_id,
        "files": files,
        **_measured(merge),
    }


def _discarded(session, cid: str) -> dict[str, tuple[Merge, Agent]]:
    """The chat's work take_in discarded, by its branch: where the newest card of that branch is
    such a one."""
    rows = session.execute(
        select(Merge, Agent)
        .join(Run, Run.id == Merge.run_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .where(Run.conversation_id == cid)
        .order_by(Merge.created_at, literal_column("merges.rowid"))
    ).tuples()
    newest = {(m.branch or {}).get("name"): (m, agent) for m, agent in rows}
    return {
        name: (merge, agent)
        for name, (merge, agent) in newest.items()
        if name and merge.status == "discarded" and (merge.taken or {}).get("by") == "orchestrator"
    }


def _users_why(state: dict) -> str | None:
    """Why a waiting branch's card is the user's alone, never take_in's (`_gone_said`)."""
    if held := state.get("held") or {}:
        theirs = state.get("theirs")
        named = HELD_NAMED.format(files=waiting.paths_said(theirs)) if theirs else ""
        return HELD_THEIRS.format(n=len(held), files=named)
    return SECRET_THEIRS if state.get("secrets") else None


def _measured(merge: Merge) -> dict:
    """KOLONİ's measure of a chat's way kept on its card (`best_way._on_card`): it
    stays as the card's record is written again."""
    return {key: said for key, said in (merge.taken or {}).items() if key == "tried"}


def already(merge: Merge, name: str) -> str | None:
    """What a take_in of a card decided earlier in the turn is told, by what was done with it - in
    the project, sent as a pull request, discarded; None for a card no way decided."""
    commit = merge.commit or {}
    if merge.status == "discarded":
        return ALREADY_DISCARDED.format(name=name)
    if merge.status != "applied":
        return None
    if commit.get("state") == "pull_request":
        return ALREADY_SENT.format(name=name, url=commit.get("url"))
    return ALREADY_IN.format(name=name)


def origin_here(project: Path) -> set[str]:
    """The commits this repository last fetched of origin's branches (`refs/remotes/origin/`), in
    place of `git.origin_held`'s asking of origin itself: take_in's look before anyone is asked
    reaches nothing outside. Refused as git's own calls."""
    exe, _folder = git.repository(project)
    asks = (*git.UNASKED, "for-each-ref", "--format=%(objectname)", "refs/remotes/origin/")
    code, out, _said = git._in(project, exe, *asks, seconds=git.SHORT_SECONDS, **git.UNASKED_ENV)
    if code:
        raise git.Refused("git did not list what it last fetched of origin")
    return set(out.decode("ascii", "replace").split())


def _told_once(state: dict, named: list[str], tip: str | None, step: str | None) -> str | None:
    """take_in's word on files named as a secret in what it would take in (`NAMED_TOLD`; never
    the user's alone since 21 Dec 2026): said on its first call of the card at this tip and these
    names - kept on the card ("named_told", with the model step it was said in) -, again on a call
    of that same step (the model has not read it yet: k-push review 7), None on a later step's
    call (it goes on) and where there are none. A step not known counts as a later one."""
    told = state.get("named_told")
    if not named or told and told[:2] == [named, tip] and (told[2:3] != [step] or not step):
        return None
    state["named_told"] = [named, tip, step]
    return NAMED_TOLD.format(files=waiting.paths_said(named))


def pr_shown(project: Path, look: dict, state: dict, words: tuple[str, str]) -> dict:
    """What take_in's asks show of its pull request (`_pr_asked`): the GitHub repository origin
    names, its title and body (sent as they are shown: `_pull_request`'s `words`), whether its
    push went at this tip already, the files under .github it sends, those named like secrets for
    a push (`secret_in_push`) and the card's tip. For a thread."""
    found = _ON_GITHUB.search(git._origin(project) or "")
    github = [
        path
        for path, letter in look["files"].items()
        if letter != "D" and ".github" in standing_names(re.split(r"[\\/]", path))
    ]
    secrets = sorted(
        path for path, letter in look["files"].items() if letter != "D" and secret_in_push(path)
    )
    sent = (state.get("sent") or {}).get("tip") == look["tip"]
    repo = found.group(1) if found else None
    shown = {"repo": repo, "words": words, "sent": sent, "github": github, "tip": look["tip"]}
    return {**shown, "secrets": secrets}


def _message(message: object, way: str) -> str | None:
    """take_in's `message`, as its tool takes it: none for a way that makes no commit and no
    pull request, or where it holds nothing; refused as the git tool's own are - longer than its
    commit's (`MESSAGE_MOST`), or, of a pull request, a title longer than its own
    (`TITLE_MOST`)."""
    from app.agent.git_tool_mixin import MESSAGE_MOST, TITLE_MOST  # (it imports this module's)

    if way in ("discard", "back", UNCOMMITTED):  # (not read at all)
        return None
    if message is not None and not isinstance(message, str) or len(message or "") > MESSAGE_MOST:
        raise ToolError(f"message: the commit's or pull request's words, at most {MESSAGE_MOST}")
    # (no control or format sign but a line's end and a tab, as a title has none - `titled`: a
    # bidi override would turn what is shown, a zero-width sign would split a secret the mask
    # looks for)
    told = "".join(
        sign
        for sign in message or ""
        if sign in "\n\t" or unicodedata.category(sign) not in ("Cc", "Cf")
    ).strip()
    if way == "pull_request" and len(told.partition("\n")[0]) > TITLE_MOST:
        raise ToolError(
            f"message: its first line is the pull request's title, at most {TITLE_MOST}"
        )
    return told or None


def _holds_work(project: Path, folder: Path, branch: str) -> list[str] | bool:
    """Whether a waiting branch's worktree holds what its branch does not: files git does not
    hold (`_unsaved_names`), or a HEAD that is not the branch's tip - a commit made on no branch
    (detached) or another; git did not say: it holds."""
    return _unsaved_names(folder) or _off_branch(project, folder, branch)


def _off_branch(project: Path, folder: Path, branch: str) -> bool:
    """`_holds_work`'s look at a worktree's HEAD: whether it is not its branch's tip."""
    tip, _known = git.branch_tip(project, branch)
    try:
        exe, _top = git.repository(folder)
        code, out, _said = git._in(folder, exe, "rev-parse", "-q", "--verify", "HEAD")
    except (git.Refused, OSError):
        return True
    return code != 0 or tip is None or out.decode("ascii", "replace").strip() != tip
