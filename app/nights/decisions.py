"""The decision log: what was decided for the user in one project, by whom and why - by the
Orchestrator (the cards it answered, the sub-agents it opened or not, the Scout's To-do proposals it
took or turned down, the To-do tasks it added, changed or marked done), by KOLONİ's judge (a command
it refused, the agent going on) and by the user's own words (Check what I said first) - and the
decisions the Orchestrator noted itself with note_decision (`NotedDecision`, the one table of the
log's own, which that tool only adds to), and the reads outside the project Full auto's judge let
through (`JudgedRead`, one by one) - and, on that table, the candidates KOLONİ picked with no card
on the Judge's two orders.
Read from the records that keep each of them: no model asked, and nothing writes here - no row is
changed or hidden by an agent. The judge's "fine" on a command is counted, not listed - but for a
push that went on it and on the user's own sentence (`_pushed_row`). Agents' and
models' words are masked, cut and marked where they read like orders (`said`); they are shown,
never given to an agent as orders.
shortcut: read from the records, a row leaves the log where its record changes - the user's own
Change, and Change and redo, clear the Orchestrator's why (`app.api.questions.change`,
`app.nights.redo`), and a task you turned down - one it added, by its row's Change; one it turned
down, rejected on To-do - is deleted (`backlog.decide`); give decisions a table of their own if
the log must keep those."""

import json
import re
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from typing import Literal, cast

from sqlalchemy import ColumnElement, and_, case, exists, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.agent import waiting
from app.agent.living_mixin import WAITS_YOU
from app.agent.spawn_mixin import SPAWN_WORDS
from app.agent.words import AGENT_TERMINAL
from app.db.away_models import Parked
from app.db.judge_models import PICK, JudgedRead
from app.db.models import (
    Agent,
    BacklogTask,
    Command,
    Conversation,
    Merge,
    Question,
    Run,
    ToolCall,
)
from app.db.turn_models import NotedDecision
from app.judge import injection, no_room, push_ask, push_judge, whole
from app.nights import not_done
from app.shapes.schemas_decisions import Decision, DecisionLine, DecisionLink, DecisionLog
from app.shell.commands import OutputMask
from app.todo.backlog import ORCHESTRATOR
from app.todo.stories import BLANK_LOOKING

SAID_MOST = 300  # characters of an agent's or a model's words a row shows
# Rows, the newest: a night of a long To-do may have more (`DecisionLog.more`). Only those are
# built - their words masked and cut (`said`).
# shortcut: Today's "(N not seen)" counts the rows given, not the period's all; count the unseen
# here too if a period of more than MOST is seen to hide some.
MOST = 500
# (`spawn_mixin._spawn_word`'s card: the one of KOLONİ's cards with these two options)
SPAWN = list(SPAWN_WORDS)
FROM: dict[Literal["preferences", "rules", "message"], str] = {
    "preferences": "your preferences",
    "rules": "this project's rules",
    "message": "your message",
}

When = ColumnElement[datetime] | InstrumentedAttribute[datetime]
Window = Callable[[When], list[ColumnElement[bool]]]
# A row as it is found: when, whether you said OK to it (None: it has no OK), and how to build it
# - only the newest MOST are built.
Later = tuple[datetime, bool | None, Callable[[], Decision]]
# What shows as nothing, or as a blank, and is no Cf: a braille blank, a Hangul filler...
# (`stories.BLANK_LOOKING`), the combining grapheme joiner and the emoji variation selector.
UNSEEN = BLANK_LOOKING | {"\N{COMBINING GRAPHEME JOINER}", "\N{VARIATION SELECTOR-16}"}


def _masked(text: str) -> str:
    """Every secret KOLONİ knows, and those known by their shape - an API key, a Bearer token, a
    password in an address (`https://user:pass@host`), a value given to a secret's name - as a
    command's output is masked (`commands.OutputMask`)."""
    return OutputMask(()).hide(text)


def _shows(ch: str) -> bool:
    """Whether a character shows: not a format character (Cf: zero-width, bidi, a soft hyphen),
    a control character but whitespace (which `said` folds), nor one of `UNSEEN`."""
    kind = unicodedata.category(ch)
    return not (kind == "Cf" or kind == "Cc" and not ch.isspace() or ch in UNSEEN)


def shown(text: str) -> tuple[str, bool]:
    """A line as a page shows it whole - neither cut nor folded, as `said` does: what nobody sees
    taken out first (a secret split by a zero-width space, a soft hyphen, an isolate or a Hangul
    filler is one again), then every secret masked - and whether anything was taken out (what runs
    still holds it: the row warns, as `said` marks)."""
    text = whole(text)
    seen = "".join(ch for ch in text if _shows(ch))
    return _masked(seen), seen != text


def said(text: str | None) -> str | None:
    """An agent's or a model's words as a row shows them: a lone surrogate the replacement
    character (`judge.whole`: else the reply fails whole), what nobody sees taken out (a secret
    split by a zero-width space or a soft hyphen is one again; no bidi control turns the row
    around), every secret masked - before the cut, which could leave half of one, and again on one
    line, where one with a space in it was written across a line break -, cut, and after
    `injection.NOTE` where the words, as written, read like orders. None for none.
    shortcut: what nobody sees goes whole - a family emoji joined by ZWJ shows as its people, a
    Persian word's ZWNJ joins its parts; keep ZWJ and ZWNJ between letters if users read those."""
    if not text:
        return None
    text = whole(text)
    seen = "".join(ch for ch in text if _shows(ch))
    shown = _masked(" ".join(_masked(seen).split()))
    cut = shown if len(shown) <= SAID_MOST else shown[: SAID_MOST - 1] + "…"
    return f"{injection.NOTE} {cut}" if injection.scan(text) else cut


