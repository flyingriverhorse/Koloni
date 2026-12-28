"""The routes of a source learned from the chat (learn_source): the user's Stop, and Undo. The
Orchestrator starts one (`app.agent.learn_mixin`); its line's message is its id here."""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_session, require_own_origin
from app.db.models import Conversation, Message, Project, ProjectKnowledge
from app.memory import knowledge, knows, learning
from app.shapes.serialize import message_out
from app.workspace.views import Refused

router = APIRouter(
    prefix="/api/learnings", tags=["knowledge"], dependencies=[Depends(require_own_origin)]
)


@router.post("/{message_id}/stop", status_code=204)
async def stop_learning(message_id: str, request: Request):
    """KOLONİ learns this source no more: no note comes of it, and no answer wakes. A guide that
    was there before stays as it was (a repository's or a folder's kept code may be the new one).
    409 where it is over, or there is none by that id."""
    if not request.app.state.runner.stop_learning(message_id):
        raise HTTPException(409, "it is not learning any more")


@router.post("/{message_id}/undo", status_code=204)
async def undo_learning(message_id: str, request: Request, session: Session = Depends(get_session)):
    """What a learning newly made goes, however it ended: its source on Memory's page, its guide and
    the pages it kept. 409 where it made none, or somebody changed it or learned it again since."""
    line = session.get(Message, message_id)
    if line is None or not line.learning:
        raise HTTPException(404, "learning not found")
    mark = {**(line.blocks or {})["learning"]}
    if not (made := mark.pop("stamp", None)):
        raise HTTPException(409, "there is nothing of it to undo")
    chat = session.get_one(Conversation, line.conversation_id)
    project = session.get(Project, chat.project_id or "")
    row = session.get(ProjectKnowledge, mark["knowledge_id"])
    if project is None or row is None:
        raise HTTPException(409, "it is gone from Memory's sources already")
    root, known = project.root_path, knows.knowledge_of(row)
    if (
        knowledge.learning(root, known)
        or learning.users(session, row, all_chats=True)
        or learning.stamp(root, row) != made
    ):
        raise HTTPException(
            409, f"{row.topic} was changed or learned again since: remove it on Memory › Sources"
        )
    try:
        await asyncio.to_thread(learning.take_out, root, known)
    except (Refused, OSError) as exc:
        why = getattr(exc, "strerror", None) or exc
        raise HTTPException(409, f"not all of it could be deleted: {why}") from None
    session.delete(row)
    line.blocks = {"learning": {**mark, "status": "undone"}}
    session.commit()
    request.app.state.bus.emit(chat.id, line.run_id, "message.completed", message_out(line))
