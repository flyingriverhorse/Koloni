"""The decision log of a project, for Today's Decisions: read only - there is no
way here to add, change or delete one of its rows (the Orchestrator's note_decision only adds one
of its own). The user's OK and Change on a decision it noted are theirs alone, from the
app's own page."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.words import KOLONIS
from app.api.conversations import post_message, queue_or_start
from app.api.deps import get_session, require_origin, require_own_origin
from app.api.usage import over_budget
from app.db.models import Conversation, Message, Project, Run, now
from app.db.turn_models import NotedDecision
from app.judge import masking
from app.nights import decisions
from app.shapes.schemas_at_work import MessageIn, PostMessageOut
from app.shapes.schemas_decisions import DecisionLog
from app.shapes.serialize import message_out, run_out
from app.teams.team import quoted

router = APIRouter(prefix="/api/projects", tags=["decisions"])


# (Not async: it reads the database for as long as a long night takes - in a worker thread, not on
# the event loop.)
@router.get("/{project_id}/decisions", response_model=DecisionLog)
def read(
    project_id: str,
    since: datetime | None = None,
    until: datetime | None = None,
    unseen: bool = False,
    session: Session = Depends(get_session),
):
    """What was decided for the user in the project from `since` until `until` (each where
    given), newest first, and how many commands the judge found fine meanwhile. `unseen`: only
    those that wait for your OK, of any age."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    return _log(session, project_id, since, until, unseen)


def _log(
    session: Session,
    project_id: str | None,
    since: datetime | None,
    until: datetime | None,
    unseen: bool,
) -> DecisionLog:
    try:
        since, until = (None if at is None else decisions.utc(at) for at in (since, until))
    except OverflowError:
        raise HTTPException(422, "since and until must be times UTC can hold") from None
    # shortcut: with no project a card's answer has no Change here (its redo is a project's
    # route); give it one if it is asked for. A noted decision has its own.
    return decisions.of(session, project_id, since, until, unseen, undo=project_id is not None)


plain_router = APIRouter(prefix="/api/decisions", tags=["decisions"])


@plain_router.get("", response_model=DecisionLog)
def read_plain(
    since: datetime | None = None,
    until: datetime | None = None,
    unseen: bool = False,
    session: Session = Depends(get_session),
):
    """The same of the chats with no project (`read`)."""
    return _log(session, None, since, until, unseen)


# --- the user's OK and Change on a decision the Orchestrator noted ----------

noted_router = APIRouter(
    prefix="/api/decisions",
    tags=["decisions"],
    # (the user's own word on it, from the app's own page: never an agent's command)
    dependencies=[Depends(require_origin), Depends(require_own_origin)],
)
# The user's Change, into the decision's own turn while it takes a word (Send now): KOLONİ's id of
# the decision, which the Orchestrator's note_decision answer named, and the user's words - no word
# of the Orchestrator's in a message of the user's (the judges read those).
CHANGE_NOW = "I change your decision {id}: {words}"
# ...and, its turn over, in a turn of KOLONİ's of its chat, as Change and redo's (`redo`): its
# words and the user's quoted, as data.
CHANGE_LATER = (
    KOLONIS + ": the user changed your decision {what} (decision {id}): {words}. Take it into "
    "account and go on with the task."
)


class NotedChangeIn(BaseModel):
    """The user's own words for a decision they change (1 to 1000 characters)."""

    words: str = Field(min_length=1, max_length=1000)


def _noted(session: Session, decision_id: str) -> tuple[NotedDecision, Run]:
    """The noted decision and the turn it was noted in, or 404."""
    row = session.get(NotedDecision, decision_id)
    if row is None:
        raise HTTPException(404, "the Orchestrator noted no decision by that id")
    return row, session.get_one(Run, row.run_id)


@noted_router.post("/{decision_id}/ok", status_code=204)
def noted_ok(decision_id: str, session: Session = Depends(get_session)):
    """The user's OK on a noted decision: it stays in the log, seen."""
    row, _turn = _noted(session, decision_id)
    row.seen_at = row.seen_at or now()
    session.commit()


@noted_router.post("/{decision_id}/change", response_model=PostMessageOut, status_code=201)
async def noted_change(
    decision_id: str, body: NotedChangeIn, request: Request, session: Session = Depends(get_session)
):
    """The user's Change on a noted decision, in their own words: into its turn while that one is
    at work and takes a word - Send now's own way (`post_message`); else in a turn of KOLONİ's of
    its chat, queued behind one at work. Seen once sent."""
    row, turn = _noted(session, decision_id)
    if row.replaced_by:
        raise HTTPException(409, f"This decision was {decisions.REPLACED}.")
    words = " ".join(body.words.split())
    if not words:
        raise HTTPException(422, "say what you decide instead")
    cid = turn.conversation_id
    if over := over_budget(session, session.get_one(Conversation, cid)):
        raise HTTPException(409, f"KOLONİ is {over}.")
    into, _why = request.app.state.runner.takes_word(cid, turn.topic_id)
    if into == turn.id:
        said = MessageIn(
            content=CHANGE_NOW.format(id=row.id, words=words), now=True, topic_id=turn.topic_id
        )
        posted = await post_message(cid, said, request, session)
        row.seen_at = row.seen_at or now()  # (once the word is on record)
        session.commit()
        return posted
    row.seen_at = row.seen_at or now()
    run = Run(conversation_id=cid, topic_id=turn.topic_id)
    queue_or_start(session, run)
    session.add(run)
    session.flush()
    told = CHANGE_LATER.format(
        what=quoted(decisions.said(row.what) or ""), id=row.id, words=quoted(masking.masked(words))
    )
    message = Message(conversation_id=cid, run_id=run.id, role="user", content=told)
    session.add(message)
    session.commit()
    bus = request.app.state.bus
    bus.emit(cid, run.id, "run.started", run_out(run))
    bus.emit(cid, run.id, "message.created", message_out(message))
    if run.status == "running":
        request.app.state.runner.start(run.id)
    return {"message": message_out(message), "run": run_out(run), "queued_why": None}


# What a page from before 0.2.1 hears when it says Allow or Leave on "Not done this turn".
NOT_DONE_GONE = (
    "Not done is gone (0.2.1): a refused command says so on its row and in the answer - ask for it "
    "again in your own words; reload the page"
)


@noted_router.post("/not-done/{run_id}", include_in_schema=False)
async def not_done_gone(run_id: str):
    """An old page's Allow and go on or Leave on a turn's "Not done this turn": 410, saying why
    (no such list since 0.2.1). Nothing runs."""
    del run_id
    raise HTTPException(410, NOT_DONE_GONE)
