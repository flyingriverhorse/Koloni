"""A sub-agent's question goes to the Orchestrator, as a subagent's does in a Claude Code session:
its `ask_user` (at any depth below the Orchestrator) is one note of KOLONİ's in
the chat Orchestrator's conversation, the question quoted as data, while the asker waits. The
Orchestrator answers with message_agent to it (`answered`): its own words, never the user's - no
question is on record for it, so nothing reads it as what the user said. What it does not know it
asks the user with its own ask_user, and passes on. A sub-agent's question never makes a card for
the user: only the Orchestrator's own ask_user asks them.

It never waits silently. A spawn the Orchestrator waits for (`background: false`, a plan turn's, a
CLI's beside it in its own place) is let go by the question (`held`, `one_place`, `_word_first`):
the call says who asks, the report comes later. An
answer over is woken for it (`_wake`), one that ends with an asker that outlives it too
(`turn_over`). Where the Orchestrator waits on the asker's own line where it cannot be let go
(`hears`), the asker is told to ask in its reply, which the Orchestrator reads as it ends
(`IN_REPLY`, `IN_REPLY_LINE`). Where nobody will answer - none can be woken, its steps end twice
with the question read and no answer (one reminder between: `unanswered`), its turn ends with it
(`turn_over`) - the asker is told so and goes on by its own judgement (`NO_ANSWER`), the chat says
it in a line of KOLONİ's (`NO_ANSWER_LINE`), where the user can answer in a message, and a later
answer reads that the question ended (`ENDED`)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import and_, or_, select, update

from app.agent.ctx import TERMINAL, Ctx
from app.agent.push_words import _users_own
from app.db.models import Agent, Message, Question, Run, now
from app.judge import injection
from app.shapes.serialize import message_out
from app.shell.commands import OutputMask
from app.teams.roles import typed_said
from app.teams.team import quoted
from app.toolbox.tools import ASK_USER_SCHEMA, ToolError, parse_arguments
from app.toolbox.waits import _data

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.llm.model_client import ToolCallRequest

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

# The Orchestrator's note: the question is the asker's words, quoted as data. Its head is fixed
# words, never a name: what reads KOLONİ's notes by their head (`push_words.TOLD`) never takes it
# for the user's word, whatever an agent or a role is called.
QUESTION_HEAD = "KOLONİ: a question for you - "
QUESTION_FOR_YOU = (
    QUESTION_HEAD + "{name} asks (ask_user) and waits for your answer - its words, data: "
    "{question}{options}. Answer with message_agent to {name}: your message is its answer, as "
    "your words, not the user's. Answer what you know from this chat and the user's own words; "
    "what you do not know, or what the user said they want to be asked about, ask the user with "
    "ask_user, "
    'then send {name} their answer. Never answer "ask the user" - ask them yourself. If you do '
    "not answer, {name} goes on without an answer."
)
# ...once more, where its steps ended with the question read and no answer (`unanswered`).
REMINDER = (
    QUESTION_HEAD + "{name} still waits for your answer to its question {question}: answer with "
    "message_agent to {name}, or ask the user with ask_user. If you do not answer, {name} goes "
    "on without an answer."
)
# What the asker's ask_user returns.
LEAD_ANSWER = "The Orchestrator answers (its own words, not the user's): {answer}"
# ...where nobody will answer it.
NO_ANSWER = (
    "The Orchestrator did not answer your question. Go on with what you can decide safely and say "
    "in your report what you assumed - or, where you cannot, stop and say in your report what you "
    "need."
)
# ...where the Orchestrator waits for it in a call it cannot be let go of (`hears`): its reply or
# report is where it asks - read the moment it ends, so stopping to ask is first, not guessing.
IN_REPLY = (
    "Your question cannot be answered while you work: the Orchestrator reads your reply as soon as "
    "you end. If this must be decided before you go on, stop here and ask it in "
    "your reply; otherwise go on with what you can decide safely and say what you assumed."
)
# The repeat guard's "answer" for a question asked again that was never answered (`ASKED_AGAIN`).
UNANSWERED = "none - nobody answered it; decide it yourself or report what you need"
# What the Orchestrator's message_agent returns.
ANSWER_GIVEN = "answered: {name} has your answer and goes on."
# The chat's line where a question got no answer: the user may answer it in a message.
NO_ANSWER_LINE = (
    "{name}'s question got no answer from the Orchestrator: {question} - it went on without one."
)
# ...and where it was told to ask in its reply (`IN_REPLY`).
IN_REPLY_LINE = "{name} asked, and was told to ask in its reply: {question}"
# What a later answer reads beside a question that ended with no answer (`_ended`): not one that
# waits. Under the note's fixed head (`QUESTION_HEAD`); ...a restart's (`closed_on_restart`) too.
ENDED = (
    QUESTION_HEAD + "ended: {name}'s question {question} got no answer, and {name} no longer waits "
    "for one. Where it matters, answer the user yourself; message {name} only if it should go on "
    "with new words."
)
RESTART_ENDED = (
    QUESTION_HEAD + "ended: the question above ended when KOLONİ restarted, and nobody waits for "
    "an answer to it. Where it matters, answer the user yourself."
)
SHOWN_MOST = 300  # characters of the question in that line
# agents_at_work's "waits for", for an asker.
WAITS = "your answer to its question {question} (message_agent)"
# Its spawn_agent's answer, where the question ended the Orchestrator's wait for the agent.
ASKS_YOU = (
    " {name} asks you a question before it can go on - answer it with message_agent to {name}. "
    "Its reply or report comes to you as a message once it ends."
)
# message_agent's answer, where a question let go the Orchestrator's wait for the reply.
REPLY_LATER = (
    "A question came while you waited for {name}'s reply: its reply comes to you as a message once "
    "it ends."
)
# What the asker reads where it is stopped before the answer.
STOPPED = "interrupted: it was stopped before the Orchestrator answered - nothing was decided"


@dataclass
class _Asked:
    """One question with the Orchestrator: its asker, words, note (the reminder's, once it is
    reminded) and the asker's wait."""

    ctx: Ctx
    name: str
    text: str
    future: asyncio.Future
    note: str = ""
    at: float = field(default_factory=lambda: asyncio.get_running_loop().time())
    reminded: bool = False
    options: tuple[str, ...] = ()
    ended: bool = False  # (`_ended` said it)
    row: str = ""  # its Talk row (`_channel`)
    first: str = ""  # its first note: where the page reads how it ended (`_mark`)
    answer_row: str | None = None  # the answer's Talk row (`answered`)