def utc(at: datetime) -> datetime:
    """A time in UTC, as the records keep it; one with no zone is UTC's. OverflowError for one
    that is out of range there (year 1 at +14:00)."""
    return at.astimezone(UTC) if at.tzinfo else at.replace(tzinfo=UTC)


def offered(question: Question) -> list[str]:
    """The other answers a card's row offers for Change and for Change and redo, each as it is
    kept: only one shown as it is, none masked, cut or marked. Change and redo takes nothing else
    (`redo._allowed`); Change itself (`app.api.questions.change`) takes any other of its
    options, or any words where it has none."""
    return [one for one in question.options or [] if one != question.answer and said(one) == one]


# Why Change and redo cannot go on with the work of the turn an answer was given in (`work`).
TAKEN_IN = "its work was taken in"
DISCARDED = "its work was discarded"
WAITS_TAKE_IN = "its work waits for your Take in in its chat"
# ...and in a ☾ Away job's chat (0.1.14: nothing of an old night runs - its kept work never lands
# through a click here).
OLD_JOB = (
    "this was a ☾ Away job of an earlier version: its work is on its card or branch - take it in "
    "there or ask in a new message"
)


def work(session: Session, question: Question) -> tuple[str | None, str | None]:
    """The work of the turn a card was answered in, as it stands: the newest Merge of the copy the
    agent that asked worked in, in that turn - its own, or, where it worked in the copy of the
    agent it works for, that one's, up the line (`merge._line_on_record`'s way, upward; never a
    sibling's copy, nor an agent's above it with a copy of its own) - or of a turn that went on
    with that work since, as its record says (`Parked.went_on`: the morning's going-on turn, Change
    and redo's in a job's chat), in its topic; never another topic's, a message of the user's, a
    To-do story's next task, a plan's work, a rerun, a comparison's side or a room's (a Take in or
    a Discard keeps its Merge: `parked.where`'s by-turn record) - its id, and why Change and redo
    cannot go on with it, None where it can (a kept copy none of which was taken in). None, None
    where none is on record: the turn changed nothing, or worked in the project itself - a fresh
    turn goes on there. Its state alone is read, never its files' diffs: whether one of them was
    taken in is asked of the database.
    shortcut: a turn that went on with a kept copy is known by its record alone - Fix it's, Change
    and redo's outside a job's chat, a job's second try (`away.TRIES`) and its Try again leave none
    (a `Parked.went_on` row would make them going-on turns, `away.going_on`): the card's own copy,
    given to it, reads as discarded (refused, never another's work); so does a morning's going-on
    turn put in another topic (`parked.begin`: the chat's last turn's). Keep the copy a turn went on
    in on its record if that is seen.
    shortcut: an agent's own card is its own copy's alone - an Orchestrator that works in the
    project, its sub-agents each in a copy of their own, has none: a fresh turn, none of theirs
    taken for its work; read the line down too if an Orchestrator's own card is seen to want one
    of them. In a ☾ Away job's chat, none: `OLD_JOB`."""
    turn = session.get_one(Run, question.run_id)
    if session.scalar(
        select(BacklogTask.id)
        .where(
            BacklogTask.conversation_id == turn.conversation_id,
            BacklogTask.away_run_id.is_not(None),
        )
        .limit(1)
    ):
        return None, OLD_JOB
    agents = {
        one: (parent, (copy or {}).get("state"))
        for one, parent, copy in session.execute(
            select(Agent.id, Agent.parent_agent_id, Agent.copy).where(Agent.run_id == turn.id)
        )
    }
    kept = set(session.scalars(select(Merge.agent_id).where(Merge.run_id == turn.id)))
    # (Up the line while it worked in its parent's copy - or never had one of its own: no copy on
    # its record and no work of its own, a Reviewer that only read. Not past one too big to copy, or
    # whose copying failed: it worked in the project.)
    owner, seen = question.agent_id, set()
    while (
        owner not in seen
        and (found := agents.get(owner))
        and found[0]
        and (found[1] == "parent" or found[1] is None and owner not in kept)
    ):
        seen.add(owner)
        owner = found[0]
    each = func.json_each(Merge.files).table_valued("value", "type")
    # (an object's state alone: a bare string among the files would make json_extract raise)
    state = case((each.c.type == "object", func.json_extract(each.c.value, "$.state")))
    taken = exists().select_from(each).where(each.c.type == "object", state == "applied")
    found = session.execute(
        select(Merge.id, Merge.status, Merge.kept_in, taken)
        .join(Run, Run.id == Merge.run_id)
        .where(
            Run.conversation_id == turn.conversation_id,
            Run.topic_id == turn.topic_id,  # (none: IS NULL - a turn on record with no topic)
            Run.created_at >= utc(turn.created_at).replace(tzinfo=None),
            or_(
                and_(Run.id == turn.id, Merge.agent_id == owner),
                and_(Run.id != turn.id, exists().where(Parked.went_on == Run.id)),
            ),
        )
        .order_by(Merge.created_at.desc())
        .limit(1)
    ).first()
    if found is None:
        return None, None
    merge_id, status, kept_in, some_taken = found
    if status == "applied" or some_taken:
        return merge_id, TAKEN_IN
    if status == "pending":
        return merge_id, WAITS_TAKE_IN
    return merge_id, None if status == "interrupted" and kept_in else DISCARDED


