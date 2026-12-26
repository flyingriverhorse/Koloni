"""Agreeing on the work first because the user said so in words (0.2.3) - `PlanningMixin`: the
agree_first tool of the Orchestrator at its own work. The model reads what the user wants, in any
language; its plan then waits on the card a plan turn's does (`Run.plan`), or the chat's Spec and
plan goes on (`Conversation.plan_first`). It turns nothing off: that is the user's."""

from datetime import date
from typing import TYPE_CHECKING

from app.agent import asks_open, candidates_plans
from app.agent.ctx import Ctx
from app.agent.words import SPEC_AND_PLAN
from app.db.models import Conversation, Run
from app.shapes.serialize import conversation_out, run_out
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import AGREE_FIRST_SCHEMA, DETAILS, TRY_WAYS_SCHEMA

if TYPE_CHECKING:
    from app.agent import AgentRunner

PLAN_MOST = 20_000  # characters
ON_ITS_CARD = (
    "Your plan is on its card: the user approves it, changes it or turns it down there. End your "
    "answer now, in one short sentence. Change nothing and start nothing: approved, the work "
    "starts as a new answer with the plan in it."
)
HELD = (
    "refused: your plan waits for the user's word on its card, and nothing changes or starts "
    "before it. End your answer now."
)
# What such an answer may still call: KOLONİ's tools that only read - with git, its actions that do
# -, each with its own cards and rules as ever, and the plan's own two. A list of what it may use:
# a tool added later is not in it unasked.
PLAN_READS = asks_open.WHILE_ASKED | {
    *candidates_plans.OWN_READS,
    *candidates_plans.WEB_READS,
    *("command_output", "view_image", "browser_read", "browser_console", "browser_screenshot"),
    *("agree_first", "update_plan"),
}
GIT_READS = frozenset({"status", "log", "pr_comments"})
# agree_first or try_ways in an answer that is none to a message of the user's.
NOT_ASKED = (
    "{tool} is not for this answer: it is for the user's own message, and they wrote none now. Go "
    "on without it."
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

    def _by_words(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether agree_first and try_ways, and when to call them, are told in this answer: the
        Orchestrator's in a project, but in a plan turn or a To-do task's work. In one the user did
        not write for too, where the calls refuse (`NOT_ASKED`): what a chat's Orchestrator is
        sent first stays the same from answer to answer (the prompt cache)."""
        run = session.get_one(Run, ctx.run_id)
        return bool(ctx.root and self._at_work_open(ctx) and not (run.task_id or run.plan_turn))

    def _by_words_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part."""
        with self._factory() as session:
            if self._by_words(session, ctx):
                schemas += [AGREE_FIRST_SCHEMA, TRY_WAYS_SCHEMA]

    def _agree_first(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The agree_first tool: `way` "plan" puts `plan` on the approval card (`_plan_on_card`),
        "spec" turns the chat's Spec and plan on (`_spec_on`). ToolError where it is not offered,
        or `way` is neither."""
        with self._factory() as session:
            if not self._agree_open(session, ctx):
                raise ToolError(NOT_ASKED.format(tool="agree_first"))
            if args.get("way") == "plan":
                return self._plan_on_card(session, ctx, args.get("plan"), args.get("details"))
            if args.get("way") == "spec":
                return self._spec_on(session, ctx)
        raise ToolError("way: plan or spec")

    def _plan_on_card(self: "AgentRunner", session, ctx: Ctx, plan: object, details: object) -> str:
        """This answer's plan, proposed as a plan turn's is (`_take_plan`), its `details` last under
        `DETAILS` as there: approved or turned down by the same routes. The rest of the answer
        changes nothing (`_plan_holds`)."""
        text = plan.strip() if isinstance(plan, str) else ""
        if not text or len(text) > PLAN_MOST:
            raise ToolError(f"plan: the whole plan, at most {PLAN_MOST} characters")
        more = details.strip() if isinstance(details, str) else ""
        if len(more) > PLAN_MOST:
            raise ToolError(f"details: at most {PLAN_MOST} characters")
        more = more.removeprefix(DETAILS).lstrip()  # (a head the model wrote itself)
        text += f"\n\n{DETAILS}\n\n{more}" if more else ""
        run = session.get_one(Run, ctx.run_id)
        if run.plan and run.plan["status"] != "proposed":
            raise ToolError("the user has decided on this answer's plan already")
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
        """`HELD` for a tool that is none of `reads` in an answer whose plan waits on its card.
        shortcut: a CLI's call sent before agree_first in the same step is made - each reaches
        KOLONİ alone and is run as it comes (`ToolServer._call`), so none is known to be the
        plan's; hold a CLI's changing calls back a moment if that is seen to matter."""
        return HELD if ctx.run_id in self._plan_waits and tool not in reads else None
