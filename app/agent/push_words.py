"""What of the user's words the push question reads (0.2.0, `JudgeMixin._push_leave`) - facts
of who typed which characters, read from the records; what they mean is the question's.

`timeline`: all their words in this chat, oldest first, as the question shows them - the lines
they typed into a message (`Message.typed`, written for each message the app's own page sends: the
whole message, or - where the page wrote it around their words, Fix it - those words alone), which
may ask, each line that holds a character the page marked as pasted (`Message.pasted`) apart; and
the words that can only take an ask back, never make one: a row with no `typed` or not marked, a
message of a turn that has not started (a queued one), the lines they pasted, their answers to
KOLONİ's own cards, their words to an agent at work - each where it came. Their answer on the page
to a question the Orchestrator asked them on its own card is their word, which may ask, shown with
that question (k-push-2 G103: `_others`)."""

import hashlib
import json
import re
from collections.abc import Sequence

from sqlalchemy import and_, literal_column, not_, or_, select

from app import judge
from app.db.models import Agent, Command, Message, Question, Run
from app.db.work_words import sent_into_work
from app.judge import push_ask
from app.llm import raw

# The mark `questions_mixin.tell_at_work` alone puts on the one note of a Tell (`Message.blocks`):
# the user's words as they typed them - what Full auto's judge reads of a Tell (`heard`), never the
# note's text, which may hold an agent's name.
USER_TELL = "user_tell"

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


def _rows(session, cid: str, most: int | None = judge.MOST_MESSAGES) -> list:
    """The user's own messages in chat `cid`, newest first, at most `most` (None: all): those
    whose turn the app's own page started (`Run.by_user`; queued too), and those KOLONİ started
    with their words in (`Message.typed`: Fix it's reply by its own route, an approved plan's
    work's - the request the plan answers, its turn their click's: `Run.users_click` - and what
    they sent into that work, which may ask)."""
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
            # (the work's own message, whose `typed` was typed before: `_once`)
            and_(Run.users_click, not_(sent_into_work())),
            Message.blocks["by_voice"].as_boolean(),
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
        .limit(most)
    ).all()


def read(
    session, cid: str, run_id: str, woken: bool = False, chain: Sequence[str] = ()
) -> tuple[list[push_ask.Said], bool]:
    """What the question reads of chat `cid` (`JudgeMixin._push_words`): all their words in one
    timeline (`timeline`), `run_id`'s message marked as the one being answered - of ONE window,
    the newest of all their words merged by time and cut by count and by characters
    (`judge.MOST_MESSAGES`, `MOST_CHARS`; the newest, where it cannot ask, counts no characters):
    nothing later than an ask it shows is ever missing, an
    ask older than it does not exist - and whether what they typed of their newest message alone
    was too long.
    `woken`: for an answer an agent's report started, `run_id` its chain's head - only that
    message may ask (no other is a yes's), and it is marked in the timeline (`push_ask.HEAD`) -
    but the user's answer to the Orchestrator's own question, which may ask wherever it stands
    (`push_ask.answered`), of the message being answered where it was given in `run_id`'s answer
    or in one of `chain` (a woken answer's chain: its head, each answer its reports woke -
    `JudgeMixin._push_words`) - or in the plan whose request `run_id` (or one of `chain`) carries
    (`_once`: the request reads as typed in that plan's turn, so do the answers given in it)."""
    items, planned = _once(
        [
            (
                at,
                id_,
                _aloud(
                    _parts_of(
                        typed,
                        pasted,
                        content,
                        bool(by_user) and status != "queued",
                        _when(status, turn == run_id),
                    ),
                    voice,
                ),
                row,
            )
            for row in _rows(session, cid)
            for id_, turn, typed, pasted, content, status, at, by_user, _own, voice in [row]
        ],
        {run_id, *chain},
    )
    now = [*chain, *planned]
    items += [(at, id_, parts, None) for at, id_, parts in _others(session, cid, run_id, now)]
    kept, size, short = [], 0, False
    for item in sorted(items, key=lambda one: (one[0], one[1]), reverse=True):
        # (the Orchestrator's question beside their answer is a model's words: it counts nothing)
        chars = sum(len(part.text) for part in item[2] if part.text.strip() and not part.asked)
        if not chars:
            continue
        # (their newest message is kept whole but where what they typed of it is too long: what
        # they pasted or showed in it is shown cut - `push_ask.parts` - never makes it so)
        full = len(kept) == judge.MOST_MESSAGES or size + chars > judge.MOST_CHARS
        if full and (kept or _typed_chars(item[2]) > judge.MOST_CHARS):
            short = not kept
            break
        kept.append(item)
        # (a newest word that cannot ask - a card's answer, a word to an agent - is shown cut and
        # counts nothing: it never pushes the message that asks out of the window)
        size += chars if len(kept) > 1 or _typed_chars(item[2]) else 0
    said = [
        part._replace(
            text=raw.hidden(part.text), head=woken and row is not None and row[1] == run_id
        )
        for _at, _id, parts, row in reversed(kept)
        for part in parts
        if part.text.strip()
    ]
    return said, short