Undo = Literal["change", "change_and_redo", "none"]


def card_undo(
    question: Question, at_work: bool, gone: Callable[[], str | None]
) -> tuple[Undo, str | None]:
    """What still undoes the Orchestrator's answer on a card, and why nothing does where nothing
    does: nothing for a card with `leave` set, one the user said OK to, one with no other answer,
    or one whose other answers all hold words masked here (`offered`). Else today's Change while
    the agent that asked works (`app.api.questions.change`); once it has finished, Change and redo
    (`app.nights.redo`) - not where its work was taken in, discarded or waits for a Take in
    (`gone`: why, asked only then). The row and Change and redo's own click go by this; that
    click also checks the rest (`redo._allowed`).
    shortcut: Change not where its agent is a CLI that hears nothing more (`steer`) - known only
    to the runner at work; the Change says so when pressed."""
    if question.leave:
        return "none", "the next step ran"
    if question.seen_at is not None:
        return "none", "you said OK to it"
    if not any(one != question.answer for one in question.options or []):
        return "none", "it has no other answer to change to"
    if not offered(question):
        return "none", "its other answers hold words masked here"
    if at_work:
        return "change", None
    why = gone()
    return ("none", why) if why else ("change_and_redo", None)


def _cards(session: Session, project_id: str, window: Window, undo: bool) -> list[Later]:
    """The cards the Orchestrator answered for the user - a sub-agent to open among them. `undo`:
    what still undoes an answer is asked (`card_undo`)."""
    at = func.coalesce(Question.answered_at, Question.created_at)
    found = session.execute(
        select(Question, at, Run.conversation_id, Conversation.title, Agent.status)
        .join(Run, Run.id == Question.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .join(Agent, Agent.id == Question.agent_id)
        .where(
            Conversation.project_id == project_id,
            Question.status == "answered",
            Question.lead_why.is_not(None),
            *window(at),
        )
    ).all()
    calls = [q.tool_call_id for q, *_ in found if q.tool_call_id]
    opened = {
        (parent, call): agent_id
        for agent_id, parent, call in session.execute(
            select(Agent.id, Agent.parent_agent_id, Agent.tool_call_id).where(
                Agent.tool_call_id.in_(calls)
            )
        )
    }
    rows: list[Later] = []
    for question, when, cid, title, status in found:
        if question.leave and question.options == SPAWN:
            child = opened.get((question.agent_id, question.tool_call_id))
            build = partial(_spawn, question, utc(when), cid, title, child)
        else:
            asked = session if undo else None
            build = partial(_answer, asked, question, utc(when), cid, title, status)
        rows.append((utc(when), question.seen_at is not None, build))
    return rows


def _answer(
    session: Session | None, question: Question, at: datetime, cid: str, title: str, status: str
) -> Decision:
    """An answer's row - what still undoes it asked of `session`; None: not asked (a count,
    `unseen_count`: none, no reason)."""
    undo, why_not = (
        card_undo(question, status not in AGENT_TERMINAL, lambda: work(session, question)[1])
        if session is not None
        else ("none", None)
    )
    note = _pushed(session, cid) if session is not None and undo == "change_and_redo" else None
    return Decision(
        id=f"answer:{question.id}",
        at=at,
        kind="answer",
        who="orchestrator",
        what="Answered a card of KOLONİ's for you"
        if question.leave
        else "Answered a question for you",
        quote=said(question.question),
        answer=said(question.answer),
        options=offered(question),
        why=said(question.lead_why),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="question", id=question.id),
        undo=undo,
        undo_reason=why_not,
        undo_note=note,
        seen=question.seen_at is not None,
    )


def _pushed(session: Session, cid: str) -> str | None:
    """What Change and redo adds to in a job's chat whose branch went to origin (its push row you
    said Run - or KOLONİ pushed as the job ended, `data["by"]`): that branch - KOLONİ's name for it,
    not an agent's word."""
    data = session.scalar(
        select(Parked.data)
        .join(BacklogTask, BacklogTask.id == Parked.task_id)
        .where(BacklogTask.conversation_id == cid, Parked.kind == "push", Parked.decision == "run")
        .order_by(Parked.decided_at.desc())
        .limit(1)
    )
    branch, by = (data or {}).get("branch"), (data or {}).get("by")
    who = "KOLONİ pushed as the job ended" if by == "koloni" else "you pushed"
    return f"adds to the branch {branch} that {who}" if branch else None


def _spawn(question: Question, at: datetime, cid: str, title: str, child: str | None) -> Decision:
    """A row of the card on opening a sub-agent: opened or not, linked to `child` where one was."""
    yes = question.answer == SPAWN[0]
    return Decision(
        id=f"spawn:{question.id}",
        at=at,
        kind="spawn",
        who="orchestrator",
        what="Opened a sub-agent" if yes else "Did not open a sub-agent",
        quote=said(question.question),
        why=said(question.lead_why),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=child)
        if child
        else DecisionLink(kind="question", id=question.id),
        undo="none",
        undo_reason="the agent was opened" if yes else "the agent was not opened",
        seen=question.seen_at is not None,  # (its card is under Decided for you, as an answer's)
    )


