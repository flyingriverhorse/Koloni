"""Routes for projects: the folders KOLONİ works in. Opening, deleting and every setting
of a project is the user's, from the app's own page; reading is open, except that listing a
GitHub repository's issues reads GitHub as the user and is the app's own page's alone. Also a
project's git state, Files window, Changes, shared folder, project map and its `.koloni/`
settings."""

import asyncio
import base64
import binascii
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, literal_column, select, text, update
from sqlalchemy.orm import Session

from app import git
from app.agent import announce, branch_held
from app.agent.chain import busy_runs, outlived
from app.api.deps import get_session, keyed_if_read_by_the_app, require_origin, require_own_origin
from app.api.teams import chat_rows
from app.checked import test_found
from app.db.models import (
    Agent,
    AllowedCommand,
    AllowedWeb,
    AwayRun,
    BacklogTask,
    Base,
    Conversation,
    Memory,
    Project,
    ProjectKnowledge,
    Role,
    Run,
    ToolCall,
    now,
)
from app.db.settings_models import app_settings
from app.memory import knowledge, knows, one_line
from app.shapes.schemas import (
    AllowedWebOut,
    ChatRulesOut,
    DiagramPictureIn,
    FileChangeDiffOut,
    FileHistoryOut,
    GitChangeOut,
    GitOut,
    GitSwitchIn,
    KoloniUseIn,
    OthersInstructionsOut,
    PartTestIn,
    ProjectDeletePreviewOut,
    ProjectEntryOut,
    ProjectFileOut,
    ProjectIn,
    ProjectMapOut,
    ProjectOut,
    ProjectPatch,
    SharedFileOut,
    SharedPathIn,
)
from app.shapes.serialize import allowed_command_out, allowed_web_out
from app.teams import handoff
from app.toolbox import diagram, git_issues
from app.workspace import (
    Workspace,
    WorkspaceError,
    copy_git,
    far_or_device,
    koloni,
    listed_folder,
    not_a_project,
    opening,
    project_files,
    project_map,
    shared,
    views,
)

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("", response_model=list[ProjectOut])
def list_projects(session: Session = Depends(get_session)):
    """Every project, oldest first."""
    return session.scalars(select(Project).order_by(Project.created_at)).all()


# Whether adding a project makes its folder a git repository by itself (0.1.14). The suite turns it
# off but in the tests of it (`tests/conftest.py`); the page's button does it all the same.
FIRST_ON_ADD = True


