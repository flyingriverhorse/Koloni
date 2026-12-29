"""The decision log: what was decided for the user in one project, by whom and why - by the
Orchestrator (the cards it answered, the sub-agents it opened or not, the Scout's To-do proposals it
took or turned down, the To-do tasks it added, changed or marked done), by KOLONİ's judge and by
the user's own words (Check what I said first) - and the
decisions the Orchestrator noted itself with note_decision (`NotedDecision`, the one table of the
log's own, which that tool only adds to), and the reads outside the project Full auto's judge let
through (`JudgedRead`, one by one) - and, on that table, the candidates KOLONİ picked with no card
on the Judge's reading.
Read from the records that keep each of them: no model asked, and nothing writes here - no row is
changed or hidden by an agent. The judge's "fine" on a command is counted, not listed - but for a
push that went on it and on the user's own sentence (`_pushed_row`). Agents' and
models' words are masked, cut and marked where they read like orders (`said`); they are shown,
never given to an agent as orders.
shortcut: read from the records, a row leaves the log where its record changes - the user's
Change and redo clears the Orchestrator's why (`app.nights.redo`; an earlier version's Change
did too), and a task you turned down - one it added, by its row's Change; one it turned
down, rejected on To-do - is deleted (`backlog.decide`); give decisions a table of their own if
the log must keep those."""

import json
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Literal, cast

from sqlalchemy import ColumnElement, and_, case, exists, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app import levels
from app.agent.words import AGENT_TERMINAL
from app.db.judge_models import PICK, JudgedRead
from app.db.models import (
    Agent,
    BacklogTask,
    Command,
    Conversation,
    FileChange,
    Merge,
    Question,
    Run,
    ToolCall,
)
from app.db.turn_models import NotedDecision
from app.judge import injection, no_room, push_ask, push_judge, whole
from app.shapes.schemas_decisions import Decision, DecisionLine, DecisionLink, DecisionLog
from app.shell.commands import OutputMask
from app.teams.roles import COMPUTER
from app.todo.backlog import ORCHESTRATOR
from app.todo.stories import BLANK_LOOKING
from app.toolbox.tools import WRITE_TOOLS
from app.workspace import _cli_home

SAID_MOST = 300  # characters of an agent's or a model's words a row shows
# Rows, the newest: a night of a long To-do may have more (`DecisionLog.more`). Only those are
# built - their words masked and cut (`said`).
# shortcut: Today's "(N not seen)" counts the rows given, not the period's all; count the unseen
# here too if a period of more than MOST is seen to hide some.
MOST = 500
# The card on opening a sub-agent, gone in 0.2.1 (no card asks before an agent opens): the one
# of KOLONİ's cards with these two options - its old rows still show.
SPAWN = ["Approve", "Reject"]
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
    """The other answers a card's row offers for Change and redo, each as it is kept: only one
    shown as it is, none masked, cut or marked. Change and redo takes nothing else
    (`redo._allowed`)."""
    return [one for one in question.options or [] if one != question.answer and said(one) == one]


# Why Change and redo cannot go on with the work of the turn an answer was given in (`work`).
TAKEN_IN = "its work was taken in"
DISCARDED = "its work was discarded"
# ...a waiting card withdrawn as its agent went on with its work (`_waiting_back`: discarded, no
# files, no folder - `waiting.nothing_in`'s way) - its work is on a later card, maybe in (G86).
WENT_ON = "its agent went on with its work later"
WAITS_TAKE_IN = "its work waits for your Take in in its chat"
# ...and in a ☾ Away job's chat (0.2.0: nothing of an old night runs - its kept work never lands
# through a click here).
OLD_JOB = (
    "this was a ☾ Away job of an earlier version: its work is on its card or branch - take it in "
    "there or ask in a new message"
)


