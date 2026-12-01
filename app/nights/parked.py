"""☾ Away, park and continue: in a job while the user is away, a command's card or a question the
Orchestrator cannot answer does not stop the job - KOLONİ parks it (`Parked`), tells the agent it
waits for the user (a command did not run), and the job goes on. In the morning the user decides
each under Waiting for you, where a job's push waits too, as KOLONİ's own row.

Every word here is KOLONİ's; what is parked - a line, a question - is data, quoted where it is said
to a model, never read as an instruction."""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.away_models import Parked
from app.db.models import (
    AwayRun,
    BacklogTask,
    Command,
    Conversation,
    Merge,
    Project,
    Question,
    Run,
    now,
)
from app.judge import injection
from app.nights import away
from app.nights.away_branch import PUSH_WHY, PUSHED_WHY
from app.shell.cards import REASONS
from app.shell.commands import _BLOCKS, _parts, _program
from app.teams.team import quoted
from app.todo import backlog
from app.workspace.copies import NOT_COPIED

# To the agent whose command was parked (CLI: `deny(text, fixed=True)`).
PARKED = (
    "KOLONİ parked this for the user, who is away: {what}. It did not run. Do what you can "
    "without it, and say in your summary what waits."
)
# ...whose question was.
PARKED_ASKED = (
    "KOLONİ parked this for the user, who is away: {what}. Do what you can without their answer, "
    "and say in your summary what waits."
)
WHY = "{n} parked"  # (a job's reason to wait, `away.turn_ended`)
# Why a question was parked where the Orchestrator gave no answer that counts.
COULD_NOT_ANSWER = "The Orchestrator could not answer it"
# What a package manager's `run` is followed by: a script's name, not a folder.
_RUNNERS = frozenset({"npm", "pnpm", "yarn", "bun"})


def said(line: str, cwd: str | None) -> str:
    """What the agent is told of its parked command."""
    at = f" in {cwd}" if cwd and cwd != "." else ""
    return PARKED.format(what=f"run {quoted(line)}{at}")


def needs_project(line: str, git: bool = False) -> bool:
    """Whether a command needs the project itself, not a copy of it: a stage of it runs git (a
    copy has no `.git` - but a job's worktree has: `git` True), or a word of it names a folder a
    copy leaves out (`copies.NOT_COPIED`: `build`, `dist`...), each word split at `=,;:<>|&()`
    and at slashes - not the script's name after a package manager's `run` (`npm run build`).
    shortcut: a script named by its runner without `run` (`yarn build`) counts as a folder; read
    the runner's own scripts if that keeps a line closed that need not be."""
    for words in _parts(line, _BLOCKS):
        if words and _program(words[0]) == "git" and not git:
            return True
        if words and _program(words[0]) in _RUNNERS and words[1:2] == ["run"]:
            words = words[:2] + words[3:]  # (its script's name is no folder)
        if any(
            part.casefold() in NOT_COPIED
            for word in words
            for piece in re.split(r"[=,;:<>|&()]+", word.strip("'\""))
            for part in re.split(r"[\\/]", piece)
        ):
            return True
    return False


def park(
    session: Session, task: BacklogTask, kind: str, ref_id: str | None, what: str, data: dict
) -> Parked:
    """A row parked for task `task` (a job of an Away) - or the one parked already: the same kind,
    the same line or question, folder and copy, not decided yet, which takes `ref_id` and `data`.
    Not committed."""
    for one in session.scalars(
        select(Parked).where(
            Parked.task_id == task.id,
            Parked.kind == kind,
            Parked.what == what,
            Parked.decision.is_(None),
        )
    ):
        if (one.data.get("cwd"), one.data.get("copy")) == (data.get("cwd"), data.get("copy")):
            # (asked again: the Run in the morning is of this card - its record, the copy's work)
            one.ref_id, one.data = ref_id, data
            return one
    seq = session.scalar(select(func.max(Parked.seq)).where(Parked.away_run_id == task.away_run_id))
    row = Parked(
        away_run_id=task.away_run_id,
        task_id=task.id,
        seq=(seq or 0) + 1,
        kind=kind,
        ref_id=ref_id,
        what=what,
        data=data,
    )
    session.add(row)
    session.flush()
    return row


