"""What Ready for you adds to each job of a night that ended, for its strip and its Markdown.
Only the night's own read builds it (`app.api.away.read_night`), never a chat's snapshot nor an
action's answer: when the job's turns of the night began and ended, what was decided for the
user in its chat, and what KOLONİ's checks did not do. All of it comes from the records alone: a
time no record holds is None - never the night's own time, nor now - and so is what was not
checked where no record says."""

from datetime import datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from app.checked.proof import TESTS_OFF
from app.db.away_models import Parked
from app.db.models import AwayRun, BacklogTask, Message, Run
from app.shapes.schemas_decisions import Decision

# A Checked note's rows that say a check was not done (`proof.row`), by their kind and state: any
# that did not run ("not_run": the tests - no command, one held by web off, none collected, a
# masked exit -, a kind's check, the Reviewer, a stronger model), the live or browser try's notes
# (not tried: no preview, nobody watching, the tests still failing; no verdict), the notes that
# nothing was - After a change set to Nothing, off for this chat, a recipe's Checks step that checks
# nothing - and its tests off there (a "tests" note, by its sentence: the other such notes say what
# was found, not what was skipped).
NOTHING_CHECKED = frozenset({"not_checked", "chat_off", "recipe_off"})
# shortcut: KOLONİ waits for no check of GitHub's on a push yet (`wait_for_ci`): a job whose
# push you said Run says so; read the record of that wait once there is one.
GITHUB = "GitHub's checks on its push were not waited for"


def _night(away: AwayRun, ended: datetime) -> list[ColumnElement[bool]]:
    """The filter for a turn of the night: put on record between its start and `ended`."""
    began = (away.started_at or ended).replace(tzinfo=None)
    return [Run.created_at >= began, Run.created_at <= ended.replace(tzinfo=None)]


def times(
    session: Session, away: AwayRun, ended: datetime, cid: str
) -> tuple[datetime | None, datetime | None]:
    """When a job's turns of the night in chat `cid` began - the first one's start, or its
    record's time where it has not started - and ended - the latest end; no end while one of them
    is still open, and None, None where the chat had no turn in the night.
    shortcut: one span - a going-on turn of the morning after the user's decisions moves the
    night's end to its own (`away.after_the_night`; Change and redo's turn does not), and the bar
    runs over the hours between; give each turn its span if that misleads."""
    found = session.execute(
        select(Run.created_at, Run.started_at, Run.ended_at).where(
            Run.conversation_id == cid, *_night(away, ended)
        )
    ).all()
    if not found:
        return None, None
    ends = [end for _created, _started, end in found if end is not None]
    began = min(started or created for created, started, _end in found)
    return began, max(ends) if len(ends) == len(found) else None


def _not_done(row: dict) -> bool:
    """Whether a Checked note's row says a check was not done (`NOTHING_CHECKED`) - or not
    counted: a look that gave no verdict line (`review_mixin.STANDS`), whose job's checks are red
    with nothing else to say why."""
    from app.agent.review_mixin import STANDS  # (here: `app.agent` reaches `app.nights`)

    kind, state = row.get("kind"), row.get("state")
    return (
        state == "not_run"
        or str(row.get("text") or "").startswith(STANDS[1:])
        or kind in NOTHING_CHECKED
        or (kind == "try" and state == "note")
        or (kind == "tests" and row.get("text") == TESTS_OFF)
    )


def not_checked(
    session: Session, away: AwayRun, ended: datetime, task: BacklogTask, cid: str
) -> list[str] | None:
    """What KOLONİ's checks did not do on a job's work, in their own sentences: the rows of the
    newest Checked note of its turns of the night that say so (`_not_done`) - and, where the job's
    push row was decided "run" (its push gone), that GitHub's checks were not waited for
    (`GITHUB`). None where the night left no Checked note in its chat (none says what was
    checked)."""
    note = session.execute(
        select(Message.blocks)
        .join(Run, Run.id == Message.run_id)
        .where(Message.role == "checked", Run.conversation_id == cid, *_night(away, ended))
        .order_by(Run.created_at.desc(), Message.created_at.desc())  # (its last turn's)
        .limit(1)
    ).first()
    if note is None:
        return None
    said = [
        str(row.get("text") or "")
        for row in (note.blocks or {}).get("rows") or []
        if _not_done(row)
    ]
    pushed = session.scalar(
        select(Parked.id)
        .where(Parked.task_id == task.id, Parked.kind == "push", Parked.decision == "run")
        .limit(1)
    )
    return said + ([GITHUB] if pushed else [])


def add(session: Session, away: AwayRun, jobs: list[dict], tasks: dict[str, BacklogTask]) -> None:
    """Add to each started job of `away`'s report (`jobs`, as `away.report` made them; `tasks`, its
    tasks by id) its times, the night's decisions in its chat and what was not checked - only where
    the night ended (one at work is not drawn: nothing of it is over). A job with no task or no
    chat yet gets none of them. A decision of no job's chat is on no job."""
    from app.nights import decisions  # (here: `decisions` reaches `away` through `app.agent`)

    ended = away.ended_at
    if away.status != "ended" or away.started_at is None or ended is None:
        return
    # (Nothing of what undoes a row is asked: the strip and its Markdown show none. Every row of
    # the night, not the project's newest `decisions.MOST`: those of a busy job hid an earlier
    # job's.)
    # shortcut: every decision of the night is masked and built, at once, in Ready's read alone (a
    # worker thread); cut each job's to its newest with the real total said ("500 of 812") if a
    # night is seen to hold too many.
    log = decisions.of(session, away.project_id, away.started_at, ended, undo=False, every=True)
    by_chat: dict[str, list[Decision]] = {}
    for row in log.rows:
        if row.conversation_id is not None:
            by_chat.setdefault(row.conversation_id, []).append(row)
    for one in jobs:
        task = tasks.get(one.get("task_id") or "")
        cid = one.get("conversation_id")
        if task is None or not cid:
            continue
        one["started_at"], one["ended_at"] = times(session, away, ended, cid)
        one["decisions"] = by_chat.get(cid, [])
        one["not_checked"] = not_checked(session, away, ended, task, cid)
