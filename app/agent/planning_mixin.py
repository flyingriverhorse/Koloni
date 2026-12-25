"""Agreeing on the work first because the user said so in words (0.2.3) - `PlanningMixin`: the
agree_first tool of the Orchestrator at its own work. The model reads what the user wants, in any
language; its plan then waits on the card a plan turn's does (`Run.plan`), or the chat's Spec and
plan goes on (`Conversation.plan_first`). It turns nothing off: that is the user's."""

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.ctx import Ctx
from app.agent.words import AGENT_TERMINAL, SPEC_AND_PLAN
from app.db.models import Agent, Conversation, Run
from app.shapes.serialize import conversation_out, run_out
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import AGREE_FIRST_SCHEMA

if TYPE_CHECKING:
    from app.agent import AgentRunner

PLAN_MOST = 20_000  # characters: what Approve takes back (`PlanApproveIn`)
ON_ITS_CARD = (
    "Your plan is on its card: the user approves it, changes it or turns it down there. End your "
    "answer now, in one short sentence. Change nothing and start nothing: approved, the work "
    "starts as a new answer with the plan in it."
)
HELD = (
    "refused: your plan waits for the user's word on its card, and nothing changes or starts "
    "before it. End your answer now."
)
SPEC_ON = (
    "Spec and plan is on in this chat now. It holds for this answer, and for a later one only "
    "where your instructions say so.\n\n"
)


class PlanningMixin:
    """The agree_first tool of `AgentRunner`, and what holds an answer whose plan waits."""

    def _planning_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part."""
        self._plan_waits: set[str] = set()  # the turns at work whose agree_first plan waits

    def _agree_open(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether agree_first is this answer's: the Orchestrator's to the user's own message, in a
        project. Not one a report woke, a click or a To-do task started, nor a plan turn: none of
        them turns planning on by itself."""
        run = session.get_one(Run, ctx.run_id)
        others = run.woken or run.users_click or run.task_id or run.plan_turn
        return bool(ctx.root and self._at_work_open(ctx) and run.by_user and not others)

    def _agree_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part."""
        with self._factory() as session:
            if self._agree_open(session, ctx):
                schemas.append(AGREE_FIRST_SCHEMA)

    def _agree_first(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The agree_first tool: `way` "plan" puts `plan` on the approval card (`_plan_on_card`),
        "spec" turns the chat's Spec and plan on (`_spec_on`). ToolError where it is not offered,
        or `way` is neither."""
        with self._factory() as session:
            if not self._agree_open(session, ctx):
                raise ToolError("agree_first is not available: only in answer to the user's words")
            if args.get("way") == "plan":
                return self._plan_on_card(session, ctx, args.get("plan"))
            if args.get("way") == "spec":
                return self._spec_on(session, ctx)
        raise ToolError("way: plan or spec")

    def _plan_on_card(self: "AgentRunner", session, ctx: Ctx, plan: object) -> str:
        """This answer's plan, proposed as a plan turn's is (`_take_plan`): approved or turned down
        by the same routes. The rest of the answer changes nothing (`_plan_holds`)."""
        text = plan.strip() if isinstance(plan, str) else ""
        if not text or len(text) > PLAN_MOST:
            raise ToolError(f"plan: the whole plan, at most {PLAN_MOST} characters")
        run = session.get_one(Run, ctx.run_id)
        if run.plan and run.plan["status"] != "proposed":
            raise ToolError("the user has decided on this answer's plan already")
        # (A report would start an answer after this one: its plan could not be approved then.)
        # shortcut: a background command or a watch of GitHub's checks does the same - the card then
        # says to ask again; refuse those too if it is ever met.
        busy = session.scalars(
            select(Agent.name)
            .join(Run, Run.id == Agent.run_id)
            .where(
                Run.conversation_id == ctx.cid,
                Agent.depth > 0,
                Agent.status.not_in(AGENT_TERMINAL),
            )
        ).all()
        if busy:
            raise ToolError(
                f"{', '.join(sorted(busy))} at work in this chat: a plan waits on its card only "
                "when nobody works. Wait for them or stop them first, or tell the user your plan "
                "in words"
            )
        run.plan = {
            "text": text,
            "status": "proposed",
            "model_id": run.model_id,
            "strongest": False,
            "why": None,
        }
        session.commit()
        self._plan_waits.add(ctx.run_id)
        self.bus.emit(ctx.cid, ctx.run_id, "run.updated", run_out(run))
        return ON_ITS_CARD

    def _spec_on(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The chat's Spec and plan on, as its level's menu turns it on, and its text at once.
        Refused where Plan first was turned on meanwhile: leaving that is the user's own."""
        conversation = session.get_one(Conversation, ctx.cid)
        if conversation.plan_first == "plan":
            raise ToolError("the user has Plan first on in this chat: only they turn it off")
        if conversation.plan_first != "spec":
            conversation.plan_first = "spec"
            session.commit()
            self.bus.emit(ctx.cid, None, "conversation.updated", conversation_out(conversation))
        return SPEC_ON + SPEC_AND_PLAN.format(today=date.today().isoformat())

    def _plan_holds(self: "AgentRunner", ctx: Ctx, tool: str, reads: frozenset[str]) -> str | None:
        """`HELD` for a tool that is none of `reads` in an answer whose plan waits on its card."""
        return HELD if ctx.run_id in self._plan_waits and tool not in reads else None
