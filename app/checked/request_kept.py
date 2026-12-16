"""A turn's files in the project as they stand on disk (`as_on_disk`): what a command put back,
on no record, is no work of the turn there."""

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.db.models import Conversation, FileChange, Run, project_of
from app.workspace import WorkspaceError, for_change


def as_on_disk(session: Session, run_id: str, went: dict) -> dict:
    """`went` - a turn's files in the project as its records count them (`merge._went_in`) -
    without each that is now, on disk, as it was before the turn: a command put it back, on no
    record, and nothing of the turn stands there (the line where its work is says so)."""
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
    root = project.root_path
    return {
        path: how
        for path, how in went.items()
        if path not in first
        or first[path].after_from
        or _text(root, path)
        != (None if first[path].kind == "create" else first[path].before_content)
    }


def _text(root: str, path: str) -> str | None:
    """A file's text as KOLONİ reads it (`for_change`); None: not there; "\\0": not read."""
    try:
        return for_change(root, path).read_text_or_none(path)
    except (WorkspaceError, OSError, ValueError):
        return "\0"  # (never a match)
