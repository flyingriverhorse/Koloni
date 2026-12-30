"""A branch's work kept unmerged, and a branch's end: what its opener is told, its worktree and
branch dropped in git, its commit's message (`_merge_waiting`, the cards that keep or discard a
branch). (Until 0.2.0 this file held a To-do story's branch and Close the story's turn
too, whence its name: the story's branch went, its helpers here stay for the agents' branches.)"""

import asyncio
import contextlib
import logging
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git
from app.agent.chain import chain_of
from app.agent.ctx import Ctx
from app.agent.merge import (
    CLOSED_KEPT,
    _as_branch,
    _branch_files,
    _kept_as,
    _kept_branch,
    _secret_forms,
    closed_gone,
)
from app.agent.not_applied import gone_said
from app.agent.take_in_texts import (
    CARD_CHANGED,
    CARD_GREW,
    SHUT_SECRET,
    STILL_SHUT,
    WORKTREE_STAYS,
)
from app.agent.waiting import _unsaved_names, counted, gone_whole, paths_said
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent, Conversation, Merge, Message, Project, Run, ToolCall
from app.git import pr_words
from app.judge import masking
from app.shapes.serialize import merge_out
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

BRANCH_SECRET_GONE = (
    "{name}'s changes were not merged, and its branch {branch} was deleted"
    "{earlier}: it held a secret given while it worked, which no branch keeps. Do not "
    "go on as if they were in the project."
)
EARLIER_TURNS_TOO = ", with the work it did earlier on it"
# A kept card of a branch with no commit on record of what it showed (made before it was kept):
# its branch is not deleted.
BRANCH_STAYS = (
    "{branch} stays in git: its card did not record which commit it showed, so KOLONİ deleted "
    "nothing - delete it with git once you have looked"
)


def _secret_given(session, run_id: str, before: datetime | None = None) -> bool:
    """Whether a secret was given on a card in the turn, or in one it goes on from - `before` a
    time, where one is said."""
    given = select(ToolCall.id).where(
        ToolCall.run_id.in_(chain_of(session, run_id)),
        ToolCall.name == "ask_secret",
        ToolCall.status == "succeeded",
    )
    if before is not None:
        given = given.where(ToolCall.ended_at < before)
    return session.scalar(given.limit(1)) is not None


