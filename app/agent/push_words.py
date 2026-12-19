"""What of the user's words the push question reads (0.2.0, `JudgeMixin._push_leave`) - facts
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
    whose turn the app's own page started (`Run.by_user`; queued too), and those KOLONİ started
    with their words in (`Message.typed`: Fix it's reply by its own route, an approved plan's
    work's - the request the plan answers, its turn their click's: `Run.users_click` - which may
    ask)."""
    return session.execute(
        select(
            Message.id,
            Message.run_id,
            Message.typed,
            Message.pasted,
            Message.content,
            Run.status,
            Message.created_at,
            # (a click's turn - an approved plan's work - asks by what they typed alone: the
            # request the plan answers, never the plan's text, `runs.start_work`)
            or_(Run.by_user, Run.users_click),
            Run.users_click,
        )
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == cid,
            Message.role == "user",
            Message.agent_id.is_(None),
            or_(Run.by_user.is_(True), Message.typed.is_not(None)),
            # (a woken answer's rows are never the user's words but what the page typed)
            or_(Run.woken.is_(False), Message.typed.is_not(None)),
        )
        .order_by(Message.created_at.desc(), literal_column("messages.rowid").desc())
        .limit(judge.MOST_MESSAGES)
    ).all()


def read(
    session, cid: str, run_id: str, woken: bool = False
) -> tuple[list[push_ask.Word], list[push_ask.Said], bool]:
    """What the question reads of chat `cid` (`JudgeMixin._push_words`): the messages a yes may
    rest on (`typed_words`), all their words in one timeline (`timeline`) - both of ONE window,
    the newest of all their words merged by time and cut by count and by characters
    (`judge.MOST_MESSAGES`, `MOST_CHARS`): nothing later than an ask it shows is ever missing, an
    ask older than it does not exist - and whether their newest words alone were too long.
    `woken`: for an answer an agent's report started, `run_id` its chain's head - only that
    message may ask (no other is a yes's), and it is marked in the timeline (`push_ask.HEAD`)."""
    items = _once(
        [
            (
                at,
                id_,
                _parts_of(
                    typed,
                    pasted,
                    content,
                    bool(by_user) and status != "queued",
                    _when(status, turn == run_id),
                ),
                row,
            )
            for row in _rows(session, cid)
            for id_, turn, typed, pasted, content, status, at, by_user, _click in [row]
        ]
    )
    items += [
        (at, id_, [push_ask.Said(False, text or "")], None)
        for at, id_, text in _others(session, cid)
    ]
    kept, size, short = [], 0, False
    for item in sorted(items, key=lambda one: (one[0], one[1]), reverse=True):
        chars = sum(len(part.text) for part in item[2] if part.text.strip())
        if not chars:
            continue
        # (their newest message is kept whole but where what they typed of it is too long: what
        # they pasted or showed in it is shown cut - `push_ask.parts` - never makes it so)
        full = len(kept) == judge.MOST_MESSAGES or size + chars > judge.MOST_CHARS
        if full and (kept or _typed_chars(item[2]) > judge.MOST_CHARS):
            short = not kept
            break
        kept.append(item)
        size += chars
    words = [
        push_ask.Word(id_, raw.hidden(text), status not in NO_LEAVE, turn == run_id)
        for *_k, row in kept
        if row is not None and row[7] and row[5] != "queued"
        for id_, turn, typed, pasted, _c, status, _at, _b, _click in [row]
        if (text := _typed_of(typed, pasted)).strip() and (turn == run_id or not woken)
    ]
    said = [
        part._replace(
            text=raw.hidden(part.text), head=woken and row is not None and row[1] == run_id
        )
        for _at, _id, parts, row in reversed(kept)
        for part in parts
        if part.text.strip()
    ]
    return words, said, short


