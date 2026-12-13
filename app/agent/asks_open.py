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
import logging
from collections.abc import Collection
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.db.models import Agent, Message, Question, Run, ToolCall, WebRequest, now
from app.llm.model_client import ToolCallRequest
from app.llm.model_session import LET_GO, LET_GONE, QUESTIONS
from app.teams.roles import LOOKUP, ORCHESTRATOR
from app.teams.team import quoted
from app.toolbox import web

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

log = logging.getLogger("app.agent")

# What is run apart from its CLI's call: a question, and a read that may wait on the user's card
# for a place outside (`_ask_outside`), and a web read on its card (`_web_card`) - kept only while
# it does. Never a write's, a command's or an http_request's card: a late yes must not act for a
# turn that is over.
HELD = LET_GO
# What an agent may still call while a question of its own waits for the user: it only reads.
# Anything else - a write, a note for its agents, a command, a check, a role, an agent, a request
# of a model, another question - is refused, a tool added later too.
WHILE_ASKED = frozenset(
    {
        *("list_dir", "read_file", "search", "recall", "recall_output", LOOKUP, "use_skill"),
        *("read_notes", "read_status", "read_backlog", "read_shared"),
        "agents_at_work",
    }
)
# ...and of a CLI's own tools (its leave is asked of `_approve`).
CLI_READS = frozenset({"Read", "Glob", "Grep", "LS", "NotebookRead"})
STILL_OPEN = (
    "refused: the user has yet to answer you (your question, or the card of your call) - wait for "
    "their answer before you start more work or ask again. End your turn now: you are started "
    "again with the answer."
)
# (Its result below it, as a tool's result is: a file's text is data, never words of KOLONİ's.)
CAME_LATER = "Your {name} call ({what}) was answered after your CLI had let go of it. Its result:"
# What the agent reads of a question closed unanswered: never a leave to go on.
UNANSWERED = "interrupted: the user did not answer this question - nothing was decided by it"
CLOSED = "{who}'s question was closed unanswered - nothing was decided by it: {what}"
# ...where the user had answered and its agent had not read it yet.
UNREAD = "{who}'s question was answered, but its work ended before it read the answer: {what}"
RESTARTED = (
    "A question was closed unanswered as KOLONİ restarted - nothing was decided by it: {what}"
)
RESTARTED_UNREAD = "A question was answered, but KOLONİ restarted before its agent read it: {what}"
_ASKS = {"ask_user": "question", "ask_folder": "path", "ask_secret": "name", "read_file": "path"}
_ASKS |= {"list_dir": "path", "read_page": "url", "web_search": "query"}
# shortcut: the note rides on the next result of a call of the agent's - one that runs beside the
# question without the tool server's turn (a spawn_agent its opener waits for) and ends after the
# answer, once its CLI's turn is over, hands it to a CLI that is gone, and no restart follows; mark
# such a note unread again when its step says it outran a call, if that is ever seen.
# A question call's wait handed on (`held`), by the call's id (unique): its agent's, and it.
_LATER: dict[str, tuple[str, asyncio.Future]] = {}
# The notes that carried such an answer, by id (unique).
# shortcut: kept for KOLONİ's life, one per answer that came late; drop read ones if ever felt.
_NOTES: set[str] = set()


def what(name: str, arguments: str) -> str:
    """What a question call asked, quoted and cut: its question, folder or variable."""
    with contextlib.suppress(ValueError):
        said = json.loads(arguments)
        if isinstance(said, dict) and (asked := said.get(_ASKS.get(name, ""))):
            # (an address as its card's row keeps it: a key in its query hidden)
            asked = web.kept_url(str(asked)) if name == "read_page" else asked
            return quoted(str(asked)[:300])
    return name


def waits(runner: "AgentRunner", ctx: "Ctx", but: str = "") -> bool:
    """Whether a question call of this agent's in this turn (but `but`) is open, or a read's
    card it let go of."""
    if any(agent == ctx.agent_id and one != but for one, (agent, _) in _LATER.items()):
        return True
    with runner._factory() as session:
        return (
            session.scalar(
                select(ToolCall.id)
                .where(ToolCall.run_id == ctx.run_id, ToolCall.agent_id == ctx.agent_id)
                .where(ToolCall.name.in_(QUESTIONS), ToolCall.status.in_(("pending", "running")))
                .where(ToolCall.id != but)
                .limit(1)
            )
            is not None
        )


def refused(runner: "AgentRunner", ctx: "Ctx", call_id: str, name: str) -> str | None:
    """`STILL_OPEN`, on the call's record too, for any call but one of `WHILE_ASKED` while a
    question call of this agent's in this turn is open; None otherwise."""
    if name in WHILE_ASKED or not waits(runner, ctx, call_id):
        return None
    runner._set_call(ctx.cid, call_id, status="denied", result=STILL_OPEN, ended_at=now())
    return STILL_OPEN