# What a command's record of the judges says, as a row: (who, what, why it cannot be undone). The
# check of the user's words is kind "words" ("" on a record from before 0.1.9); its "ask" was the
# user's card, not a decision. The judge's "fine" is counted (`of`); its "refuse" is a row only
# where its model looked ("looked", `risk_judge_mixin._risk_asked`). Its "risky" is none: the user
# was asked - its card, or its row parked at night, waits for them or they decided it - nothing
# was decided for them.
COMMANDS: dict[tuple[str, str], tuple[Literal["judge", "your_words"], str, str]] = {
    ("words", "run"): (
        "your_words",
        "Ran a command without asking, on a line of {source}",
        "it ran",
    ),
    ("words", "refuse"): (
        "your_words",
        "Did not run a command, on a line of {source}",
        "it did not run",
    ),
}


def _commands(session: Session, project_id: str, window: Window) -> tuple[list[Later], int]:
    """The commands the judges decided - and how many the judge found fine."""
    found = session.execute(
        # (Its columns, not the record: a command's output may be long.)
        select(
            Command.id,
            Command.command,
            Command.judged,
            Command.created_at,
            Run.conversation_id,
            Conversation.title,
            Command.status,
            Command.run_id,
            Command.exit_code,
        )
        .join(Run, Run.id == Command.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            # (A JSON column keeps None as the text "null": not SQL's NULL.)
            func.json_type(Command.judged) == "object",
            *window(Command.created_at),
        )
    ).all()
    rows: list[Later] = []
    fine = 0
    unasked: dict[str, list] = {}
    for command_id, line, judged, at, cid, title, status, run_id, code in found:
        judged = judged or {}
        kind = "risk" if judged.get("kind") == "risk" else "words"
        # (a push that went on the judge's "fine" and a sentence of yours, and ran: its row)
        if _pushed_on_your_word(judged, status):
            build = partial(_pushed_row, command_id, judged, utc(at), (cid, title), (status, code))
            rows.append((utc(at), None, build))
            continue
        if kind == "risk" and judged.get("verdict") == "fine":
            fine += 1
        # (run as with the judge off, every judge refused for room: one row a turn, below - not
        # one refused for another reason, an agent's program with nobody to ask)
        if kind == "risk" and judged.get("verdict") == "unasked" and status != "refused":
            unasked.setdefault(run_id, []).append((command_id, line, judged, utc(at), cid, title))
            continue
        said_of = COMMANDS.get((kind, judged.get("verdict", "")))
        # (A card of KOLONİ's the judge gave no verdict of its own for - not asked, no answer it
        # could read, the program changed while it looked - is no decision of the judge's.)
        if said_of is None or kind == "risk" and judged.get("looked") is not True:
            continue
        build = partial(_command, command_id, line, judged, utc(at), (cid, title), said_of)
        rows.append((utc(at), _command_seen(judged), build))
    for ran in unasked.values():
        seen = all(_command_seen(one[2]) for one in ran)
        rows.append((max(one[3] for one in ran), seen, partial(_unasked, ran)))
    return rows, fine


def _command(
    command_id: str,
    line: str,
    judged: dict,
    at: datetime,
    chat: tuple[str, str],
    said_of: tuple[Literal["judge", "your_words"], str, str],
) -> Decision:
    """A row of a command a judge decided (`said_of`: who, what it did, why it cannot be undone)."""
    who, what, why_not = said_of
    cid, title = chat
    return Decision(
        id=f"command:{command_id}",
        at=at,
        kind="command",
        who=who,
        what=what.format(source=FROM.get(judged.get("source", ""), "your words")),
        quote=said(line),
        why=said(judged.get("why") if who == "judge" else judged.get("quote")),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="command", id=command_id),
        undo="none",
        undo_reason=why_not,
        seen=_command_seen(judged),
        # (one of `FROM`'s, or none: the record's word is not taken as it is)
        source=next((one for one in FROM if one == judged.get("source")), None)
        if who == "your_words"
        else None,
    )


# What an answer an agent's report started - nobody there to say yes - did not run and left for
# the user (`LivingMixin._waits_you`): a push, a pull request or a command; and why it is no undo.
WAITED = "{what} waits for you: {line} - not {done} (in an answer nobody typed for)"
WAITED_WHY = "Nothing was sent or run: ask for it in your next message"
_SENDS = re.compile(r"\s*(git\s+push|gh\s+pr\s+create)\b")


def _waited_rows(session: Session, project_id: str, window: Window) -> list[Later]:
    """The commands an answer nobody typed for left for the user (`_waited`): on record as not
    run, KOLONİ's own words of it their output (`WAITS_YOU`), in such an answer."""
    found = session.execute(
        select(Command.id, Command.command, Command.created_at, Run.conversation_id)
        .add_columns(Conversation.title)
        .join(Run, Run.id == Command.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            Run.woken.is_(True),
            Run.by_user.is_(False),
            Command.status == "refused",
            Command.output.startswith(WAITS_YOU.partition("{")[0], autoescape=True),
            *window(Command.created_at),
        )
    ).all()
    # (and a tool of a CLI's own it was not let use there: KOLONİ's denied row of it, `_approve`)
    tools = session.execute(
        select(
            ToolCall.id, ToolCall.name, ToolCall.ended_at, ToolCall.agent_id, Run.conversation_id
        )
        .add_columns(Conversation.title)
        .join(Run, Run.id == ToolCall.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            Run.woken.is_(True),
            Run.by_user.is_(False),
            ToolCall.status == "denied",
            ToolCall.result.startswith(WAITS_YOU.partition("{")[0], autoescape=True),
            ToolCall.ended_at.is_not(None),
            *window(cast(When, ToolCall.ended_at)),  # (not None: the line above)
        )
    ).all()
    return [
        (utc(at), None, partial(_waited, command_id, line, utc(at), (cid, title)))
        for command_id, line, at, cid, title in found
    ] + [
        (utc(at), None, partial(_waited, call_id, name, utc(at), (cid, title), agent_id))
        for call_id, name, at, agent_id, cid, title in tools
    ]