# --- Waiting for you: the list, a decision, Stop this task --------------------------------------

# Why a row's decision waits (`closed`): all of them...
AT_WORK = "Its job is at work: decide once its turn is over"
LAST = "Waits for this task's other decisions and its going-on turn"
# ...and a command's Run (its Reject stays open).
GONE = "Its copy is gone: there is nothing to run it in"
NEEDS = "Needs the project itself: Take in first"
# (a line of a job on its branch, its work taken in since: it would run on your checkout - a git
# line in a wrapper or a variable too, which no reading of it finds)
BRANCH_GIT = "A line of its branch's worktree: it never runs in your project - run it yourself"
NOWHERE = "Where it would run is not known: Reject it, or run it yourself"
ELSEWHERE = "The project runs commands elsewhere now: Reject it, or set that back"
# ...a line a CLI ran in its own shell (bash's quoting is not PowerShell's), and a server.
CLI_SHELL = "Its CLI's own shell would run it: Reject it, or run it yourself"
SERVER = "A server line: run it yourself"
# Why a line you said Run did not run in the morning, though: where it would run moved since you
# decided - or anything of its job's copy changed after it was parked (an agent's write, a
# command's, a line of this morning's; not for a line that runs none of the project's code).
MOVED = "its copy was taken in after your Run - run it yourself"
WROTE_SINCE = "the job changed files after this was parked: run it yourself"
# ...where it would run in the project, its copy's work (some of it) taken in since it was parked.
TAKEN_IN = "its work was taken in after this was parked: run it yourself"
STOPPED = "Stopped by you."
CLOSED_MEANWHILE = away.CLOSED_MEANWHILE
# What the list's "Runs a file an agent wrote: ..." says of a line not read whole.
UNREAD_FILES = "maybe - KOLONİ could not read all of this line"


class Refused(ValueError):
    """A decision not taken, with its HTTP status: 404 no such row, 409 not now, 422 not so -
    and, a push's, what its second Run is asked over (`notes`)."""

    def __init__(self, status: int, why: str, notes: list[str] | None = None):
        super().__init__(why)
        self.status, self.notes = status, notes


@dataclass(frozen=True)
class Kind:
    """A kind of parked row: the words it is decided with, why its doing word is closed now
    (`closed`: None, open), and - `act` - what its own click does at once (a push); without one,
    a row is decided with the task's others, then one going-on turn (`ready`). `last`: closed
    while another row of its task waits for a decision, or its going-on turn runs."""

    words: frozenset[str]
    closed: Callable[[Session, Parked, BacklogTask], str | None]
    act: Callable[..., Awaitable[str]] | None = None
    last: bool = False


def where(session: Session, row: Parked) -> tuple[Literal["copy", "project", "gone"], Merge | None]:
    """Where a parked command would run now: in the job's copy, kept and untouched ("copy"); in
    the project, some of the copy taken in ("project"); nowhere, the copy thrown
    away or never made ("gone"). With the copy's Merge."""
    copy = row.data.get("copy")
    merge = session.scalar(select(Merge).where(Merge.kept_in == copy).limit(1)) if copy else None
    if merge is not None:
        taken = any(one.get("state") == "applied" for one in merge.files)
        return ("project" if taken else "copy"), merge
    command = session.get(Command, row.ref_id or "") if copy else None
    # (A Take in or a Discard that ended the copy takes its folder off its Merge: by its turn.)
    merge = (
        session.scalar(
            select(Merge)
            .where(Merge.run_id == command.run_id, Merge.kept_in.is_(None))
            .order_by(Merge.decided_at.desc())
            .limit(1)
        )
        if command is not None
        else None
    )
    return ("project" if merge is not None and merge.status == "applied" else "gone"), merge