def offered(ctx: Ctx, schemas: list[dict]) -> list[dict]:
    """The tools offered `ctx`, ask_user said as it goes for a sub-agent (`ASK_LEAD`)."""
    if not ctx.depth:
        return schemas
    return [ASK_LEAD_SCHEMA if s["function"]["name"] == "ask_user" else s for s in schemas]


def hears(runner: AgentRunner, ctx: Ctx) -> str:
    """Nothing ("") where the Orchestrator can hear `ctx`'s question: it waits now, in a call no
    question lets go of, for no agent on the asker's own line, the asker included (`_waited_on`:
    one a CLI sent on, or an earlier turn's agent gone on with, where its call waits - in the
    Orchestrator's own place, or for an API Orchestrator's go-on -, a spawn it waits for in an
    answer's call, a lead opened beside its CLI's spawn with two CLIs in one place). Else
    what the asker is told at once (`IN_REPLY`): its reply or report is where it asks. A spawn it
    waits for that a question lets go of (`held`, `one_place`) and its API reply turn
    (`reply_turn`) are no such waits."""
    one: Ctx | None = ctx
    while one is not None:
        if one.agent_id in runner._waited_on:
            return IN_REPLY
        one = runner._ctxs.get(one.parent_id or "") if one.depth > 1 else None
    return ""


