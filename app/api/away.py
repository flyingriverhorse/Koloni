"""What is left of ☾ Away (0.1.14: no night starts any more - step 8, S4): an earlier night's
record, read - the project's last night and a chat's cards, what its jobs parked, its report
marked seen. Nothing here starts, stops or goes on with a night, nor runs what one parked: Go
away, I'm back, Stop all, Try again and a parked row's Run are gone (404)."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.db.models import AwayRun, Conversation, Project, now
from app.nights import away, away_night, parked
from app.shapes.schemas import AwayOut

router = APIRouter(prefix="/api", tags=["away"])
OWN = [Depends(require_own_origin)]


class WaitingOut(BaseModel):
    """A row of Waiting for you (`parked.waiting`): what a job parked, why in KOLONİ's words
    alone, and - not decided yet - why it cannot be now (`closed`; None: it can)."""

    id: str
    kind: str  # `parked.KINDS`: "command", "question"...
    task_id: str
    task: str
    conversation_id: str | None
    what: str  # the line or the question, whole: data
    # ...as the page shows it, and its Markdown copies it: secrets masked (`OutputMask`).
    what_shown: str
    cwd: str | None
    why: str
    warn: str | None  # (`injection.NOTE` where it reads like orders)
    options: list[str]
    decision: str | None
    answer: str | None
    result: str | None
    closed: str | None
    held: bool  # (closed for every word, Reject too)
    seq: int
    tip: str | None = None  # (a push's: the commit it pushes - its Run sends it back)
    opens_pr: bool | None = None  # (a push's: its Run opens a pull request too)
    # (a push decided "run": "koloni" where KOLONİ pushed it as the job ended - no Run of theirs)
    by: str | None = None
    place: Literal["copy", "project", "gone"] | None  # (a command's: where it would run)
    danger: str | None  # (its card's sentence)
    wrote: str | None  # (the file an agent wrote that it runs, by its path)


def _away(session: Session, away_id: str) -> AwayRun:
    """The Away card (`AwayRun`), or 404."""
    found = session.get(AwayRun, away_id)
    if found is None:
        raise HTTPException(404, "no such card")
    return found


# (Not async, these two: a report reads the night's records - each job's turns, checks and
# decisions - in a worker thread, not on the event loop; the chat's reads every night it had.)
@router.get("/projects/{project_id}/away", response_model=AwayOut | None)
def read_night(project_id: str, session: Session = Depends(get_session)):
    """The project's night that runs, else its last one; null: it never had one; 404 for an
    unknown project. Only this answer carries the night's strip on Ready for you
    (`away_night`): building it reads every decision of the night, and a chat's snapshot, on
    the event loop, reads every night the chat had."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    night = away.running(session, project_id) or session.scalar(
        select(AwayRun)
        .where(AwayRun.project_id == project_id, AwayRun.status == "ended")
        .order_by(AwayRun.started_at.desc())
        .limit(1)
    )
    if night is None:
        return None
    said = away.report(session, night)
    away_night.add(session, night, said["jobs"], {t.id: t for t in away.tasks_of(session, night)})
    return said


@router.get("/conversations/{cid}/away", response_model=list[AwayOut])
def read_cards(cid: str, session: Session = Depends(get_session)):
    """The cards the Lead put in this chat, oldest first - with their nights."""
    if session.get(Conversation, cid) is None:
        raise HTTPException(404, "conversation not found")
    return [
        away.report(session, one)
        for one in session.scalars(
            select(AwayRun).where(AwayRun.conversation_id == cid).order_by(AwayRun.created_at)
        )
    ]


@router.post("/away/{away_id}/seen", status_code=204, dependencies=OWN)
async def seen(away_id: str, session: Session = Depends(get_session)):
    """The night's report was on the user's screen: KOLONİ opened from now on does not go to it."""
    card = _away(session, away_id)
    if card.status == "ended" and card.seen_at is None:
        card.seen_at = now()
        session.commit()
    return Response(status_code=204)


@router.get("/away/{away_id}/waiting", response_model=list[WaitingOut])
async def read_waiting(away_id: str, session: Session = Depends(get_session)):
    """Waiting for you: what the card's jobs parked, its jobs in order, each in the order
    parked."""
    return parked.waiting(session, _away(session, away_id))
