"""The project's memory, for the user: read it, write a fact, take out what an agent learned, and
set the standing rules. Every change here is the user's own - so every route
that changes something takes only a request that says it comes from the app's own page
(`require_own_origin`). Reading is open."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import text as sql
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent import announce_memory
from app.api.deps import get_session, require_own_origin
from app.db.models import Memory, Message, Project
from app.memory import earlier, learned, preference_words, project_notes
from app.memory.around import Around
from app.shapes.schemas import (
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
from app.workspace import views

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


# (Not async: hundreds of sentences take seconds to read - in a worker thread, not on the event
# loop.)
@router.get("/projects/{project_id}/memory", response_model=ProjectMemoryOut)
def read_memory(
    project_id: str,
    past: int = Query(kept.MAX_PAST, ge=0),
    session: Session = Depends(get_session),
):
    """The project's memory as the page shows it, with the lines kept from suggestions. `past`: how
    many of what is no longer in effect, the newest first."""
    # One moment of the database for all of its queries: a decision may be made between two of them.
    session.execute(sql("BEGIN"))
    project = _project(session, project_id)
    lines = preference_words.kept_lines(session, project)
    around = Around(session, project.id, project.root_path, lines)
    found = [kept.out(session, project.root_path, one, around=around) for one in lines]
    marked = preference_words.unconfirmed(session)
    return {
        **kept.overview(session, project, past),
        "from_words": found,
        "unconfirmed": marked,
        "unconfirmed_heard": preference_words.heard_as(session, marked),
    }


@router.get("/projects/{project_id}/memory/search", response_model=MemorySearchOut)
def search_memory(project_id: str, q: str = "", session: Session = Depends(get_session)):
    """What an agent's `recall` would find for these words: the same searches, so the
    user sees what an agent would be shown. Words that say nothing find nothing."""
    project = _project(session, project_id)
    query = kept.one_line(q)[: kept.MAX_QUERY]
    also = kept.also(session, project)
    records = kept.matching(session, project, query, also=also)
    around = Around(session, project.id, project.root_path, records)
    return {
        "memory": [
            kept.out(session, project.root_path, one, also.linked.get(one.project_id), around)
            for one in records
        ],
        "turns": earlier.found(session, project.id, query, also),
    }


@router.get(
    "/projects/{project_id}/memory/export",
    response_class=Response,
    responses={
        200: {"content": {"text/markdown": {}}, "description": "What was learned, as MEMORY.md"}
    },
)
def export_memory(project_id: str, session: Session = Depends(get_session)):
    """What the project learned, as a Markdown file to keep. A copy: it is never read back."""
    return Response(
        kept.exported(session, _project(session, project_id)),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="MEMORY.md"'},
    )


@router.get("/projects/{project_id}/memory/{memory_id}", response_model=MemoryOut)
def one_memory(project_id: str, memory_id: str, session: Session = Depends(get_session)):
    """One record, wherever it stands, for a line in a chat of the project: also one the page has
    not loaded, or another project's, by that project's name (its file is not looked at here)."""
    here = _project(session, project_id)
    record, project = _record(session, memory_id)
    elsewhere = None if project.id == here.id else project.name
    return kept.out(session, here.root_path, record, elsewhere)


@router.post(
    "/projects/{project_id}/memory",
    response_model=MemoryOut,
    status_code=201,
    dependencies=[Depends(require_own_origin)],
)
async def write_fact(
    project_id: str, body: MemoryIn, request: Request, session: Session = Depends(get_session)
):
    """The user writes a sentence, in the place of the one on the same subject.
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
        preference_words.save_rules(project, body.rules)  # (into .koloni/rules.md too)
    except kept.Refused as exc:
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
    """The Project notes, the rules' second box - what the user keeps for the project, a
    line each, as the user writes them (`project_notes.check`); one text, as the preferences."""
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
    before = kept.preferences(session)
    try:
        text = kept.change_preferences(session, body.text)
    except kept.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    preference_words.typed(session, before, text)  # (a marked line typed back: theirs)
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
    """Every project, on a suggestion's card: its line into the preferences; "not now" is
    `reject`."""
    record, project = _record(session, memory_id)

    def add():
        kept.add_preference(session, record)
        record.noted_by = {**(record.noted_by or {}), "kept_in": "all"}
        preference_words.unmark(session, record.text)  # (the user's click confirms it)
        session.commit()
        return record

    return _done(request, session, project, add)


