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
from app.agent.merge import _secret_forms
from app.agent.waiting import paths_said
from app.db.models import Agent, Message
from app.nights import away_branch
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

BRANCH_KEPT = (
    "{name}'s changes are committed on branch {branch}, not merged into the project's: {why}. "
    "The user can merge it with git. Do not go on as if they were in the project."
)
BRANCH_SECRET_GONE = (
    "{name}'s changes were not merged, and its branch {branch} was deleted"
    "{earlier}: it held a secret given this turn, which no branch keeps. Do not "
    "go on as if they were in the project."
)
EARLIER_TURNS_TOO = ", with the work of its earlier turns on it"
# A kept card of a branch with no commit on record of what it showed (made before it was kept):
# its branch is not deleted.
BRANCH_STAYS = (
    "{branch} stays in git: its card did not record which commit it showed, so KOLONİ deleted "
    "nothing - delete it with git once you have looked"
)


def branch_there(root: str, branch: str) -> bool:
    """Whether the project's git still has the branch (`refs/heads/<branch>`). Where git cannot
    be asked, it counts as there: nothing is taken for gone on a guess."""
    try:
        exe, _folder = git.repository(Path(root))
        return (
            git._in(Path(root), exe, "rev-parse", "--verify", "-q", f"refs/heads/{branch}")[0] == 0
        )
    except (git.Refused, OSError):
        return True


class StoryBranchMixin:
    """A branch kept, or dropped, in `AgentRunner`."""

    def _story_closed(self: "AgentRunner", run_id: str) -> None:
        """Nothing since Close the story's turn went (0.1.14).
        shortcut: kept as the point `tests/test_take_in_tool.py` patches between a turn and its
        end (another slice's file); drop it once that test patches another point."""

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
        named = away_branch.titled(named, copy.every_secret())  # (as the task line is: `first`)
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
        stays, as unmerged work does. A night's job's branch that went is marked on its record,
        for its morning row (`away_branch.row`)."""
        if on_branch is None:
            return
        # (Deleted only at the commit its card shows - "shown", in one step: a commit made since
        # keeps it. A card with none on record - written before it was kept - never deletes it,
        # and says where it stays.)
        shown = on_branch.get("shown")
        keep = on_branch["branch"] in self._keep_branches or not shown
        self._keep_branches.discard(on_branch["branch"])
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
            return
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        if isinstance(away := record.get("away"), dict):
            self._set_agent(ctx.cid, ctx.agent_id, copy={**record, "away": {**away, "gone": True}})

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
        return away_branch.titled(first, copy.every_secret())[:COMMIT_LINE]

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