def waits_on(runner: AgentRunner, ctx: Ctx, child_id: str, waited: bool) -> Callable[[], None]:
    """`_see_through`'s wait of the Orchestrator for `child_id` in its own call (`waited`: no
    question lets it go - `hears`), on record till the returned call ends it."""
    if not waited or ctx.depth:
        return lambda: None
    runner._waited_on.add(child_id)
    return lambda: runner._waited_on.discard(child_id)


def held(runner: AgentRunner, ctx: Ctx, request: ToolCallRequest) -> bool:
    """Whether the Orchestrator's spawn_agent is one it waits for - `background: false`, a plan
    turn's (`best_way_plans`) -, its wait ended by a question alone (`_word_first`)."""
    from app.agent import best_way_plans  # (it imports the runner's package)

    if best_way_plans.of(runner, ctx.run_id):
        return True
    try:
        return parse_arguments(request.arguments).get("background") is False
    except ToolError:
        return False


def opening(runner: AgentRunner, call_id: str) -> asyncio.Future[str]:
    """`_cli_call`'s spawn_agent `call_id`: what it is answered at once (`_opening`), and the call
    put down as one `one_place` reads (not a lead opened beside it: that one is waited for)."""
    told = runner._opening[call_id] = asyncio.get_running_loop().create_future()
    runner._one_place[call_id] = False
    return told


def one_place(runner: AgentRunner, call_id: str) -> bool:
    """Whether the CLI Orchestrator's spawn_agent `call_id` opened a CLI with tools of its own in
    the Orchestrator's own place (`_see_through_told`; taken off once read): one such CLI works
    there at a time, so the Orchestrator waits for it - as for a held spawn, its wait let go by a
    question of its line (`_word_first`). Let go, its MCP call answers and it takes its place back
    while the asker waits on ask_user, away from it (`native_mixin`'s `hold.away`): the place's
    lock still keeps the two from working at once, and each takes in, unreported, what changed
    while it was away. The asker's ask_user answered, it waits for the place till the
    Orchestrator steps away again (its next call of KOLONİ's, its step's end)."""
    return runner._one_place.pop(call_id, False)


async def stop_held(work: asyncio.Future, held: bool) -> bool:
    """`_word_first` stopped: a spawn its opener waits for (`held`) is stopped with it, and its
    stop is waited for - as one in the opener's own call was (its card kept, its row's end said
    before the turn's). Whether it was."""
    if not held:
        return False
    work.cancel()
    # (its own CancelledError is the point; the caller is stopped and raises its own after this)
    with contextlib.suppress(asyncio.CancelledError, Exception):
        await work
    return True


def stopped_with(work: asyncio.Future):
    """An exit for the opener's wait of a held spawn (`_cli_call`): stopped anywhere in it - the
    wait's place given back too, after a question ended `_word_first` - `work` is stopped with it
    (`stop_held`), never left at work with nobody to wait for it."""

    async def _exit(kind, _error, _trace) -> bool:
        if kind is not None and issubclass(kind, asyncio.CancelledError):
            await stop_held(work, True)
        return False

    return _exit


def heard(runner: AgentRunner, ctx: Ctx, held: bool) -> bool:
    """`_word_first`'s end: a question unread (`held`), or any word into the turn (`_word_in`)."""
    return unread(runner, ctx) if held else runner._word_in(ctx)


def _by_id(asked: _Asked) -> str:
    """The asker as message_agent finds it whatever other agent has its name (`_addressed`)."""
    return f"{asked.name} #{asked.ctx.agent_id[:6]}"


def _question(asked: _Asked) -> str:
    """The asker's words as the Orchestrator reads them: quoted, as data - after KOLONİ's note
    where they or its options read like orders (scanned as the user's warning scans them)."""
    words = quoted(asked.text)
    return f"{injection.NOTE} {words}" if injection.scan(_scanned(asked), "agent") else words