# Any existing folder made a project - one its agents then work in: the user's to open, from the
# app's own page.
@router.post(
    "", response_model=ProjectOut, status_code=201, dependencies=[Depends(require_own_origin)]
)
def create_project(
    body: ProjectIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Open an existing folder as a project, one its agents then work in: the user's to open,
    from the app's own page. 422 for a folder that does not exist or is not a full path, a share
    or device path, or one KOLONİ cannot open; a folder already opened answers 200 with its
    project. A folder in no git repository is made one, with its first commit (`git_start` says
    what was done, or why not: it is added all the same)."""
    root = Path(body.root_path).expanduser()
    # (A share or a device is refused before it is looked at on disk: a share is dialled.)
    if far_or_device(str(root)) or not root.is_absolute() or not root.is_dir():
        raise HTTPException(422, f"{body.root_path} is not an existing folder")
    root = root.resolve()
    if far_or_device(str(root)):  # (led there by a link)
        raise HTTPException(422, f"{body.root_path} leads to a network or device path")
    if why := not_a_project(root):
        raise HTTPException(422, f"{body.root_path} cannot be opened as a folder: {why}")
    existing = session.scalar(select(Project).where(Project.root_path == str(root)))
    if existing:
        response.status_code = 200
        return existing
    project = Project(name=body.name or root.name, root_path=str(root))
    if FIRST_ON_ADD:
        _first_commit(project, request)
    session.add(project)
    session.commit()
    return project


# What the project's git_start says where its first commit was not made - and, where the button can
# make it now, that it does (`first_wanted`, asked again after the failure).
NOT_MADE = "KOLONİ made no first commit in this folder: {why}."
WHY_MOST = 500
TRY_AGAIN = " Its agents work in copies of it until then; “Make this a git repository” tries again."


def _first_commit(project: Project, request: Request) -> None:
    """Make the project's folder a git repository with its first commit, where it is in none (or
    has no `.git` at all), and keep on it what was done or why not. 409 where
    another click is making it already: what that one says is kept."""
    no_hooks = request.app.state.settings.runtime_root / "no-hooks"
    root = Path(project.root_path)
    try:
        said = git.first_commit(root, no_hooks)
    except git.Refused as exc:
        if str(exc) == git.FIRST_BUSY:
            raise HTTPException(409, f"{project.name}: {exc}") from None
        said = _not_made(root, exc)
    except (
        OSError,
        ValueError,
    ) as exc:  # (a folder that cannot be written, a name git cannot take)
        said = _not_made(root, exc)
    if said is not None:
        project.git_start = said


def _not_made(root: Path, exc: Exception) -> str:
    try:
        again = git.first_wanted(root)
    except (git.Refused, OSError):
        again = False
    # (git's words, and a name in them, on one line and cut: they are kept and shown on the page.)
    why = one_line(str(exc))
    why = why if len(why) <= WHY_MOST else why[: WHY_MOST - 1] + "…"
    return NOT_MADE.format(why=why.rstrip(".")) + (TRY_AGAIN if again else "")


@router.get("/{project_id}/git-start", dependencies=[Depends(require_origin)])
def git_start_offered(project_id: str, session: Session = Depends(get_session)) -> dict:
    """For the Project page: whether “Make this a git repository” is offered - the folder is in
    no repository - or why it cannot be (null where it
    is not wanted: a repository with a commit, a folder inside a bigger one)."""
    try:
        return {"offered": git.first_wanted(Path(_root(session, project_id))), "why_not": None}
    except git.Refused as exc:
        return {"offered": False, "why_not": str(exc)}


@router.post(
    "/{project_id}/git-start", response_model=ProjectOut, dependencies=[Depends(require_own_origin)]
)
def make_git_start(project_id: str, request: Request, session: Session = Depends(get_session)):
    """“Make this a git repository”: what adding a project does now, for one added before 0.1.14
    or whose first commit failed - the user's click, from the app's own page. 409 while a turn of
    the project runs - its agents may be writing in the folder -, or another click makes it. A
    finished agent's work that waits (a Take in, a kept copy) is no reason: it is in its copy, and
    the first commit takes only the folder's own files into a new repository."""
    project = _project(session, project_id)
    of_it = Run.conversation_id.in_(
        select(Conversation.id).where(Conversation.project_id == project.id)
    )
    if why := outlived(session, of_it):
        raise HTTPException(409, why)
    if session.scalar(
        select(Run.id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(Conversation.project_id == project.id, busy_runs())
        .limit(1)
    ):
        raise HTTPException(409, "a turn of the project is running — wait for it to end")
    _first_commit(project, request)
    session.commit()
    return project


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, session: Session = Depends(get_session)):
    """One project; 404 if it is not there."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.get("/{project_id}/delete-preview", response_model=ProjectDeletePreviewOut)
def delete_preview(project_id: str, session: Session = Depends(get_session)):
    """What a delete of the project takes from KOLONİ, counted for its dialog."""
    _project(session, project_id)

    def count(model) -> int:
        return (
            session.scalar(
                select(func.count()).select_from(model).where(model.project_id == project_id)
            )
            or 0
        )

    return {
        "chats": count(Conversation),
        "memory": count(Memory),
        "tasks": count(BacklogTask),
        "knowledge": count(ProjectKnowledge),
    }


@router.delete("/{project_id}", status_code=204, dependencies=[Depends(require_own_origin)])
async def delete_project(
    project_id: str, request: Request, session: Session = Depends(get_session)
):
    """KOLONİ's record of the project gone for good, in one transaction: its chats with all
    of their turns, its memory, knowledge, To-do, nights and usage. Not
    while anything of it is at work (409, why in words). Its folder, files, git and .koloni/
    are never touched - but KOLONİ's own worktrees and copies in .koloni/ go
    (`copy_git.drop_project`); KOLONİ's own files of its chats go as a chat's delete takes them
    (`_forget_files`: CLI sessions, attachments, kept sides of a commit). On the loop, as the
    app's clock is.
    shortcut: KOLONİ's own model call after a turn that ended (the Scout's proposals) is
    not waited for; a row of the project it writes after the delete is refused by the foreign
    key. Wait for it here if that bites."""
    from app.api.conversations import (  # (it imports this module)
        _cli_sessions,
        _delete_for_good,
        _forget_files,
        _remove,
    )

    project = _project(session, project_id)
    # A write first, that changes nothing: no other writer commits until this does, so
    # nothing starts in the project between the checks below and the delete.
    session.execute(update(Project).where(Project.id == project_id).values(name=Project.name))
    chats = list(
        session.scalars(select(Conversation.id).where(Conversation.project_id == project_id))
    )
    if why := _at_work(session, project, chats, request.app.state.runner):
        raise HTTPException(409, why)
    learned = set(
        session.scalars(
            select(ProjectKnowledge.id).where(ProjectKnowledge.project_id == project_id)
        )
    )
    kept = _cli_sessions(session, chats)
    if chats:
        _delete_for_good(session, chats)
    session.execute(text("DELETE FROM said_in_turns WHERE project_id = :p"), {"p": project_id})
    # Rows kept by the project's id alone (its allowed commands, ...).
    for table in Base.metadata.sorted_tables:
        column = table.c.get("project_id")
        if column is not None and not column.foreign_keys:
            session.execute(delete(table).where(column == project_id))
    for role in session.scalars(select(Role)):
        if any(one["knowledge_id"] in learned for one in role.knows or []):
            role.knows = [one for one in role.knows if one["knowledge_id"] not in learned]
            role.updated_at = now()
    for other in session.scalars(select(Project).where(Project.id != project_id)):
        if project_id in (other.memory_links or []):
            # (Else the other's next save of its links is refused: one is not a project.)
            other.memory_links = [one for one in other.memory_links if one != project_id]
    root = Path(project.root_path)
    _remove(session, Project.__table__, Project.id == project_id)
    session.commit()
    _forget_files(request, session, chats, kept)
    await asyncio.to_thread(copy_git.drop_project, root, request.app.state.settings.runtime_root)
    return Response(status_code=204)


def _at_work(session: Session, project: Project, chats: list[str], runner) -> str | None:
    """Why the project is not deleted now: a turn of it at work or waiting, a command it
    started still running, work of it waiting to be applied, a night of it, or knowledge of
    it learning."""
    if held := branch_held(session, project.id):
        return held[1]
    if any(runner.commands.live_outputs(cid) for cid in chats):
        # (Kept running past its turn - a dev server - it would go on with no card to stop it.)
        return "a command it started is still running: stop it first"
    if why := runner.checks_in(project.id):  # (one waiting for the machine starts later)
        return why
    if session.scalar(
        select(AwayRun.id)
        .where(AwayRun.project_id == project.id, AwayRun.status == "running")
        .limit(1)
    ):
        return "its jobs are being worked on while you're away: stop them first"
    rows = session.scalars(
        select(ProjectKnowledge).where(ProjectKnowledge.project_id == project.id)
    )
    if any(knowledge.learning(project.root_path, knows.knowledge_of(row)) for row in rows):
        return "its knowledge is learning: delete the project once that is done"
    return None


@router.get("/{project_id}/sites", response_model=list[AllowedWebOut])
def project_sites(project_id: str, session: Session = Depends(get_session)):
    """The sites the project's agents' browsers open, oldest first: read
    as a chat's rules are, from anywhere; changed only from the app's own page (web_requests)."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    return session.scalars(
        select(AllowedWeb)
        .where(AllowedWeb.project_id == project_id)
        .order_by(AllowedWeb.created_at, literal_column("allowed_web.rowid"))
    )


