"""What of the user's words the day's push question reads (0.1.14, `JudgeMixin._push_leave`) - facts
of who typed which characters, read from the records; what they mean is the question's.

`typed_words`: the user's messages of this chat as they typed them (`Message.typed`, written for
each message the app's own page sends: the whole message, or - where the page wrote it around
their words, Fix it - those words alone), each line that holds a character the page marked as
pasted taken out (`Message.pasted`, `push_ask.cut`). A row with no `typed`, or not marked, is not
quotable; nor is a message of a turn that has not started (a queued one). `take_back_words`: the
user's other words in this chat - such a row's message, the lines they pasted into, their answers
to questions, their words to an agent at work - shown to the question as words that can only take
an ask back, never make one."""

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
            Message.id, Message.run_id, Message.typed, Message.pasted, Message.content, Run.status
        )
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == cid,
            Message.role == "user",
            Message.agent_id.is_(None),
            Run.by_user.is_(True),
            Run.status != "queued",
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
        for id_, turn, typed, pasted, _content, status in _rows(session, cid)
        if typed and pasted is not None and (text := push_ask.cut(typed, pasted)[0]).strip()
    ]


def take_back_words(session, cid: str) -> list[str]:
    """The user's other words in chat `cid`, newest first, masked: a message of theirs with no
    `typed` (read whole: it may hold a model's words, which can only make a card) or with none
    marked as pasted (`pasted` None: an older page - read whole too), the lines of the others
    that hold what they pasted (`_back_of`), their answers to questions (not the Orchestrator's
    for them), and their words to an agent at work."""
    rows = [
        (None, one)
        for _i, _t, typed, pasted, content, _s in _rows(session, cid)
        for one in _back_of(typed, pasted, content)
    ]
    answers = session.execute(
        select(Question.answered_at, Question.answer)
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
        select(Message.created_at, Message.content)
        .where(
            Message.conversation_id == cid,
            Message.role == "agent",
            Message.from_agent_id.is_(None),
            or_(*(Message.content.startswith(one) for one in TOLD)),
        )
        .order_by(Message.created_at.desc())
        .limit(judge.MOST_MESSAGES)
    ).all()
    timed = sorted([*answers, *told], key=lambda one: one[0], reverse=True)
    return [raw.hidden(text) for _at, text in [*rows, *timed] if text and text.strip()]


def digest(words: list[push_ask.Word], back: list[str], also: str) -> str:
    """One digest of what the question was asked on - the rows' ids and texts, which give leave,
    which are this turn's, the words that can take back - and `also` (`_words_read`'s)."""
    shown = [[one.id, one.text, one.leave, one.now] for one in words]
    return hashlib.sha256(json.dumps([shown, back, also]).encode()).hexdigest()


def _back_of(typed: str | None, pasted: list | None, content: str) -> list[str]:
    """What of a message of theirs can only take an ask back (`take_back_words`): one with no
    `typed` whole (it may hold a model's words); one not marked (`pasted` None: an older page)
    whole; else the lines that hold what they pasted (`push_ask.cut`)."""
    if typed is None:
        return [content]
    if not typed:
        return []
    return [typed] if pasted is None else [one for one in push_ask.cut(typed, pasted)[1] if one]