async def held(
    runner: "AgentRunner", ctx: "Ctx", call_id: str, request: ToolCallRequest
) -> tuple[str, str]:
    """A question or read call its CLI made, run apart from the call: where the CLI lets go of it
    while it waits on the user and the turn is not being stopped, its wait goes on (`_later`) and
    nothing of it is closed; else it is closed as `_run_from_cli` closes any call."""
    work = asyncio.ensure_future(runner._run_call(ctx, call_id, request))
    gone, taken, _claimed = LET_GONE.get() or (None, None, None)  # (`ToolServer._apart`)
    try:
        if gone is None:
            return await asyncio.shield(work)
        letting = asyncio.ensure_future(gone.wait())
        try:
            await asyncio.wait({work, letting}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            letting.cancel()
        if not gone.is_set():
            return work.result()
        raise asyncio.CancelledError  # (let go of: decided below, as a cancelled call is)
    except asyncio.CancelledError:
        try:
            _let_go_of(runner, ctx, call_id, request, work)
        finally:
            if taken is not None:
                taken.set()
        raise


def _let_go_of(
    runner: "AgentRunner", ctx: "Ctx", call_id: str, request: ToolCallRequest, work: asyncio.Future
) -> None:
    """`held`: a call its CLI let go of - handed on where it waits on the user and the turn is not
    being stopped, else closed as `_run_from_cli` closes any call."""
    task = runner._tasks.get(ctx.run_id)
    asks = not (ctx.answering or ctx.discussion) and (
        request.name in QUESTIONS
        or runner.asks_outside(call_id)  # (a read: on its card)
        or _web_card(runner, call_id)
    )
    # (one that outlives its answer has no turn at work: its own work is what stops)
    stopping = (task is None or task.cancelling()) and not runner._lives_on(ctx.agent_id)
    if not asks or runner._closing or stopping or work.cancelled():
        work.cancel()
        with contextlib.suppress(Exception):
            runner._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})
        with contextlib.suppress(Exception):
            runner._at_work_again(ctx)
        return
    later = asyncio.ensure_future(_later(runner, ctx, call_id, request, work))
    _LATER[call_id] = (ctx.agent_id, later)
    later.add_done_callback(lambda _done: _LATER.pop(call_id, None))
    runner._answers_out.setdefault(ctx.agent_id, []).append(later)


def _web_card(runner: "AgentRunner", call_id: str) -> bool:
    """Whether this call's web card (`_ask_web`) waits for the user."""
    with runner._factory() as session:
        return (
            session.scalar(
                select(WebRequest.id)
                .where(WebRequest.tool_call_id == call_id, WebRequest.status == "proposed")
                .limit(1)
            )
            is not None
        )


def claim() -> None:
    """Said first as an agent of KOLONİ's takes a call of its CLI: one of `LET_GO` its CLI lets go
    of is then decided by `held`, not cut with the call (`ToolServer._apart`).
    shortcut: a call let go of before its agent's first step took it is cut, as ever - a loop's turn
    at most; hand it on there too if one is ever seen lost."""
    if (let := LET_GONE.get()) is not None:
        let[2].set()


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
    except BaseException as exc:  # (Stop, its work over - or a bug: never a call left running)
        work.cancel()
        if not isinstance(exc, asyncio.CancelledError):
            log.warning("agent %s: its question %s failed: %r", ctx.agent_id, call_id, exc)
        with contextlib.suppress(Exception):
            runner._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})
        raise
    told = CAME_LATER.format(name=request.name, what=what(request.name, request.arguments))
    # (A read's result holds names and text from outside: framed as data, as a fetched page is.)
    said = said if request.name in QUESTIONS else web.framed(said, f"result of your {request.name}")
    told = f"{told}\n\n{said}"
    note = runner._send(
        ctx, runner._ctxs.get(ctx.agent_id, ctx), told, delivered=False, koloni=True
    )
    _NOTES.add(note)
    return "the user", told, note


def only_answers(runner: "AgentRunner", ctx: "Ctx") -> bool:
    """Whether all that waits unread for this agent is the answer to its questions (`_later`)."""
    with runner._factory() as session:
        unread = session.scalars(
            select(Message.id).where(
                Message.agent_id == ctx.agent_id,
                Message.run_id == ctx.run_id,
                Message.role == "agent",
                Message.delivered_at.is_(None),
            )
        ).all()
    return bool(unread) and set(unread) <= _NOTES


def heard(session, calls: list[ToolCall]) -> set[str]:
    """Of these open question calls, those the user had answered: their agent had not read it yet
    (a card's call is "running" from the user's word on; an ask_user's, its question's record)."""
    asked = [c.id for c in calls if c.name == "ask_user"]
    answered = session.scalars(
        select(Question.tool_call_id).where(
            Question.tool_call_id.in_(asked), Question.status == "answered"
        )
    )
    others = {c.id for c in calls if c.name in QUESTIONS - {"ask_user"} and c.status == "running"}
    return {*answered, *others}


def closed(session, calls: list[ToolCall], answered: set[str]) -> list[str]:
    """The chat's line for each of these question calls closed, `answered` ones unread."""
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
        (UNREAD if c.id in answered else CLOSED).format(
            who=names.get(c.agent_id) or "An agent", what=what(c.name, c.arguments)
        )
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
        answered = heard(session, [call for call, _cid in open_])
        for call, cid in open_:
            said = RESTARTED_UNREAD if call.id in answered else RESTARTED
            text = said.format(what=what(call.name, call.arguments))
            session.add(
                Message(conversation_id=cid, run_id=call.run_id, role="koloni", content=text)
            )
        session.commit()