def _once(items: list, turns: set[str]) -> tuple[list, list[str]]:
    """`read`'s messages with an approved plan's work's own (its first: its `typed` the request the
    plan answers, `runs.start_work` - a word sent into the work stays where it was typed) read once,
    where the request was typed: at the time of the newest message of a turn of theirs before it
    that says the same - that one left out -, so what they answered the planner after it ("no,
    don't push") stays after it, as it came. And the turns of the messages left out for a work of
    `turns`: the plans whose request it carries."""
    out, gone, planned = list(items), set(), []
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
            # (their word came as the request did: said aloud, where that was)
            out[i], gone = (when, id_, _aloud(parts, items[j][3][9]), row), gone | {j}
            planned += [items[j][3][1]] if row[1] in turns else []
    return [one for j, one in enumerate(out) if j not in gone], planned


def _aloud(parts: list[push_ask.Said], voice: bool | None) -> list[push_ask.Said]:
    """`parts` of a word of theirs, marked where a speech model wrote it down (`push_ask.ALOUD`):
    never the question, nor what counts as pasted (heard over a reading: maybe KOLONİ's voice)."""
    return [one._replace(aloud=not (one.asked or one.pasted)) for one in parts] if voice else parts


def timeline(session, cid: str) -> list[push_ask.Said]:
    """The user's words in chat `cid`, oldest first, masked, each where it came (`push_ask.Said`;
    `read`'s window): what they typed of each message, which may ask, and their words that can
    only take an ask back - a message of theirs not quotable (queued, of a turn KOLONİ started,
    not marked), the lines they pasted, each in the order it stands in its message
    (`_parts_of`), their answers to questions (not the Orchestrator's for them; one to the
    Orchestrator's own question may ask: `_others`), and their words to an agent at work."""
    return read(session, cid, "")[0]


def _others(
    session,
    cid: str,
    run_id: str = "",
    chain: Sequence[str] = (),
    most: int | None = judge.MOST_MESSAGES,
) -> list:
    """Their answers to questions in chat `cid` (not the Orchestrator's for them) and their words
    to an agent at work, newest first, at most `most` (None: all) of each: (at, id, the parts
    the timeline shows). An answer the user gave on the page to a question the Orchestrator itself
    asked on its card (`_users_own`) is shown with that question, as their own word, which may
    ask (`push_ask.answered`, of `run_id`'s message or one answered earlier: `_when`) - but what
    they pasted of it (`Question.pasted`); any other
    answer - to KOLONİ's own card - and a word to an agent can only take back."""
    answers = session.execute(
        select(
            Question.answered_at,
            Question.id,
            Question.answer,
            Question.question,
            Question.pasted,
            _users_own(),
            Question.run_id,
            Run.status,
            Question.by_voice,
        )
        .join(Run, Run.id == Question.run_id)
        .join(Agent, Agent.id == Question.agent_id)
        .where(
            Run.conversation_id == cid,
            Question.answer.is_not(None),
            Question.lead_why.is_(None),
        )
        .order_by(Question.answered_at.desc())
        .limit(most)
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
        .limit(most)
    ).all()
    return [
        *(
            (
                at,
                id_,
                _aloud(
                    push_ask.answered(
                        asked,
                        text or "",
                        _when(status, turn == run_id or turn in chain),
                        pasted or [],
                    ),
                    voice,
                ),
            )
            if own
            else (at, id_, [push_ask.Said(False, push_ask.cut_words(text or ""))])
            for at, id_, text, asked, pasted, own, turn, status, voice in answers
        ),
        *(
            (at, id_, [push_ask.Said(False, push_ask.cut_words(text or ""))])
            for at, id_, text in told
        ),
    ]


def heard(session, cid: str) -> list[str]:
    """What Full auto's command judge reads beside the user's messages (0.2.1, S2 of its review:
    "ask for it again" said as an answer or a Tell): their answers to the Orchestrator's own
    questions, each with its question (`_others`, as `_users_own` holds them), and their words told
    to an agent at work - only as they typed them, found by the mark the Tell's route alone sets
    (`questions_mixin.USER_TELL` on its one note), never a note's text: that may hold an agent's
    name, and KOLONİ's other notes begin as a Tell's does (the re-check's R3). Oldest first, each
    one JSON line marked as what it is (no line of a model's can stand as a block or a mark of the
    prompt's), masked. At most `judge.MOST_MESSAGES` of each."""
    found = []
    for at, id_, parts in _others(session, cid):
        if parts and parts[0].asked:
            answer = "\n".join(one.text for one in parts[1:])
            found.append((at, id_, {"orchestrator_asked": parts[0].text, "user_answered": answer}))
    tell = Message.blocks[USER_TELL].as_string()
    for at, id_, words in session.execute(
        select(Message.created_at, Message.id, tell)
        .where(
            Message.conversation_id == cid,
            Message.role == "agent",
            Message.from_agent_id.is_(None),
            tell.is_not(None),
        )
        .order_by(Message.created_at.desc())
        .limit(judge.MOST_MESSAGES)
    ):
        found.append((at, id_, {"user_told_an_agent_at_work": push_ask.cut_words(words)}))
    return [
        json.dumps({key: raw.hidden(one) for key, one in line.items()}, ensure_ascii=False)
        for _at, _id, line in sorted(found, key=lambda one: (one[0], one[1]))
    ]