def gone_on_in(session: Session, run_id: str) -> Merge | None:
    """The kept copy a morning's going-on turn (`run_id`) goes on in, by its rows' own record: the
    newest of the copies its commands were parked in - else the newest kept by the turns that parked
    them -, none of it taken in. Never the chat's newest kept copy of another turn: another topic's,
    a message of the user's. None: a fresh copy."""
    rows = session.scalars(select(Parked).where(Parked.went_on == run_id)).all()
    copies = {row.data.get("copy") for row in rows} - {None}
    asked = {"command": Command, "question": Question}
    turns = {
        one.run_id
        for row in rows
        if row.kind in asked and (one := session.get(asked[row.kind], row.ref_id or ""))
    }
    kept = session.scalars(
        select(Merge)
        .where(Merge.status == "interrupted", Merge.kept_in.is_not(None))
        .where(or_(Merge.kept_in.in_(copies), Merge.run_id.in_(turns)))
        .order_by(Merge.created_at.desc())
    ).all()
    found = next((one for one in kept if one.kept_in in copies), None) or next(iter(kept), None)
    if found is None or any(one.get("state") == "applied" for one in found.files):
        return None
    return found


def _command_closed(session: Session, row: Parked, task: BacklogTask) -> str | None:
    """Why a parked command's Run is closed now - it runs only as it was recorded; None: open."""
    place, _merge = where(session, row)
    if place == "gone":
        return GONE
    if row.data.get("origin") == "cli":
        return CLI_SHELL
    if row.data.get("server"):
        return SERVER
    if row.data.get("needs_project") and place != "project":
        return NEEDS
    if place == "project" and row.data.get("branch"):
        return BRANCH_GIT
    if row.data.get("cwd") is None:  # (a CLI that did not say where its shell stood)
        return NOWHERE
    if row.data.get("moved") and not row.data.get("no_code"):  # (`AwayMixin._mark_moved`)
        return WROTE_SINCE
    project = session.get(Project, task.project_id)
    image = project.docker_image if project and project.exec_location == "docker" else None
    recorded = (row.data.get("location"), row.data.get("image"))
    if project is None or (project.exec_location, image) != recorded:
        return ELSEWHERE
    return None


# A job's push (`AwayBranchMixin._push_row`): KOLONİ's own row - why its Run is closed.
PUSH_TAKEN = "Its work was taken in or discarded: nothing to push"
NOTES_FIRST = "Look at what KOLONİ notes, then Run again"
# (a Run is of the commit the row showed - never a later one made since it was read)
SEEN_MOVED = "Its branch moved since you looked: look at the row again"


def _push_closed(session: Session, row: Parked, _task: BacklogTask) -> str | None:
    """Why a push's Run is closed: its kept worktree was taken in - some of it - or discarded, or
    none is on record (`PUSH_TAKEN`); None: open."""
    tree = row.data.get("tree")
    merge = session.scalar(select(Merge).where(Merge.kept_in == tree).limit(1)) if tree else None
    if merge is None or any(one.get("state") == "applied" for one in merge.files):
        return PUSH_TAKEN
    return None


async def _push_now(
    _session: Session,
    row: Parked,
    task: BacklogTask,
    *,
    runner,
    seen: list[str] | None = None,
    tip: str | None = None,
) -> str:
    """A push row's Run or Reject (`AgentRunner.push_away_branch`): what came of it. A Run is of
    the commit the row showed (`tip`: the page's; `SEEN_MOVED` else). Where it pushed nothing
    (`refused`) the row waits again; where it notes something not seen yet, nothing is decided
    (`Refused` 409 with its `notes`)."""
    if row.decision == "run" and tip != row.data.get("tip"):
        raise Refused(409, SEEN_MOVED)
    done = await runner.push_away_branch(row.away_run_id, task.id, row.decision, seen or [])
    if done["state"] == "asks":
        raise Refused(409, NOTES_FIRST, done["notes"])
    if done["state"] == "refused":
        row.decision = row.decided_at = None
        return done["why"]
    if done["state"] == "rejected":
        return f"Rejected: {row.data.get('branch')} stays as it is"
    return pushed_said(row.data.get("branch"), done)


def pushed_said(branch: str | None, done: dict) -> str:
    """A push row's result once its branch is on origin (`push_away_branch`'s "pushed" or
    "pull_request") - the user's Run, or the job's own ask as its turn ended."""
    said = f"Pushed {branch} to origin as {done['sha'][:7]}"
    if done.get("url"):
        said += f"; pull request: {done['url']}"
    return said + (f" ({done['why']})" if done.get("why") else "")


KINDS: dict[str, Kind] = {
    "command": Kind(frozenset({"run", "reject"}), _command_closed),
    "question": Kind(frozenset({"answer"}), lambda _session, _row, _task: None),
    "push": Kind(frozenset({"run", "reject"}), _push_closed, _push_now, last=True),
}


