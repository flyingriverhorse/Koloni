"""The project's memory, for the user: read it, write a fact, decide on what agents put
forward, and set the standing rules. Every change here is the user's own - so every route
that changes something takes only a request that says it comes from the app's own page
(`require_own_origin`). Reading is open."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent import announce_memory
from app.api.deps import get_session, require_own_origin
from app.db.models import Memory, Message, Project
from app.memory import earlier, preference_words, project_notes
from app.shapes.schemas import (
    MemoryApproveIn,
    MemoryIn,
    MemoryOut,
    MemoryPatch,
    MemorySearchOut,
    PreferencesIn,
    PreferencesOut,
    ProjectMemoryOut,
    RulesIn,
    RulesOut,
)
from app.shapes.serialize import message_out
from app.workspace import koloni, views

router = APIRouter(prefix="/api", tags=["memory"])


def _project(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


def _record(session: Session, memory_id: str) -> tuple[Memory, Project]:
    """The memory record and its project, or 404."""
    record = session.get(Memory, memory_id)
    if record is None:
        raise HTTPException(404, "memory record not found")
    return record, session.get_one(Project, record.project_id)


def _done(request: Request, session: Session, project: Project, change) -> dict:
    """Make a change, tell the project's conversations, and return the record."""
    try:
        record = change()
    except kept.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    announce_memory(request.app.state.session_factory, request.app.state.bus, project.id)
    return kept.out(session, project.root_path, record)


@router.get("/projects/{project_id}/memory", response_model=ProjectMemoryOut)
async def read_memory(project_id: str, session: Session = Depends(get_session)):
    """The project's memory as the page shows it."""
    return kept.overview(session, _project(session, project_id))


@router.get("/projects/{project_id}/memory/search", response_model=MemorySearchOut)
def search_memory(project_id: str, q: str = "", session: Session = Depends(get_session)):
    """What an agent's `recall` would find for these words: the same searches, so the
    user sees what an agent would be shown. Words that say nothing find nothing."""
    project = _project(session, project_id)
    query = kept.one_line(q)[: kept.MAX_QUERY]
    also = kept.also(session, project)
    return {
        "memory": [
            kept.out(session, project.root_path, record, also.linked.get(record.project_id))
            for record in kept.matching(session, project, query, also=also)
        ],
        "turns": earlier.found(session, project.id, query, also),
    }


@router.get(
    "/projects/{project_id}/memory/export",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}}, "description": "The core, as MEMORY.md"}},
)
def export_memory(project_id: str, session: Session = Depends(get_session)):
    """The core as a Markdown file to read or keep. A copy: it is never read back."""
    return Response(
        kept.exported(session, _project(session, project_id)),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="MEMORY.md"'},
    )


@router.post(
    "/projects/{project_id}/memory",
    response_model=MemoryOut,
    status_code=201,
    dependencies=[Depends(require_own_origin)],
)
async def write_fact(
    project_id: str, body: MemoryIn, request: Request, session: Session = Depends(get_session)
):
    """The user writes a fact into the core, in the place of the one on the same subject.
    It may rest on lines of a project file, which are read here and now."""
    project = _project(session, project_id)

    def write():
        source = kept.user_source(project.root_path, body.file, body.start_line, body.end_line)
        return kept.keep_fact(session, project.id, body.text, body.about, source)

    return _done(request, session, project, write)


@router.put(
    "/projects/{project_id}/rules",
    response_model=RulesOut,
    dependencies=[Depends(require_own_origin)],
)
async def set_rules(
    project_id: str, body: RulesIn, request: Request, session: Session = Depends(get_session)
):
    """The user's standing rules for agents working in this project."""
    project = _project(session, project_id)
    try:
        # Into the folder's .koloni/rules.md too (slice 86c), where what is in effect changes.
        if (tidy := kept.check_rules(body.rules)) != kept.rules_in_effect(project):
            koloni.save_rules(project.root_path, tidy)
        kept.change_rules(project, body.rules)
    except (kept.Refused, koloni.Refused) as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    announce_memory(request.app.state.session_factory, request.app.state.bus, project.id)
    return {"rules": kept.rules_in_effect(project)}


@router.put(
    "/projects/{project_id}/project-notes",
    response_model=PreferencesOut,
    dependencies=[Depends(require_own_origin)],
)
async def set_project_notes(
    project_id: str, body: PreferencesIn, request: Request, session: Session = Depends(get_session)
):
    """The Project notes, the rules' second box - what the user kept at turns' ends, a
    line each, as the user corrects them (`project_notes.check`); one text, as the preferences."""
    project = _project(session, project_id)
    try:
        project.project_notes = project_notes.check(body.text)
    except views.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    announce_memory(request.app.state.session_factory, request.app.state.bus, project.id)
    return {"text": project.project_notes}