def _waited(
    command_id: str, line: str, at: datetime, chat: tuple[str, str], agent: str | None = None
) -> Decision:
    """The row of a command a woken answer left waiting for the user (`WAITED`): no OK, no undo.
    `agent`: a tool of its CLI's own instead (`line` its call's name, `command_id` the call's),
    linked to that agent."""
    sends = None if agent else _SENDS.match(line)
    what = "A command" if sends is None else "A push" if "push" in sends[1] else "A pull request"
    what = "A tool" if agent else what
    line = line.partition("__")[2] if agent else line  # (its CLI's name off: `claude__`)
    shown = json.dumps(said(line) or "", ensure_ascii=False)
    cid, title = chat
    return Decision(
        id=f"{'tool' if agent else 'command'}:{command_id}",
        at=at,
        kind="command",
        who="orchestrator",
        what=WAITED.format(what=what, line=shown, done="sent" if sends else "run"),
        quote=said(line),
        why=None,
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=agent)
        if agent
        else DecisionLink(kind="command", id=command_id),
        undo="none",
        undo_reason=WAITED_WHY,
        seen=None,
    )


# A push Full auto's judge called fine that went on the second key, the user's own sentence
# (`RiskJudgeMixin._push_goes`): the branch, the remote, and that sentence - none of it to OK or
# undo; one whose command then failed, timed out or was stopped - it may have left all the same -
# and one let go whose command never said how it ended (its start never reported: a CLI's).
PUSHED_ON = "Pushed {branch} to {remote}{marks} - on your word: '{quote}'"
# A push on your word: KOLONİ's record of the tests its judge model was shown (`tests_fact`).
PUSH_ON_TESTS = " - the tests as KOLONİ had them then: {tests}"
PUSH_ENDED_ON = (
    "A push of {branch} to {remote}{marks} on your word: '{quote}' - its command {ended}"
)
PUSH_REACHED = "; this repository's record of {remote}'s branch shows it there"
PUSH_NOT_KNOWN = "; whether it reached {remote} is not known: look there"
# How a row says a let-go push's command ended badly, by its status (`Command.status`); any status
# not here but "exited": it did not say how it ended. And the statuses of one never let go.
_NOT_LET = ("refused", "rejected", "proposed", "parked")
_RAN = {
    "exited": "",
    "timed_out": "timed out",
    "killed": "was stopped",
    "interrupted": "was cut off",
}


def _pushed_on_your_word(judged: dict, status: str | None) -> bool:
    """Whether a command's record is a push let go on the judge's "fine" and a sentence of the
    user's (`quote`, beside what it looked at, `push`) - from the moment it was let go, whatever
    came of it (a record kept on a card that asked holds none of these: `_kept`)."""
    return (
        judged.get("kind") == "risk"
        and judged.get("verdict") == "fine"
        and isinstance(judged.get("push"), dict)
        and bool(judged.get("quote"))
        and status not in _NOT_LET
    )


def _pushed_row(
    command_id: str,
    judged: dict,
    at: datetime,
    chat: tuple[str, str],
    end: tuple[str, int | None],
) -> Decision:
    """The row of a push on your word (`_pushed_on_your_word`), the sentence it went on quoted,
    what of it was forced or a standing word's, and the tests' fact its judge model was shown
    (`push_ask.tests_fact`). One whose command did not exit 0
    says so, and whether the repository's own ref of the remote's branch holds the commit it sent
    (`push_judge.reached`: git updates it as the remote takes it) - else that it is not known."""
    pushed, (status, code) = judged["push"], end
    branch = said(str(pushed.get("branch") or "")) or "the branch"
    if pushed.get("tag") or pushed.get("delete"):  # (what it sent is no branch of HEAD's)
        what = "the tag" if pushed.get("tag") else "a delete of"
        branch = f"{what} {said(str(pushed.get('to') or ''))}"
    remote = said(str(pushed.get("remote") or "origin")) or "origin"
    marks = "".join(
        f" ({one})"
        for one, on in (
            ("force", pushed.get("force")),
            ("standing", judged.get("standing")),
            ("in an answer nobody typed for", judged.get("woken")),
        )
        if on
    )
    words = {
        "branch": branch,
        "remote": remote,
        "marks": marks,
        "quote": said(str(judged["quote"])) or "",
    }
    if status == "exited" and code == 0:
        what = PUSHED_ON.format(**words)
    else:
        ended = (
            _RAN.get(status, "has not said how it ended")
            if status != "exited"
            else f"failed (exit {code})"
        )
        reached = PUSH_REACHED if push_judge.reached(pushed) else PUSH_NOT_KNOWN
        what = PUSH_ENDED_ON.format(**words, ended=ended) + reached.format(remote=remote)
    if judged.get("tests"):  # (the tests' fact the judge model was shown, whatever it read)
        what += PUSH_ON_TESTS.format(tests=said(push_ask.tests_said(str(judged["tests"]))))
    return Decision(
        id=f"command:{command_id}",
        at=at,
        kind="command",
        who="your_words",
        what=what,
        quote=None,
        why=None,
        conversation_id=chat[0],
        chat=said(chat[1]),
        link=DecisionLink(kind="command", id=command_id),
        undo="none",
        undo_reason="it was pushed",
        seen=None,
        source="message",
    )