@router.post(
    "/memory/{memory_id}/add-to-rules",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def add_to_rules(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """This project, on a suggestion's card: the user's own sentence into the project's rules
    (and its .koloni/rules.md) - only from the app's own page: no agent writes a rule."""
    record, project = _record(session, memory_id)
    return _done(
        request, session, project, lambda: preference_words.add_to_rules(session, project, record)
    )


class MoveIn(BaseModel):
    """Where a kept line goes: "project" (this project's rules) or "all" (Your preferences)."""

    to: Literal["project", "all"]


@router.post(
    "/memory/{memory_id}/move",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def move_line(
    memory_id: str, body: MoveIn, request: Request, session: Session = Depends(get_session)
):
    """Move a line kept from a suggestion between Your preferences and this project's rules."""
    record, project = _record(session, memory_id)
    return _done(
        request, session, project, lambda: preference_words.move(session, project, record, body.to)
    )


@router.post(
    "/memory/{memory_id}/remove-line",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def remove_line(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Take a line kept from a suggestion out of wherever it is kept; its record says so."""
    record, project = _record(session, memory_id)

    def remove():
        preference_words.remove(session, project, record)
        session.commit()
        return record

    return _done(request, session, project, remove)


@router.post(
    "/memory/{memory_id}/undo",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def undo(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Undo on the chat's "Learned: …" line: the sentence out, what it replaced back."""
    record, project = _record(session, memory_id)
    return _done(request, session, project, lambda: learned.undo(session, record))


@router.post(
    "/memory/{memory_id}/reject",
    response_model=MemoryOut,
    dependencies=[Depends(require_own_origin)],
)
async def reject(memory_id: str, request: Request, session: Session = Depends(get_session)):
    """Say no to a suggestion, or take a record out of effect. It stays on record."""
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
    """Say of a record whose source changed or moved: still true. A new record takes its place, on
    the lines where they stand now or, where they are not found, on the user's word (the source
    state "confirmed"). Anything but such a source is a 409."""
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
    """Correct a sentence, yours or an agent's: a new record of yours takes its place."""
    record, project = _record(session, memory_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("text") is None:
        changes.pop("text", None)
    return _done(
        request, session, project, lambda: kept.correct(session, project.root_path, record, changes)
    )


# --- New preferences from your words (suggest_preference, the user's setting) ----------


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


class LineIn(BaseModel):
    """A line of Your preferences, as it stands there."""

    line: str


@router.post(
    "/preferences/keep-as-mine",
    status_code=204,
    dependencies=[Depends(require_own_origin)],
)
def keep_as_mine(body: LineIn, session: Session = Depends(get_session)):
    """Keep as mine on a line of Your preferences added by itself: the user confirms it, and what
    decides whether a command may run reads it from now on - only from the app's own page."""
    if not preference_words.unmark(session, body.line):
        raise HTTPException(404, "that line is not one added by itself")
    session.commit()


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
    _on_line(request, session, message_id, preference_words.undo)


@router.post(
    "/preference-lines/{message_id}/keep",
    status_code=204,
    dependencies=[Depends(require_own_origin)],
)
async def keep_preference_line(
    message_id: str, request: Request, session: Session = Depends(get_session)
):
    """Keep it anyway on KOLONİ's "Not kept, for this task only: …" line: the suggestion waits on
    its card again (never added by itself) - only from the app's own page."""
    _on_line(request, session, message_id, preference_words.keep_anyway)


def _on_line(request: Request, session: Session, message_id: str, change) -> None:
    """Do `change` on KOLONİ's line in the chat, commit, and show the line as it is now."""
    message = session.get(Message, message_id)
    if message is None:
        raise HTTPException(404, "no such line")
    try:
        record = change(session, message)
    except kept.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from None
    session.commit()
    request.app.state.bus.emit(
        message.conversation_id, message.run_id, "message.completed", message_out(message)
    )
    announce_memory(request.app.state.session_factory, request.app.state.bus, record.project_id)