def wrote(session, cid: str, quote: str) -> bool:
    """Whether `quote` stands in what the user ever wrote in chat `cid` - a message of theirs, an
    answer or a word to an agent at work (`_rows`, `_others`: never a model's) - whole words of it,
    case, spacing and the marks around it aside (`judge._plain`). As typed or as masked: the model
    may have been shown either."""
    wanted = judge._plain(quote.strip().strip("\"'“”‘’«»„")).strip()
    if not wanted:
        return False
    texts = [row[4] if row[2] is None else row[2] for row in _rows(session, cid, None)]
    for _at, _id, parts in _others(session, cid, most=None):
        texts.append("\n".join(one.text for one in parts if not one.asked))
    held = re.compile(rf"(?<!\w){re.escape(wanted)}(?!\w)")
    return any(
        held.search(judge._plain(form)) for one in texts if one for form in {one, raw.hidden(one)}
    )


def _users_own():
    """Whether a question's answer is the user's own word to the Orchestrator's own question
    (k-push-2 G103), by what its record can tell: asked by the Orchestrator itself (its agent at
    depth 0 - a sub-agent's question is a note to the Orchestrator, never a card: `lead_questions`),
    not KOLONİ's own card (`leave`: may a tool run, a step's Stop), answered - not one that went on
    unanswered (`went_on`), nor asked again (`superseded`) - and the answer the page sent
    (`api/questions.answer`, or their typed words sent now, `conversations._as_answer`:
    the app's own page alone, `require_own_origin`), never one the
    Orchestrator gave for them (`lead_why`, left out above) nor one an earlier
    version's Change and redo put in (`seen_at`: that click is never their word)."""
    return and_(
        Agent.depth == 0,
        Question.leave.is_(False),
        Question.status == "answered",
        Question.seen_at.is_(None),
    )


def digest(said: list[push_ask.Said], also: str) -> str:
    """One digest of what the question was asked on - the timeline it shows, each line with which
    message it is of and whether it may ask - and `also` (`_words_read`'s)."""
    return hashlib.sha256(json.dumps([said, also]).encode()).hexdigest()


def _place(push: dict) -> tuple:
    """Where a push goes and as what: a gate's, or a refused one's (`push_ask.refused_push`)."""
    tag = push.get("tag")
    to = tag if isinstance(tag, str) and tag else push.get("to") or push.get("branch")
    kinds = tuple(bool(push.get(one)) for one in ("tag", "delete", "pr"))
    return push.get("remote") or "origin", push.get("address"), to, *kinds


def refused_before(session, cid: str, push: dict) -> dict:
    """The newest record in chat `cid` of a refused push to where `push` goes (`_place`) that sent
    files named like secrets, where none of the same went since; {} for none. By the commands'
    records alone (`judge_mixin._secrets_of`), never a word of the user's."""
    last: dict = {}
    for judged, status, code in session.execute(
        select(Command.judged, Command.status, Command.exit_code)
        .join(Run, Run.id == Command.run_id)
        .where(Run.conversation_id == cid, Command.judged.is_not(None))
        .order_by(literal_column("commands.rowid"))
    ):
        record = judged if isinstance(judged, dict) else {}
        no, went, pr = (record.get(one) for one in ("refused_push", "push", "pr"))
        if isinstance(no, dict) and _place(no) == _place(push):
            last = no if no.get("files") else last
        elif record.get("verdict") == "fine" and status == "exited" and code == 0:
            # (a pull request that went pushed its branch too, and keeps no address)
            sent = isinstance(went, dict) and _place(went) == _place(push)
            if sent or isinstance(pr, dict) and pr.get("branch") == _place(push)[2]:
                last = {}
    return last


def _typed_chars(parts: list[push_ask.Said]) -> int:
    """How long a message is as what may ask (`read`): its typed lines - none of what they pasted
    or showed, nor any word that can only take back (shown cut: `push_ask.cut_words`)."""
    return sum(len(one.text) for one in parts if one.asks and one.text.strip())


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
        return [push_ask.Said(False, push_ask.cut_words(content))]
    if not typed:
        return []
    if pasted is None:
        parts = [push_ask.Said(False, push_ask.cut_words(typed))]
    else:
        parts = push_ask.parts(typed, pasted, when)
    # (a shown run of a message that may not ask: words that can only take back, never typed)
    return (
        parts
        if may
        else [
            push_ask.Said(
                False,
                push_ask.cut_words(one.text) if one.asks else one.text,
                pasted=one.pasted or one.shown,
            )
            for one in parts
        ]
    )
