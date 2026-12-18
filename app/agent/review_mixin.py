"""Where a Reviewer works - `ReviewMixin`. A built-in Reviewer or Security reviewer an agent opens
(`_looks_in_place`: its role has no tool that writes a file) looks at the work where it is: it gets
no copy or branch of its own (`_copy_owner`), and its commands are any agent's there - its role's
run_command tile, asked about as the place's rules say; what one writes in another's working copy
(a team lead's worktree) stays there, as any agent's write. Also the snapshot and put back of a run
of KOLONİ's own in a copy (`_look_trace`, `_look_untrace`: Code style's)."""

import asyncio
import logging
from typing import TYPE_CHECKING

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.teams.roles import DIAGRAM, WRITE, builtin_name
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

REVIEWERS = ("Reviewer", "Security reviewer")
# What a run of KOLONİ's own in a copy (Code style's) wrote there that could not be put back
# (`_look_untrace`).
LEFT_IN_COPY = "\n\nKOLONİ could not put back what this command wrote in the copy: {paths}"
# (a copy whose window another run holds past the wait: `KindsMixin._copy_window`)
COPY_BUSY = (
    "not run: the copy is busy with KOLONİ's own test run - read the files, or run it again "
    "in a while"
)


class ReviewMixin:
    """Where a Reviewer looks; a copy's snapshot and put back around a run of KOLONİ's own."""

    @staticmethod
    async def _look_trace(copy) -> tuple:
        """The copy as it is before a run of KOLONİ's own in it, for `_look_untrace`. A copy that
        cannot be read first: the command is not run (ToolError) - never one whose writes could
        not be put back."""
        try:
            was, kept = await asyncio.to_thread(
                lambda: copy.snapshot([path for path, _kind, _state in copy.changes()])
            )
        except OSError as exc:
            raise ToolError(
                f"not run: KOLONİ could not read the copy it runs in first ({exc})"
            ) from None
        return copy, was, kept

    async def _look_untrace(self: "AgentRunner", ctx: Ctx, trace: tuple) -> str:
        """Put back what one run of KOLONİ's own wrote in the copy (a report, a cache): it is not
        the work, and is never taken in. Returns a sentence naming at most five paths that
        could not be put back, "" where all were."""
        copy, was, kept = trace
        try:
            touched = await asyncio.to_thread(copy.moved_since, was)
            failed = copy.put_back(touched, was, kept)
            if touched:
                copy.save()
        except OSError as exc:
            failed = [str(exc)]
        if not failed:
            return ""
        log.warning("run %s: a run of KOLONİ's left in the copy: %s", ctx.run_id, failed)
        return LEFT_IN_COPY.format(paths=", ".join(failed[:5]))

    @staticmethod
    def _looks_in_place(role) -> bool:
        """Whether a spawn of `role` is a built-in Reviewer or Security reviewer (never a role of
        the user's own of that name) with no tool that writes a file: it looks at the work where
        it is - no copy or branch of its own (`_review_commands`). Where the user gave the role
        such a tool, it is an agent that writes, as any."""
        return (
            role.builtin
            and builtin_name(role) in REVIEWERS
            and not any(tool in role.tools for tool in (*WRITE, *DIAGRAM))
        )

    def _review_refuses(self: "AgentRunner", ctx: Ctx, tool: str) -> None:
        """A plan's candidate calls only what it may (`candidates_plans.refuses`): any other tool
        is refused by raising ToolError. Calls of any other agent pass."""
        if refused := candidates_plans.refuses(self, ctx, tool):  # (a plan's candidate)
            raise ToolError(refused)