def at_work(session: Session, task: BacklogTask) -> bool:
    """Whether a turn of the task's chat has not ended - one that waits for the user too."""
    return task.conversation_id is not None and (
        session.scalar(
            select(Run.id)
            .where(Run.conversation_id == task.conversation_id, Run.status.not_in(backlog.ENDED))
            .limit(1)
        )
        is not None
    )


def _undecided(session: Session, task: BacklogTask, but: str = "") -> list[Parked]:
    """The task's rows not decided yet, but the row whose id is `but`."""
    return list(
        session.scalars(
            select(Parked).where(
                Parked.task_id == task.id, Parked.decision.is_(None), Parked.id != but
            )
        )
    )


def _held(session: Session, night: AwayRun, row: Parked, task: BacklogTask) -> str | None:
    """Why no decision of the row is taken now: the user is away (one at a time: a going-on
    turn would be a second job), its job's turn is at work - and, of a `last` kind, its task's
    other rows wait, or its going-on turn runs. None: nothing holds it."""
    if away.running(session, night.project_id) is not None:
        return away.AWAY_NOW
    kind = KINDS.get(row.kind)
    if (
        kind is not None
        and kind.last
        and (
            at_work(session, task)
            or any(not KINDS[one.kind].last for one in _undecided(session, task, row.id))
        )
    ):
        return LAST
    return AT_WORK if at_work(session, task) else None


def closed(session: Session, night: AwayRun, row: Parked, task: BacklogTask) -> str | None:
    """What the list says of a row not decided: why it cannot be (Run) now; None: it can."""
    kind = KINDS.get(row.kind)
    return _held(session, night, row, task) or (kind.closed(session, row, task) if kind else None)


def _why(row: Parked) -> str:
    """Why it was parked: a command's, the card's family (`cards.REASONS`) or the card's own line
    where a judge looked ("KOLONİ's judge: …"), whose why is the judge model's sentence, masked
    and cut where it was read; a push's, `PUSH_WHY` - or `PUSHED_WHY` where KOLONİ pushed it
    itself; a question's reason, the Orchestrator's, quoted."""
    if row.kind == "push":  # (never "before you say so" of one KOLONİ pushed itself)
        return PUSHED_WHY if row.data.get("by") == "koloni" else PUSH_WHY
    if row.kind != "command":
        said = row.data.get("why") or COULD_NOT_ANSWER
        return said if said == COULD_NOT_ANSWER else f"The Orchestrator: {quoted(said)}"
    return row.data.get("judge") or REASONS.get(row.data.get("reason") or "", REASONS["other"])


def waiting(session: Session, night: AwayRun) -> list[dict]:
    """Waiting for you (`WaitingOut`): what an Away parked, its jobs in the card's order, each
    job's in the order parked - not a task's whose chat was deleted, nor Change and redo's
    record (kind "redo")."""
    from app.nights import decisions  # (here: `decisions` reaches this module through `app.agent`)

    order = {job["task_id"]: at for at, job in enumerate(night.jobs) if job.get("task_id")}
    # (Not a Change and redo's record, `redo`: the user's own word, no row of theirs to decide.)
    rows = list(
        session.scalars(select(Parked).where(Parked.away_run_id == night.id, Parked.kind != "redo"))
    )
    tasks = {
        task.id: task
        for task in session.scalars(
            select(BacklogTask).where(BacklogTask.id.in_({row.task_id for row in rows}))
        )
    }
    project = session.get(Project, night.project_id)
    # (a push's: whether its Run opens a pull request too - the project's way now, as it pushes)
    opens_pr = project is not None and project.finish_way == "pull_request"
    found = []
    for row in sorted(rows, key=lambda one: (order.get(one.task_id, len(order)), one.seq)):
        task = tasks.get(row.task_id)
        if task is None or session.get(Conversation, task.conversation_id or "") is None:
            continue
        what_shown, hid = decisions.shown(row.what)
        found.append(
            {
                "id": row.id,
                "kind": row.kind,
                "task_id": task.id,
                "task": task.title,
                "conversation_id": task.conversation_id,
                "what": row.what,
                # (as it is shown and copied: every secret KOLONİ knows, and those known by
                # their shape, masked - `what` whole stays for what runs, KOLONİ's alone)
                "what_shown": what_shown,
                "cwd": row.data.get("cwd"),
                "why": _why(row),
                # (and where what nobody sees was taken out of what is shown: it runs as recorded)
                "warn": injection.NOTE if hid or injection.scan(row.what) else None,
                "options": row.data.get("options") or [],
                "decision": row.decision,
                "answer": row.answer,
                "result": row.result,
                "closed": None if row.decision else closed(session, night, row, task),
                # (no word of it is taken now - Reject too: away, its job at work, or a last kind's)
                "held": not row.decision and _held(session, night, row, task) is not None,
                "seq": row.seq,
                # (a push's: the commit it pushes, sent back with its Run)
                "tip": row.data.get("tip") if row.kind == "push" else None,
                "opens_pr": opens_pr if row.kind == "push" else None,
                "by": row.data.get("by") if row.kind == "push" else None,
                # (where it would run, the card's own sentence, a file an agent wrote it runs)
                "place": where(session, row)[0] if row.kind == "command" else None,
                "danger": row.data.get("danger") or None,
                "wrote": (file or {}).get("rel")
                if (file := row.data.get("file")) and file.get("agents")
                else None,
            }
        )
    return found


