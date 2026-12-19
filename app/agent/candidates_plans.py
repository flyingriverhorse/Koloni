"""The user's candidates with Plan first on (0.2.0): a `/candidates` message in a chat that plans
first is a plan turn (`Run.plan_turn`) whose Orchestrator may open agents (`opens`) - its
candidates, each answering with a plan (`chat_candidates`). Nothing of the project, its git or
`.koloni/` changes in that turn: every agent of it may call only an allow-list (`allowed`) - a
candidate the plan turn's tools and its own reads, the Orchestrator those and the tools that open,
see, answer and stop agents (never one of an earlier message: `_message_unknown`); every other
tool is refused before it runs (`refuses`, in `_refuse_call`) and never offered (`offered`), a
tool added later too; a candidate may read the web too (`WEB_READS`). No MCP server of KOLONİ's.
A CLI at work with tools of its own is held to reading as a read-only role is on it - its own
tools asked of KOLONİ (`_approve`), not through `refuses` -, and one KOLONİ cannot hold so is no
candidate (`held`). The Orchestrator's own answer is the turn's plan, which waits for the user's
approval as any plan's does (`_take_plan`)."""

from dataclasses import replace
from typing import TYPE_CHECKING

from app.teams.team import reads_only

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
    "{provider} cannot be held to reading as a plan's candidate: its own tools neither ask KOLONİ "
    "first nor start read-only. Open this candidate on another provider with spawn_agent's "
    "provider - a model of KOLONİ's own tools, or Claude Code, Codex, GitHub Copilot CLI or agy"
)
NOT_FOR_PLAN = "{tool} is not available: a candidate that writes a plan only reads"
NOT_IN_PLANS = (
    "{tool} is not available: this turn plans - nothing changes before the user approves its plan"
)
# ...message_agent to an agent of an earlier message, at work or gone on with: its run is not this
# turn's, so the allow-list does not hold it (`_message`, `_message_unknown`).
EARLIER_AGENT = (
    "message_agent to {name} is not available: {name} is an agent of an earlier message, and a "
    "turn that plans changes nothing before the user approves its plan - tell it after the plan"
)
# The turn's allow-list (`allowed`). Every agent's own reads, no role's: what a call of its own
# printed (show, recall_output) and the files the user's message brought (read_attachment).
OWN_READS = ("show", "recall_output", "read_attachment")
# Besides, for the Orchestrator: opening its candidates, seeing, answering and stopping them.
OPENS = ("spawn_agent", "stop_agent", "agents_at_work", "message_agent")
# And for a candidate whose role has them: the web tools that only read (never http_request: it
# can POST). Each keeps its own cards and rules, as for any agent.
WEB_READS = ("web_search", "read_page")


def lead_tools(runner: "AgentRunner", run_id: str, tools: list[str]) -> list[str]:
    """A plan turn's Orchestrator's tools (`_lead_tools`, as the turn begins): the plan turn's
    (`PLAN_TOOLS`) - and spawn_agent where its message asked for candidates (`chat_candidates`),
    the one way a plan turn opens agents: such a turn is kept (`of`), with message_agent to answer
    a candidate's question (`lead_questions`). Its web reads too (`WEB_READS`), never offered it
    nor called (`allowed`). A candidate's tools are its role's within the plan turn's reads
    (`_caps`), so it may read the web where its role has them."""
    from app.agent import PLAN_TOOLS, chat_candidates  # (it imports this module)

    opens = chat_candidates.of_run(runner, run_id) is not None and "spawn_agent" in tools
    if opens:
        runner.__dict__.setdefault("_plans_turns", set()).add(run_id)
    # (message_agent: a candidate's question - its ask_user - is the Orchestrator's to answer)
    kept = ("spawn_agent", "message_agent", *WEB_READS) if opens else ()
    return [tool for tool in tools if tool in PLAN_TOOLS or tool in kept]


def of(runner: "AgentRunner", run_id: str) -> bool:
    """Whether `run_id` is a plan turn that opens the user's candidates (`lead_tools`), till it is
    over (`forget`)."""
    return run_id in runner.__dict__.get("_plans_turns", ())


def forget(runner: "AgentRunner", run_id: str) -> None:
    """The turn is over (`_forget_turn`)."""
    runner.__dict__.get("_plans_turns", set()).discard(run_id)


def allowed(runner: "AgentRunner", ctx: "Ctx") -> tuple[str, ...] | None:
    """The tools an agent of a turn of plans' candidates may call - an allow-list, so a tool added
    to KOLONİ later is refused here until it is put on it: a candidate the plan turn's
    (`PLAN_TOOLS`), its own reads (`OWN_READS`) and the web's (`WEB_READS`); the Orchestrator the
    first two and `OPENS`. None: no such turn."""
    from app.agent import PLAN_TOOLS  # (it imports this module)

    if not of(runner, ctx.run_id):
        return None
    reads = (*PLAN_TOOLS, *OWN_READS)
    return (*reads, *OPENS) if ctx.depth == 0 else (*reads, *WEB_READS)


def offered(runner: "AgentRunner", ctx: "Ctx", schemas: list[dict]) -> list[dict]:
    """The tool schemas an agent is offered, as `_offered` built them - in a turn of plans'
    candidates, only those of its allow-list (`allowed`)."""
    tools = allowed(runner, ctx)
    return schemas if tools is None else [s for s in schemas if s["function"]["name"] in tools]


def _unheld(runner: "AgentRunner", child: "Ctx", provider, tools: tuple[str, ...]) -> bool:
    """Whether the candidate's CLI cannot be held to reading with `tools`. A CLI at work with tools
    of its own (`_cannot_be_held`) is held as a read-only role is on it: started read-only
    (`team.reads_only`: Codex's sandbox, Copilot's view tool, agy reading), or asking KOLONİ before
    each tool of its own (`asks`: Claude Code, native agy) - its writes and commands then refused
    by the role it has here (`_approve`), which writes nothing and runs nothing. Fails closed for a
    client that is no such CLI (only its provider says so) or one that does neither."""
    from app.agent.cards import _unasked  # (as `_native_refused` reads a CLI)

    model = child.model
    if not runner._cannot_be_held(model, provider):
        return False
    return not getattr(model, "native", False) or _unasked(model) and not reads_only(model, tools)


def held(runner: "AgentRunner", child: "Ctx") -> tuple["Ctx", str | None]:
    """A sub-agent as it starts in a turn of plans' candidates: no MCP server of KOLONİ's, the plan
    turn's tools alone (`PLAN_TOOLS`) and the web's that read (`WEB_READS`), where its role has
    them, told it writes a plan (`TOLD`) - on a CLI that works with tools of its own, held to
    reading as a read-only role is (`_unheld`). Or why it cannot start: a CLI KOLONİ cannot hold
    so - said with where to open it instead (`CLI_CANNOT`). Any other turn: as it is.
    Such a CLI's own tools are not asked through `refuses` but by `_approve`, as for any role that
    may not both write and run: one KOLONİ does not know - a tool of the user's own Claude Code
    setup's MCP servers among them, never KOLONİ's own (`koloni_tool`) - is refused in words, at
    every level (`_approve_read`)."""
    from app.agent import PLAN_TOOLS  # (it imports this module)
    from app.db.models import Provider

    if not of(runner, child.run_id):
        return child, None
    with runner._factory() as session:
        provider = session.get(Provider, child.provider_id or "")
    tools = tuple(tool for tool in child.tools if tool in (*PLAN_TOOLS, *WEB_READS))
    if _unheld(runner, child, provider, tools):
        return child, CLI_CANNOT.format(provider=child.provider or "its CLI")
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