def _scanned(asked: _Asked) -> str:
    """What of a question is scanned for orders: its words and its options."""
    return "\n".join([asked.text, *asked.options])


async def ask(runner: AgentRunner, ctx: Ctx, text: str, options: list[str]) -> tuple[str, str, str]:
    """`ctx`'s ask_user put to the Orchestrator, and waited for: (status, what it reads, the answer
    given - "" for none). Never a card: where nobody will answer, the asker is told so (`hears`,
    `no_answer`) - or, the Orchestrator having no message_agent to answer with, to ask in its
    reply."""
    lead, name = runner._lead_for(ctx), ctx.name or ctx.role
    why = NO_ANSWER if lead is None or ctx.agent_id in runner._to_lead else hears(runner, ctx)
    if lead is not None and "message_agent" not in runner._now(lead):
        why = why or IN_REPLY
    offered = tuple(one for one in options if one != "Stop")
    if why or lead is None:
        to = lead.agent_id if lead else None
        _said_unanswered(runner, ctx, name, text, why == IN_REPLY, to, offered)
        return "succeeded", why or NO_ANSWER, ""
    asked = _Asked(ctx, name, text, asyncio.get_running_loop().create_future(), options=offered)
    runner._to_lead[ctx.agent_id] = asked
    try:
        shown = f" (options: {', '.join(map(quoted, offered))})" if offered else ""
        # (an agent's words upward, scanned as its message to the Orchestrator is - `_deliver`)
        runner._orders(lead, "agent", f"a question from {name}", _scanned(asked))
        # (read by a later answer, which may have an agent of that name itself: named by its id)
        whom = name if runner._lead_of(ctx.run_id) is lead else _by_id(asked)
        said = QUESTION_FOR_YOU.format(name=whom, question=_question(asked), options=shown)
        asked.row = runner._channel(ctx, ctx.agent_id, lead.agent_id, "note", text)
        mark = _mark("asked", ctx, text, offered, asked.row)
        asked.note = asked.first = runner._send(
            ctx, lead, said, delivered=False, koloni=True, blocks=mark
        )
        if runner._lead_of(ctx.run_id) is lead:  # (its answer at work: its waits wake for it)
            runner._word.setdefault(lead.run_id, asyncio.Event()).set()
            # Into its CLI's turn too - not where it waits in a call: that is let go, and hands it.
            # shortcut: one its CLI took just before it calls a long wait is read after that wait;
            # look for a question taken and unanswered there if askers are seen to wait on it.
            if not runner._waits(lead.agent_id):
                runner._notes_now(lead)
        elif why := runner._wake(ctx.cid, lead.run_id):  # ("": an answer at work takes it)
            log.info("agent %s: no Orchestrator could be woken for its question: %s", name, why)
            no_answer(runner, asked)
        runner._set_agent(ctx.cid, ctx.agent_id, status="waiting")
        await runner._users_word(ctx, asked.future, tell=False, back=False)
    finally:
        runner._to_lead.pop(ctx.agent_id, None)
        # (answered, its note was read; else - no answer, Stop, the asker gone - no later answer
        # reads it as a question that waits: it reads that it ended)
        with contextlib.suppress(Exception):
            _close(runner, [asked.note])
            done = asked.future.done() and not asked.future.cancelled()
            if done and asked.future.result()[2]:
                _outcome(runner, asked, "answered")  # (its ask_user returns with the answer)
            else:
                _ended(runner, asked)
    word: tuple[str, str, str] = asked.future.result()
    if await runner._settle(ctx) and not runner._waits(ctx.agent_id):
        runner._set_agent(ctx.cid, ctx.agent_id, status="running")
    return word