def work(session: Session, question: Question) -> tuple[str | None, str | None]:
    """The work of the turn a card was answered in, as it stands: the newest Merge of the copy the
    agent that asked worked in, in that turn - its own, or, where it worked in the copy of the
    agent it works for, that one's, up the line (`merge._line_on_record`'s way, upward; never a
    sibling's copy, nor an agent's above it with a copy of its own) - never another turn's, a
    message of the user's, a To-do story's next task, a plan's work, a rerun, a comparison's side
    or a room's (a Take in or a Discard keeps its Merge) - its id, and why Change and redo
    cannot go on with it, None where it can (a kept copy none of which was taken in). None, None
    where none is on record: the turn changed nothing, or worked in the project itself - a fresh
    turn goes on there. Its state alone is read, never its files' diffs: whether one of them was
    taken in is asked of the database.
    shortcut: a turn that went on with a kept copy - Fix it's, Change and redo's - leaves no
    record of it: the card's own copy, given to it, reads as discarded (refused, never another's
    work). Keep the copy a turn went on in on its record if that is seen.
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
        select(
            Merge.id,
            Merge.status,
            Merge.kept_in,
            taken,
            func.json_array_length(Merge.files),
            func.json_extract(Merge.taken, "$.waits"),
        )
        .join(Run, Run.id == Merge.run_id)
        .where(
            Run.conversation_id == turn.conversation_id,
            Run.topic_id == turn.topic_id,  # (none: IS NULL - a turn on record with no topic)
            Run.created_at >= utc(turn.created_at).replace(tzinfo=None),
            Run.id == turn.id,
            Merge.agent_id == owner,
        )
        .order_by(Merge.created_at.desc())
        .limit(1)
    ).first()
    if found is None:
        return None, None
    merge_id, status, kept_in, some_taken, files, waited = found
    if status == "applied" or some_taken:
        return merge_id, TAKEN_IN
    if status == "pending":
        return merge_id, WAITS_TAKE_IN
    if status == "discarded" and waited and not (files or kept_in):
        return merge_id, WENT_ON
    return merge_id, None if status == "interrupted" and kept_in else DISCARDED


Undo = Literal["change", "change_and_redo", "none"]

# Why an old answer's row is not redone while the agent that asked works (`card_undo`).
AT_WORK = "the agent that asked is still at work"


def card_undo(
    question: Question, at_work: bool, gone: Callable[[], str | None]
) -> tuple[Undo, str | None]:
    """What still undoes the Orchestrator's answer on a card, and why nothing does where nothing
    does: nothing for a card with `leave` set, one the user said OK to, one with no other answer,
    or one whose other answers all hold words masked here (`offered`), nor while the agent that
    asked works (k-soru-2: no Change into its work - the Orchestrator answers for the user no
    more; such a row is an old one). Once it has finished, Change and redo (`app.nights.redo`) -
    not where its work was taken in, discarded or waits for a Take in (`gone`: why, asked only
    then). The row and Change and redo's own click go by this; that click also checks the rest
    (`redo._allowed`)."""
    if question.leave:
        return "none", "the next step ran"
    if question.seen_at is not None:
        return "none", "you said OK to it"
    if not any(one != question.answer for one in question.options or []):
        return "none", "it has no other answer to change to"
    if not offered(question):
        return "none", "its other answers hold words masked here"
    if at_work:
        return "none", AT_WORK
    why = gone()
    return ("none", why) if why else ("change_and_redo", None)


def _cards(session: Session, project_id: str | None, window: Window, undo: bool) -> list[Later]:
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
        seen=question.seen_at is not None,
    )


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


def _commands(session: Session, project_id: str | None, window: Window) -> tuple[list[Later], int]:
    """The commands the judges decided - and how many the judge found fine. The judge's "risky"
    is no row: the user was asked - its card waits for them or they decided it -, nor its "refuse"
    (its row in the chat says it, and the answer: 0.2.1). A record of the check of the user's
    words, gone in 0.2.0, kept from before is none either."""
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
        risk = judged.get("kind") == "risk"
        # (a push that went on the judge's "fine" and a sentence of yours, and ran: its row)
        if _pushed_on_your_word(judged, status, line):
            # (a tag the remote held already shows in git's own words alone: `held_already`)
            tag = (judged.get("push") or {}).get("tag")
            output = select(Command.output).where(Command.id == command_id)
            printed = session.scalar(output) if tag else None
            row = partial(_pushed_row, command_id, judged, utc(at), (cid, title), (status, code))
            build = partial(row, _tag_held(printed or ""))
            rows.append((utc(at), None, build))
            continue
        # (a pull request let go on the push question is no "fine" of the judge's)
        if risk and judged.get("verdict") == "fine" and not judged.get("pr"):
            fine += 1
        # (run where the judge could not look - no model, no room, no answer to go by...: one row
        # a turn, below - not one refused)
        if risk and judged.get("verdict") == "unasked" and status != "refused":
            unasked.setdefault(run_id, []).append((command_id, line, judged, utc(at), cid, title))
    for ran in unasked.values():
        seen = all(_command_seen(one[2]) for one in ran)
        rows.append((max(one[3] for one in ran), seen, partial(_unasked, ran)))
    return rows, fine


# A push that went on the push question's yes, the sentence of the user's the judge quoted
# (`RiskJudgeMixin._push_goes`): the branch, the remote, that sentence and the judge's why - none
# of it to OK or undo; one whose command then failed, timed out or was stopped - it may have left
# all the same - and one let go whose command never said how it ended (its start never reported:
# a CLI's). One that went where the judge could not look (`unjudged`) says so instead of a
# sentence (`ON_ITS_OWN`).
PUSHED_ON = "Pushed {branch} to {remote}{marks} - {on}"
PUSH_ENDED_ON = "A push of {branch} to {remote}{marks} - {on} - its command {ended}"
# ...one that sent nothing: the remote held it already (git's `UP_TO_DATE`).
PUSHED_NOTHING = "Nothing to push: {remote} already had {branch}{marks} - {on}"
UP_TO_DATE = "Everything up-to-date"
ON_YOUR_WORD = "on KOLONİ's judge's reading - it quoted: '{quote}'"
# ...a yes of the judge's that quoted no sentence (an answer whose first word is yes).
ON_JUDGES_YES = "on KOLONİ's judge's yes - it quoted no sentence of yours"
JUDGE_WHY = " (judge: {why})"
ON_ITS_OWN = (
    "KOLONİ's judge could not look at this {what} ({why}): it went on the Orchestrator's own "
    "reading of your words"
)
# ...a pull request let go on it (`RiskJudgeMixin._pr_judged`): the git tool's, take_in's - on its
# `gh pr create` line's row alone (take_in's push line carries the same record).
PR_ON = "Opened a pull request of {branch} into {into} - {on}"
PR_ENDED_ON = "A pull request of {branch} into {into} - {on} - its command {ended}"
# ...what a force push dropped of the remote's branch, said after its marks (`push_ask.DROPPED`:
# "Pushed main to origin (force): it dropped 1 commit origin's main held: '...'"); one whose
# command did not end well says what it drops if it went (`push_ask.DROPPED_IF`).
PUSH_REACHED = "; this repository's record of {remote}'s branch shows it there"
PUSH_NOT_KNOWN = "; whether it reached {remote} is not known: look there"
# ...a pull request whose push went and whose `gh` did not (`take_in_ways._pr_failed`).
PR_PUSHED = "; {branch} itself reached origin - only the pull request was not opened"
# How a row says a let-go push's command ended badly, by its status (`Command.status`); any status
# not here but "exited": it did not say how it ended. And the statuses of one never let go.
_NOT_LET = ("refused", "rejected", "proposed", "parked")
_RAN = {
    "exited": "",
    "timed_out": "timed out",
    "killed": "was stopped",
    "interrupted": "was cut off",
}


def _pushed_on_your_word(judged: dict, status: str | None, line: str = "") -> bool:
    """Whether a command's record is a push let go on the push question - a sentence of the
    user's (`quote`), or where its judge could not look (`unjudged`) - beside what it looked at
    (`push`; a pull request's `pr`, on its `gh pr create` line), from the moment it was let go,
    whatever came of it (a record kept on a card that asked holds none of these: `_kept`)."""
    sent = isinstance(judged.get("push"), dict) or (
        isinstance(judged.get("pr"), dict) and line.startswith("gh pr create")
    )
    return (
        judged.get("kind") == "risk"
        and judged.get("verdict") == "fine"
        and sent
        and bool(judged.get("quote") or judged.get("source") == "message" or judged.get("unjudged"))
        and status not in _NOT_LET
    )


def _tag_held(output: str) -> bool:
    """Whether git said of a tag's push that the remote held it: its own sentence a line of its own,
    and no ref's line beside it (a hook or the remote may print that sentence too)."""
    return UP_TO_DATE in map(str.strip, output.splitlines()) and " -> " not in output


def _ref_said(name: object) -> str:
    """A branch's, a tag's or a remote's name as a row shows it: quoted where it is not plain Latin
    (`push_ask.shown_name`: a name writes no words into the row)."""
    return said(push_ask.shown_name(name)) or ""


def _pushed_row(
    command_id: str,
    judged: dict,
    at: datetime,
    chat: tuple[str, str],
    end: tuple[str, int | None],
    up_to_date: bool = False,
) -> Decision:
    """The row of a push on your word (`_pushed_on_your_word`), the sentence it went on quoted
    with the judge's why - or why its judge could not look -, and what of it was forced or a
    standing word's. One the remote held already sent nothing, and says so. One whose command did
    not exit 0
    says so, and whether the repository's own ref of the remote's branch holds the commit it sent
    (`push_judge.reached`: git updates it as the remote takes it) - else that it is not known.
    `up_to_date`: of a tag, git said so itself (a branch's record says it: `held_already`)."""
    status, code = end
    if not isinstance(judged.get("push"), dict):
        return _pr_row(command_id, judged, at, chat, end)
    pushed = judged["push"]
    went = status == "exited" and code == 0
    nothing = went and (up_to_date if pushed.get("tag") else push_judge.held_already(pushed))
    branch = _ref_said(pushed.get("branch")) or "the branch"
    if pushed.get("tag") or pushed.get("delete"):  # (what it sent is no branch of HEAD's)
        what = "the tag" if pushed.get("tag") else "a delete of"
        branch = f"{what} {_ref_said(pushed.get('to'))}"
    remote = _ref_said(pushed.get("remote")) or "origin"
    marks = "".join(
        f" ({one})"
        for one, on in (
            ("force", pushed.get("force")),
            ("standing", judged.get("standing")),
            ("in an answer nobody typed for", judged.get("woken")),
            (f"by {said(str(judged.get('by') or ''))}", judged.get("by")),
            (
                f"sending files named like secrets: {_secret_names(judged)}",
                judged.get("secrets") and not nothing,
            ),
            (REWRITTEN_MARK, isinstance(pushed.get("rewritten"), dict)),
        )
        if on
    )
    # (what a force push dropped of the remote's branch - k-push-4 G118: on its record alone)
    marks += "" if nothing else _brought_mark(pushed, went)
    form = push_ask.DROPPED if went else push_ask.DROPPED_IF
    drops = push_ask.dropped(pushed, lambda one: said(one) or "", form)
    marks += f": {drops}" if drops else ""
    words = {"branch": branch, "remote": remote, "marks": marks, "on": _went_on(judged, "push")}
    if went:
        what = (PUSHED_NOTHING if nothing else PUSHED_ON).format(**words)
    else:
        ended = (
            _RAN.get(status, "has not said how it ended")
            if status != "exited"
            else f"failed (exit {code})"
        )
        reached = PUSH_REACHED if push_judge.reached(pushed) else PUSH_NOT_KNOWN
        what = PUSH_ENDED_ON.format(**words, ended=ended) + reached.format(remote=remote)
    return _sent_row(command_id, what, at, chat)


# What a push's record says it was shown of git's facts (`JudgeMixin.KEPT_FACTS`; k-push-4 review
# S1): the branch the answer began on rewritten in it, and what it sent of other branches' work as
# the answer began (`push_ask.BROUGHT`) - "would send" where its command did not end well.
REWRITTEN_MARK = "rewritten in this answer"
BROUGHT_MARK = " ({sent} {count} {commits} that {verb} on other branches{names})"


def _brought_mark(pushed: dict, went: bool) -> str:
    """`BROUGHT_MARK` of a push's record ("" none): the first 5 branches named, how many more."""
    count = push_ask.brought(pushed)[0]
    if not count:
        return ""
    listed = push_ask.brought_names(pushed, said)
    return BROUGHT_MARK.format(
        sent="it sent" if went else "if it went, it sent",
        count=count,
        commits="commit" if count == 1 else "commits",
        verb="was" if count == 1 else "were",
        names=f": {listed}" if listed else "",
    )


def _secret_names(judged: dict) -> str:
    """The files named like secrets a push sent, as its row names them (`_pushed_row`, `_pr_row`,
    `_taken_row`): the first 5, and how many more."""
    names = judged.get("secrets")
    if not isinstance(names, list):
        return ""
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    return ", ".join(said(str(one)) or "" for one in names[:5]) + more


def _secrets_mark(names: object) -> str:
    """A row's mark of the files named like secrets it sent or took in ("" for none)."""
    shown = _secret_names({"secrets": names})
    return f" (files named like secrets: {shown})" if names and shown else ""


def _went_on(judged: dict, what: str) -> str:
    """What a push or a pull request let go went on (`_pushed_row`): the user's sentence, with the
    judge's why - or why its judge could not look."""
    why = said(str(judged.get("why") or ""))
    if judged.get("quote") or judged.get("source") == "message":
        quote = said(str(judged.get("quote") or ""))
        quoted = ON_YOUR_WORD.format(quote=quote) if quote else ON_JUDGES_YES
        return quoted + (JUDGE_WHY.format(why=why) if why else "")
    if judged["unjudged"] == levels.NOT_JUDGED:  # (a Full access chat: nothing asked of it)
        return levels.NOT_JUDGED
    return ON_ITS_OWN.format(what=what, why=said(str(judged["unjudged"])))


def _pr_row(
    command_id: str,
    judged: dict,
    at: datetime,
    chat: tuple[str, str],
    end: tuple[str, int | None],
) -> Decision:
    """The row of a pull request let go on the push question (`_pushed_row`'s, of a `pr`)."""
    pr, (status, code) = judged["pr"], end
    branch = _ref_said(pr.get("branch")) or "the branch"
    into = _ref_said(pr.get("into")) or "its base"
    words = {"branch": branch, "into": into, "on": _went_on(judged, "pull request")}
    words["into"] += _secrets_mark(judged.get("secrets"))
    if status == "exited" and code == 0:
        what = PR_ON.format(**words)
    else:
        ended = _RAN.get(status, "has not said how it ended") if status != "exited" else ""
        what = PR_ENDED_ON.format(**words, ended=ended or f"failed (exit {code})")
        what += PR_PUSHED.format(branch=branch) if judged.get("pushed") else ""
    return _sent_row(command_id, what, at, chat)


def _sent_row(command_id: str, what: str, at: datetime, chat: tuple[str, str]) -> Decision:
    """A push's or a pull request's row (`_pushed_row`): none of it to OK or undo."""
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
    """The one row of a turn's commands run where Full auto's judge could not look (its record
    "unasked"): its sentence (`no_room.unasked_said`: when, why - each record's own,
    `no_room.unlooked_why` -, how many) and the lines, each with its command's id - its OK is
    theirs, all."""
    first = min(ran, key=lambda one: one[3])
    whys = [said(no_room.unlooked_why(one[2])) or "" for one in ran]
    what = no_room.unasked_said([one[3] for one in ran], whys, len(ran))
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


def _tasks(session: Session, project_id: str | None, window: Window) -> list[Later]:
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
    session: Session, project_id: str | None, since: datetime | None, until: datetime | None
) -> list[Later]:
    """The To-do tasks the Orchestrator - or a sub-agent with the tools - added, changed or marked
    done with add_task and change_task (0.2.0; kept on the task, `backlog._logged`): no OK and no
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
    project_id: str | None,
    since: datetime | None = None,
    until: datetime | None = None,
    unseen: bool = False,
    undo: bool = True,
    every: bool = False,
) -> DecisionLog:
    """What was decided for the user in project `project_id` (None: in the chats with none) at or
    after `since` and before `until` (each where given; a time with no zone is UTC's), newest
    first - the newest `MOST`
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
    rows += _taken_in(session, project_id, window)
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


def _noted(session: Session, project_id: str | None, window: Window) -> list[Later]:
    """The decisions the Orchestrator noted for the user (note_decision): its words, masked and
    cut as every row's; your OK on them, and Change - your own words to it (`app.api.decisions`)."""
    found = session.execute(
        select(NotedDecision, Run.conversation_id, Conversation.title)
        .join(Run, Run.id == NotedDecision.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project_id, *window(NotedDecision.created_at))
    ).all()
    return [
        (utc(one.created_at), _noted_seen(one), partial(_noted_row, one, cid, title))
        for one, cid, title in found
    ]


def _noted_seen(one: NotedDecision) -> bool:
    """Whether a noted decision waits for your OK no more: seen, or replaced by a later one."""
    return one.seen_at is not None or one.replaced_by is not None


def _noted_row(one: NotedDecision, cid: str, title: str) -> Decision:
    """A row of a decision the Orchestrator noted: Change is open on it - not on one a later
    decision replaced (`REPLACED`)."""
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
        undo="none" if one.replaced_by else "change",
        undo_reason=REPLACED if one.replaced_by else None,
        seen=_noted_seen(one),
    )