def _unasked(ran: list[tuple]) -> Decision:
    """The one row of a turn's commands run as with Full auto's judge off, every judge refused for
    want of room (`JudgeRoomMixin._as_off`): its sentence (`no_room.unasked_said`: when, which
    providers, how many) and the lines, each with its command's id - its OK is theirs, all."""
    first = min(ran, key=lambda one: one[3])
    names = list(dict.fromkeys(name for one in ran for name in one[2].get("names") or []))
    shown = [said(name) or "" for name in names]
    what = no_room.unasked_said([one[3] for one in ran], shown, len(ran))
    return Decision(
        id=f"unasked:{first[0]}",
        at=max(one[3] for one in ran),
        kind="unasked",
        who="judge",
        what=what,
        quote=None,
        why=None,
        conversation_id=first[4],
        chat=said(first[5]),
        link=DecisionLink(kind="command", id=first[0]),
        undo="none",
        undo_reason="they ran",
        seen=all(_command_seen(one[2]) for one in ran),
        lines=[DecisionLine(id=one[0], command=said(one[1]) or "") for one in ran],
    )


def _not_done(session: Session, project_id: str, window: Window) -> list[Later]:
    """Each turn's "Not done this turn" (`not_done`): what the judge refused (Refuse and go on) and
    the reads outside not read, one row a turn, its lines with what can still be said on each -
    Allow and go on, Leave - while not seen."""
    # (only the turns that have some: a refusal of the judge's on record, or a read not read)
    # (in the period: by when each was refused or not read)
    refused = select(Command.run_id).where(
        func.json_extract(Command.judged, "$.verdict") == "refuse", *window(Command.created_at)
    )
    unread = select(JudgedRead.run_id).where(
        JudgedRead.unread.is_not(None), *window(JudgedRead.created_at)
    )
    found = session.execute(
        select(Run.id, Run.conversation_id, Conversation.title)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            or_(Run.id.in_(refused), Run.id.in_(unread)),
        )
    ).all()
    rows: list[Later] = []
    for run_id, cid, title in found:
        lines = not_done.lines(session, run_id)
        if lines:
            seen = all(line.seen for line in lines)
            at = utc(max(line.at for line in lines))
            rows.append((at, seen, partial(_not_done_row, run_id, cid, title, at, lines)))
    return rows


def _not_done_row(
    run_id: str, cid: str, title: str, at: datetime, lines: list[not_done.Line]
) -> Decision:
    """The row of a turn's list (`_not_done`)."""
    return Decision(
        id=f"not_done:{run_id}",
        at=at,
        kind="not_done",
        who="judge",
        what=f"Not done this turn: {len(lines)}",  # (all of them; `more_lines` past the shown)
        quote=None,
        why=None,
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="command", id=run_id),
        undo="none",
        undo_reason=None,
        seen=all(line.seen for line in lines),
        lines=[
            DecisionLine(
                id=line.id,
                command=said(line.what) or "",
                kind=line.kind,
                why=said(line.why),
                seen=line.seen,
                said=line.said if line.said in ("allowed", "left", "done") else None,
                instead_of=said(line.instead_of),
                why_not=line.why_not,
            )
            for line in lines[: not_done.MOST_LINES]
        ],
        more_lines=max(0, len(lines) - not_done.MOST_LINES) or None,
        open_ids=[line.id for line in lines if not line.seen],
        allow_ids=[line.id for line in lines if not line.seen and not line.why_not],
    )


def _command_seen(judged: dict) -> bool:
    """Whether the user said OK to a command's row (its record's "seen"), as to a card's answer."""
    return bool(judged.get("seen"))


def _task_undo(task: BacklogTask, added: bool) -> str | None:
    """Why today's Change (`backlog.decide`) no longer works on the Orchestrator's word on a task;
    None: it does."""
    if (task.po or {}).get("seen"):
        return "you said OK to it"
    if added:
        return None if task.status == "todo" else "it has started"
    return None if task.status == "proposed" else "you added it since"


def _tasks(session: Session, project_id: str, window: Window) -> list[Later]:
    """The Scout's proposals the Orchestrator took onto the To-do list, or turned down, at Full
    auto. shortcut: `po` keeps no time of the Orchestrator's word; the proposal's own (the same
    turn's end) stands for it - keep the word's time in `po` if the two are seen to differ."""
    found = session.scalars(
        select(BacklogTask).where(
            BacklogTask.project_id == project_id,
            BacklogTask.po.is_not(None),
            *window(BacklogTask.created_at),
        )
    ).all()
    return [
        (utc(task.created_at), _task_seen(task), partial(_task, task))
        for task in found
        if (task.po or {}).get("lead") in ("add", "no")
    ]


def _task_seen(task: BacklogTask) -> bool:
    """Your OK on the Orchestrator's word on a task - or one it turned down that you added since:
    your own word on it, nothing left to OK."""
    po = task.po or {}
    return bool(po.get("seen")) or (po.get("lead") == "no" and task.status != "proposed")


def _task(task: BacklogTask) -> Decision:
    """A row of the Orchestrator's word on a task the Scout proposed: Add or Reject."""
    po = task.po or {}
    added = po["lead"] == "add"
    why_not = _task_undo(task, added)
    return Decision(
        id=f"task:{task.id}",
        at=utc(task.created_at),
        kind="task",
        who="orchestrator",
        what="Decided on a task the Scout proposed",
        quote=said(task.title),
        answer="Add" if added else "Reject",
        why=said(po.get("lead_why")),
        conversation_id=po.get("chat"),
        link=DecisionLink(kind="task", id=task.id),
        undo="none" if why_not else "change",
        undo_reason=why_not,
        seen=_task_seen(task),
    )