@router.get("/{project_id}/allowed", response_model=list[ChatRulesOut])
def project_allowed(project_id: str, session: Session = Depends(get_session)):
    """What runs without asking in each chat of the project (the Project page): its
    "Always run" commands made here and its web rules, by chat, newest chat first; chats with
    none left out. Read as a chat's rules are, from anywhere; changed by their own endpoints.
    The sites, the project's, are `/sites`."""
    if session.get(Project, project_id) is None:
        raise HTTPException(404, "project not found")
    chats = session.scalars(
        select(Conversation)
        .where(Conversation.project_id == project_id)
        .order_by(Conversation.updated_at.desc())
    ).all()
    commands = session.scalars(
        select(AllowedCommand)
        .where(AllowedCommand.project_id == project_id)
        .order_by(AllowedCommand.created_at, literal_column("allowed_commands.rowid"))
    ).all()
    web = session.scalars(
        select(AllowedWeb)
        .where(AllowedWeb.conversation_id.in_([chat.id for chat in chats]))
        .order_by(AllowedWeb.created_at, literal_column("allowed_web.rowid"))
    ).all()
    listed = [
        {
            "conversation_id": chat.id,
            "title": chat.title,
            "commands": [
                allowed_command_out(rule) for rule in commands if rule.conversation_id == chat.id
            ],
            "web": [allowed_web_out(rule) for rule in web if rule.conversation_id == chat.id],
        }
        for chat in chats
    ]
    return [chat for chat in listed if chat["commands"] or chat["web"]]


