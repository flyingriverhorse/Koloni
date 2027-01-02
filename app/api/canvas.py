"""The routes of what is drawn on a chat's Canvas (`app.canvas`): the page reads it, and changes it
as the user does."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import canvas, canvas_chart
from app.api.deps import get_session, require_own_origin
from app.db.models import Conversation

router = APIRouter(prefix="/api/conversations/{conversation_id}/canvas", tags=["canvas"])
By = Literal["model", "user"]


class CanvasChart(BaseModel):
    """What a chart is of: a file of the project, and its columns; `x` None: the row's number."""

    file: str
    as_: Literal["line", "bars", "numbers", "table"] = Field(alias="as")
    x: str | None = None
    y: list[str]
    title: str | None = None


class CanvasThing(BaseModel):
    """A text, a chart, a group (`title`) or an arrow (`from`, `to`), and where it stands: `at`, in
    a group from its corner; None where nobody gave it a place. Or where a box of the work stands -
    its node's id, `at` from the Orchestrator's box -: that has none of those, and no `by`."""

    id: str
    text: str | None = None
    chart: CanvasChart | None = None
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


class CanvasReadingOut(BaseModel):
    """What a chart's file held when it was last read (`canvas_chart.look`): `rows`, each x and
    every y, None where there is no number; `total`, how many the file has; `passed`, how
    many more were passed over, with more cells than the header. `missing`: columns
    asked for that are not there, and then `columns`, those that are. `open`: its last line has no
    line break yet, and is left out. `whose`: the agent in whose
    working copy it was read. `why`: what keeps the file from being read now."""

    rows: list[list[float | str | None]]
    total: int
    passed: int
    missing: list[str]
    columns: list[str]
    open: bool
    whose: str | None
    read_at: datetime | None
    why: str | None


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


@router.get("/{thing}/reading", response_model=CanvasReadingOut)
def reading(conversation_id: str, thing: str, request: Request, session: Session = Depends(_chat)):
    """What a chart on the chat's Canvas shows now; its file is read where it has changed."""
    row = canvas.standing(session, conversation_id)
    chart = row.things.get(thing, {}).get("chart") if row else None
    if chart is None:
        raise HTTPException(404, "no such chart on the Canvas")
    runner = request.app.state.runner
    among = canvas_chart.places(runner, session, conversation_id)
    read = canvas_chart.look(session, conversation_id, thing, chart, among)
    return read | {"whose": runner._name_of(read["owner"]) if read["owner"] else None}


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
