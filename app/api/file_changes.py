"""Read the whole diff of a recorded file change or revert an applied change."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app import levels
from app.api.deps import get_session, require_origin, require_own_origin
from app.db.models import Conversation, FileChange, Project, Run
from app.levels import FULL_ACCESS
from app.shapes.schemas import FileChangeDiffOut, FileChangeOut
from app.shapes.serialize import file_change_out
from app.workspace import CliHome, WorkspaceError, for_change, unified_diff
from app.workspace.changes import ChangeConflict, revert_change

router = APIRouter(
    prefix="/api/file-changes", tags=["file changes"], dependencies=[Depends(require_origin)]
)

# The most of a file, before and after together, that is sent whole to be read in the window.
WHOLE_BYTES = 200_000


def _change(session: Session, change_id: str) -> FileChange:
    """The file change row, or 404."""
    change = session.get(FileChange, change_id)
    if change is None:
        raise HTTPException(404, "file change not found")
    return change


@router.get("/{change_id}/diff", response_model=FileChangeDiffOut)
def whole_diff(change_id: str, session: Session = Depends(get_session)):
    """The change's diff with all of the file around it, for the Changes window to open what
    it folded - asked for, one change at a time; events and the snapshot carry three lines
    around each change. Too large a file is refused, and its folds stay folded."""
    change = _change(session, change_id)
    before, after = change.before_content or "", change.after_content or ""
    if len(before.encode()) + len(after.encode()) > WHOLE_BYTES:
        raise HTTPException(413, "the file is too large to show whole")
    lines = max(len(before.splitlines()), len(after.splitlines()))
    return {"diff": unified_diff(before, after, change.path, context=lines)[0]}


def held_by_another(request: Request, root: str, change: FileChange) -> str | None:
    """Why the change cannot be reverted now: an agent other than its own is changing the
    file. A revert cannot wait for it, so it is refused until that one is done. The agent
    whose change this is may hold the file itself; that was never in the way."""
    holder = request.app.state.runner.holds(root, change.path)
    if holder is not None and holder[0] != change.agent_id:
        return f"{holder[1]} is changing {change.path} now; revert this change when it has finished"
    return None


# A change its chat may no longer write where it is (made at Full access, the chat lowered since).
NOT_HERE_NOW = "not reverted: it is outside what this chat may write now"


async def revert_one(request: Request, session: Session, change: FileChange) -> dict:
    """Revert one applied change, or raise 409 with why not; the one revert there is (the
    Revert button's)."""
    run = session.get_one(Run, change.run_id)
    conversation = session.get_one(Conversation, run.conversation_id)
    project = session.get_one(Project, conversation.project_id)
    if why := held_by_another(request, project.root_path, change):
        raise HTTPException(409, why)
    # (a Full access chat's, as its file tools open places - KOLONİ not elevated: `never`'s `wide`)
    wide = conversation.permission_mode == FULL_ACCESS and not levels.elevated()
    ws = for_change(project.root_path, change.path, wide)
    try:  # (a place this chat may no longer write in: said so, not as a file that changed)
        ws.resolve(change.path)
    except CliHome:
        pass  # (a CLI's settings file: `revert_change` says it is changed back by hand)
    except WorkspaceError as exc:
        raise HTTPException(409, f"{NOT_HERE_NOW} ({exc})") from None
    try:
        revert_change(session, ws, change, request.app.state.settings.runtime_root)
    except (ValueError, ChangeConflict, WorkspaceError) as exc:
        raise HTTPException(409, str(exc)) from None
    # Not the doing of a CLI that is at work in a copy of the project and watched there.
    await request.app.state.runner.seen_in_project(project.root_path, {change.path})
    payload = file_change_out(change)
    request.app.state.bus.emit(conversation.id, run.id, "file_change.updated", payload)
    # (the line under its answer goes on saying "In the project" else)
    request.app.state.runner._say_landed(conversation.id, run.id, True, again=True)
    return payload


@router.post(
    "/{change_id}/revert", response_model=FileChangeOut, dependencies=[Depends(require_own_origin)]
)
async def revert(change_id: str, request: Request, session: Session = Depends(get_session)):
    """Revert one applied change (`revert_one`); 409 with why where it cannot be."""
    return await revert_one(request, session, _change(session, change_id))