# A noted decision's row where the Orchestrator noted a later one in its place (the user's word).
REPLACED = "replaced by a later decision"


# What an agent did that the judge let through, as a row's sentence (`_reads`): outside the
# project, and (0.2.1's `k-yol-kartsiz`) a file step in it the judge was asked of - a secret file,
# a file that steers later work.
READ_WHAT = {
    "read_file": "Let {who} read a file outside the project without asking",
    "list_dir": "Let {who} list a folder outside the project without asking",
    "search": "Let {who} search a folder outside the project without asking",
    "write_file": "Let {who} write a file outside the project without asking",
    "edit_file": "Let {who} change a file outside the project without asking",
    "save_attachment": "Let {who} put an attached file outside the project without asking",
}
IN_PROJECT_WHAT = {
    "read_file": "Let {who} read a secret file without asking",
    "write_file": "Let {who} write a secret file, or one that steers later work, without asking",
    "edit_file": "Let {who} change a secret file, or one that steers later work, without asking",
    "save_attachment": "Let {who} write a secret file, or one that steers later work, without "
    "asking",
}
# A judged step that is no file step (0.2.1's k-ag-kartsiz): its `path` is a host, a site,
# "<server> · <tool>" or a skill's name - and nothing takes it back here.
ACTION_WHAT = {
    "http_request": "Let {who} send a web request without asking",
    "mcp": "Let {who} call an MCP tool without asking",
    "browser_open": "Let {who} open a site without asking",
    "browser_click": "Let {who} act on a site's page without asking",
    "browser_type": "Let {who} type on a site's page without asking",
    "browser_key": "Let {who} act on a site's page without asking",
    "add_skill": "Let {who} add a skill without asking",
    "spawn_agent": "Let {who} give an agent a copy of a secret file without asking",
    **dict.fromkeys(COMPUTER, "Let {who} use a program on your computer without asking"),
}
# A step let through that went, then failed (a send timed out, an MCP tool said it failed).
FAILED_AFTER = " - it failed after it was let through"
PICKED = "the pick was made"  # (a pick on the Judge's word: nothing to undo here)
# A file step that wrote, by its change's record (`FileChange.status`; F708 G129: "it was read"
# was said of a write whose Revert worked).
DONE, REVERTED = "it was done", "it was reverted"
BY_HAND = "it is a CLI's settings file, changed back by hand"  # (`changes.NOT_HERE`: no Revert)


