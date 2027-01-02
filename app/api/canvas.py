"""The routes of what is drawn on a chat's Canvas (`app.canvas`): the page reads it, and changes it
as the user does."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import canvas
from app.api.deps import get_session, require_own_origin
from app.db.models import Conversation

router = APIRouter(prefix="/api/conversations/{conversation_id}/canvas", tags=["canvas"])
By = Literal["model", "user"]


class CanvasThing(BaseModel):
    """A text, a group (`title`) or an arrow (`from`, `to`), and where it stands: `at`, in a group
    from its corner; None where nobody gave it a place. Or where a box of the work stands - its
    node's id, `at` from the Orchestrator's box -: that has none of those, and no `by`."""

    id: str
    text: str | None = None
    title: str | None = None
    from_: str | None = Field(None, alias="from")
    to: str | None = None
    in_: str | None = Field(None, alias="in")
    near: str | None = None
    at: tuple[int, int] | None = None
    size: tuple[int, int] | None = None
    holds: Literal["waiting", "working", "done"] | None = None
    fold: bool | None = None
    mark: bool | None = None
    by: By | None = None
    placed_by: By | None = None


class CanvasOut(BaseModel):
    """What is drawn, as change `seq` left it, and whether there is one to undo or redo."""

    seq: int
    things: list[CanvasThing]
    undo: bool
    redo: bool


class CanvasPatch(BaseModel):
    """A change of the user's, as `canvas.apply` reads it."""

    put: list[dict[str, Any]] = []
    remove: list[str] = []
    laid: dict[str, list[float]] = {}


def _chat(conversation_id: str, session: Session = Depends(get_session)) -> Session:
    """The request's session; 404 where there is no such chat."""
    if session.get(Conversation, conversation_id) is None:
        raise HTTPException(404, "conversation not found")
    return session


def _as_it_stands(session: Session, cid: str) -> dict:
    row = canvas.standing(session, cid)
    things = [{"id": own, **one} for own, one in row.things.items()] if row else []
    ways = canvas.ways(session, cid)
    return {"seq": row.seq if row else 0, "things": things} | {
        way: to is not None for way, to in ways.items()
    }


@router.get("", response_model=CanvasOut, response_model_exclude_none=True)
def read(conversation_id: str, session: Session = Depends(_chat)):
    """What is drawn on the chat's Canvas."""
    return _as_it_stands(session, conversation_id)


@router.patch(
    "",
    response_model=CanvasOut,
    response_model_exclude_none=True,
    dependencies=[Depends(require_own_origin)],
)
async def change(
    conversation_id: str, body: CanvasPatch, request: Request, session: Session = Depends(_chat)
):
    """The user's change, all of it or none (422), on what stands now; then what stands."""
    try:
        seq = canvas.change(session, conversation_id, body.model_dump(), "user")
    except canvas.NotTaken as exc:
        raise HTTPException(422, str(exc)) from None
    if seq is not None:
        request.app.state.bus.emit(conversation_id, None, "canvas.changed", {"seq": seq})
    return _as_it_stands(session, conversation_id)


@router.post(
    "/{way}",
    response_model=CanvasOut,
    response_model_exclude_none=True,
    dependencies=[Depends(require_own_origin)],
)
async def go(
    conversation_id: str,
    way: Literal["undo", "redo"],
    request: Request,
    session: Session = Depends(_chat),
):
    """Undo or redo the newest change, the Orchestrator's or the user's (409: there is none). No
    file and no work changes."""
    try:
        seq = canvas.go(session, conversation_id, way, "user")
    except canvas.NotTaken as exc:
        raise HTTPException(409, str(exc)) from None
    request.app.state.bus.emit(conversation_id, None, "canvas.changed", {"seq": seq})
    return _as_it_stands(session, conversation_id)