class StoryBranchMixin:
    """A branch kept, or dropped, in `AgentRunner`."""

    def _drop_branch(self: "AgentRunner", copy: copies.Copy, force: bool = False) -> None:
        """A branch copy's worktree is dropped in git, and so is its branch (`git.drop_branch`).
        Git's record of the worktree goes once its folder is gone - this does not delete the
        folder's files. The branch goes where its work is merged, or `force` (turned down); one
        the user asked to keep is not deleted. Git's refusal is ignored: the branch stays.
        shortcut: on the event loop, as the folder's delete is; a thread if that is felt."""
        if copy.branch:
            with contextlib.suppress(git.Refused):
                git.drop_branch(
                    copy.project,
                    copy.root,
                    copy.branch,
                    self.settings.runtime_root / "no-hooks",
                    force,
                    keep=copy.branch in self._keep_branches,
                )
            self._keep_branches.discard(copy.branch)

    def _shown_name(self: "AgentRunner", ctx: Ctx) -> str:
        """An agent as the screen calls it (the Orchestrator, not "Lead"), for a branch's commit
        subject; the commit's `Koloni-Agent:` trailer keeps its recorded name."""
        with self._factory() as session:
            return self._title(session, ctx.cid, ctx.name)

    def _commit_message(self: "AgentRunner", ctx: Ctx, copy: copies.Copy, first: str) -> str:
        """KOLONİ's commit on a branch (`_commit_line`): who, what, and the `Koloni-Agent:`
        trailer. What: the user's words on the Orchestrator's own branch; on a sub-agent's, its
        branch's name made readable - the task line its opener wrote goes in the body (a model's
        sentence, a lead-in ending in ":" among them, is no title for a commit that may go out:
        seen live 10 Dec 2026)."""
        if not ctx.depth:
            return f"{self._shown_name(ctx)}: {first}\n\nKoloni-Agent: {ctx.name}"
        named = (copy.branch or "").removeprefix(git.BRANCH_PREFIX).replace("-", " ")
        named = pr_words.titled(named, copy.every_secret())  # (as the task line is: `first`)
        return f"{self._shown_name(ctx)}: {named}\n\n{first}\n\nKoloni-Agent: {ctx.name}"

    async def _kept_branch_gone(
        self: "AgentRunner",
        ctx: Ctx,
        project: Path,
        held: Path,
        on_branch: dict | None,
        decision: str,
    ) -> None:
        """A kept branch copy's folder is gone (`_decide_kept`): git's record of its worktree
        goes, its git lock taken off first, and its branch (`git.drop_branch`): forced where the
        user turned it down, or took all of it in and no go-on is on record to open it again
        (`tip`), or squash-merged it (`_merge_waiting`: "merged" - unless the user kept it,
        `_keep_branch`); else only where git finds it merged. Where git will not, the branch
        stays, as unmerged work does. Not while its worktree is still there (a removal that
        failed): a branch deleted under it leaves the worktree on no branch, all its files "not
        saved" to git - and so kept at every start. Both stay; the folder goes at the next start
        (`copy_git.may_hold_work`), the branch as unmerged work does."""
        if on_branch is None:
            return
        # (Deleted only at the commit its card shows - "shown", in one step: a commit made since
        # keeps it. A card with none on record - written before it was kept - never deletes it,
        # and says where it stays.)
        shown = on_branch.get("shown")
        keep = on_branch["branch"] in self._keep_branches or not shown
        self._keep_branches.discard(on_branch["branch"])
        if (held / copies.TREE).exists():
            return
        force = decision in ("reject", "merged") or bool(on_branch.get("card"))
        force = force or not on_branch["tip"]  # (all taken in, no go-on on record: 0.1.13's)
        try:
            await asyncio.to_thread(  # (some five git calls: a second and more on a busy machine)
                git.drop_branch,
                project,
                held / copies.TREE,
                on_branch["branch"],
                self.settings.runtime_root / "no-hooks",
                force=force,
                keep=keep,
                at=shown if force else None,
            )
        except git.Refused:
            return
        if not shown and on_branch["branch"] not in self._keep_branches:
            self._koloni_line(ctx.cid, ctx.run_id, BRANCH_STAYS.format(branch=on_branch["branch"]))

    def _worktree_stays(self: "AgentRunner", merge_id: str, folder: Path) -> None:
        """A merged, or sent, card whose worktree could not be deleted says where it is."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            step = merge.commit or {}
            notes = [*(step.get("notes") or []), WORKTREE_STAYS.format(folder=folder)]
            merge.commit = {**step, "notes": notes}
            session.commit()

    def settle_cut_off(self: "AgentRunner") -> None:
        """As KOLONİ starts, beside everything else: the work its last end cut off, still a plain
        kept card (`recover_copies`), is put on its branch, each chat's in a task of its own
        (`_cut_off_settled`). What needs a card as it ends waits for its chat's (`cut_off_over`)."""
        by: dict[str, list[str]] = {}
        with self._factory() as session:
            for merge, cid in session.execute(
                select(Merge, Run.conversation_id)
                .join(Run, Run.id == Merge.run_id)
                .join(Agent, Agent.id == Merge.agent_id)
                .where(
                    Merge.status == "interrupted",
                    Merge.kept_in.is_not(None),
                    Agent.status == "interrupted",
                )
                .order_by(Merge.created_at)
            ).tuples():
                if not (merge.taken or {}).get("waits"):
                    by.setdefault(cid, []).append(merge.id)
        two = asyncio.Semaphore(2)  # (chats at once: each settling runs git, as KOLONİ starts)

        async def settled(cid: str, merge_ids: list[str]) -> None:
            async with two:
                await self._cut_off_settled(cid, merge_ids)

        for cid, merge_ids in by.items():
            task = self._cut_off[cid] = asyncio.create_task(settled(cid, merge_ids))
            self._run_ending.add(task)
            task.add_done_callback(self._run_ending.discard)

    async def cut_off_over(self: "AgentRunner", cid: str) -> None:
        """The chat's work that KOLONİ's last end cut off is on its cards as it stays."""
        if (task := self._cut_off.get(cid)) is not None:
            await asyncio.shield(task)

    async def _cut_off_first(self: "AgentRunner", merge_id: str, decision: str, said: dict) -> None:
        """Before a card is decided (`decide_kept`): its chat's cut off work is on its cards as it
        stays. Refused for "approve" where the card came to wait on its branch meanwhile: what that
        card says first (a secret by its name, a clash) was not shown. Then `_shut_again`."""

        def look() -> tuple[str, bool] | None:
            with self._factory() as session:
                merge = session.get(Merge, merge_id)
                if merge is None:
                    return None
                cid = session.get_one(Run, merge.run_id).conversation_id
                return cid, bool((merge.taken or {}).get("waits"))

        if (was := look()) is None:
            return
        await self.cut_off_over(was[0])
        if decision != "approve":
            return
        if look() != was:
            raise git.Refused(CARD_CHANGED)
        # (not between a pull request's asks and its push: what goes is what was shown)
        if said.get("click") or said.get("way") != "pull_request" or "look_only" in said:
            await self._shut_again(merge_id, bool(said.get("click")))

    async def _shut_again(self: "AgentRunner", merge_id: str, click: bool) -> None:
        """A waiting branch's card with files that could not be opened as its agent ended
        (`copies.SHUT`), as it is taken in: one that can be now is committed and on the card, as at
        that end (`_branch_ready`). Shown again first (CARD_CHANGED) after a click, and where the
        worktree holds more than the card named: those named (CARD_GREW). Refused, the card as it
        is, where nothing but such files is on it still. A branch that moved is `_merge_waiting`'s
        to say; one pushed already ("sent") gets no commit: origin holds what the card showed."""
        from app.agent.take_in_mixin import _tip_known, waiting_branch  # (it imports this module's)

        def shut(files: list[dict]) -> list[str]:
            return [one["path"] for one in files if one.get("note") == copies.SHUT]

        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            was, files, record = shut(merge.files), list(merge.files), waiting_branch(merge)
            folder = merge.kept_in or ""
            busy = session.get_one(Agent, merge.agent_id).status not in AGENT_TERMINAL
            if not was or not record or merge.status != "interrupted" or not folder:
                return
            if busy or merge.agent_id in self._copies or (merge.branch or {}).get("sent"):
                return
            given = _secret_given(session, merge.run_id)
        try:
            found = await asyncio.to_thread(self._cut_off_copy, merge_id)
        except (OSError, ValueError):  # (its folder unread or gone: `_waiting_decided` says so)
            return
        if found:
            tip, _known = await asyncio.to_thread(_tip_known, found[1].project, record["branch"])
            if tip != record["tip"]:
                return
        if found and not all(copies.shut(found[1].root / path) for path in was):
            owner, copy = found
            copy.secrets = self.given_spellings
            named = {one["path"] for one in files if one["state"] == "refused"}
            more = set(await asyncio.to_thread(_unsaved_names, copy.root)) - named
            try:
                ready = await self._branch_ready(owner, copy)
            except OSError as exc:
                raise git.Refused(f"its worktree could not be read: {exc}") from None
            if isinstance(ready, tuple):  # (else: nothing on it, or a secret - its merge refuses)
                shown, state, why = ready
                files = list(shown.values())
                self._shut_shown(owner, merge_id, files, state, why)
                # (only what goes in: one held back for a secret is not named)
                grew = sorted(path for path in more & set(shown) if shown[path]["state"] == "ready")
                if click or more:
                    raise git.Refused(
                        CARD_GREW.format(files=paths_said(grew)) if grew else CARD_CHANGED
                    )
        if (left := shut(files)) and len(left) == len(files):
            said = SHUT_SECRET if given else STILL_SHUT
            raise git.Refused(said.format(files=paths_said(left), folder=masking.masked(folder)))

    def _shut_shown(
        self: "AgentRunner", owner: Ctx, merge_id: str, files: list[dict], state: dict, why
    ) -> None:
        """`_shut_again`'s card and its agent's record, as `_kept_for_lead` writes them."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.files, merge.branch = files, {**(merge.branch or {}), **state}
            merge.taken = {**(merge.taken or {}), "why": why}
            agent = session.get_one(Agent, owner.agent_id)
            agent.copy = {**(agent.copy or {}), "tip": state["tip"]}
            session.commit()
            payload = merge_out(merge)
        self.bus.emit(owner.cid, owner.run_id, "merge.updated", payload)

    async def _cut_off_settled(self: "AgentRunner", cid: str, merge_ids: list[str]) -> None:
        """`settle_cut_off`'s cards of one chat, each as a Stop leaves its agent's work
        (`_cut_off_one`); one that stays the user's to take in or discard is said in the chat, once
        (`CLOSED_KEPT`)."""
        for merge_id in merge_ids:
            try:
                await self._cut_off_one(merge_id)
            except Exception as exc:  # (whatever is wrong with it: a kept card, as it was)
                log.warning("card %s: its work is not on its branch: %r", merge_id, exc)
            with contextlib.suppress(Exception), self._factory() as session:
                merge = session.get(Merge, merge_id)
                if merge is None or merge.kept_in is None or (merge.taken or {}).get("waits"):
                    continue
                name = session.get_one(Agent, merge.agent_id).name
                folder = masking.masked(merge.kept_in)
                self._koloni_line(cid, merge.run_id, CLOSED_KEPT.format(name=name, folder=folder))

    def _left_said(self: "AgentRunner", ctx: Ctx, said: str) -> None:
        """What `_into_project` tells the opener of an agent a Stop or KOLONİ's end cut short, said
        in the chat: its opener is stopped too. Not the facts of work that waits on its card
        (`WAITS_FACTS`), which are the Orchestrator's: it reads them in its next turn
        (`waiting_line`), and the user has the card and the answer's own line (`landed`)."""
        if said and not said.startswith("WAITS"):
            self._koloni_line(ctx.cid, ctx.run_id, said)

    async def _cut_off_one(self: "AgentRunner", merge_id: str) -> None:
        """One agent's work a close or a crash cut off, put where a Stop puts it: the agent and its
        copy as they were at work, then `_into_project` (`_stopped_in_copy`'s step) - its branch
        committed and on its card, or refused as there. Not work of no branch, a worktree that is
        not read by what it was made from, a card some files of were taken in or whose files git
        ignores, all of them (nothing to commit: its worktree would go), nor work of an agent a
        secret was given to on a card: that secret's value went with the process, so nothing could
        be held back for it."""
        found = await asyncio.to_thread(self._cut_off_copy, merge_id)
        if found is None or not self._held_for_lead(*found):
            return
        owner, copy = found
        self._ctxs[owner.agent_id], self._copies[owner.agent_id] = owner, copy
        try:
            self._left_said(
                owner, await self._into_project(owner, copy, "interrupted", lambda: None)
            )
        finally:
            for held in (self._ctxs, self._copies, self._kept_live):
                held.pop(owner.agent_id, None)
            self._take_in_forget(owner.run_id)
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            if merge.status != "interrupted" or (copy.root.exists() or not copy.project.is_dir()):
                return
            closed_gone(merge, gone_said(merge))  # (nothing of it was to merge: gone, as there)
            session.commit()
            payload = merge_out(merge)
        self.bus.emit(owner.cid, owner.run_id, "merge.updated", payload)

    def _cut_off_copy(self: "AgentRunner", merge_id: str) -> tuple[Ctx, copies.Copy] | None:
        """`_cut_off_one`'s agent and copy, from the records and the disk; None for a card that
        stays as it is. For a thread."""
        runtime = self.settings.runtime_root
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            agent, run = session.get_one(Agent, merge.agent_id), session.get_one(Run, merge.run_id)
            root = session.scalar(
                select(Project.root_path)
                .join(Conversation, Conversation.project_id == Project.id)
                .where(Conversation.id == run.conversation_id)
            )
            name = copies.named(runtime, merge.kept_in or "")
            held = copies.place(runtime, name)
            record = _kept_branch(session, agent.id, held)
            if (
                root is None
                or record is None
                or any(one["state"] == "applied" for one in merge.files)
                or (merge.files and not counted(merge.files))
                or _secret_given(session, run.id)
            ):
                return None
            tree, recorded, part = _kept_as(session, agent.id, held)
            where = agent.copy or {}
            owner = Ctx(
                run.id,
                run.conversation_id,
                root,
                agent.id,
                agent.role_name,
                tuple(agent.tools),
                agent.depth,
                task=agent.task,
                name=agent.name,
            )
        copy = _as_branch(copies.kept(Path(root), runtime, name, tree, recorded, part), record)
        if copy.two_way:
            return None
        copy.config_at, copy.from_head = where.get("config"), where.get("from_head")
        copy.not_taken = tuple(where.get("not_taken") or ())
        return owner, copy

    async def _refused_card(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, why: str, short: dict
    ) -> str:
        """C19 (K3b-1): a finished branch git refused KOLONİ's commit on, or with no start on
        record, waits on a branch card all the same - never a plain kept copy, never merged unasked
        (`_refused_waits`). Where that card cannot be made (git or the disk failed it), its work is
        kept whole as 0.1.13 kept it (`_branch_unread`): its worktree is never left for the turn's
        end to delete."""
        try:
            return await self._refused_waits(owner, copy, why, short)
        except Exception:
            return self._branch_unread(owner, copy, why)

    async def _refused_waits(
        self: "AgentRunner", owner: Ctx, copy: copies.Copy, why: str, short: dict
    ) -> str:
        """`_refused_card`'s card: what IS committed on the branch, as git looks now (none where git
        cannot), the commit it is at, what its earlier cards held back and the secrets given while
        its agents worked (`_held_before`); `why` its note and take_in's reason to leave it to the
        user. A secret given this turn on it drops it, as `_branch_ready` does
        (`_secret_branch_gone`: what its opener is told). Its Merge takes what is committed; the
        worktree stays while it holds anything git did not commit (`_branch_in`). `short`:
        `_cut_short`'s. What its opener is told, the facts."""
        from app.agent.take_in_mixin import _named_first, _named_in  # (it imports this module's)

        with self._factory() as session:
            conversation = session.get_one(Conversation, owner.cid)
            project_id = conversation.project_id
        branch, start = copy.branch or "", copy.start
        held, secrets = self._held_before(branch, project_id)
        secrets = max(secrets, len(self._secrets_given.get(owner.run_id, {})))
        copy.secret_held = tuple(dict.fromkeys((*copy.secret_held, *held)))
        look = await self._branch_look(copy) if start else None
        if look and look["tip"] and (gone := await self._secret_branch_gone(owner, copy, look)):
            return gone  # (a secret given this turn: never kept on a card a later click merges)
        files: dict[str, dict] = {}
        if look is not None and look["tip"]:
            files = await asyncio.to_thread(_branch_files, copy, look, None)
        # (Named as a secret in its agent's own commits: said first on the card, as `_branch_ready`
        # says it - its Merge is the user's word on it.)
        named = _named_in((look or {}).get("files") or {})
        state = {
            "name": branch,
            "into": start[0] if start else None,
            "start": list(start) if start else None,
            "snapshot": copy.snapshot_sha,
            # (The commit its card shows: its Discard deletes the branch at that tip alone.)
            "tip": (look or {}).get("tip")
            or (await asyncio.to_thread(git.branch_tip, copy.project, branch))[0],
            "conflicts": (look or {}).get("conflicts") or [],
            "dirty": (look or {}).get("dirty") or [],
            "note": _named_first(named, why),
            # (Open pull request beside Merge where origin is on GitHub: git's config, no gh - and
            # never with no commit it began from, where the click could only be refused.)
            "pr_offered": bool(start) and await asyncio.to_thread(git.github_remote, copy.project),
            "held": held,
            "secrets": secrets,
            "named": named,
            "config": copy.config_at,  # (git's settings as its work first began: `_pr_held`)
            "in_folder": not files,  # (nothing of it committed: `waiting.place` says where it is)
            **short,
        }
        self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        return self._kept_for_lead(owner, copy, why, (files, state))

    def _branch_unread(self: "AgentRunner", owner: Ctx, copy: copies.Copy, why: str) -> str:
        """A finished branch whose worktree could not be read (`_branch_waits`): kept whole, as
        0.1.13 kept it - its card lists what its records say, never merged unasked, taken only by
        the user's click. Its card records the tip it shows: its Discard deletes the branch only
        at that tip. What its opener is told."""
        from app.agent import KEPT  # (it imports this)

        # shortcut: read on the event loop - an await here would let a Stop land before the card.
        tip = git.branch_tip(copy.project, copy.branch or "")[0]
        with self._factory() as session:
            record = session.get_one(Agent, owner.agent_id).copy or {}
        self._set_agent(owner.cid, owner.agent_id, copy={**record, "shown": tip})
        self._keep_copy(owner.agent_id, why)
        with self._factory() as session:  # (why it is there: what take_in says of it)
            held = select(Merge).where(
                Merge.kept_in == str(copy.root), Merge.status == "interrupted"
            )
            for merge in session.scalars(held):
                merge.taken = {**(merge.taken or {}), "why": why}
            session.commit()
        return KEPT.format(name=owner.name, why=why, folder=copy.root)

    def _gone_closed(self: "AgentRunner", session, ctx: Ctx) -> None:
        """F3b-4b: the chat's waiting cards whose worktree folder and branch were both deleted by
        hand, closed as take_in looks for one by name (`waiting.gone_whole`)."""
        from app.agent.take_in_mixin import _waiting  # (it imports this module's neighbours)

        root = Path(ctx.root or "")
        closed = [m for m, _a in _waiting(session, ctx.cid) if gone_whole(session, m, root)]
        session.commit()
        for merge in closed:
            self.bus.emit(ctx.cid, merge.run_id, "merge.updated", merge_out(merge))

    def _gone_now(self: "AgentRunner", ctx: Ctx, merge_id: str, root: Path) -> bool:
        """A Merge, or take_in, of a waiting card whose worktree folder is gone and whose branch
        git does not have: closed (F3b-4b), and why (`git.Refused`). False where git did not say:
        the card stays, only to discard."""
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            why = gone_whole(session, merge, root)
            session.commit()
            run_id, payload = merge.run_id, merge_out(merge)
        if why is None:
            return False
        self.bus.emit(ctx.cid, run_id, "merge.updated", payload)
        raise git.Refused(why)

    async def _secret_branch_gone(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, look: dict | None = None
    ) -> str:
        """A branch that would sit unmerged with a secret given this turn on it is not kept.
        It is dropped whole, its worktree and the branch (`-D`). The result is what its opener
        is told; "" where it holds none. `look`: `git.branch_look`'s, made already.
        shortcut: a branch opened again (`_branch_again`: a tip on its record) goes whole, with
        the work of its earlier turns, and is said so; take this turn's commits off alone if
        that loss is felt (its reflog holds the secret still)."""
        look = look or await self._branch_look(copy)
        if not look["tip"] or not await asyncio.to_thread(
            git.holding,
            copy.project,
            look["tip"],
            [path for path, letter in look["files"].items() if letter != "D"],
            _secret_forms(copy, every=False),  # (one KOLONİ knows stops it, never drops it)
        ):
            return ""
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        self._drop_copy(ctx.agent_id, "rejected")
        return BRANCH_SECRET_GONE.format(
            name=ctx.name,
            branch=copy.branch,
            earlier=(EARLIER_TURNS_TOO if record.get("tip") else ""),
        )

    def _first_line(self: "AgentRunner", ctx: Ctx, copy: copies.Copy) -> str:
        """A branch's task line, for its commit and its merge's (a waiting branch's step,
        `_merge_waiting`): its agent's task - the Orchestrator's whole turn on a branch: what the
        user asked of it - first line, no secret KOLONİ checks nor a mention in it, cut."""
        from app.agent import COMMIT_LINE  # (it imports this)

        task = ctx.task
        if task is None:
            with self._factory() as session:
                task = session.scalar(
                    select(Message.content)
                    .where(Message.run_id == ctx.run_id, Message.role == "user")
                    .order_by(Message.created_at)
                    .limit(1)
                )
        first = ((task or "").strip().splitlines() or [copy.branch or ""])[0]
        return pr_words.within(pr_words.titled(first, copy.every_secret()), COMMIT_LINE)

    def _merge_asks(
        self: "AgentRunner",
        copy: copies.Copy,
        look: dict,
        files: dict[str, dict],
        secret: list[str],
        project_id: str,
    ) -> tuple[str | None, str | None, bool, dict]:
        """What a branch's card says beside git's look (`_merge_waiting`): what
        blocks its merge at any word - git did not say, a squash left half way, a secret KOLONİ
        knows in what it would bring (`secret`) -, the card's note else - the user's uncommitted
        work under it, the project moved off what the branch was made from, a change of how git
        reads the tree or of what is no file (`git.branch_look`), a change over what the user had
        not committed when it began -, whether a merge with nobody asked waits (those but the
        first, or a file that waits for the user's word as at Take in), and the card's other
        notes (`_branch_notes`)."""
        from app.agent import BRANCH_OVER_YOURS, BRANCH_SECRET, BRANCH_SPECIAL  # (imports this)

        blocked = (
            look["note"]
            or look["half"]
            or (BRANCH_SECRET.format(files=paths_said(secret)) if secret else None)
        )
        special = look.get("special") and BRANCH_SPECIAL.format(files=paths_said(look["special"]))
        yours, said_too = self._branch_notes(copy, look, project_id)
        # (What the share changes of what the user had not committed when it began.)
        over = look.get("over") and BRANCH_OVER_YOURS.format(files=paths_said(look["over"]))
        # (but those take_in found the chat Orchestrator's own: `waiting.lead_look`'s "own_over")
        let_go = set(look.get("own_over") or ())
        asks = bool(
            look["drift"]
            or special
            or set(look.get("over") or ()) - let_go
            or any(one["note"] for one in files.values() if one["state"] == "ready")
        )
        return blocked, yours or look["drift"] or special or over or None, asks, said_too

    async def _branch_look(self: "AgentRunner", copy: copies.Copy) -> dict:
        """`git.branch_look` of a branch copy, with its name - and where git did not say,
        nothing to merge yet and why (`note`). It is measured from the snapshot the copy began
        from."""
        try:
            found = await asyncio.to_thread(
                git.branch_look, copy.project, copy.branch or "", copy.start, copy.snapshot_sha
            )
        except git.Refused as exc:
            return {
                "name": copy.branch,
                "into": None,
                "files": {},
                "conflicts": [],
                "dirty": [],
                "special": [],
                "drift": None,
                "half": None,
                "tip": None,
                "share": None,
                "yours": [],
                "since": None,
                "over": [],
                "note": str(exc),
            }
        return {"name": copy.branch, **found, "note": None}