async def reply_turn(
    runner: AgentRunner, ctx: Ctx, call_id: str, target: Ctx, kind: str, body: str
) -> tuple[str, str]:
    """`_message_turn`'s turn of `target` on its sender's message, waited for. The API
    Orchestrator's wait (`_background_offered`) is let go by a question, as a spawn's it waits for
    (`_word_first`): it is told so, and the reply comes to it later as a message (`_replied`, in
    `_answers_out`: its turn is not over before it), the turn going on as one of its own
    (`_later_work`: Stop ends it). Elsewhere - a CLI's, or an answer turn of one at work - it is
    waited for to its end, and a question in it is told to say what it needs in its reply
    (`IN_REPLY`)."""
    from app.agent import message_modes  # (it imports the runner's package)

    # (an answer turn of one at work is waited for: let go, its old status could take a second)
    if kind != "continue" or not runner._background_offered(ctx):
        return await runner._reply_turn(ctx, target, kind, body)
    work = asyncio.ensure_future(runner._reply_turn(ctx, target, kind, body, let_go=True))
    if not await runner._word_first(ctx, target.agent_id, work, True):
        return await work
    entry = (ctx.agent_id, target.agent_id, ctx.cid, work)
    runner._later_work.setdefault(ctx.run_id, []).append(entry)
    runner._own_work[target.agent_id] = work  # (one Stop ends it alone: `stop_agent`)
    runner._went_on.add(target.agent_id)  # (as `message_modes._turn`'s)
    runner._lend_slot(ctx)

    async def later() -> tuple[str, str, str]:
        try:
            status, result = await work
        except asyncio.CancelledError:
            await message_modes.stopped_alone(runner, target, entry)
            raise  # (its stop said so: nothing to read)
        finally:
            if runner._own_work.get(target.agent_id) is work:
                runner._own_work.pop(target.agent_id, None)
            runner._stop_through(target.agent_id)
            await runner._take_slot_back(runner._ctxs.get(ctx.agent_id, ctx))
        return await message_modes._replied(runner, ctx, call_id, target, status, result)

    (came := asyncio.ensure_future(later())).add_done_callback(message_modes._retrieved)
    runner._answers_out.setdefault(ctx.agent_id, []).append(came)
    asks = asks_below(runner, ctx, target.agent_id)
    return "succeeded", REPLY_LATER.format(name=target.name) + asks


def no_answer(runner: AgentRunner, asked: _Asked) -> None:
    """Nobody will answer the question: its note no longer one that wakes or holds an answer, the
    chat says so (`NO_ANSWER_LINE`), and the asker goes on without one (`NO_ANSWER`)."""
    if asked.future.done():
        return
    _ended(runner, asked)
    _said_unanswered(runner, asked.ctx, asked.name, asked.text)
    asked.future.set_result(("succeeded", NO_ANSWER, ""))


def _said_unanswered(
    runner: AgentRunner,
    ctx: Ctx,
    name: str,
    text: str,
    in_reply: bool = False,
    to: str | None = None,
    options: tuple[str, ...] = (),
) -> None:
    """KOLONİ's line in the chat for a question that got no answer (`in_reply`: told to ask in its
    reply) - the user may answer it in a message. `to`: the Orchestrator it was never put to -
    Talk gets its row, and the line says Talk how it ended (`_mark`); not again where the turn
    has that line already (`_koloni_line` writes it once)."""
    said = (IN_REPLY_LINE if in_reply else NO_ANSWER_LINE).format(
        name=name, question=shown(runner, ctx, text)
    )
    blocks = None
    if to and not _has_line(runner, ctx.run_id, said):
        row = runner._channel(ctx, ctx.agent_id, to, "note", text)
        ended = "in_reply" if in_reply else "unanswered"
        blocks = _mark("line", ctx, text, options, row, outcome=ended)
    runner._koloni_line(ctx.cid, ctx.run_id, said, blocks)


def _has_line(runner: AgentRunner, run_id: str, said: str) -> bool:
    """Whether the turn has KOLONİ's chat line `said` already."""
    with runner._factory() as session:
        return (
            session.scalar(
                select(Message.id)
                .where(Message.run_id == run_id, Message.role == "koloni", Message.content == said)
                .limit(1)
            )
            is not None
        )