def _todo(
    session: Session, project_id: str, since: datetime | None, until: datetime | None
) -> list[Later]:
    """The To-do tasks the Orchestrator - or a sub-agent with the tools - added, changed or marked
    done with add_task and change_task (0.1.14; kept on the task, `backlog._logged`): no OK and no
    undo of their own - the row opens the task, whose own Delete, Edit and status are the way back.
    shortcut: gone with the task (and past its last `backlog.LOGGED`)."""
    found = session.scalars(
        select(BacklogTask).where(BacklogTask.project_id == project_id, BacklogTask.po.is_not(None))
    ).all()
    return [
        (at, None, partial(_todo_row, task, i, entry, at))
        for task in found
        for i, entry in enumerate((task.po or {}).get("log") or [])
        if (at := utc(datetime.fromisoformat(entry["at"])))
        and (since is None or at >= utc(since))
        and (until is None or at < utc(until))
    ]


def _todo_row(task: BacklogTask, i: int, entry: dict, at: datetime) -> Decision:
    """A row of an agent's add or change of a To-do task: "Added to To-do", "Marked done" (its
    evidence as the row's why) or "Changed title, detail" (a title's earlier one as its why) - its
    title quoted, by whom where not the Orchestrator itself."""
    did, by = entry.get("did"), entry.get("by") or ""
    what = (
        "Added to To-do"
        if did == "added"
        else "Marked done"
        if did == "done"
        else "Changed " + ", ".join(entry.get("fields") or [])
    )
    return Decision(
        id=f"todo:{task.id}:{i}",
        at=at,
        kind="task",
        who="orchestrator",
        what=what if by == ORCHESTRATOR else f"{what} (by {by})",
        quote=said(entry.get("title") or task.title),
        # (its evidence; of a changed title, the one before - to read the change back)
        why=said(entry.get("evidence") or (f"was: {entry['was']}" if entry.get("was") else None)),
        conversation_id=entry.get("in"),
        link=DecisionLink(kind="task", id=task.id),
        undo="none",
        undo_reason=None,
        seen=None,
    )


def as_shown(task: BacklogTask, expect: str) -> bool:
    """Whether the Orchestrator's word on a task stands as a row of the log showed it - the
    state its Change acts on (`api.backlog.decide`'s `expect`): "proposed", one it turned down
    and still proposed; "added", one it added, still todo and not OK'd (`backlog.unseen`)."""
    po = task.po or {}
    if expect == "proposed":
        return po.get("lead") == "no" and task.status == "proposed"
    unseen = po.get("lead") == "add" and not po.get("seen")
    return expect == "added" and unseen and task.status == "todo"


def unseen_count(session: Session, project_id: str) -> int:
    """How many of the project's decisions wait for your OK, of any age and of every chat: Not
    seen's rows, uncut - the one count the top bar's pill and a chat's line say too.
    shortcut: reads all the project's judged commands, answers and tasks at each board read (every
    5 s; 86 ms at 3,000 judged commands, measured 26 Nov): count in SQL if a log grows past that."""
    return len(of(session, project_id, unseen=True, undo=False, every=True).rows)


def of(
    session: Session,
    project_id: str,
    since: datetime | None = None,
    until: datetime | None = None,
    unseen: bool = False,
    undo: bool = True,
    every: bool = False,
) -> DecisionLog:
    """What was decided for the user in project `project_id` at or after `since` and before
    `until` (each where given; a time with no zone is UTC's), newest first - the newest `MOST`
    (`every`: all), `more` where there were more. `unseen`: only those that wait for your OK. `undo`
    False: what still undoes an answer is not asked - "none", no reason (a count, which shows no
    undo: `work` reads each chat's work). The judge's "fine" count is 0 for `unseen`."""

    def window(at: When) -> list[ColumnElement[bool]]:
        return [
            *([at >= utc(since)] if since else []),
            *([at < utc(until)] if until else []),
        ]

    commands, fine = _commands(session, project_id, window)
    cards = _cards(session, project_id, window, undo)
    noted = _noted(session, project_id, window)
    rows = [*cards, *commands, *_tasks(session, project_id, window), *noted]
    rows += _todo(session, project_id, since, until)
    rows += _reads(session, project_id, window)
    rows += _not_done(session, project_id, window)
    rows += _taken_in(session, project_id, window)
    rows += _waited_rows(session, project_id, window)
    if unseen:  # (only what waits for your OK - before the cut: one of any age is found)
        rows = [row for row in rows if row[1] is False]
    rows.sort(key=lambda row: row[0], reverse=True)
    shown = rows if every else rows[:MOST]
    return DecisionLog(
        rows=[build() for _at, _seen, build in shown],
        # (Not seen has no period: the judge's "fine" of all time is no count of it - nor waits.)
        judge_fine=0 if unseen else fine,
        more=len(shown) < len(rows),
    )


def _noted(session: Session, project_id: str, window: Window) -> list[Later]:
    """The decisions the Orchestrator noted for the user (note_decision): its words, masked and
    cut as every row's; your OK on them, and Change - your own words to it (`app.api.decisions`)."""
    found = session.execute(
        select(NotedDecision, Run.conversation_id, Conversation.title)
        .join(Run, Run.id == NotedDecision.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project_id, *window(NotedDecision.created_at))
    ).all()
    return [
        (utc(one.created_at), one.seen_at is not None, partial(_noted_row, one, cid, title))
        for one, cid, title in found
    ]


