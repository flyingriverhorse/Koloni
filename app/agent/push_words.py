"""What of the user's words the day's push question reads (0.1.14, `JudgeMixin._push_leave`) - facts
of who typed which characters, read from the records; what they mean is the question's.

`typed_words`: the user's messages of this chat as they typed them (`Message.typed`, written for
each message the app's own page sends: the whole message, or - where the page wrote it around
their words, Fix it - those words alone), each line that holds a character the page marked as
pasted taken out (`Message.pasted`, `push_ask.cut`). A row with no `typed`, or not marked, is not
quotable; nor is a message of a turn that has not started (a queued one). `timeline`: all their
words in this chat, oldest first, as the question shows them - those typed lines, which may ask,
and the words that can only take an ask back, never make one: such a row's message, the lines they
pasted into, their answers to questions, their words to an agent at work - each where it came."""

import hashlib
import json

from sqlalchemy import literal_column, or_, select

from app import judge
from app.db.models import Message, Question, Run
from app.judge import push_ask
from app.llm import raw

# How a turn ended where its words are no leave (`judge_mixin.NO_LEAVE`, kept here as it is).
NO_LEAVE = ("failed", "cancelled", "interrupted")
# The user's words told while agents work begin so - to an agent, to the Orchestrator of one, or
# about one (`questions_mixin.USER_TOLD`, `LEAD_TOLD`, `words.LEAD_TOLD_ABOUT`: KOLONİ's own notes
# of them, kept equal by tests/test_push_leave.py).
TOLD = (
    "The user tells you while you work - their own word: ",
    "KOLONİ: the user told ",
    "KOLONİ: the user's word to you about ",
)


def _rows(session, cid: str) -> list:
    """The user's own messages in chat `cid`, newest first, at most `judge.MOST_MESSAGES`: those
    whose turn the app's own page started (`Run.by_user`) and has started (not queued)."""
    return session.execute(
        select(
            Message.id,
            Message.run_id,
            Message.typed,
            Message.pasted,
            Message.content,
            Run.status,
            Message.created_at,
        )
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == cid,
            Message.role == "user",
            Message.agent_id.is_(None),
            Run.by_user.is_(True),
            Run.status != "queued",
            # (a woken answer's rows are never the user's words but what the page typed)
            or_(Run.woken.is_(False), Message.typed.is_not(None)),
        )
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
        .limit(judge.MOST_MESSAGES)
    ).all()


def typed_words(session, cid: str, run_id: str) -> list[push_ask.Word]:
    """The messages a yes may rest on: what the user typed, its pasted parts cut out, masked,
    each with whether its turn gives leave and is `run_id`'s. A row with no `typed` (one written
    before 0.1.14, or by no page) or none marked (`pasted` None: an older page) is not one."""
    return [
        push_ask.Word(id_, raw.hidden(text), status not in NO_LEAVE, turn == run_id)
        for id_, turn, typed, pasted, _content, status, _at in _rows(session, cid)
        if (text := _typed_of(typed, pasted)).strip()
    ]


def timeline(session, cid: str) -> list[push_ask.Said]:
    """The user's words in chat `cid`, oldest first, masked, each where it came (`push_ask.Said`):
    what they typed of each message (`typed_words`' lines), which may ask, and their words that
    can only take an ask back - a message of theirs not quotable, the lines they pasted, each in
    the order it stands in its message (`_parts_of`), their answers to questions (not the
    Orchestrator's for them), and their words to an agent at work."""
    rows = [
        (at, id_, part)
        for id_, _t, typed, pasted, content, _s, at in _rows(session, cid)
        for part in _parts_of(typed, pasted, content)
    ]
    answers = session.execute(
        select(Question.answered_at, Question.id, Question.answer)
        .join(Run, Run.id == Question.run_id)
        .where(
            Run.conversation_id == cid,
            Question.answer.is_not(None),
            Question.lead_why.is_(None),
        )
        .order_by(Question.answered_at.desc())
        .limit(judge.MOST_MESSAGES)
    ).all()
    told = session.execute(
        select(Message.created_at, Message.id, Message.content)
        .where(
            Message.conversation_id == cid,
            Message.role == "agent",
            Message.from_agent_id.is_(None),
            or_(*(Message.content.startswith(one) for one in TOLD)),
        )
        .order_by(Message.created_at.desc())
        .limit(judge.MOST_MESSAGES)
    ).all()
    rows += [(at, id_, push_ask.Said(False, text or "")) for at, id_, text in [*answers, *told]]
    # (by time, then id; the sort is stable: a message's lines stay in the order they stand in it)
    return [
        push_ask.Said(part.asks, raw.hidden(part.text))
        for _at, _id, part in sorted(rows, key=lambda one: (one[0], one[1]))
        if part.text.strip()
    ]


def digest(words: list[push_ask.Word], said: list[push_ask.Said], also: str) -> str:
    """One digest of what the question was asked on - the rows' ids and texts, which give leave,
    which are this turn's, the timeline the question shows - and `also` (`_words_read`'s)."""
    shown = [[one.id, one.text, one.leave, one.now] for one in words]
    return hashlib.sha256(json.dumps([shown, said, also]).encode()).hexdigest()


def _parts_of(typed: str | None, pasted: list | None, content: str) -> list[push_ask.Said]:
    """A message of theirs in the timeline (`timeline`): one with no `typed` whole, which can only
    take an ask back (it may hold a model's words); one not marked (`pasted` None: an older page)
    whole too; else its typed lines, which may ask, and the lines that hold what they pasted, in
    the order they stand (`push_ask.parts`)."""
    if typed is None:
        return [push_ask.Said(False, content)]
    if not typed:
        return []
    return [push_ask.Said(False, typed)] if pasted is None else push_ask.parts(typed, pasted)


def _typed_of(typed: str | None, pasted: list | None) -> str:
    """What of a message they typed may ask (`push_ask.cut`): none of a row with no `typed` or
    none marked (`pasted` None: an older page)."""
    return push_ask.cut(typed, pasted)[0] if typed and pasted is not None else ""