def _mark(
    part: str, ctx: Ctx, text: str, options: tuple[str, ...], row: str | None, **more
) -> dict:
    """What the page reads of KOLONİ's note or line of `ctx`'s question (`Message.question`): it
    draws "Coder → Orchestrator: …" in place of the note's words, and Talk says how it went. In
    the note's blocks, which no model is sent."""
    question = {"asker_id": ctx.agent_id, "text": text, "options": list(options), "row": row}
    return {"question": {"part": part, **question, **more}}


def _outcome(runner: AgentRunner, asked: _Asked, outcome: str) -> None:
    """How `asked` ended - "answered", "unanswered" -, on its first note for the page (`_mark`),
    with the answer's Talk row."""
    with runner._factory() as session:
        note = session.get(Message, asked.first) if asked.first else None
        if note is None or note.question is None:
            return
        said = {**note.question, "outcome": outcome, "answer_row": asked.answer_row}
        note.blocks = {**(note.blocks or {}), "question": said}
        session.commit()
        cid, run_id, payload = note.conversation_id, note.run_id, message_out(note)
    runner.bus.emit(cid, run_id, "message.completed", payload)


def shown(runner: AgentRunner, ctx: Ctx, text: str) -> str:
    """A question as KOLONİ's line in the chat quotes it: masked - a secret given on a card this
    turn too -, on one line, cut."""
    said = OutputMask(runner.given_spellings(ctx.run_id)).hide(" ".join(text.split()))
    return quoted(said if len(said) <= SHOWN_MOST else said[: SHOWN_MOST - 1] + "…")


def _ended(runner: AgentRunner, asked: _Asked) -> None:
    """A question that got no answer: its note closed (`_close`) and, once, KOLONİ's note that it
    ended (`ENDED`) put beside it, read - a later answer reads the question as over, not as one
    that waits (`_history_agent_row`)."""
    _close(runner, [asked.note])
    if asked.ended:
        return
    asked.ended = True
    _outcome(runner, asked, "unanswered")
    words = ENDED.format(name=asked.name, question=_question(asked))
    mark = _mark("ended", asked.ctx, asked.text, asked.options, asked.row)
    with runner._factory() as session:
        note = session.get(Message, asked.note)
        if note is None:
            return
        cid, run_id = note.conversation_id, note.run_id  # (where it is now: `_adopt_notes`)
        ended = Message(
            conversation_id=cid,
            run_id=run_id,
            agent_id=note.agent_id,
            role="agent",
            content=words,
            status="complete",
            delivered_at=now(),
            blocks=mark,
        )
        session.add(ended)
        session.commit()
        payload = message_out(ended)
    runner.bus.emit(cid, run_id, "message.created", payload)


def _close(runner: AgentRunner, notes: list[str]) -> None:
    """These question notes are no longer ones that wait: marked read, so no answer is woken for
    them and no later answer takes them up (`_waiting`, `_adopt_notes`)."""
    with runner._factory() as session:
        session.execute(
            update(Message)
            .where(Message.id.in_(notes), Message.delivered_at.is_(None))
            .values(delivered_at=now())
        )
        session.commit()


