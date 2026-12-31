"""Where a Reviewer works - `ReviewMixin`. A built-in Reviewer or Security reviewer an agent opens
(`_looks_in_place`: its role has no tool that writes a file) looks at the work where it is: it gets
no copy or branch of its own (`_copy_owner`), and its commands are any agent's there - its role's
run_command tile, asked about as the place's rules say; what one writes in another's working copy
(its opener's worktree) stays there, as any agent's write. And whose work is not in yet, for whoever
opens a check to be told (`_not_in_yet`)."""

from typing import TYPE_CHECKING

from sqlalchemy import or_, select

from app.agent import best_way_plans
from app.agent.ctx import Ctx
from app.agent.planning_mixin import GIT_READS, PLAN_READS
from app.db.models import Agent, ToolCall
from app.teams.roles import DIAGRAM, WRITE, builtin_name
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner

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
        """A plan's agent calls only what it may (`best_way_plans.refuses`): any other tool
        is refused by raising ToolError. Calls of any other agent pass - but in an answer whose
        plan waits for the user's word (`PlanningMixin._plan_holds`): it only reads."""
        if refused := best_way_plans.refuses(self, ctx, tool):  # (a plan's agent)
            raise ToolError(refused)
        reads = PLAN_READS | {"git"} if args.get("action") in GIT_READS else PLAN_READS
        if args.get("path") is not None:  # (a screenshot is then a file of the project too)
            reads -= {"browser_screenshot"}
        if held := self._plan_holds(ctx, tool, reads):
            raise ToolError(held)

    def _not_in_yet(self: "AgentRunner", session, ctx: Ctx) -> list[str]:
        """The agents this one opened whose work waits in a copy of its own, not in the
        project yet - changed there (the copy is made at its first change), its call not
        returned: at work, or its Take in to come - or sent on, at work on a message (`_own_work`),
        its new change to come there. Only the Orchestrator's helpers each have
        one; where the Orchestrator works in a copy (`_works_in`) all work in it, which a check
        reads: none is listed.
        (Opened together in one reply, none has changed anything yet: they work at once.)
        A check opened meanwhile is told them, and where a finished one's work is read
        (`spawn_mixin.CHECK_BESIDE`, G41): no refusal."""
        if ctx.depth or self._works_in(ctx) is not None:
            return []
        return [
            name
            for agent_id, name, sent_on in session.execute(
                select(Agent.id, Agent.name, Agent.report.is_not(None))
                .join(ToolCall, ToolCall.id == Agent.tool_call_id)
                .where(
                    Agent.run_id == ctx.run_id,
                    Agent.parent_agent_id == ctx.agent_id,
                    or_(
                        ToolCall.status.in_(("pending", "running")), Agent.id.in_([*self._own_work])
                    ),
                )
                .order_by(Agent.created_at)
            )
            if self._copies.get(agent_id, sent_on and self._to_branch(ctx, agent_id) or None)
        ]