def ready(session: Session, task: BacklogTask) -> bool:
    """Every row of a task decided that goes on in its going-on turn (no `act` of its own), and
    one such not gone on yet: the turn may start."""
    rows = [
        one
        for one in session.scalars(select(Parked).where(Parked.task_id == task.id))
        if (kind := KINDS.get(one.kind)) is not None and kind.act is None
    ]
    return all(one.decision for one in rows) and any(
        one.decision != "stop" and one.went_on is None for one in rows
    )


def _answered(row: Parked, word: str, answer: str | None) -> str:
    """A question's answer as the user gave it, stripped - one of its options where it has some:
    `Refused` 422 for an empty answer or one not among them."""
    given, options = (answer or "").strip(), row.data.get("options") or []
    if word == "answer" and (not given or (options and given not in options)):
        raise Refused(422, "answer with one of its options" if options else "an answer, please")
    return given


async def decide(
    session: Session, night: AwayRun, item_id: str, word: str, answer: str | None, **more
) -> BacklogTask | None:
    """The user's word on a parked row. `Refused`: 404 no such row of `night`; 409 decided
    already, held (`_held`) or its Run closed now (a Reject is refused only while the row is
    held, never because its Run is closed), and a push's own refusals from its act (`SEEN_MOVED`,
    `NOTES_FIRST` with its notes: `_push_now`); 422 a word or an answer it does not take. A row
    with an `act` does its work at once (`more`: what it is given - the runner, the notes seen);
    else the task, where this was its last decision (`ready`) - its going-on turn may start - or
    None. Committed."""
    row = session.get(Parked, item_id)
    task = session.get(BacklogTask, row.task_id) if row is not None else None
    kind = KINDS.get(row.kind) if row is not None else None
    if row is None or row.away_run_id != night.id or task is None or kind is None:
        raise Refused(404, "no such item of this card")
    if row.decision is not None:
        raise Refused(409, "decided already")
    if word not in kind.words:
        raise Refused(422, f"a {row.kind} is decided with {', '.join(sorted(kind.words))}")
    if why := _held(session, night, row, task) or (
        kind.closed(session, row, task) if word != "reject" else None
    ):
        raise Refused(409, why)
    given = _answered(row, word, answer)
    row.decision, row.answer, row.decided_at = word, given or None, now()
    if word == "run" and row.kind == "command":  # (where it would run as you said Run)
        row.data = {**row.data, "place": where(session, row)[0]}
    if row.kind == "question" and (question := session.get(Question, row.ref_id or "")):
        question.status, question.answer, question.answered_at = "answered", given, now()
    if kind.act is not None:
        row.result = await kind.act(session, row, task, **more)
        session.commit()
        return None
    session.commit()
    return task if ready(session, task) else None


