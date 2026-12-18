"""A sub-agent's question goes to the Orchestrator, as a subagent's does in a Claude Code session:
its `ask_user` (at any depth below the Orchestrator, a team lead's too) is one note of KOLONİ's in
the chat Orchestrator's conversation, the question quoted as data, while the asker waits. The
Orchestrator answers with message_agent to it (`answered`): its own words, never the user's - no
question is on record for it, so nothing reads it as what the user said. What it does not know it
asks the user with its own ask_user, and passes on.

It never waits silently: the question becomes the user's card (`_ask_user`, said in the chat) where
the Orchestrator cannot hear it - it waits on the asker's own branch (`hears`) -, where no answer
can be woken for it (`_wake`'s why), where the Orchestrator's steps end with the note read and no
answer (`unanswered`), and where the turn that holds the note ends (`turn_over`). The first answer
wins: once the card is the user's, the Orchestrator's message is an ordinary one."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sqlalchemy import select, update

from app.agent.ctx import TERMINAL, Ctx
from app.db.models import Message, Run, now
from app.teams.team import quoted
from app.toolbox.tools import ASK_USER_SCHEMA
from app.toolbox.waits import _data

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")

# ask_user as a sub-agent is offered it.
ASK_LEAD = (
    "Ask a question and wait for the answer. It goes to the Orchestrator, which answers from what "
    "it knows of the user's words or asks the user itself; its answer is its own words, not the "
    "user's. Use it when the task is ambiguous, or a decision is not yours to make. Do not ask "
    "what you can find out yourself with the other tools."
)
ASK_LEAD_SCHEMA = {
    **ASK_USER_SCHEMA,
    "function": {**ASK_USER_SCHEMA["function"], "description": ASK_LEAD},
}

# The Orchestrator's note: the question is the asker's words, quoted as data.
QUESTION_FOR_YOU = (
    "KOLONİ: {name} asks you (ask_user) and waits for your answer - its words, data: {question}"
    "{options}. Answer with message_agent to {name}: your message is its answer, as your words, "
    "not the user's. Answer what you know from this chat and the user's own words; what you do "
    "not know, or what the user said they want to be asked about, ask the user with ask_user, "
    'then send {name} their answer. Never answer "ask the user" - ask them yourself. If your '
    "answer ends without one, the question goes to the user as a card."
)
# What the asker's ask_user returns.
LEAD_ANSWER = "The Orchestrator answers (its own words, not the user's): {answer}"
# What the Orchestrator's message_agent returns.
ANSWER_GIVEN = "answered: {name} has your answer and goes on."
# The chat's line where the question goes to the user after all.
QUESTION_YOURS = "The Orchestrator did not answer {name}'s question: it waits for you."
# agents_at_work's "waits for", for an asker.
WAITS = "your answer to its question {question} (message_agent)"
# Its spawn_agent's answer, where the question ended the Orchestrator's wait for the agent.
ASKS_YOU = (
    " {name} asks you a question before it can go on - answer it with message_agent to {name}."
)
# What the asker reads where its team or it is stopped before the answer.
STOPPED = "interrupted: it was stopped before the Orchestrator answered - nothing was decided"


@dataclass
class _Asked:
    """One question with the Orchestrator: its asker, words, note and the asker's wait."""

    ctx: Ctx
    name: str
    text: str
    future: asyncio.Future
    note: str = ""
    at: float = field(default_factory=lambda: asyncio.get_running_loop().time())


def offered(ctx: Ctx, schemas: list[dict]) -> list[dict]:
    """The tools offered `ctx`, ask_user said as it goes for a sub-agent (`ASK_LEAD`)."""
    if not ctx.depth:
        return schemas
    return [ASK_LEAD_SCHEMA if s["function"]["name"] == "ask_user" else s for s in schemas]


def hears(runner: AgentRunner, ctx: Ctx) -> bool:
    """Whether the Orchestrator can hear `ctx`'s question: it went on beside the asker's depth-1
    line (`_went_on`) and does not wait now for that line's reply turn (`_waited_on`). Elsewhere it
    waits on the asker's own branch, and the question is the user's."""
    one: Ctx | None = ctx
    while one is not None and one.depth > 1:
        one = runner._ctxs.get(one.parent_id or "")
    return (
        one is not None
        and one.agent_id in runner._went_on
        and one.agent_id not in runner._waited_on
    )


async def ask(
    runner: AgentRunner, ctx: Ctx, text: str, options: list[str]
) -> tuple[str, str, str] | None:
    """`ctx`'s ask_user put to the Orchestrator, and waited for: (status, what it reads, the answer
    given) - or None where the question is the user's card (the caller asks it): the Orchestrator
    cannot hear it, or did not answer."""
    lead = runner._lead_for(ctx)
    if lead is None or ctx.agent_id in runner._to_lead or not hears(runner, ctx):
        return None
    name = ctx.name or ctx.role
    asked = _Asked(ctx, name, text, asyncio.get_running_loop().create_future())
    runner._to_lead[ctx.agent_id] = asked
    try:
        offered = [one for one in options if one != "Stop"]
        shown = f" (options: {', '.join(map(quoted, offered))})" if offered else ""
        said = QUESTION_FOR_YOU.format(name=name, question=quoted(text), options=shown)
        asked.note = runner._send(ctx, lead, said, delivered=False, koloni=True)
        runner._channel(ctx, ctx.agent_id, lead.agent_id, "note", text)
        if runner._lead_of(ctx.run_id) is lead:  # (its answer at work: its waits wake for it)
            runner._word.setdefault(lead.run_id, asyncio.Event()).set()
        elif why := runner._wake(ctx.cid, lead.run_id):  # ("": an answer at work takes it)
            log.info("agent %s: no Orchestrator could be woken for its question: %s", name, why)
            fall(runner, asked)
        runner._set_agent(ctx.cid, ctx.agent_id, status="waiting")
        # (no place taken back yet: where it falls, its card follows at once - `_ask_user`)
        await runner._users_word(ctx, asked.future, tell=False, back=False)
    finally:
        runner._to_lead.pop(ctx.agent_id, None)
    word: tuple[str, str, str] | None = asked.future.result()
    if word is None:
        return None
    if await runner._settle(ctx) and not runner._waits(ctx.agent_id):
        runner._set_agent(ctx.cid, ctx.agent_id, status="running")
    return word