def checked_folders(given: list[str], root: str | None = None) -> list[str]:
    """Folders to work in besides a project, as they really are - or 422 with why not.
    Never the project's own folder `root`, nor one in it (listed, it seemed added). One
    that holds it may be: an agent in a working copy is refused the project's
    files through it (`OF_THE_PROJECT`), so its work still goes in by Take in only."""
    try:
        folders = [listed_folder(folder) for folder in given]
    except WorkspaceError as exc:
        raise HTTPException(422, str(exc)) from None
    own = Path(root).resolve() if root else None
    for entry, folder in zip(given, folders, strict=True):
        if own and folder.is_relative_to(own):
            raise HTTPException(
                422,
                f"{entry} is the project's own folder, or in it: its agents "
                "work there already, so it is not added",
            )
    return list(dict.fromkeys(str(folder) for folder in folders))


def _root(session: Session, project_id: str) -> str:
    """The project's folder, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project.root_path


def _answer(read, *args):
    """What `read` gives, or the HTTP error of what the Files code refuses."""
    try:
        return read(*args)
    except project_files.Refused as refused:
        raise HTTPException(refused.status, str(refused)) from None


# shortcut: the latest reports only, one per branch or folder; page them if users ask for more.
MOST_REPORTS = 20


def _reports(session: Session, project: Project, seen: dict) -> list[dict]:
    """What agents of the project said with report_git, latest first and one per branch or
    worktree, each with whether git shows it now. The agent's words, as text."""
    root = Path(project.root_path)
    folders = {git.folder_key(one["path"], root) for one in seen["worktrees"]}
    found, had = [], set()
    for arguments, at, agent in session.execute(
        select(ToolCall.arguments, ToolCall.started_at, Agent.name)
        .join(Agent, Agent.id == ToolCall.agent_id)
        .join(Run, Run.id == ToolCall.run_id)
        .join(Conversation, Conversation.id == Run.conversation_id)
        .where(
            Conversation.project_id == project.id,
            ToolCall.name == "report_git",
            ToolCall.status == "succeeded",
        )
        .order_by(ToolCall.started_at.desc())
        .limit(MOST_REPORTS * 5)
    ):
        try:
            said = git.reported(json.loads(arguments), root)
        except (ValueError, TypeError, AttributeError):
            continue  # (not JSON, not an object, or refused when it was said)
        branch, worktree = said.get("branch"), said.get("worktree")
        if (branch, worktree) in had or not (branch or worktree):
            continue
        had.add((branch, worktree))
        found.append(
            {
                "branch": branch,
                "worktree": worktree,
                "merge_into": said.get("merge_into"),
                "why": said.get("why"),
                "commits": said.get("commits"),
                "agent": agent,
                "at": at,
                "seen": (not branch or branch in seen["names"])
                and (not worktree or git.folder_key(worktree, root) in folders),
            }
        )
        if len(found) == MOST_REPORTS:
            break
    return found


@router.get(
    "/{project_id}/git", response_model=GitOut | None, dependencies=[Depends(require_origin)]
)
def project_git(project_id: str, session: Session = Depends(get_session)):
    """The project's git for the top bar and its map, read with git only: null
    where the project is not a repository's top folder, or git does not answer in time."""
    project = _project(session, project_id)
    root = Path(project.root_path)
    seen = git.look(root)
    return _git_out(session, project, seen, git.unsaved(root) if seen else None)


@router.get("/{project_id}/pull-request", dependencies=[Depends(require_origin)])
def pull_request_ready(project_id: str, session: Session = Depends(get_session)) -> dict:
    """For the Project page: whether a finished branch can go as a pull request - null -
    or why not (gh not installed or not logged in, no GitHub remote). Runs gh, not git's push."""
    return {"why_not": git.pr_ready(Path(_project(session, project_id).root_path))[1]}


@router.post("/{project_id}/github-issues", dependencies=[Depends(require_own_origin)])
def github_issues(project_id: str, session: Session = Depends(get_session)) -> dict:
    """ "From a GitHub issue…": the open issues of the project's GitHub repository, read
    with the user's own gh - or none, and why (gh not installed or logged in, no GitHub remote).
    A POST from the app's own page only: it reads GitHub as the user."""
    found, why = git_issues.issues(Path(_project(session, project_id).root_path))
    return {"why_not": why, "issues": found}