def _reads(session: Session, project_id: str | None, window: Window) -> list[Later]:
    """The reads outside the project Full auto's judge let through, and done: who read, where,
    and the judge's sentence - each with no OK (seen None), nothing to undo but a write's change
    (`_read_undo`). And a candidate
    a recipe's Judge picked with no card (`PICK`, before 0.2.1): KOLONİ's sentence of it, the
    Judge's on its work."""
    changed = (
        select(FileChange.status)
        .where(
            FileChange.run_id == JudgedRead.run_id,
            FileChange.tool_call_id == JudgedRead.tool_call_id,
        )
        .limit(1)
        .scalar_subquery()
    )
    found = session.execute(
        select(
            JudgedRead,
            Agent.name,
            Agent.parent_agent_id,
            Run.conversation_id,
            Conversation.title,
            ToolCall.status,
            changed,
        )
        .join(Run, Run.id == JudgedRead.run_id)
        .join(Agent, Agent.id == JudgedRead.agent_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        # (a read that was done: a row is kept as the judge lets it through, before the read)
        .outerjoin(ToolCall, ToolCall.id == JudgedRead.tool_call_id)
        .where(
            Conversation.project_id == project_id,
            or_(
                ToolCall.status == "succeeded",
                JudgedRead.action == PICK,
                # (a send, an MCP call, a page step let through that left and then failed: it went)
                and_(
                    ToolCall.status == "failed",
                    JudgedRead.action.in_(ACTION_WHAT),
                    JudgedRead.unread.is_(None),
                ),
            ),
            *window(JudgedRead.created_at),
        )
    ).all()
    # (the turn's own agent by what the user calls it; a sub-agent by its name)
    return [
        (
            utc(one.created_at),
            None,
            partial(
                _read_row, one, name if parent else None, cid, title, status == "failed", change
            ),
        )
        for one, name, parent, cid, title, status, change in found
    ]


def _read_undo(one: JudgedRead, change: str | None) -> tuple[Literal["revert", "none"], str | None]:
    """How a judged step is undone, or why not - of a write, by the status of the change it made
    (None: none on record)."""
    if one.action == PICK:
        return "none", PICKED
    if one.action not in WRITE_TOOLS:
        return "none", DONE if one.action in ACTION_WHAT else "it was read"
    if change == "applied" and _cli_home(Path(one.path)) is None:
        return "revert", None
    return "none", {"applied": BY_HAND, "reverted": REVERTED}.get(change or "", DONE)


def _read_row(
    one: JudgedRead,
    sub: str | None,
    cid: str,
    title: str,
    failed: bool = False,
    change: str | None = None,
) -> Decision:
    """A row of a file step the judge let through - outside the project, or in it
    (`IN_PROJECT_WHAT`) - or one that ran where it could not look (its `why` says so: the
    agent's own reading: `who` the Orchestrator, or "agent" for a sub-agent's, `sub` its name); or
    of a pick on the Judge's word (`PICK`: KOLONİ's own sentence of it is the row's, linked to
    the candidate picked). `failed`: a step let through that went and then failed - said so.
    `change`: the status of the change a write made (`_read_undo`)."""
    picked = one.action == PICK
    undo, why_not = _read_undo(one, change)
    what = READ_WHAT if Path(one.path).is_absolute() else IN_PROJECT_WHAT
    what = {**what, **ACTION_WHAT}
    return Decision(
        id=f"read:{one.id}",
        at=utc(one.created_at),
        kind="read",
        who="judge" if one.model or picked else "agent" if sub is not None else "orchestrator",
        what=one.path
        if picked
        else what.get(one.action, what["read_file"]).format(who=sub or "Orchestrator")
        + (FAILED_AFTER if failed else ""),
        quote=None if picked else said(one.path),
        why=said(one.why),
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=one.agent_id),
        undo=undo,
        undo_reason=why_not,
        seen=None,
    )


