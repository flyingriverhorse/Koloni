"""Applying and reverting recorded file changes, never over content that moved on."""

import hashlib
from pathlib import Path, PurePath

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.db.models import Agent, FileChange, Run, now
from app.workspace import (
    CliHome,
    Workspace,
    WorkspaceError,
    attachments,
    in_trees,
    sha256_text,
    unified_diff,
)

# What a deletion stores where other changes store the digest of the new content.
DELETED_SHA = "deleted"


class ChangeConflict(Exception):
    """The file on disk is no longer what the change expects."""


# A file in a CLI's own folder: nothing grants it outside the one call the user said yes to.
# shortcut: so its change is not undone from here; give the revert a card if users want it.
NOT_HERE = "in a CLI's own folder"


def _current_sha(ws: Workspace, path: str, change: FileChange | None = None) -> str | None:
    """The digest of the file as it is now; an unreadable file matches nothing.
    It is of the file's text, or of its bytes for a file the user attached (`after_from`), as
    that change's are. None when the file is not there. It is `NOT_HERE` for a file in a CLI's
    own folder and "unreadable" for one that cannot be read."""
    try:
        if change is not None and change.after_from:
            target = ws.resolve(path)
            return hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else None
        return sha256_text(ws.read_text_or_none(path))
    except CliHome:
        return NOT_HERE
    except (WorkspaceError, OSError):
        return "unreadable"


def _kept(session: Session, change: FileChange, runtime_root: Path | None, id: str) -> bytes | None:
    """The bytes KOLONİ keeps by an id in the store of the change's conversation; None: none."""
    cid = session.get_one(Run, change.run_id).conversation_id
    kept = runtime_root and attachments.path_of(runtime_root, cid, id)
    try:
        return kept.read_bytes() if kept else None
    except OSError:
        return None


def _keep_before(session: Session, change: FileChange, runtime_root: Path, target: Path) -> None:
    """Keep what an attached file is put over by the change's id, beside the conversation's
    attachments and gone with them: no text's record holds it, and Revert puts it back."""
    try:
        cid = session.get_one(Run, change.run_id).conversation_id
        attachments.keep(runtime_root, cid, change.id, target.read_bytes(), None)
    except OSError as exc:
        why = exc.strerror or exc
        raise WorkspaceError(f"could not keep what {change.path} held: {why}") from None


def apply_change(
    session: Session,
    ws: Workspace,
    change: FileChange,
    runtime_root: Path | None = None,
    keeps: bool = True,
) -> str:
    """Write the change if the file still has the content it was planned against.
    `runtime_root` is where KOLONİ keeps attached files: an attached file's change is written
    from there, found again by its id, never from where its record says (`attachments.path_of`).
    `keeps`: whether what it is put over is kept (`_keep_before`) - not in a copy, whose changes go
    in by a merge, which Revert does not take back. Returns the change's new status, "applied" or
    "conflict". If the disk refuses the write, the change is recorded as "failed" and the
    WorkspaceError is raised."""
    error: WorkspaceError | None = None
    if _current_sha(ws, change.path, change) != change.before_sha:
        change.status = "conflict"
    else:
        try:
            if change.kind == "delete":
                ws.delete(change.path)
            elif change.after_from:
                data = _kept(session, change, runtime_root, PurePath(change.after_from).name)
                if data is None or runtime_root is None:
                    raise WorkspaceError("the attached file is no longer kept")
                if change.kind == "create":  # (never over one made meanwhile: a failure)
                    ws.write_new(change.path, data)
                else:
                    if keeps:
                        _keep_before(session, change, runtime_root, ws.resolve(change.path))
                    ws.write_text(change.path, data)
            else:
                ws.write_text(change.path, change.after_content)
            change.status = "applied"
        except WorkspaceError as exc:
            change.status, error = "failed", exc
    change.decided_at = now()
    session.commit()
    if error:
        raise error
    return change.status


def changed_since(change: FileChange, current: str | None) -> str | None:
    """Why the change cannot be reverted over a file whose digest is `current`; None if it can."""
    # A deletion is reverted only while the file is still gone.
    expected = None if change.kind == "delete" else change.after_sha
    if current == NOT_HERE:
        return (
            f"{change.path} can't be undone here: it is a CLI's settings for this whole "
            "computer, which KOLONİ opens one call at a time; change it back by hand"
        )
    return (
        None
        if current == expected
        else (f"{change.path} has changed since this edit; revert it by hand")
    )


def revert_change(
    session: Session, ws: Workspace, change: FileChange, runtime_root: Path | None = None
) -> None:
    """Put back what an applied change replaced, unless the file was edited since. `runtime_root`
    as `apply_change`'s: what an attached file was put over is kept there (`_keep_before`).
    ValueError for a change that is not applied; ChangeConflict when the file changed since."""
    if change.status != "applied":
        raise ValueError("only an applied change can be reverted")
    if why := changed_since(change, _current_sha(ws, change.path, change)):
        raise ChangeConflict(why)
    if change.kind == "create":
        ws.delete(change.path)
    elif change.after_from:
        before = _kept(session, change, runtime_root, change.id)
        if before is None:
            raise ChangeConflict(f"what {change.path} held before is no longer kept")
        ws.write_text(change.path, before)
    else:
        ws.write_text(change.path, change.before_content or "")
    change.status = "reverted"
    change.decided_at = now()
    session.commit()
    if runtime_root and change.after_from:  # (what it was put over is back)
        cid = session.get_one(Run, change.run_id).conversation_id
        attachments.forget(runtime_root, cid, change.id)


def made_by(agent_ids: list[str]) -> tuple:
    """Conditions: the changes these agents made. By their runs too, as a change is always on record
    in its agent's own: `file_changes` has an index of the runs alone, and a look by the agents
    alone reads the whole table."""
    runs = select(Agent.run_id).where(Agent.id.in_(agent_ids))
    return FileChange.run_id.in_(runs), FileChange.agent_id.in_(agent_ids)


def in_copy(session: Session, agent_ids: list[str]) -> list[dict]:
    """What these agents' working copy holds that the project does not, as its record has it.
    Each file is listed once, from what it held when the copy took it to what its last change
    made it, as {path, kind, diff, additions, deletions}, in path order. A file changed back to
    what it was is not listed, and neither is one in KOLONİ's trees.
    shortcut: from the record, not the copy's files - a CLI's own writes are on it from its next
    look; read the copy itself (`copies.Copy.changes`) if that is seen to lag."""
    first: dict[str, FileChange] = {}
    last: dict[str, FileChange] = {}
    for row in session.scalars(
        select(FileChange)
        .where(*made_by(agent_ids), FileChange.status == "in_copy")
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    ):
        if in_trees(row.path):
            continue  # (as a Take in leaves it out: `copies._scan`)
        first.setdefault(row.path, row)
        last[row.path] = row
    files = []
    for path in sorted(first):
        before = first[path].before_content
        after = None if last[path].kind == "delete" else last[path].after_content
        if before == after:
            continue
        diff, additions, deletions = unified_diff(before, after or "", path)
        kind = "delete" if after is None else "create" if before is None else "modify"
        files.append(
            {
                "path": path,
                "kind": kind,
                "diff": diff,
                "additions": additions,
                "deletions": deletions,
            }
        )
    return files
