"""A To-do task's turn on a git branch, and Close the story's turn.
The branch is its story's, kept from one task to the next and merged at Close the story, or the
task's own where it has no story. Close the story's turn runs no model: KOLONİ checks the
story's branch and merges it, or opens a pull request (`AgentRunner._merge_branch`)."""

import asyncio
import contextlib
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import git
from app.agent import candidates_plans
from app.agent.ctx import Ctx, announce
from app.agent.merge import _secret_forms
from app.agent.risk_judge_mixin import NO_CARD_HERE
from app.agent.waiting import paths_said
from app.db.models import Agent, BacklogTask, Message, Run, Story, now
from app.nights import away_branch
from app.teams.team import only_in_project, quoted
from app.todo import backlog, stories
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner, _LeadTurn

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
# A story's tasks go on on its branch, one after another; it goes in at Close the story.
STORY_BRANCH = "it is its story's branch: it goes in when the user closes the story"
# ...where KOLONİ's check of it, at Close the story, did not pass - or the branch holds a secret:
# the branch waits, the story's last task is stuck with why (Fix it).
STORY_RED = "the check {command} did not pass on the story's branch"
# ...or it could not run: it asks on a card of its own, which Close the story has no call to show.
STORY_NO_CARD = (
    "the check {command} did not run - it runs only on a card of its own, which Close the story "
    "cannot show: the story is not closed; make it your own test command on the project map "
    "(Project page › Tests and git), then close the story again"
)
STORY_SECRET = "the story's branch holds a secret KOLONİ knows, in {files}: take it off the branch"
# ...or the user turned its merge down: the branch stays, the story open.
STORY_TURNED_DOWN = "you turned its merge down: the story stays open"
# Close the story where its branch cannot be opened now.
CLOSE_NOT_NOW = "the story's branch {branch} could not be opened: {why}. Nothing of it went in"
NOT_ON_A_BRANCH = "the project is not on a branch with a commit now (HEAD detached, or no git)"
# Under a story task's turn: where its work is (`_say_landed`).
STORY_LANDED = (
    "Not in the project yet: the work is on the story's branch {branch}, and goes in when you "
    "close the story."
)