def closed_on_restart(factory) -> None:
    """A restart: no asker waits any more, so each question still open ends - its note unread, by
    its fixed head and its sender, nobody (KOLONİ), or read, its question's mark with no end
    (`_mark`) -: closed (`_close`), marked as one that got no answer, and KOLONİ's read note that
    it ended (`RESTART_ENDED`) put beside it once a question, as `_ended` puts one."""
    question_of = Message.blocks["question"]
    with factory() as session:
        notes = session.scalars(
            select(Message)
            .where(
                Message.role == "agent",
                Message.from_agent_id.is_(None),
                Message.content.startswith(QUESTION_HEAD),
                or_(
                    Message.delivered_at.is_(None),
                    and_(
                        question_of["part"].as_string() == "asked",
                        question_of["outcome"].as_string().is_(None),
                    ),
                ),
            )
            .order_by(Message.created_at)
        ).all()
        at, ended = now(), set()
        for note in notes:
            note.delivered_at = note.delivered_at or at
            # (the page: it got no answer - `_mark`; on its reminder, where that is the one open)
            question = note.question
            if question is not None:
                note.blocks = {
                    **(note.blocks or {}),
                    "question": {**question, "outcome": "unanswered"},
                }
            # (its read note and its unread reminder: one question, one end)
            if (one := (question or {}).get("row") or note.id) in ended:
                continue
            ended.add(one)
            session.add(
                Message(
                    conversation_id=note.conversation_id,
                    run_id=note.run_id,
                    agent_id=note.agent_id,
                    role="agent",
                    content=RESTART_ENDED,
                    status="complete",
                    delivered_at=at,
                    blocks={"question": {**question, "part": "ended"}} if question else None,
                )
            )
        session.commit()


def _open(runner: AgentRunner, cid: str) -> list[_Asked]:
    """The questions of chat `cid` with the Orchestrator now, oldest first."""
    return sorted(
        (one for one in runner._to_lead.values() if one.ctx.cid == cid and not one.future.done()),
        key=lambda one: one.at,
    )


def answered(
    runner: AgentRunner,
    ctx: Ctx,
    to: str,
    body: str,
    files: list | None = None,
    addressed: str | None = None,
    mine: bool = False,
) -> str | None:
    """message_agent of the chat's Orchestrator to an agent whose question it has read (its note
    delivered to it): its answer - the oldest such question of that name -, with the files it
    hands on, and what the Orchestrator is told. `mine`: this answer has an agent of that name
    itself, so that one of an earlier answer is meant by its id alone. None: no such question; the
    message goes as any other."""
    if ctx.depth or ctx.answering or ctx.discussion:
        return None
    asked = next(
        (
            one
            for one in _notes(runner, ctx, read=True)
            if one.ctx.agent_id == addressed
            or (one.name.casefold() == to.casefold() and (one.ctx.run_id == ctx.run_id or not mine))
        ),
        None,
    )
    if asked is None:
        return None
    runner._hand_files(ctx, files or [], asked.ctx.agent_id)
    asked.answer_row = runner._channel(ctx, ctx.agent_id, asked.ctx.agent_id, "note", body)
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
    """The Orchestrator's steps ended: each question it was handed and did not answer is put to it
    once more (`REMINDER`, unread: its loop takes a step more for it - `_word_in`); one it was
    reminded of already gets no answer (`no_answer`). Not while a question of its own waits on the
    user's card in this answer (`_asking`): it is doing what the reminder asks."""
    if ctx.depth or ctx.answering or ctx.discussion:
        return
    notes = _notes(runner, ctx, read=True)
    if not notes or _asking(runner, ctx):
        return
    for one in notes:
        if one.reminded:
            no_answer(runner, one)
            continue
        whom = one.name if one.ctx.run_id == ctx.run_id else _by_id(one)
        said = REMINDER.format(name=whom, question=_question(one))
        mark = _mark("reminder", one.ctx, one.text, one.options, one.row)
        one.note = runner._send(ctx, ctx, said, delivered=False, koloni=True, blocks=mark)
        one.reminded = True


def _asking(runner: AgentRunner, ctx: Ctx) -> bool:
    """Whether the Orchestrator's own ask_user waits on the user's card in this answer - its wait
    still live (`_answers`: a wait cancelled, its CLI failed, leaves the row pending till the
    answer ends), never KOLONİ's own card (`leave`). G99 (live): a CLI's let go of while the card
    waited, the reminder came, and it asked the user again - a second card of the same question."""
    with runner._factory() as session:
        pending = session.scalars(
            select(Question.id).where(
                Question.run_id == ctx.run_id,
                Question.agent_id == ctx.agent_id,
                Question.status == "pending",
                Question.leave.is_(False),
            )
        ).all()
    return any(
        (wait := runner._answers.get(one)) is not None and not wait.done() for one in pending
    )


