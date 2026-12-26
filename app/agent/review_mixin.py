"""Where a Reviewer works - `ReviewMixin`. A built-in Reviewer or Security reviewer an agent opens
(`_looks_in_place`: its role has no tool that writes a file) looks at the work where it is: it gets
no copy or branch of its own (`_copy_owner`), and its commands are any agent's there - its role's
run_command tile, asked about as the place's rules say; what one writes in another's working copy
(its opener's worktree) stays there, as any agent's write."""

import logging
from typing import TYPE_CHECKING

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.agent.planning_mixin import GIT_READS, PLAN_READS
from app.teams.roles import DIAGRAM, WRITE, builtin_name
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

REVIEWERS = ("Reviewer", "Security reviewer")


class ReviewMixin:
    """Where a Reviewer looks."""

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

    def _review_refuses(self: "AgentRunner", ctx: Ctx, tool: str, args: dict) -> None:
        """A plan's candidate calls only what it may (`candidates_plans.refuses`): any other tool
        is refused by raising ToolError. Calls of any other agent pass - but in an answer whose
        plan waits for the user's word (`PlanningMixin._plan_holds`): it only reads."""
        if refused := candidates_plans.refuses(self, ctx, tool):  # (a plan's candidate)
            raise ToolError(refused)
        reads = PLAN_READS | {"git"} if args.get("action") in GIT_READS else PLAN_READS
        if args.get("path") is not None:  # (a screenshot is then a file of the project too)
            reads -= {"browser_screenshot"}
        if held := self._plan_holds(ctx, tool, reads):
            raise ToolError(held)