def story_red(check: dict | None) -> str:
    """Why Close the story holds its branch where its check does not let it in: it did not pass,
    or it never ran for want of a card (`RiskJudgeMixin._card_on`)."""
    held = NO_CARD_HERE in ((check or {}).get("note") or "")
    command = quoted((check or {}).get("command") or "")
    return (STORY_NO_CARD if held else STORY_RED).format(command=command)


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
    """The git branch of a To-do task's turn in `AgentRunner`, and the closing of a story."""

    def _branch_of(
        self: "AgentRunner", session: Session, run: Run
    ) -> tuple[str | None, tuple[str, str] | None]:
        """The story a To-do task's turn (or Close the story's) works for, and the git branch it
        works on (`_turn_on_branch`), named by its story's title and id - the task's where it is
        of no story, or its story is gone or another project's. The result is (story id, (title,
        id) the branch is named by). None for both: no task's - nor a night's job, whose copy is
        its own."""
        story_id = self._closes_story.get(run.id)
        task = session.get(BacklogTask, run.task_id) if run.task_id and not story_id else None
        if task is not None and task.away_run_id is not None:
            return None, None
        story = (
            session.get(Story, story_id)
            if story_id
            else stories.story_of(session, task.story_id, task.project_id)
            if task
            else None
        )
        if story is not None:
            return story.id, (story.title, story.id)
        return None, (task.title, task.id) if task is not None else None

    async def _turn_on_branch(self: "AgentRunner", run_id: str, t: "_LeadTurn", ctx: Ctx) -> None:
        """A To-do task's whole turn - the Orchestrator too - works on a git branch.
        The branch is its story's, kept from one task to the next (`_branch_again` from the
        story's last Orchestrator on it) and merged when the user closes the story; a task of no
        story's own is merged at its end as a team's branch is (`_merge_branch`). Not where git
        cannot hold one (no git, HEAD on no branch, no commit), nor where the Orchestrator is a
        CLI working in the project itself: the task works in the project, its agents held to
        their claims. Nor in a plan or a night's job.
        shortcut: the user's own message in a story's topic works in the project, not on its
        branch; take it onto the branch if users expect the story's work there."""
        closing = run_id in self._closes_story
        # (Nor a turn of plans' candidates: it only reads, as a plan turn does.)
        if not (t.on_branch and t.root) or t.planning or t.job or candidates_plans.of(self, run_id):
            return
        if not closing and only_in_project(t.model, t.lead_tools):
            return
        seen = await asyncio.to_thread(git.where, Path(t.root))
        if not (seen and seen["branch"] and seen["head"]):
            return
        self._on_branch[ctx.agent_id] = git.task_branch(*t.on_branch)
        self._branch_runs[run_id] = ctx.agent_id
        if t.story_id is not None:
            self._story_runs[run_id] = t.story_id
        # (Its story's last turn on the branch - a task of no story's own last, kept where it did
        # not finish: its fix round, a run again after a Stop, goes on there.)
        with self._factory() as session:
            earlier = stories.branch_lead(
                session, t.story_id, None if t.story_id else t.on_branch[1]
            )
        if earlier is not None:
            self._branch_again(ctx, earlier)
        if ctx.agent_id in self._left_on:
            # Its worktree at once, not at its first change: what it reads is the branch's work.
            await self._git_start(ctx)
            await self._working_copy(ctx, ctx.agent_id)

    def _landed_on_branch(self: "AgentRunner", session: Session, run_id: str) -> str | None:
        """Where a story task's turn left its work (`_say_landed`): on the story's branch, for
        Close the story - None for any other turn, or one that left nothing on the branch.
        The result is the text `STORY_LANDED` with the branch's name."""
        if run_id not in self._story_runs or run_id in self._closes_story:
            return None
        held = session.scalar(
            select(Agent.copy).where(Agent.run_id == run_id, Agent.depth == 0).limit(1)
        )
        branch = (held or {}).get("on_branch")
        return STORY_LANDED.format(branch=branch) if branch else None

    def close_story(self: "AgentRunner", run_id: str, story_id: str) -> None:
        """Close the story (`app.api.stories`): start its turn, on the story's branch.
        The turn runs no model - its branch goes in by KOLONİ's check (`_close_story`)."""
        self._closes_story[run_id] = story_id
        self.start(run_id)

    async def _close_story(self: "AgentRunner", ctx: Ctx) -> tuple[str, str | None]:
        """Close the story's turn, in place of a model's: the story's branch opened in a worktree
        (`_working_copy`, at the commit its last task left), for `_merge_branch` to check - with
        every secret KOLONİ knows looked for in it, not only this turn's - and merge, or open a
        pull request (`finish_way`), at the turn's end. Where it cannot be opened: the story is
        done only where git says the branch is gone (deleted by hand); else the turn fails with
        why, the story open and its branch as it was. The result is the turn's status
        ("completed" or "failed") and, for a failure, the text of `CLOSE_NOT_NOW`."""
        story_id = self._closes_story[ctx.run_id]
        with self._factory() as session:
            lead = stories.branch_lead(session, story_id)
            held = (session.get_one(Agent, lead).copy or {}) if lead else {}
        branch = held.get("on_branch") or held.get("left_on") or ""
        copy = None
        if ctx.run_id in self._branch_runs:
            await self._git_start(ctx)
            copy = await self._working_copy(ctx, ctx.agent_id)
        if copy is not None and copy.branch:
            # (and every secret KOLONİ checks, at its merge: `Copy.every_secret`)
            copy.secrets = lambda run_id=ctx.run_id: self.given_spellings(run_id)
            return "completed", None
        why = self._no_branch.get(ctx.agent_id) or NOT_ON_A_BRANCH
        self._drop_copy(ctx.agent_id)  # (a plain copy in its place is nothing to take in)
        self._branch_runs.pop(ctx.run_id, None)
        if branch and ctx.root and not await asyncio.to_thread(branch_there, ctx.root, branch):
            self._went_in.add(ctx.run_id)  # (gone from git: nothing of it waits)
            return "completed", None
        return "failed", CLOSE_NOT_NOW.format(branch=branch or "?", why=why.rstrip("."))

    def _story_closed(self: "AgentRunner", run_id: str) -> None:
        """After Close the story's turn: its branch went in - the story is done - or it was held
        (its check did not pass, it holds a secret): the story's last task is stuck with why (Fix
        it goes on on the branch). Otherwise (turned down, stopped, not opened) it stays open."""
        story_id = self._closes_story.get(run_id)
        if story_id is None:
            return
        with self._factory() as session:
            story = session.get(Story, story_id)
            if story is None:
                return
            if run_id in self._went_in:
                # (No later turn goes on on that branch: it went in.)
                if (lead := stories.branch_lead(session, story_id)) is not None:
                    agent = session.get_one(Agent, lead)
                    agent.copy = {**(agent.copy or {}), stories.BRANCH_GONE: True}  # (whole)
                story.closed_at = now()
            elif (red := self._closed_red.get(run_id)) and (
                last := stories.last_task(session, story_id)
            ) is not None:
                last.status = "blocked"
                backlog.set_flow(last, stuck=red, fix=None)
            session.commit()
            project_id = story.project_id
        announce(self._factory, self.bus, project_id, "backlog.changed")

    async def _branch_kept(
        self: "AgentRunner", ctx: Ctx, copy: copies.Copy, look: dict, why: str
    ) -> str:
        """`_merge_branch`'s work left committed on its branch, unmerged: what its opener is told.
        Told to go on, the agent goes on there (`_branch_again`), and so does its story's next
        turn: the commit it stopped on goes on its record. (A branch holding a secret given in
        its turn is deleted instead, and its opener told so (`_secret_branch_gone`) - but not at
        Close the story, whose every earlier task's work is on it: it is held.)"""
        with self._factory() as session:
            record = session.get_one(Agent, ctx.agent_id).copy or {}
        closing = ctx.run_id in self._closes_story
        if not closing and (gone := await self._secret_branch_gone(ctx, copy, look)):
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