def _git_out(session: Session, project: Project, seen: dict | None, unsaved: str | None):
    """The project's git as the page is told of it, with the reports of agents and why a
    branch switch is blocked; None where there is no git."""
    if seen is None:
        return None
    held = branch_held(session, project.id)
    return {
        **seen,
        "reports": _reports(session, project, seen),
        "commit": app_settings(session).git_commit,
        "switch_blocked": held[1] if held else unsaved,
    }


@router.post(
    "/{project_id}/git/switch",
    response_model=GitOut | None,
    dependencies=[Depends(require_own_origin)],
)
async def switch_branch(
    project_id: str, body: GitSwitchIn, request: Request, session: Session = Depends(get_session)
):
    """The git map's Switch to, or New branch from here - from the app's own page
    only (an agent's request must not move the project under another's work). Not while a
    turn of the project runs, a Take in or a kept copy waits, or the working tree holds what
    is not committed (409, why in words); a turn that starts meanwhile waits for it
    (`AgentRunner.switching`). The project's git as it is afterwards."""
    project = _project(session, project_id)
    root = Path(project.root_path)
    async with request.app.state.runner.switching(project.root_path):
        held = branch_held(session, project.id)
        if why := held[1] if held else await asyncio.to_thread(git.unsaved, root):
            raise HTTPException(409, why)
        try:
            await asyncio.to_thread(
                git.switch, root, body.name, body.new, request.app.state.settings.runtime_root
            )
        except git.Refused as refused:
            raise HTTPException(422, str(refused)) from None
    seen = await asyncio.to_thread(git.look, root)
    unsaved = await asyncio.to_thread(git.unsaved, root) if seen else None
    return _git_out(session, project, seen, unsaved)


# The Files window: the project's tree one level at a time, and a file read only.
# `ref`, a branch's full name from the git map, reads that branch from git instead -
# without switching to it - and Changes is what it changed since it left the project's branch.
@router.get(
    "/{project_id}/files",
    response_model=list[ProjectEntryOut],
    dependencies=[Depends(require_origin)],
)
def project_files_of(
    project_id: str, path: str = "", ref: str | None = None, session: Session = Depends(get_session)
):
    """One level of the project's tree for the Files window; with `ref`, a branch's full name
    from the git map, that branch is read from git instead - without switching to it."""
    root = _root(session, project_id)
    return (
        _answer(project_files.listing_at, root, ref, path)
        if ref
        else _answer(project_files.listing, root, path)
    )


@router.get(
    "/{project_id}/file", response_model=ProjectFileOut, dependencies=[Depends(require_origin)]
)
def project_file(
    project_id: str, path: str, ref: str | None = None, session: Session = Depends(get_session)
):
    """A file of the project, read only; with `ref`, as that branch has it."""
    root = _root(session, project_id)
    return (
        _answer(project_files.text_at, root, ref, path)
        if ref
        else _answer(project_files.text_of, root, path)
    )


# The Workspace's Changes tab - what git says is changed, and one file's diff.
@router.get(
    "/{project_id}/changes",
    response_model=list[GitChangeOut] | None,
    dependencies=[Depends(require_origin)],
)
def project_changes(
    project_id: str, ref: str | None = None, session: Session = Depends(get_session)
):
    """What git says is changed, for the Changes tab (with `ref`, what that branch changed
    since it left the project's branch). null where the project shows no git: the tab lists
    KOLONİ's own record then. With `ref`, null where the project has no commit to compare from,
    and 404 where git refuses."""
    root = _root(session, project_id)
    return _answer(project_files.changes_at, root, ref) if ref else git.changes(Path(root))


@router.get(
    "/{project_id}/changes/diff",
    response_model=FileChangeDiffOut,
    dependencies=[Depends(require_origin)],
)
def project_change_diff(
    project_id: str,
    path: str,
    ref: str | None = None,
    side: Literal["head", "staged", "worktree"] = "head",
    session: Session = Depends(get_session),
):
    """One file's diff. `side`: what is staged of the file, or what is not
    staged yet; a branch (`ref`) has one side."""
    root = _root(session, project_id)
    return (
        _answer(project_files.diff_at, root, ref, path)
        if ref
        else _answer(project_files.diff_of, root, path, side)
    )


# The last works KOLONİ has on record of one file, for the line over it in the
# Workspace; the path vetted as the file endpoints vet theirs (a secret: 404, nothing said).
@router.get(
    "/{project_id}/file-history",
    response_model=list[FileHistoryOut] | None,
    dependencies=[Depends(require_origin)],
)
def project_file_history(project_id: str, path: str, session: Session = Depends(get_session)):
    """The last works KOLONİ has on record of one file, for the line over it in the
    Workspace; the path is vetted as the file endpoints vet theirs (a secret: 404, nothing said)."""
    root = Path(_root(session, project_id)).resolve()
    if not path or _answer(project_files._where, root, path) == root:
        raise HTTPException(404, "no such file")
    return handoff.on_file(session, project_id, path)


