"""The user's candidates with Plan first on (0.2.0): a `/candidates` message in a chat that plans
first is a plan turn (`Run.plan_turn`) whose Orchestrator may open agents (`opens`) - its
candidates, each answering with a plan (`chat_candidates`). Nothing of the project, its git or
`.koloni/` changes in that turn: every agent of it may call only an allow-list (`allowed`) - a
candidate the plan turn's tools and its own reads, the Orchestrator those and the tools that open,
see and stop agents; every other tool is refused before it runs (`refuses`, in `_refuse_call`) and
never offered (`offered`), a tool added later too. No MCP server; a CLI KOLONİ cannot hold to
reading is no candidate (`held`). The Orchestrator's own answer is the turn's plan, which waits
for the user's approval as any plan's does (`_take_plan`)."""

from dataclasses import replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

# What a plan's candidate is told before its first step.
TOLD = (
    "KOLONİ: you are one of the user's candidates, and Plan first is on: write a plan only. Read "
    "and search the project as much as you need, but change nothing - you have no tool that "
    "writes or runs. Answer with your plan: the steps in order, the files that will change, and "
    "the risks. The Orchestrator reads each candidate's plan and proposes one to the user."
)
CLI_CANNOT = (
    "{provider} cannot write a candidate's plan: it works with tools of its own, which KOLONİ "
    "cannot hold to reading - a candidate that writes a plan runs on a model KOLONİ's own tools "
    "hold"
)
NOT_FOR_PLAN = "{tool} is not available: a candidate that writes a plan only reads"
NOT_IN_PLANS = (
    "{tool} is not available: this turn plans - nothing changes before the user approves its plan"
)
# The turn's allow-list (`allowed`). Every agent's own reads, no role's: what a call of its own
# printed (show, recall_output) and the files the user's message brought (read_attachment).
OWN_READS = ("show", "recall_output", "read_attachment")
# Besides, for the Orchestrator: opening its candidates, seeing and stopping them.
OPENS = ("spawn_agent", "stop_agent", "agents_at_work")


def lead_tools(runner: "AgentRunner", run_id: str, tools: list[str]) -> list[str]:
    """A plan turn's Orchestrator's tools (`_lead_tools`, as the turn begins): the plan turn's
    (`PLAN_TOOLS`) - and spawn_agent where its message asked for candidates (`chat_candidates`),
    the one way a plan turn opens agents: such a turn is kept (`of`)."""
    from app.agent import PLAN_TOOLS, chat_candidates  # (it imports this module)

    opens = chat_candidates.of_run(runner, run_id) is not None and "spawn_agent" in tools
    if opens:
        runner.__dict__.setdefault("_plans_turns", set()).add(run_id)
    return [tool for tool in tools if tool in PLAN_TOOLS or (opens and tool == "spawn_agent")]


def of(runner: "AgentRunner", run_id: str) -> bool:
    """Whether `run_id` is a plan turn that opens the user's candidates (`lead_tools`), till it is
    over (`forget`)."""
    return run_id in runner.__dict__.get("_plans_turns", ())


def forget(runner: "AgentRunner", run_id: str) -> None:
    """The turn is over (`_forget_turn`)."""
    runner.__dict__.get("_plans_turns", set()).discard(run_id)


def users_only(_runner: "AgentRunner", _run_id: str) -> bool:
    """Whether a card is a plans' pick card: none is made since 0.2.0.
    shortcut: kept for `candidates_pick.card`'s clause (slice T4's file); T4 drops both."""
    return False


def allowed(runner: "AgentRunner", ctx: "Ctx") -> tuple[str, ...] | None:
    """The tools an agent of a turn of plans' candidates may call - an allow-list, so a tool added
    to KOLONİ later is refused here until it is put on it: a candidate the plan turn's
    (`PLAN_TOOLS`) and its own reads (`OWN_READS`); the Orchestrator those and `OPENS`. None: no
    such turn."""
    from app.agent import PLAN_TOOLS  # (it imports this module)

    if not of(runner, ctx.run_id):
        return None
    reads = (*PLAN_TOOLS, *OWN_READS)
    return (*reads, *OPENS) if ctx.depth == 0 else reads


def offered(runner: "AgentRunner", ctx: "Ctx", schemas: list[dict]) -> list[dict]:
    """The tool schemas an agent is offered, as `_offered` built them - in a turn of plans'
    candidates, only those of its allow-list (`allowed`)."""
    tools = allowed(runner, ctx)
    return schemas if tools is None else [s for s in schemas if s["function"]["name"] in tools]


def held(runner: "AgentRunner", child: "Ctx") -> tuple["Ctx", str | None]:
    """A sub-agent as it starts in a turn of plans' candidates: no MCP server, the plan turn's
    tools alone (`PLAN_TOOLS`), told it writes a plan (`TOLD`) - or why it cannot start: a CLI
    that works with tools of its own, which KOLONİ cannot hold to reading (`_cannot_be_held`: its
    own tools are never asked through `refuses`) - fails closed. Any other turn: as it is."""
    from app.agent import PLAN_TOOLS  # (it imports this module)
    from app.db.models import Provider

    if not of(runner, child.run_id):
        return child, None
    with runner._factory() as session:
        provider = session.get(Provider, child.provider_id or "")
    if runner._cannot_be_held(child.model, provider):
        return child, CLI_CANNOT.format(provider=child.provider or "its CLI")
    tools = tuple(tool for tool in child.tools if tool in PLAN_TOOLS)
    child = runner._ctxs[child.agent_id] = replace(child, tools=tools, mcp=())
    runner._set_agent(child.cid, child.agent_id, mcp=[])
    runner._nudge(child, TOLD)
    return child, None


def refuses(runner: "AgentRunner", ctx: "Ctx", tool: str) -> str | None:
    """Why an agent of a turn of plans' candidates may not call `tool` - any not on its
    allow-list (`allowed`), whatever it was offered or its role holds: checked first thing in
    `_refuse_call`, before anything is asked, run or dispatched (git, a team's shared notes, MCP).
    None: it may, or it is no such turn."""
    tools = allowed(runner, ctx)
    if tools is None or tool in tools:
        return None
    return (NOT_FOR_PLAN if ctx.depth else NOT_IN_PLANS).format(tool=tool)
