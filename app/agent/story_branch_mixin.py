"""A branch's work kept unmerged, and a branch's end: what its opener is told, its worktree and
branch dropped in git, its commit's message (`AgentRunner._merge_branch`, the cards that keep or
discard a branch). (Until 0.1.14 this file held a To-do story's branch and Close the story's turn
too, whence its name: the story's branch went, its helpers here stay for the agents' branches.)"""

import asyncio
import contextlib
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app import git
from app.agent.ctx import Ctx
from app.agent.merge import _branch_files, _secret_forms
from app.agent.waiting import gone_whole, paths_said
from app.db.models import Agent, Conversation, Merge, Message, Project
from app.git import pr_words
from app.shapes.serialize import merge_out
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

BRANCH_KEPT = (
    "{name}'s changes are committed on branch {branch}, not merged into the project's: {why}. "
    "The user can merge it with git. Do not go on as if they were in the project."
)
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


class StoryBranchMixin:
    """A branch kept, or dropped, in `AgentRunner`."""

    async def _branch_kept(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, look: dict, why: str
    ) -> str:
        """`_merge_branch`'s work left committed on its branch, unmerged: what its opener is told.
        Told to go on, the agent goes on there (`_branch_again`): the commit it stopped on goes on
        its record. (A branch holding a secret given in its turn is deleted instead, and its opener
        told so: `_secret_branch_gone`.)"""
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        if gone := await self._secret_branch_gone(ctx, copy, look):
            return gone
        # (The commit it stopped on: a go-on opens this branch only while it holds it.)
        self._set_agent(
            ctx.cid, ctx.agent_id, copy={**record, "tip": look["tip"] or record.get("tip")}
        )
        return BRANCH_KEPT.format(name=ctx.name, branch=copy.branch or "", why=why)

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

    def _kept_branch_gone(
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
            git.drop_branch(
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

    async def _refused_card(self: "AgentRunner", owner: Ctx, copy: copies.Copy, why: str) -> str:
        """C19 (K3b-1): a finished branch git refused KOLONİ's commit on, or with no start on
        record, waits on a branch card all the same - never a plain kept copy, never merged unasked
        (`_refused_waits`). Where that card cannot be made (git or the disk failed it), its work is
        kept whole as 0.1.13 kept it (`_branch_unread`): its worktree is never left for the turn's
        end to delete."""
        try:
            return await self._refused_waits(owner, copy, why)
        except Exception:
            return self._branch_unread(owner, copy, why)

    async def _refused_waits(self: "AgentRunner", owner: Ctx, copy: copies.Copy, why: str) -> str:
        """`_refused_card`'s card: what IS committed on the branch, as git looks now (none where git
        cannot), the commit it is at, what its earlier cards held back and the secrets given while
        its agents worked (`_held_before`); `why` its note and take_in's reason to leave it to the
        user. A secret given this turn on it drops it, as `_branch_ready` does
        (`_secret_branch_gone`: what its opener is told). Its Merge takes what is committed; the
        worktree stays while it holds anything git did not commit (`_branch_in`). What its opener
        is told, the facts."""
        from app.agent.take_in_mixin import _named_first, _named_in  # (it imports this module's)

        with self._factory() as session:
            conversation = session.get_one(Conversation, owner.cid)
            mode, project_id = conversation.permission_mode, conversation.project_id
            way = session.get_one(Project, project_id).finish_way
        branch, start = copy.branch or "", copy.start
        held, secrets = self._held_before(branch, project_id)
        secrets = max(secrets, len(self._secrets_given.get(owner.run_id, {})))
        copy.secret_held = tuple(dict.fromkeys((*copy.secret_held, *held)))
        look = await self._branch_look(copy) if start else None
        if look and look["tip"] and (gone := await self._secret_branch_gone(owner, copy, look)):
            return gone  # (a secret given this turn: never kept on a card a later click merges)
        files: dict[str, dict] = {}
        if look is not None and look["tip"]:
            files = await asyncio.to_thread(_branch_files, copy, look, mode, None)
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
            "way": "pull_request" if way == "pull_request" else None,
            "held": held,
            "secrets": secrets,
            "named": named,
        }
        self._given_back.discard(owner.agent_id)  # (waits as it is now: not a stopped one's)
        return self._kept_for_lead(owner, copy, None, why, (files, state))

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
        """A branch's task line, for its commit and its merge's (`_merge_branch`, a waiting
        branch's step): its agent's task - the Orchestrator's whole turn on a branch: what the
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
        return pr_words.titled(first, copy.every_secret())[:COMMIT_LINE]

    def _merge_asks(
        self: "AgentRunner",
        copy: copies.Copy,
        look: dict,
        files: dict[str, dict],
        secret: list[str],
        project_id: str,
    ) -> tuple[str | None, str | None, bool, dict]:
        """What a branch's card says beside git's look (`_merge_branch`, `_merge_waiting`): what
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
        asks = bool(
            look["drift"]
            or special
            or over
            or any(one["note"] for one in files.values() if one["state"] == "ready")
        )
        return blocked, yours or look["drift"] or special or over or None, asks, said_too

    async def _said_gone(self: "AgentRunner", ctx: Ctx, copy: copies.Copy) -> None:
        """Stop - or the app closing - while a branch's way in is under way (its card, its
        check, a resolve): `_secret_branch_gone`, said in the chat; else the branch stays."""
        with contextlib.suppress(Exception):
            if said := await self._secret_branch_gone(ctx, copy):
                self._koloni_line(ctx.cid, ctx.run_id, said)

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