def _noted_row(one: NotedDecision, cid: str, title: str) -> Decision:
    """A row of a decision the Orchestrator noted: Change is always open on it."""
    return Decision(
        id=f"noted:{one.id}",
        at=utc(one.created_at),
        kind="noted",
        who="orchestrator",
        what="Decided",
        quote=said(one.what),
        why=said(one.why),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="noted", id=one.id),
        undo="change",
        undo_reason=None,
        seen=one.seen_at is not None,
    )


# What an agent did that the judge let through, as a row's sentence (`_reads`).
READ_WHAT = {
    "read_file": "Let {who} read a file outside the project without asking",
    "list_dir": "Let {who} list a folder outside the project without asking",
    "search": "Let {who} search a folder outside the project without asking",
}
PICKED = "the pick was made"  # (a pick on the Judge's word: nothing to undo here)


def _reads(session: Session, project_id: str, window: Window) -> list[Later]:
    """The reads outside the project Full auto's judge let through, and done: who read, where,
    and the judge's sentence - each with no OK (seen None), nothing to undo. And a candidate
    KOLONİ picked with no card on the Judge's two orders (`PICK`): KOLONİ's sentence of it, the
    Judge's on its work."""
    found = session.execute(
        select(
            JudgedRead, Agent.name, Agent.parent_agent_id, Run.conversation_id, Conversation.title
        )
        .join(Run, Run.id == JudgedRead.run_id)
        .join(Agent, Agent.id == JudgedRead.agent_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        # (a read that was done: a row is kept as the judge lets it through, before the read)
        .outerjoin(ToolCall, ToolCall.id == JudgedRead.tool_call_id)
        .where(
            Conversation.project_id == project_id,
            or_(ToolCall.status == "succeeded", JudgedRead.action == PICK),
            *window(JudgedRead.created_at),
        )
    ).all()
    # (the turn's own agent by what the user calls it; a sub-agent by its name)
    return [
        (
            utc(one.created_at),
            None,
            partial(_read_row, one, name if parent else "Orchestrator", cid, title),
        )
        for one, name, parent, cid, title in found
    ]


def _read_row(one: JudgedRead, who: str, cid: str, title: str) -> Decision:
    """A row of a read outside the project the judge let through - or of a pick on the Judge's
    word (`PICK`: KOLONİ's own sentence of it is the row's, linked to the candidate picked)."""
    picked = one.action == PICK
    return Decision(
        id=f"read:{one.id}",
        at=utc(one.created_at),
        kind="read",
        who="judge",
        what=one.path
        if picked
        else READ_WHAT.get(one.action, READ_WHAT["read_file"]).format(who=who or "an agent"),
        quote=None if picked else said(one.path),
        why=said(one.why),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=one.agent_id),
        undo="none",
        undo_reason=PICKED if picked else "it was read",
        seen=None,
    )


# What a take-in's row says of the agent's own tests (`waiting.tests_of`).
TESTS_SAID = {"passed": "tests passed", "failed": "tests failed", "none": "no tests of its own"}


def _taken_in(session: Session, project_id: str, window: Window) -> list[Later]:
    """The agents' work the Orchestrator took into the project with take_in (`Merge.taken`, 0.1.14):
    who, on which words of the user's - its own, masked and cut as every row's -, or on its own
    judgement. No OK (nothing to say OK to: it is in, and git's revert takes it out)."""
    found = session.execute(
        select(Merge, Agent.name, Run.conversation_id, Conversation.title)
        .join(Run, Run.id == Merge.run_id)
        .join(Agent, Agent.id == Merge.agent_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project_id,
            func.json_type(Merge.taken) == "object",
            Merge.decided_at.is_not(None),
            *window(cast(When, Merge.decided_at)),  # (not None: the line above)
        )
    ).all()
    return [
        (utc(merge.decided_at), None, partial(_taken_row, merge, name, cid, title))
        for merge, name, cid, title in found
        if (merge.taken or {}).get("by") == "orchestrator" and merge.decided_at is not None
    ]


def _taken_row(merge: Merge, name: str, cid: str, title: str) -> Decision:
    """A row of a take-in: "Took Coder 2's work into the project (3 files, tests passed) - quoting
    words it gave as yours" (the quote the row's: the model's, never checked as the user's) or
    "- on its own judgement"; of work its tests did not vouch for, "although its tests failed"
    (or "did not run") with the reason it gave as the row's why."""
    taken = merge.taken or {}
    # (what that take_in brought in; a record from before it said so: the card's files in)
    brought = taken.get("files")
    applied = [one for one in merge.files if one.get("state") == "applied"]
    files = len(brought) if isinstance(brought, list) else len(applied)
    tests = TESTS_SAID.get(said_of := waiting.tests_of(merge.check), f"tests {said_of}")
    words = taken.get("said")
    how = "quoting words it gave as yours" if words else "on its own judgement"
    n = f"{files} file{'' if files == 1 else 's'}"
    red = waiting.red_said(taken) if taken.get("tests") else None
    return Decision(
        id=f"take_in:{merge.id}",
        at=utc(merge.decided_at or merge.created_at),
        kind="take_in",
        who="orchestrator",
        what=f"Took {name}'s work into the project ({n}) although {red} - {how}"
        if red
        else f"Took {name}'s work into the project ({n}, {tests}) - {how}",
        quote=said(words),
        why=said(taken.get("although")) if red else None,
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=merge.agent_id),
        undo="none",
        undo_reason="uncommitted: each change's own Revert; committed: git's revert of its commit",
        seen=None,
    )
