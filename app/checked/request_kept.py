"""A turn's files in the project as they stand on disk (`as_on_disk`): what a command put back,
on no record, is no work of the turn there."""

import contextlib
import os
from collections.abc import Collection
from datetime import UTC
from pathlib import Path

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.db.models import Agent, Conversation, FileChange, Run, ShownFile, project_of
from app.workspace import WorkspaceError, for_change
from app.workspace.views import made_here


def as_on_disk(session: Session, run_id: str, went: dict) -> dict:
    """`went` - a turn's files in the project as its records count them (`merge._went_in`) -
    without each that is now, on disk, as it was before the turn: a command put it back, on no
    record, and nothing of the turn stands there (the line where its work is says so). One that a
    command deleted after the turn changed it is "deleted"."""
    run = session.get(Run, run_id)
    conversation = session.get(Conversation, run.conversation_id) if run is not None else None
    project = project_of(session, conversation) if conversation is not None else None
    if project is None or not went:
        return went
    first: dict[str, FileChange] = {}
    for one in session.scalars(
        select(FileChange)
        .where(FileChange.run_id == run_id, FileChange.status == "applied")
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    ):
        first.setdefault(one.path, one)
    now = {}
    for path, how in went.items():
        one = first.get(path)
        if one is not None and not one.after_from:
            text = _text(project.root_path, path)
            if text == (None if one.kind == "create" else one.before_content):
                continue
            how = "deleted" if text is None else how
        now[path] = how
    return now


def made_on_disk(session: Session, run_id: str, named: Collection[str]) -> list[str]:
    """The documents and pictures a turn's agents made in the project (`ShownFile`: a docx, an
    xlsx, a pdf), which no change record holds - what is not text has none -, but for those `named`
    on one: those still there, and written since the turn began. One that was only shown is older.
    (1 Jan 2027, live: "Nothing of this answer is in the project now", beside the letter it made.)
    One an earlier turn made has its row there, and is this turn's too when written while it ran.
    shortcut: by the file's time, so one the user saves meanwhile counts as well.
    """
    run = session.get(Run, run_id)
    conversation = session.get(Conversation, run.conversation_id) if run is not None else None
    project = project_of(session, conversation) if conversation is not None else None
    if run is None or project is None:
        return []
    shown = session.execute(
        select(ShownFile.path, Agent.run_id)
        .join(Agent, ShownFile.agent_id == Agent.id)
        .where(ShownFile.conversation_id == run.conversation_id, ShownFile.copy_owner.is_(None))
        .order_by(ShownFile.created_at, literal_column("shown_files.rowid"))
    ).all()
    own = {path for path, by in shown if by == run_id}
    began = run.created_at.replace(tzinfo=UTC).timestamp()
    ended = run.ended_at.replace(tzinfo=UTC).timestamp() if run.ended_at else float("inf")
    found = []
    for path in dict.fromkeys(path for path, _by in shown):
        if path in named or not made_here(path):
            continue
        with contextlib.suppress(OSError):  # (gone since)
            file = Path(project.root_path, path)
            # (`getctime`: a file copied with its old time, by when it came to stand here)
            written = max(os.path.getmtime(file), os.path.getctime(file))
            if began <= written and (path in own or written <= ended):
                found.append(path)
    return found


def _text(root: str, path: str) -> str | None:
    """A file's text as KOLONİ reads it (`for_change`); None: not there; "\\0": not read."""
    try:
        return for_change(root, path).read_text_or_none(path)
    except (WorkspaceError, OSError, ValueError):
        return "\0"  # (never a match)