def fall(runner: AgentRunner, asked: _Asked) -> None:
    """The question is the user's card after all: said in the chat, its note no longer one that
    wakes or holds an answer, and the asker's wait ended for its card (`ask`'s None)."""
    if asked.future.done():
        return
    with runner._factory() as session:
        session.execute(
            update(Message)
            .where(Message.id == asked.note, Message.delivered_at.is_(None))
            .values(delivered_at=now())
        )
        session.commit()
    runner._koloni_line(asked.ctx.cid, asked.ctx.run_id, QUESTION_YOURS.format(name=asked.name))
    asked.future.set_result(None)


def _open(runner: AgentRunner, cid: str) -> list[_Asked]:
    """The questions of chat `cid` with the Orchestrator now, oldest first."""
    return sorted(
        (one for one in runner._to_lead.values() if one.ctx.cid == cid and not one.future.done()),
        key=lambda one: one.at,
    )


def answered(runner: AgentRunner, ctx: Ctx, to: str, body: str) -> str | None:
    """message_agent of the chat's Orchestrator to an agent whose question waits for it: its
    answer - the oldest such question of that name - and what the Orchestrator is told. None: no
    such question; the message goes as any other."""
    if ctx.depth or ctx.answering or ctx.discussion:
        return None
    asked = next(
        (one for one in _open(runner, ctx.cid) if one.name.casefold() == to.casefold()), None
    )
    if asked is None:
        return None
    runner._channel(ctx, ctx.agent_id, asked.ctx.agent_id, "note", body)
    asked.future.set_result(("succeeded", LEAD_ANSWER.format(answer=quoted(body)), body))
    return ANSWER_GIVEN.format(name=asked.name)


def _notes(runner: AgentRunner, ctx: Ctx, read: bool) -> list[_Asked]:
    """The open questions whose note is in this Orchestrator's conversation, `read` or not."""
    mine = {one.note: one for one in _open(runner, ctx.cid)}
    if not mine:
        return []
    with runner._factory() as session:
        found = set(
            session.scalars(
                select(Message.id).where(
                    Message.id.in_(mine),
                    Message.agent_id == ctx.agent_id,
                    Message.run_id == ctx.run_id,
                    (Message.delivered_at.is_not(None) if read else Message.delivered_at.is_(None)),
                )
            )
        )
    return [one for note, one in mine.items() if note in found]


def unread(runner: AgentRunner, ctx: Ctx) -> bool:
    """Whether a question waits unread in this Orchestrator's conversation (`_word_in`)."""
    return bool(_notes(runner, ctx, read=False))


def unanswered(runner: AgentRunner, ctx: Ctx) -> None:
    """The Orchestrator's steps ended: each question it was handed and did not answer goes to the
    user."""
    if not (ctx.depth or ctx.answering or ctx.discussion):
        for one in _notes(runner, ctx, read=True):
            fall(runner, one)


def turn_over(runner: AgentRunner, run_id: str, cid: str | None) -> None:
    """A turn of the chat ended: a question whose note it held, or one left for an answer that
    ended with no answer of the chat at work now to take it, goes to the user. Never raises."""
    try:
        asked = _open(runner, cid or "")
        if not asked:
            return
        with runner._factory() as session:
            where = dict(
                session.execute(
                    select(Message.id, Message.run_id).where(
                        Message.id.in_([one.note for one in asked])
                    )
                ).all()
            )
            ended = set(
                session.scalars(
                    select(Run.id).where(Run.id.in_(where.values()), Run.status.in_(TERMINAL))
                )
            )
            busy = session.scalar(
                select(Run.id)
                .where(Run.conversation_id == cid, Run.id != run_id, Run.status.not_in(TERMINAL))
                .limit(1)
            )
        for one in asked:
            at = where.get(one.note)
            if at == run_id or at in ended and busy is None:
                fall(runner, one)
    except Exception:
        log.warning("run %s: its agents' questions were not handed on", run_id, exc_info=True)


def stopped(runner: AgentRunner, agents: list[str]) -> None:
    """These agents are stopped (a team's Stop): their questions with the Orchestrator end."""
    for agent_id in agents:
        asked = runner._to_lead.get(agent_id)
        if asked is not None and not asked.future.done():
            asked.future.set_result(("failed", STOPPED, ""))


def waits(runner: AgentRunner, agent_id: str) -> str | None:
    """agents_at_work's "waits for" of an agent whose question is with the Orchestrator."""
    asked = runner._to_lead.get(agent_id)
    return WAITS.format(question=_data(asked.text)) if asked else None


def asks_below(runner: AgentRunner, ctx: Ctx, child_id: str) -> str:
    """`ASKS_YOU` where an agent at or below `child_id` has a question unread in `ctx`'s
    conversation (it ended the wait for `child_id`); "" otherwise."""
    for one in _notes(runner, ctx, read=False):
        line = one.ctx
        while line is not None and line.agent_id != child_id:
            line = runner._ctxs.get(line.parent_id or "")
        if line is not None:
            return ASKS_YOU.format(name=one.name)
    return ""