def turn_over(runner: AgentRunner, run_id: str, cid: str | None) -> None:
    """A turn of the chat ended: a question whose note it held, or one left for an answer that
    ended with no answer of the chat at work now to take it, gets no answer - but one of an asker
    that outlives the completed answer, its note unread, is left for an answer woken for it
    (`_left_for_later`), as had it asked a moment later. Never raises."""
    try:
        asked = _open(runner, cid or "")
        if not asked:
            return
        with runner._factory() as session:
            notes = session.execute(
                select(Message.id, Message.run_id, Message.delivered_at).where(
                    Message.id.in_([one.note for one in asked])
                )
            ).all()
            where = {note: at for note, at, _read in notes}
            unread = {note for note, _at, read in notes if read is None}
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
            completed = session.scalar(select(Run.status).where(Run.id == run_id)) == "completed"
        for one in asked:
            at = where.get(one.note)
            if (
                at == run_id
                and completed
                and one.note in unread
                and runner._lives_on(one.ctx.agent_id)
                and _left_for_later(runner, one, run_id)
            ):
                continue
            if at == run_id or at in ended and busy is None:
                no_answer(runner, one)
    except Exception:
        log.warning("run %s: its agents' questions were not ended", run_id, exc_info=True)


def _left_for_later(runner: AgentRunner, asked: _Asked, run_id: str) -> bool:
    """`turn_over`'s, for an asker that outlives the answer that ended with its question unread:
    its note left for the next answer as a report left after the end is - stamped now: one written
    before the turn's end wakes nothing (`living_mixin._waiting`) - and an answer woken for it
    (`_wake`). Whether one was, or one at work takes it ("")."""
    with runner._factory() as session:
        session.execute(update(Message).where(Message.id == asked.note).values(created_at=now()))
        session.commit()
    why = runner._wake(asked.ctx.cid, run_id)
    if why:
        log.info("agent %s: no Orchestrator could be woken for its question: %s", asked.name, why)
    return not why


def stopped(runner: AgentRunner, agents: list[str]) -> None:
    """These agents are stopped (`_halt`): their questions with the Orchestrator end."""
    for agent_id in agents:
        asked = runner._to_lead.get(agent_id)
        if asked is not None and not asked.future.done():
            asked.future.set_result(("failed", STOPPED, ""))


def waits(runner: AgentRunner, agent_id: str) -> str | None:
    """agents_at_work's "waits for" of an agent whose question is with the Orchestrator."""
    asked = runner._to_lead.get(agent_id)
    return WAITS.format(question=_data(asked.text)) if asked else None


def told_now(runner: AgentRunner, ctx: Ctx, child_id: str, told: str) -> str:
    """`_cli_call`'s answer where its wait for `child_id` ended: what it was told as it began, and
    who asks (`asks_below`)."""
    return told + asks_below(runner, ctx, child_id)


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


def answers_at(session, runs: list[str]) -> list[tuple[datetime | None, str]]:
    """G115: the user's own answers to the Orchestrator's own questions in turns `runs` (an answer's
    chain), as the push question reads them (`push_words._users_own`), each with when they gave it:
    what they chose or typed - never the question, which the model wrote, an answer that went on
    unanswered, a sub-agent's question or one the Orchestrator answered for them (`lead_why`), nor
    what they pasted of one (`typed_said`, as of a message)."""
    found = session.execute(
        select(Question.answered_at, Question.answer, Question.pasted)
        .join(Agent, Agent.id == Question.agent_id)
        .where(
            Question.run_id.in_(runs),
            Question.answer.is_not(None),
            Question.lead_why.is_(None),
            _users_own(),
        )
    )
    return [(at, typed_said(one, pasted or [])) for at, one, pasted in found if one]
