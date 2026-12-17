"""take_in's ways besides a merge (k-take-in-way, 0.2.1): what a branch card's Open pull request
and Discard do, as the Orchestrator's decision - `TakeInWaysMixin`, of `TakeInMixin`. Its pull
request is asked as the git tool's push and pull request are (`_pr_asked`: no rule of its own);
its discard destroys nothing that holds work (`_left_waiting`). The record of a card take_in
decided (`_by_lead`)."""

import asyncio
import contextlib
import os
from pathlib import Path
from typing import TYPE_CHECKING

from app import git
from app.agent import waiting
from app.agent.chain import plan_work
from app.agent.ctx import Ctx
from app.agent.take_in_texts import (
    DISCARDED,
    LEFT_BOTH,
    LEFT_IN_FOLDER,
    LEFT_ON_BRANCH,
    NOT_ALONE,
    WAITS,
)
from app.agent.waiting import _unsaved_names
from app.agent.words import PLAN_GO
from app.db.models import Agent, Merge
from app.judge import masking
from app.shapes.serialize import merge_out
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

# take_in's ways (its `way`): what the card's Merge, Open pull request and Discard do.
WAYS = ("merge", "pull_request", "discard")
# A command of take_in's pull request that was allowed, closed where the step did not run it.
NOT_SENT = "not run: the pull request was not opened"


class TakeInWaysMixin:
    """take_in's pull request and discard, of `AgentRunner`."""

    async def _pr_asked(
        self: "AgentRunner", ctx: Ctx, call_id: str, branch: str, into: str | None
    ) -> tuple[str | None, list[str]]:
        """take_in's pull request goes the git tool's own way (`_git_gate`, `push_rule`): its push
        and its `gh pr create`, each a line KOLONİ writes, asked as the git tool's push and
        pull_request are - nothing here opens what that rule holds. Why not, where either is
        refused (the one allowed before it closed as not run); else the commands' ids, closed
        once the step is done (`_asked_ended`)."""
        from app.agent.git_tool_mixin import _line  # (it imports this module's neighbours)

        lines = (
            ("push", _line("git", "push", "origin", branch)),
            ("pull_request", _line("gh", "pr", "create", "--head", branch, "--base", into or "")),
        )
        asked: list[str] = []
        for action, line in lines:
            allowed, command_id, told = await self._git_gate(ctx, call_id, action, line, False)
            if not allowed:
                self._asked_ended(ctx, asked, 1, NOT_SENT)
                return f"{line} was not run - {told.rstrip('.')}", []
            asked.append(command_id)
        return None, asked

    def _asked_ended(self: "AgentRunner", ctx: Ctx, asked: list[str], code: int, said: str) -> None:
        """`_pr_asked`'s commands on record as over, with what the step did."""
        for command_id in asked:
            self._git_ended(ctx, command_id, code, said)

    async def _left_waiting(self: "AgentRunner", ctx: Ctx, merge_id: str, kept: tuple) -> bool:
        """take_in's discard (k-take-in-way, 0.2.1): the card closed as "discarded", and nothing
        that holds work destroyed - its branch stays in git as it is; its worktree folder goes,
        with git's record of it, only where git holds all it has (`_unsaved_names`, once KOLONİ's
        own links in it are taken out). A folder that holds what git does not - or any card with
        no branch: the folder is all there is - stays on disk, its links out, on its agent's record
        as "left" (`recover_copies` keeps it at a start, with no card) until its chat goes. The
        user's own Discard is `_discard_waiting`'s."""
        root, name, _tree, _recorded, _part, record = kept
        runtime = self.settings.runtime_root
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            folder, files = (
                Path(merge.kept_in or ""),
                {one["path"]: dict(one) for one in merge.files},
            )
            where = session.get_one(Agent, ctx.agent_id).copy or {}
        async with self._way_in(root):
            with contextlib.suppress(OSError, ValueError):
                copies.unlink(runtime, name)  # (its links are no work, and lead nowhere after)
            there = os.path.lexists(folder)
            holds = (
                ["?"]
                if record is None
                else there and await asyncio.to_thread(_unsaved_names, folder)
            )
            if holds:
                with contextlib.suppress(ValueError):
                    left = str(copies.place(runtime, name) / copies.TREE)
                    self._set_agent(ctx.cid, ctx.agent_id, copy={**where, "left": left})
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
        if not decided:  # (a decision of the user's on its way: theirs)
            return WAITS.format(why=NOT_ALONE)
        kept = folder if folder and os.path.lexists(folder) else None
        with self._factory() as session:
            merge = session.get_one(Merge, merge_id)
            merge.taken = {**_by_lead(session, ctx, merge, said, []), "left": kept}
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
        return DISCARDED.format(
            name=name, where=(LEFT_BOTH if kept else LEFT_ON_BRANCH).format(**on)
        )


def _by_lead(session, ctx: Ctx, merge: Merge, said: str | None, files: list[str]) -> dict:
    """A card decided by take_in, as on record (`Merge.taken`): the Orchestrator's, with the words
    it quoted - none of an approved plan's own message (`PLAN_GO`) -, its run, and the paths it
    brought in (none of a pull request or a discard: the way is the card's status and commit)."""
    plan = plan_work(session, ctx.run_id)
    words = None if plan and (said or "").lstrip().startswith(PLAN_GO) else said
    return {
        "by": "orchestrator",
        "said": waiting.said_kept(words),
        **({"plan": True} if plan else {}),
        "run": ctx.run_id,
        "files": files,
        **_measured(merge),
    }


def _measured(merge: Merge) -> dict:
    """KOLONİ's measure of a chat's candidate kept on its card (`chat_candidates._on_card`): it
    stays as the card's record is written again."""
    measured = (merge.taken or {}).get("measured")
    return {"measured": measured} if measured else {}