def _taken_in(session: Session, project_id: str | None, window: Window) -> list[Later]:
    """The agents' work the Orchestrator took into the project with take_in (`Merge.taken`, 0.2.0):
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


def _taken_undo(merge: Merge) -> str:
    """What takes a take-in back out: the user's Revert of each change where it is not committed,
    the git tool's revert of a merged branch's commit - none where its squash brought nothing (no
    commit on its card)."""
    if merge.status == "discarded":
        left = (merge.taken or {}).get("left")
        # (G69: said as it was then - its agent may have gone on there since, and merged it)
        branch = (merge.branch or {}).get("name")
        kept = f"it was left on branch {branch} when it was discarded" if merge.branch else ""
        return "; ".join(filter(None, [kept, left and f"its folder stays in {left}"])) or "-"
    if (merge.commit or {}).get("state") == "pull_request":
        return "the pull request is on GitHub: close it there"
    if (merge.commit or {}).get("state") == "put_in":
        return "not committed: Undo on its card takes it back out"
    if not merge.branch:
        return "not committed: each change's own Revert under Changes takes it back"
    if sha := (merge.commit or {}).get("sha"):
        return f"it is commit {sha[:12]}: ask the Orchestrator to revert it"
    return "the project held all of it already: no commit was made for it"


# The most of a pull request's body a take-in's row says (its card shows all of it).
BODY_SHOWN = 300


def _taken_row(merge: Merge, name: str, cid: str, title: str) -> Decision:
    """A row of a take-in: "Took Coder 2's work into the project (3 files) - quoting your words"
    (the quote the row's, found in the chat's own: `theirs`; of a record from before that look,
    "words it gave as yours") or "- on its own judgement". No word on tests: none runs before a
    take-in (0.2.0)."""
    taken = merge.taken or {}
    # (what that take_in brought in; a record from before it said so: the card's files in)
    brought = taken.get("files")
    applied = [one for one in merge.files if one.get("state") == "applied"]
    files = len(brought) if isinstance(brought, list) else len(applied)
    words = taken.get("said")
    # (`taken["plan"]`: an approved plan's work, as KOLONİ read the run - never the model's words)
    alone = "on the plan you approved" if taken.get("plan") else "on its own judgement"
    quoting = "quoting your words" if taken.get("theirs") else "quoting words it gave as yours"
    how = quoting if words else alone
    n = f"{files} file{'' if files == 1 else 's'}"
    # (0.2.1: its way is the card's - a pull request sent, or a discard that left it on its branch)
    commit, branch = merge.commit or {}, (merge.branch or {}).get("name")
    # (the title it went in with: its commit's - the Orchestrator's message, or KOLONİ's)
    named = said((commit.get("message") or "").partition("\n")[0]) if commit.get("sha") else None
    # (a pull request's body as it was sent, and the title its pushed commit kept from a first try)
    body = said(" ".join(str(commit.get("body") or "").split()))
    kept = said(str(commit.get("pushed_title") or ""))
    did = (
        f"Discarded {name}'s work" + (f", left on branch {branch}" if branch else "")
        if merge.status == "discarded"
        else f"Sent {name}'s work as a pull request ({commit.get('url')})"
        if commit.get("state") == "pull_request"
        else f"Took {name}'s work into the project ({n})"
    ) + (
        f", titled {json.dumps(named, ensure_ascii=False)}"
        if named and merge.status == "applied"
        else ""
    )
    # (what it was told of files named like secrets at the tip it went at: `_told_once`)
    told, tip = (merge.branch or {}).get("named_told"), (merge.branch or {}).get("tip")
    went = merge.status == "applied" and isinstance(told, list) and told[1:2] == [tip]
    did += _secrets_mark(told[0]) if went and isinstance(told, list) else ""
    if commit.get("state") == "pull_request" and merge.status == "applied":
        did += f", its text {json.dumps(body[:BODY_SHOWN], ensure_ascii=False)}" if body else ""
        did += (
            f" (its pushed commit keeps the title {json.dumps(kept, ensure_ascii=False)})"
            if kept
            else ""
        )
    return Decision(
        id=f"take_in:{merge.id}",
        at=utc(merge.decided_at or merge.created_at),
        kind="take_in",
        who="orchestrator",
        what=f"{did} - {how}",
        quote=said(words),
        why=None,
        conversation_id=cid,
        chat=said(title),
        link=DecisionLink(kind="agent", id=merge.agent_id),
        undo="none",
        undo_reason=_taken_undo(merge),
        seen=None,
    )