class ProjectPathIn(BaseModel):
    """A file of the project, by its path in it ('/' between folders)."""

    path: str = Field(max_length=1000)


# The Workspace's Show in folder and Open (the user's word: from the app's own page only): a
# file of the project handed to the system - vetted as the window reads it (`opening`).
@router.post("/{project_id}/reveal", status_code=204, dependencies=[Depends(require_own_origin)])
def reveal_file(project_id: str, body: ProjectPathIn, session: Session = Depends(get_session)):
    """The system's file manager on a file of the project, the file selected (Linux: its
    folder). 400 / 404 as the Workspace refuses to read it, or where its path holds what is not
    handed to the system; 409 where the system could not start its file manager."""
    _answer(opening.reveal, _answer(opening.located, _root(session, project_id), body.path))


@router.post("/{project_id}/open-file", status_code=204, dependencies=[Depends(require_own_origin)])
def open_file(project_id: str, body: ProjectPathIn, session: Session = Depends(get_session)):
    """A document of the project opened with the system's own program: only a plain file whose
    last suffix is on `opening.OPENED` - a program, a script or a macro file never (400); 409
    where the system has no program for it."""
    _answer(opening.open_document, _answer(opening.document, _root(session, project_id), body.path))


# The teams' shared folder, on the canvas; a file of it taken into the project
# (the user's word: from the app's own page only).
@router.get(
    "/{project_id}/shared",
    response_model=list[SharedFileOut],
    dependencies=[Depends(require_origin)],
)
def shared_files(project_id: str, session: Session = Depends(get_session)):
    """The files in the teams' shared folder, for the canvas."""
    return shared.listing(_root(session, project_id))


@router.post("/{project_id}/shared/take", dependencies=[Depends(require_own_origin)])
def take_shared(
    project_id: str, body: SharedPathIn, session: Session = Depends(get_session)
) -> SharedPathIn:
    """Take a file of the shared folder into the project (the user's word: from the app's own
    page only); answers with its path."""
    try:
        return SharedPathIn(path=_answer(shared.take, _root(session, project_id), body.path))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


# The user's "Save as PNG / SVG" in the Workspace - their own write, no card (as the
# attachments they save): the picture the viewer drew, beside the diagram, by its name.
@router.post(
    "/{project_id}/diagram-picture",
    response_model=SharedPathIn,
    dependencies=[Depends(require_own_origin)],
)
def save_diagram_picture(
    project_id: str, body: DiagramPictureIn, session: Session = Depends(get_session)
) -> SharedPathIn:
    """The user's "Save as PNG / SVG" in the Workspace - their own write, no card: the
    picture the viewer drew, beside the diagram, by its name, over an earlier one. 404 for a path
    that is not a file; 422 for one that is not a diagram, a picture that is not base64 or not
    of its format, one over 20 MB, or a picture whose name is a secret's or a file later turns
    obey."""
    root = Path(_root(session, project_id)).resolve()
    # (Vetted as a file the Workspace reads - and there: no picture of a diagram that is not.)
    if not _answer(project_files._where, root, body.path).is_file():
        raise HTTPException(404, "no such diagram")
    try:
        data = base64.b64decode(body.data, validate=True)
        return SharedPathIn(
            path=diagram.write_picture(Workspace(root), body.path, body.format, data)
        )
    except (binascii.Error, WorkspaceError) as exc:
        raise HTTPException(
            422, str(exc) if isinstance(exc, WorkspaceError) else "the picture is not base64"
        ) from None


# Other projects' instruction files on the Project page. In a thread: the walk may take its 2 s.
@router.get(
    "/{project_id}/others-instructions",
    response_model=OthersInstructionsOut,
    dependencies=[Depends(require_origin)],
)
def others_instructions(project_id: str, session: Session = Depends(get_session)):
    """For the Project page: the agent instruction files of other projects below this one's
    root (never the root's own) - the first `MOST_SHOWN` paths, how many more, and whether a cap
    stopped the walk first. Names only: no file is read, no link followed. The walk may take its
    2 s, so it runs in a thread."""
    return project_files.others_instructions(_root(session, project_id))