def close_rows(session: Session, task: BacklogTask) -> None:
    """A task's rows not decided are closed - Stop this task, Try again: nothing of them runs,
    no going-on turn; its parked questions are cancelled. Not committed."""
    for row in _undecided(session, task):
        row.decision, row.decided_at = "stop", now()
        if row.kind == "question" and (question := session.get(Question, row.ref_id or "")):
            question.status = "cancelled"


def stop(session: Session, night: AwayRun, task: BacklogTask) -> None:
    """Stop this task: what waits of it is closed, it is stopped by the user. Committed.
    `Refused` 404 for a task that is no job of `night`."""
    if task.away_run_id != night.id:
        raise Refused(404, "no such job of this card")
    close_rows(session, task)
    task.away_state, task.away_why = "stopped", STOPPED
    session.commit()


# --- the morning: what ran, and the going-on turn (`AwayMixin._go_on_parked`) ---------------------

# The going-on turn's message: KOLONİ's, never the user's (`KOLONIS`; `Run.by_user` False).
GO_ON = "KOLONİ: the user decided: {decided}. Go on with the task."


# How a line you said Run ended, as the going-on message says it (`AwayMixin._run_parked`).
ENDED = {"ran": "ran {what} ({said})", "timed_out": "ran {what}, which timed out ({said})"}
ENDED["stopped"] = "ran {what}, which was stopped ({said})"
# ...and, once for all of them, the secrets held back from them (`AwayMixin._morning`).
HELD = (
    "(secret variables held back from these commands: {names} - the user can pass one on "
    "the Project page, under Commands)"
)


def told(rows: list[Parked]) -> str:
    """The going-on turn's message: each decision of `rows`, in their order (the caller's: as
    parked) - what a Run printed, why one could not run and your answer all quoted, as data (a
    line of its own in them cannot pass for KOLONİ's); what a Run printed that reads like orders
    behind KOLONİ's note (`injection.noted`). A stopped row says nothing. The secrets held back
    from what ran, once (`HELD`)."""
    said = []
    for row in rows:
        what = quoted(row.what)
        if row.decision == "reject":
            said.append(f"rejected {what}")
        elif row.decision == "answer":
            said.append(f"answered {what}: {quoted(row.answer or '')}")
        elif row.decision == "run":
            out = quoted(injection.noted(row.result or GONE, "command"))
            shape = ENDED.get(row.data.get("ended") or "", "could not run {what}: {said}")
            said.append(shape.format(what=what, said=out))
    held = next((row.data["held"] for row in rows if row.data.get("held")), None)
    note = f" {HELD.format(names=', '.join(held))}" if held else ""
    return GO_ON.format(decided="; ".join(said)) + note


def stale(session: Session, row: Parked, task: BacklogTask) -> str | None:
    """Why a line you said Run does not run now, after all: its Run is closed now - or it
    would run elsewhere than where it would have as you said Run (`MOVED`: its copy taken in
    since)."""
    kind = KINDS.get(row.kind)
    if kind is not None and (why := kind.closed(session, row, task)):
        return why
    place = row.data.get("place")
    return MOVED if place is not None and place != where(session, row)[0] else None


def begin(session: Session, task_id: str) -> tuple[str, str, str] | None:
    """The going-on turn on record, "queued" - its rows' `went_on` - where it may start: every
    decision in, the user not away, its job's chat not at work, none started for them yet. Its
    run id, chat and project; None: not now. Committed."""
    task = session.get(BacklogTask, task_id)
    if (
        task is None
        or task.conversation_id is None
        or away.running(session, task.project_id) is not None
        or at_work(session, task)
        or not ready(session, task)
    ):
        return None
    cid = task.conversation_id
    last = session.scalar(
        select(Run).where(Run.conversation_id == cid).order_by(Run.created_at.desc()).limit(1)
    )
    run = Run(
        conversation_id=cid,
        topic_id=last.topic_id if last is not None else None,
        status="queued",
        task_id=task.id,
    )
    session.add(run)
    session.flush()
    for row in session.scalars(
        select(Parked).where(
            Parked.task_id == task.id,
            Parked.went_on.is_(None),
            Parked.decision.is_not(None),
            Parked.decision != "stop",
        )
    ):
        if (kind := KINDS.get(row.kind)) is not None and kind.act is None:
            row.went_on = run.id
    task.status, task.away_state, task.away_why = "doing", None, None
    session.commit()
    return run.id, cid, task.project_id
