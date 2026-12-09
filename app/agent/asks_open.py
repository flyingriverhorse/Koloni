"""A question an agent put to the user from its CLI - `ask_user`, `ask_folder`, `ask_secret` over
its MCP bridge - stays the user's when the CLI lets go of the call: its turn over (live, Codex as
the Orchestrator ended its turn 179 s after asking, KOLONİ closed the question, and its end check
went on with the recipe's rounds the user had been asked about), or the call given up
(`model_session._given_up`). Its wait goes on apart from the call (`held`); the agent's turn waits
for it before any end check (`team_requests.woken`), and the agent is started again with the
answer, as a note. Meanwhile it opens no more work (`refused`). A Stop, the agent's work ending, or
a restart closes it unanswered, and the chat says so (`closed`, `said_on_restart`).
`ask_secret`'s value never travels this way: the note carries the call's result, which names the
variable only (`SECRET_GIVEN`), hidden as every result is (`_run_call`)."""

import asyncio
import contextlib
import json
from collections.abc import Collection
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.db.models import Agent, Message, Run, ToolCall, now
from app.llm.model_client import ToolCallRequest
from app.llm.model_native import QUESTIONS
from app.teams.roles import ORCHESTRATOR
from app.teams.team import quoted

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

# What sets more work going, refused while a question of the agent's waits - a question too.
SPENDS = frozenset({"spawn_agent", "message_agent", "request_work", "discuss"}) | QUESTIONS
STILL_OPEN = (
    "refused: your question to the user is still open - wait for their answer before you start "
    "more work or ask again. End your turn now: you are started again with the answer."
)
CAME_LATER = "The answer to your {name} ({what}) came after your CLI had let go of the call: {said}"
# What the agent reads of a question closed unanswered: never a leave to go on.
UNANSWERED = "interrupted: the user did not answer this question - nothing was decided by it"
CLOSED = "{who}'s question was closed unanswered - nothing was decided by it: {what}"
RESTARTED = (
    "A question was closed unanswered as KOLONİ restarted - nothing was decided by it: {what}"
)
_ASKS = {"ask_user": "question", "ask_folder": "path", "ask_secret": "name"}
# A question call's wait handed on (`held`), by the call's id (unique): its agent's, and it.
_LATER: dict[str, tuple[str, asyncio.Future]] = {}


def what(name: str, arguments: str) -> str:
    """What a question call asked, quoted and cut: its question, folder or variable."""
    with contextlib.suppress(ValueError):
        said = json.loads(arguments)
        if isinstance(said, dict) and (asked := said.get(_ASKS.get(name, ""))):
            return quoted(str(asked)[:300])
    return name


def refused(runner: "AgentRunner", ctx: "Ctx", call_id: str, name: str) -> str | None:
    """`STILL_OPEN`, on the call's record too, for a call of `SPENDS` while a question call of this
    agent's in this turn is open; None otherwise."""
    if name not in SPENDS:
        return None
    with runner._factory() as session:
        open_ = session.scalar(
            select(ToolCall.id)
            .where(ToolCall.run_id == ctx.run_id, ToolCall.agent_id == ctx.agent_id)
            .where(ToolCall.name.in_(QUESTIONS), ToolCall.status.in_(("pending", "running")))
            .where(ToolCall.id != call_id)
            .limit(1)
        )
    if open_ is None:
        return None
    runner._set_call(ctx.cid, call_id, status="denied", result=STILL_OPEN, ended_at=now())
    return STILL_OPEN


async def held(
    runner: "AgentRunner", ctx: "Ctx", call_id: str, request: ToolCallRequest
) -> tuple[str, str]:
    """A question call its CLI made, run apart from the call: where the CLI lets go of it and the
    turn is not being stopped, its wait goes on (`_later`) and nothing of it is closed; on a Stop it
    is closed as `_run_from_cli` closes any call."""
    work = asyncio.ensure_future(runner._run_call(ctx, call_id, request))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        task = runner._tasks.get(ctx.run_id)
        if runner._closing or task is None or task.cancelling() or work.cancelled():
            work.cancel()
            with contextlib.suppress(Exception):
                runner._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})
            with contextlib.suppress(Exception):
                runner._at_work_again(ctx)
            raise
        later = asyncio.ensure_future(_later(runner, ctx, call_id, request, work))
        _LATER[call_id] = (ctx.agent_id, later)
        later.add_done_callback(lambda _done: _LATER.pop(call_id, None))
        runner._answers_out.setdefault(ctx.agent_id, []).append(later)
        raise


def let_go(call_ids: Collection[str] = (), agent_id: str | None = None) -> None:
    """The waits handed on (`held`) of these calls - closed: its CLI failed, its turn stopped - or
    of this agent, whose work is over, end; their questions are closed unanswered."""
    for call_id in [
        one for one, (agent, _) in _LATER.items() if agent == agent_id or one in call_ids
    ]:
        _LATER.pop(call_id)[1].cancel()


async def _later(
    runner: "AgentRunner", ctx: "Ctx", call_id: str, request: ToolCallRequest, work: asyncio.Future
) -> tuple[str, str, str]:
    """The answer to a question its CLI let go of, left for the agent as a note: (who, what it is
    told, the note's id), as `team_requests.woken` reads it. Cancelled - its agent's work over,
    Stop - the question is closed unanswered."""
    try:
        _status, said = await work
    except asyncio.CancelledError:
        work.cancel()
        with contextlib.suppress(Exception):
            runner._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})
        raise
    told = CAME_LATER.format(
        name=request.name, what=what(request.name, request.arguments), said=said
    )
    to = runner._ctxs.get(ctx.agent_id, ctx)
    return "the user", told, runner._send(ctx, to, told, delivered=False, koloni=True)


def closed(session, calls: list[ToolCall]) -> list[str]:
    """The chat's line for each of these question calls closed unanswered."""
    if not calls:
        return []
    names = {
        agent: ORCHESTRATOR if depth == 0 else name
        for agent, name, depth in session.execute(
            select(Agent.id, Agent.name, Agent.depth).where(
                Agent.id.in_([c.agent_id for c in calls])
            )
        )
    }
    return [
        CLOSED.format(who=names.get(c.agent_id) or "An agent", what=what(c.name, c.arguments))
        for c in calls
    ]


def said_on_restart(session_factory) -> None:
    """Before a restart closes them (`recover_interrupted`): a line in each chat for a question call
    still open, which no turn will answer now."""
    with session_factory() as session:
        open_ = session.execute(
            select(ToolCall, Run.conversation_id)
            .join(Run, Run.id == ToolCall.run_id)
            .where(ToolCall.name.in_(QUESTIONS), ToolCall.status.in_(("pending", "running")))
        ).all()
        for call, cid in open_:
            text = RESTARTED.format(what=what(call.name, call.arguments))
            session.add(
                Message(conversation_id=cid, run_id=call.run_id, role="koloni", content=text)
            )
        session.commit()