# The project map in Settings (This folder), with the user's test commands.
# In a thread: a scan may take its seconds (`project_map`).
def _map(project: Project, fresh: bool = False) -> dict:
    """The project map with the user's test commands; a scan may take seconds, so in a thread."""
    return project_map.edited(project_map.scan(project.root_path, fresh), project.test_commands)


def _project(session: Session, project_id: str) -> Project:
    """The project row, or 404."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    return project


@router.get(
    "/{project_id}/map", response_model=ProjectMapOut, dependencies=[Depends(require_origin)]
)
def project_map_of(project_id: str, session: Session = Depends(get_session)):
    """The project's map, in Settings (This folder), with the user's test commands."""
    return _map(_project(session, project_id))


@router.post(
    "/{project_id}/map/refresh",
    response_model=ProjectMapOut,
    dependencies=[Depends(require_origin)],
)
def refresh_map(project_id: str, session: Session = Depends(get_session)):
    """The project's map, scanned afresh."""
    return _map(_project(session, project_id), fresh=True)


@router.put(
    "/{project_id}/map/test",
    response_model=ProjectMapOut,
    dependencies=[Depends(require_own_origin)],
)
def set_part_test(project_id: str, body: PartTestIn, session: Session = Depends(get_session)):
    """The user's test command for a part, from the app's own page only: run to the letter in
    its part's folder, it is asked at no level and Full auto's judge lets it run, so an agent's
    request must not set it. Empty: no test. 422 for a path that is not a part of the map,
    unless the user set a command for it before (a part the map no longer has may still be
    changed)."""
    project = _project(session, project_id)
    # (the root is always one: its test runs on the whole project - `project_map.edited`)
    if body.path not in (*project.test_commands, project_map.ROOT) and body.path not in {
        part["path"] for part in _map(project)["parts"]
    }:
        raise HTTPException(422, f"{body.path} is not a part of the project's map")
    project.test_commands = {**project.test_commands, body.path: body.command.strip()}
    session.commit()
    return _map(project)


@router.delete(
    "/{project_id}/map/test",
    response_model=ProjectMapOut,
    dependencies=[Depends(require_own_origin)],
)
def reset_part_test(project_id: str, path: str, session: Session = Depends(get_session)):
    """The user's test command for a part is taken away: the Orchestrator is asked for it again."""
    project = _project(session, project_id)
    project.test_commands = {
        key: value for key, value in project.test_commands.items() if key != path
    }
    session.commit()
    return _map(project)


# A page, a drawing or a picture of the project, previewed in a sandboxed frame. No
# origin is asked for: the frame's own requests come from an origin of their own ("null").
@router.get("/{project_id}/raw/{path:path}", include_in_schema=False)
def project_raw(
    project_id: str, path: str, request: Request, session: Session = Depends(get_session)
):
    """A page, a drawing or a picture of the project, as a frame previews it. No origin is
    asked for: the frame's own requests come from an origin of their own ("null"). A document no
    frame loads is 401 without the page key."""
    data, kind = _answer(project_files.raw, _root(session, project_id), path)
    keyed_if_read_by_the_app(request, kind)
    return Response(data, media_type=kind, headers=views.headers_of(kind))


def _change_docker(project: Project, body: ProjectPatch) -> None:
    """Apply the Docker image, network and where commands run; 422 for Docker with no image."""
    if body.docker_image is not None:
        project.docker_image = body.docker_image.strip() or None
    if body.docker_network is not None:
        project.docker_network = body.docker_network
    if body.exec_location is not None:
        if body.exec_location == "docker" and not project.docker_image:
            raise HTTPException(422, "choose a Docker image first")
        project.exec_location = body.exec_location


def _change_teams_and_folders(
    session: Session, request: Request, project: Project, body: ProjectPatch
) -> None:
    """Apply the teams its new chats work with, and the folders it also works in or
    reads in; each is the user's to say, from the app's own page."""
    if body.teams_mode is not None or body.teams is not None:
        # The teams its new chats work with: the user's to say, as a chat's are.
        require_own_origin(request)
        project.teams_mode = body.teams_mode or project.teams_mode
        rows = chat_rows(session, project.teams_mode, body.teams)
        if rows is not None or project.teams_mode != "manual":
            project.teams = rows or []
    for name in ("also_in", "read_in"):
        if getattr(body, name) is not None:
            # Where its agents work without asking to go there: the user's to say, from the
            # app's own page - not a command's that an agent runs against the app's address.
            require_own_origin(request)
            setattr(project, name, checked_folders(getattr(body, name), project.root_path))