@router.get("/preferences", response_model=PreferencesOut)
async def read_preferences(session: Session = Depends(get_session)):
    """The user's own preferences: one text, given to every agent in every project."""
    return {"text": kept.preferences(session)}


@router.put(
    "/preferences",
    response_model=PreferencesOut,
    dependencies=[Depends(require_own_origin)],
)
async def set_preferences(body: PreferencesIn, session: Session = Depends(get_session)):
    """Set them; an empty text clears them. shortcut: no project's page is told (they are
    nobody's project's), the page reads the memory again itself after the save."""
    try:
        text = kept.change_preferences(session, body.text)
    except kept.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    return {"text": text}


@router.post(
    "/memory/{memory_id}/add-to-preferences",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def add_to_preferences(
    memory_id: str, request: Request, session: Session = Depends(get_session)
):
    """Add a line the summariser suggested to the preferences; "not now" is `reject`."""
    record, project = _record(session, memory_id)
    return _done(request, session, project, lambda: kept.add_preference(session, record))


@router.post(
    "/memory/{memory_id}/approve",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def approve(
    memory_id: str,
    request: Request,
    body: MemoryApproveIn | None = None,
    session: Session = Depends(get_session),
):
    """Let a waiting note into the core, as it is or with its words corrected."""
    record, project = _record(session, memory_id)
    text = body.text if body else None
    return _done(
        request, session, project, lambda: kept.approve(session, project.root_path, record, text)
    )


@router.post(
    "/memory/{memory_id}/reject",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def reject(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Say no to a waiting note, or take a record out of effect. It stays on record."""
    record, project = _record(session, memory_id)
    return _done(request, session, project, lambda: kept.reject(session, record))


@router.post(
    "/memory/{memory_id}/restore",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def restore(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Take back a record that was rejected or superseded."""
    record, project = _record(session, memory_id)
    return _done(request, session, project, lambda: kept.restore(session, record))


@router.post(
    "/memory/{memory_id}/confirm",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def confirm(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Say of a block that moved: these are the same lines. The record is pinned to
    where they stand now. Anything but a source that moved is a 409."""
    record, project = _record(session, memory_id)
    return _done(
        request, session, project, lambda: kept.confirm(session, project.root_path, record)
    )


@router.patch(
    "/memory/{memory_id}",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def correct(
    memory_id: str,
    body: MemoryPatch,
    request: Request,
    session: Session = Depends(get_session),
):
    """Correct a fact of the core: a new record in its place, the old one superseded."""
    record, project = _record(session, memory_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("text") is None:
        changes.pop("text", None)
    return _done(
        request, session, project, lambda: kept.correct(session, project.root_path, record, changes)
    )


# --- New preferences from your words (suggest_preference, the user's setting, 28 Nov) ----------


class FromWordsOut(BaseModel):
    # "add": your own sentence is added at once, with Undo in the chat (the default); "ask": a card.
    """How the Orchestrator treats a preference the user states in their words: "add" or "ask"."""

    mode: Literal["add", "ask"]


@router.get("/preferences/from-words", response_model=FromWordsOut)
def read_from_words(session: Session = Depends(get_session)):
    """What the Orchestrator does with a preference the user states: add it at once (the
    default), or ask."""
    return {"mode": preference_words.mode(session)}


@router.put(
    "/preferences/from-words",
    response_model=FromWordsOut,
    dependencies=[Depends(require_own_origin)],
)
def set_from_words(body: FromWordsOut, session: Session = Depends(get_session)):
    """The user's setting, for every project: what the Orchestrator does with a preference you
    state - add your sentence at once, or ask you first."""
    preference_words.choose(session, body.mode)
    session.commit()
    return {"mode": preference_words.mode(session)}


@router.post(
    "/preference-lines/{message_id}/undo",
    status_code=204,
    dependencies=[Depends(require_own_origin)],
)
async def undo_preference_line(
    message_id: str, request: Request, session: Session = Depends(get_session)
):
    """Undo on KOLONİ's "Added to your preferences: …" line: exactly that line out of Your
    preferences, the chat's line marked undone - only from the app's own page."""
    message = session.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "no such line")
    try:
        preference_words.undo(session, message)
    except kept.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    request.app.state.bus.emit(
        message.conversation_id, message.run_id, "message.completed", message_out(message)
    )