def _once(items: list) -> list:
    """`read`'s messages with an approved plan's work's (`Run.users_click`: its `typed` the request
    the plan answers, `runs.start_work`) read once, where the request was typed: at the time of the
    newest message of a turn of theirs before it that says the same - that one left out -, so what
    they answered the planner after it ("no, don't push") stays after it, as it came."""
    out, gone = list(items), set()
    for i, (at, id_, parts, row) in enumerate(items):
        if row is None or not row[8] or row[2] is None:
            continue
        asked = [
            (one[0], j)
            for j, one in enumerate(items)
            # (a message of a turn their page started, read as one that may ask: never one that
            # can only take an ask back is left out)
            if one[3] is not None
            and one[3][7]
            and not one[3][8]
            and one[3][5] != "queued"
            and one[0] <= at
            and (one[3][4] if one[3][2] is None else one[3][2]) == row[2]
        ]
        if asked:
            when, j = max(asked)
            out[i], gone = (when, id_, parts, row), gone | {j}
    return [one for j, one in enumerate(out) if j not in gone]


def typed_words(session, cid: str, run_id: str) -> list[push_ask.Word]:
    """The messages a yes may rest on, newest first (`read`'s window): what the user typed, its
    pasted lines taken out, masked, each with whether its turn gives leave and is `run_id`'s. A
    row with no `typed` (one written before 0.2.0, or by no page), none marked (`pasted` None:
    an older page), queued or of a turn KOLONİ started is not one."""
    return read(session, cid, run_id)[0]


def timeline(session, cid: str) -> list[push_ask.Said]:
    """The user's words in chat `cid`, oldest first, masked, each where it came (`push_ask.Said`;
    `read`'s window): what they typed of each message, which may ask, and their words that can
    only take an ask back - a message of theirs not quotable (queued, of a turn KOLONİ started,
    not marked), the lines they pasted, each in the order it stands in its message
    (`_parts_of`), their answers to questions (not the Orchestrator's for them), and their words
    to an agent at work."""
    return read(session, cid, "")[1]


def _others(session, cid: str) -> list:
    """Their answers to questions in chat `cid` (not the Orchestrator's for them) and their words
    to an agent at work, newest first, at most `judge.MOST_MESSAGES` of each: (at, id, text)."""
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
    return [*answers, *told]


def digest(words: list[push_ask.Word], said: list[push_ask.Said], also: str) -> str:
    """One digest of what the question was asked on - the rows' ids and texts, which give leave,
    which are this turn's, the timeline the question shows - and `also` (`_words_read`'s)."""
    shown = [[one.id, one.text, one.leave, one.now] for one in words]
    return hashlib.sha256(json.dumps([shown, said, also]).encode()).hexdigest()


def _typed_chars(parts: list[push_ask.Said]) -> int:
    """How long a message is as they typed it (`read`): none of what they pasted or showed."""
    return sum(len(one.text) for one in parts if one.text.strip() and not (one.pasted or one.shown))


def _when(status: str, now: bool) -> str:
    """Which message a row is for the question (`push_ask.WHEN`): of an answer stopped or failed,
    the one being answered (`now`), or one answered earlier."""
    return "stopped" if status in NO_LEAVE else "now" if now else "earlier"


def _parts_of(
    typed: str | None, pasted: list | None, content: str, may: bool = True, when: str = ""
) -> list[push_ask.Said]:
    """A message of theirs in the timeline (`read`): one with no `typed` whole, which can only
    take an ask back (it may hold a model's words); one not marked (`pasted` None: an older page)
    whole too; else its typed lines, which may ask (of `when`'s message, `_when`) - but where not
    `may` (queued, of an answer KOLONİ started) -, the typed lines it shows inside a fence, a
    quote or an indented block, and the lines that hold what they pasted, in the order they stand
    (`push_ask.parts`)."""
    if typed is None:
        return [push_ask.Said(False, content)]
    if not typed:
        return []
    parts = [push_ask.Said(False, typed)] if pasted is None else push_ask.parts(typed, pasted, when)
    # (a shown run of a message that may not ask: words that can only take back, never typed)
    return (
        parts
        if may
        else [push_ask.Said(False, one.text, pasted=one.pasted or one.shown) for one in parts]
    )


def _typed_of(typed: str | None, pasted: list | None) -> str:
    """What of a message they typed may ask (`push_ask.cut`): none of a row with no `typed` or
    none marked (`pasted` None: an older page)."""
    return push_ask.cut(typed, pasted)[0] if typed and pasted is not None else ""