async def _change_commands(project: Project, body: ProjectPatch) -> None:
    """Apply the measure command, how a finished branch is handed over (a pull request only
    where gh can open one: 422 else) and the variables passed on."""
    if body.measure_command is not None:
        project.measure_command = body.measure_command.strip() or None
    if body.finish_way is not None:
        # A pull request is the user's consent to push its branches - only where gh can
        # open one (greyed out with this why on the Project page).
        if body.finish_way == "pull_request" and (
            why := (await asyncio.to_thread(git.pr_ready, Path(project.root_path)))[1]
        ):
            raise HTTPException(422, f"a pull request cannot be opened: {why}")
        project.finish_way = body.finish_way
    if body.pass_env is not None:
        project.pass_env = body.pass_env.strip() or None


def _change_switches(project: Project, body: ProjectPatch) -> None:
    """Forget the tests found (the Orchestrator is asked again at the next change)."""
    if body.forget_tests_found:  # (the Orchestrator is asked again at the next change)
        green, mine = project.tests_green or {}, project.test_commands or {}
        project.tests_green = test_found.green_forgotten(green, project.tests_found or {}, mine)
        project.tests_found = {}


def _change_memory(session: Session, project: Project, body: ProjectPatch) -> None:
    """Apply the projects whose memory its recall also reads: projects of this KOLONİ, never
    itself (422 else)."""
    if body.memory_links is not None:
        # Whose memory its recall also reads - projects of this KOLONİ, never itself.
        others = list(dict.fromkeys(body.memory_links))
        known = set(session.scalars(select(Project.id).where(Project.id.in_(others))))
        if project.id in others or set(others) - known:
            raise HTTPException(422, "a project to look in is another project of this KOLONİ")
        project.memory_links = others


# On the event loop, as everything that reaches the runner is. A project's settings - where its
# commands run (Docker or this machine), the command that scores an agent's work, how a team's
# branch reaches the user's, its secret variables, its folders and teams - are the user's to say,
# from the app's own page: not a command's that an agent runs against the app's address (the
# whole route, every field; the app's settings are `PATCH /api/settings`'s, which refuses
# all but that page too).
@router.patch(
    "/{project_id}", response_model=ProjectOut, dependencies=[Depends(require_own_origin)]
)
async def patch_project(
    project_id: str, body: ProjectPatch, request: Request, session: Session = Depends(get_session)
):
    """Change a project's settings - where its commands run (Docker or this machine), the
    command that scores an agent's work, how a team's branch reaches the user's, its secret
    variables, its folders and teams. Every field is the user's to say, from the app's own page: not
    a command's that an agent runs against the app's address. What changed is saved into the
    folder's .koloni/ too. On the event loop, as everything that reaches the runner is."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    before = {name: getattr(project, name) for name in koloni.SETTINGS}
    _change_docker(project, body)
    _change_teams_and_folders(session, request, project, body)
    await _change_commands(project, body)
    _change_switches(project, body)
    _change_memory(session, project, body)
    changed = {
        name: getattr(project, name)
        for name in koloni.SETTINGS
        if getattr(project, name) != before[name]
    }
    # Into the folder's .koloni/: the route is the app's own page's alone.
    if changed:
        try:
            koloni.save_settings(project.root_path, changed)
        except project_files.Refused as refused:
            raise HTTPException(refused.status, str(refused)) from None
    session.commit()
    if body.forget_tests_found:  # (as a save tells it, `FoundMixin._project_changed`)
        announce(
            request.app.state.session_factory, request.app.state.bus, project.id, "project.changed"
        )
    return project


@router.post(
    "/{project_id}/koloni/use",
    response_model=ProjectOut,
    dependencies=[Depends(require_own_origin)],
)
def use_koloni(project_id: str, body: KoloniUseIn, session: Session = Depends(get_session)):
    """The user's yes to the settings the folder's .koloni/settings.json asks for,
    which may come from another machine: where its commands run is the user's to say. Only
    to what the page showed (`body.asks`): a script, a pull or a checkout may have changed
    the file since, and what it says now has not been seen."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "project not found")
    values, why = koloni.settings(project.root_path)
    if values is None:
        raise HTTPException(422, why or f"{koloni.SETTINGS_FILE} is not there")
    asks = {name: value for name, value in values.items() if getattr(project, name) != value}
    if dict(body.asks) != asks:
        raise HTTPException(
            409, "the folder's settings changed since they were shown: look at them again"
        )
    for name, value in asks.items():
        setattr(project, name, value)
    if project.exec_location == "docker" and not project.docker_image:
        raise HTTPException(422, "choose a Docker image first")
    session.commit()
    return project
