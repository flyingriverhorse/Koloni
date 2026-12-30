"""open_folder: from a chat with no folder, the user's request goes on in one (K308).

The Orchestrator says which folder; KOLONİ makes it (its last part only) or opens the one there,
moves the chat, and puts the user's same message in a turn of the project, queued behind the answer
at work - which has nothing more to do (`HELD`). When to use it is the model's to read; what is held
here: who may, which folder, and at every level the user's yes on a card for one that is not simply
new or empty (`_why_asked`) - the model wrote the path, and may have read it on a page.

The checks and the move are the page's own (`api.projects.folder_to_open`,
`api.conversations.why_stays`). Functions of the runner's: `runner` is the `AgentRunner`."""

import asyncio
import contextlib
import os
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from fastapi import HTTPException
from sqlalchemy import select

from app.agent.ctx import Ctx, _NobodyToAsk
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent, Conversation, Project, Question, Run, now
from app.shapes.schemas import ProjectOut
from app.shapes.serialize import conversation_out, message_out, run_out
from app.teams.team import quoted
from app.toolbox.tools import ToolError
from app.workspace import far_or_device, not_a_project, not_written_as_named
from app.workspace.copies import _in_git
from app.workspace.desktop import on_desktop
from app.workspace.homes import home_of

if TYPE_CHECKING:
    from app.agent import AgentRunner

NOT_HERE = (
    "open_folder is not for this answer: it is for the user's own message, in a chat with no "
    "folder. Go on without it."
)
OPENED = (
    "{path} is open, and this chat works there from now on. End this answer now, with one short "
    "line at most: the next one begins there by itself, with the user's same message and the "
    "tools for files and commands."
)
HELD = (
    "refused: this chat's folder is open, and the work goes on there in the next answer, which "
    "begins by itself. End your answer now."
)
# The card's, and KOLONİ's lines in the chat (`UNFOLDED` in MessageList.tsx keeps these in sight).
ASKED = (
    "Open this folder in KOLONİ?\n\n{path}\n\n"
    "{why} This chat moves there, and its agents can read and change what is in it."
)
# ...and why it asks.
HOLDS = "It holds files."
IN_PROJECT = "It is inside {name}, a project you opened."
IN_GIT = "It is inside a git repository."
BY_ITSELF = "Programs may read or run files in such a folder by themselves."
YES, NO = "Open it", "No"
MADE_LINE = "KOLONİ made {path} and moved this chat there."
OPENED_LINE = "KOLONİ opened {path} and moved this chat there."
DECLINED = (
    "rejected: the user did not say yes to opening {path}; they answered {answer}. Nothing was "
    "opened. Do not open it another way: ask what they would like instead."
)


class _Found(NamedTuple):
    root: Path  # as it really is, links followed
    there: bool
    why: str  # it is asked about; "": opened unasked


# Folders, by a part of the path in small letters, whose files a program reads or runs unasked
# (a shell's profile, what starts with the computer, an app's settings), as in one with a dot first.
# (PowerShell's wherever it is: its Documents may be moved, or have another name.)
APPS_OWN = {"appdata", "library", "programdata", "powershell", "windowspowershell"}


def _by_itself(parts: tuple[str, ...]) -> bool:
    return any(part.startswith(".") or part.casefold() in APPS_OWN for part in parts)


def _why_asked(runner: "AgentRunner", root: Path) -> str:
    """Why a folder is not opened without the user's yes; "" for one new or empty that is nobody's
    yet. By its real path."""
    why = [HOLDS] if root.is_dir() and any(root.iterdir()) else []
    above = [str(one).casefold() for one in root.parents]
    with runner._factory() as session:
        opened = session.execute(select(Project.name, Project.root_path)).all()
    around = next((name for name, path in opened if path.casefold() in above), None)
    if around is not None:
        why.append(IN_PROJECT.format(name=around))
    elif _in_git(root):
        why.append(IN_GIT)
    if _by_itself(root.parts):
        why.append(BY_ITSELF)
    return " ".join(why)


def offered(runner: "AgentRunner", ctx: Ctx) -> bool:
    """Whether open_folder is this answer's: the Orchestrator's to the user's own message, in a chat
    with no folder. Not one a report woke, a click or a To-do task started."""
    if ctx.root is not None or not runner._at_work_open(ctx):
        return False
    with runner._factory() as session:
        run = session.get_one(Run, ctx.run_id)
        return run.by_user and not (run.woken or run.users_click or run.task_id)


def _found(runner: "AgentRunner", path: str) -> _Found:
    """The folder a path names, looked at now; ValueError (or OSError) with why it is not opened:
    what `folder_to_open` refuses, and of one not there yet a parent that is not there. Blocking."""
    from app.api.projects import folder_to_open  # (it imports this package)
    from app.extensions.mcp_client import visible_lines  # (its toolbox import: here)

    named = on_desktop(home_of(path))
    # (Before anything is looked at on disk: a share is dialled.)
    if "\0" in named or far_or_device(named) or not Path(named).is_absolute():
        raise ValueError(f"{path!r} is not the full path of a folder on this computer")
    if why := not_written_as_named(named):
        raise ValueError(f"{path!r} is not opened: {why}")
    there = os.path.lexists(named)
    if there:
        # shortcut: macOS leaves the letters as written (`SHOP` for `Shop`): asked about all the
        # same, but a project of its own; fcntl.F_GETPATH when somebody meets it.
        root = folder_to_open(named)
    else:
        parent = Path(named).parent
        if not parent.is_dir():
            raise ValueError(f"{parent} is not there: KOLONİ makes only the last folder of a path")
        root = parent.resolve() / Path(named).name
        if far_or_device(str(root)):  # (led there by a link)
            raise ValueError(f"{path!r} leads to a network or device path")
        if why := not_a_project(root):
            raise ValueError(f"{path!r} cannot be opened as a folder: {why}")
    # (The card and the chat show the path the way it is: none that reads as another.)
    if "\n" in str(root) or visible_lines(str(root)) != str(root):
        raise ValueError(f"{path!r} holds characters that cannot be seen")
    return _Found(root, there, _why_asked(runner, root))


async def open_folder(runner: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
    """An open_folder call, and what its agent is told; ToolError with why nothing was opened,
    `_NobodyToAsk` for the user's no."""
    path = args.get("path")
    if not offered(runner, ctx):
        raise ToolError(NOT_HERE)
    if not isinstance(path, str) or not path.strip():
        raise ToolError("path: give the folder's full path")
    path, yes, opened = path.strip(), None, None
    try:
        while opened is None:  # (again where it filled, or led elsewhere, after it was looked at)
            found = await asyncio.to_thread(_found, runner, path)
            if why := _stays(runner, ctx, found.root):  # (before a card is put up for nothing)
                raise ToolError(why)
            if found.why and found != yes:
                await _asked(runner, ctx, call_id, found)
                yes = found
            opened = _opened(runner, ctx, path, yes)
    except (ValueError, OSError) as exc:
        raise ToolError(f"nothing was opened: {exc}") from None
    root, made, new = opened
    line = (MADE_LINE if made else OPENED_LINE).format(path=root)
    runner._koloni_line(ctx.cid, ctx.run_id, line)
    if new:  # (last: one that cannot be made is said on the project, and undoes nothing)
        await asyncio.to_thread(_first_commit, runner, new)
    return OPENED.format(path=root)


def _stays(runner: "AgentRunner", ctx: Ctx, root: Path) -> str | None:
    """Why this answer's chat cannot move to the folder now, or None."""
    from app.api.conversations import why_stays  # (it imports this package)
    from app.api.usage import over_budget

    # (A CLI's call is no part of the answer's task: a Stop does not end it at once.)
    task = runner._tasks.get(ctx.run_id)
    if runner._closing or task is None or task.done() or task.cancelling():
        return "this answer is over"
    with runner._factory() as session:
        # (one that goes on after the answer too: its report would come to another folder's chat)
        busy = select(Agent.name).where(
            Agent.run_id == ctx.run_id, Agent.depth > 0, Agent.status.not_in(AGENT_TERMINAL)
        )
        if name := session.scalar(busy.limit(1)):
            return f"{name} is still at work: wait for it or stop it first"
        conversation = session.get_one(Conversation, ctx.cid)
        if conversation.project_id is not None:
            return "this chat has a folder already"
        # (as for a message sent: the user's goes on there in a turn of its own)
        if over := over_budget(session, conversation):
            return f"KOLONİ is {over}, so no new answer begins: tell the user"
        live = bool(runner.commands.live_outputs(ctx.cid))
        return why_stays(session, conversation, live, root.name, but=ctx.run_id)


async def _asked(runner: "AgentRunner", ctx: Ctx, call_id: str, found: _Found) -> None:
    """The card for a folder that is asked about, waited for however long: `_NobodyToAsk` for any
    answer but its own yes - words typed for it are the model's to read, never a yes."""
    ids: list[str] = []
    card = {"question": ASKED.format(path=found.root, why=found.why), "options": [YES, NO]}
    await runner._ask_user(ctx, call_id, card, ids=ids)
    with runner._factory() as session:
        answer = session.get_one(Question, ids[0]).answer or ""
    if answer != YES:
        raise _NobodyToAsk(DECLINED.format(path=found.root, answer=quoted(answer)))


def _opened(
    runner: "AgentRunner", ctx: Ctx, path: str, yes: _Found | None
) -> tuple[Path, bool, str | None] | None:
    """The folder looked at once more, made where it is not there, its project, the chat moved to it
    and the user's message again in a turn behind this one: all of it, or nothing - a folder made
    here goes again. (The folder, whether it was made, the project's id where it is new.) None
    where it is asked about and is not, as it is now, what the user said `yes` to. Nothing is
    awaited: no Stop and no other call comes between the look and the move."""
    from app.api.conversations import moved, said_again  # (it imports this package)

    found = _found(runner, path)
    root, there, why = found
    if why and found != yes:
        return None
    if why := _stays(runner, ctx, root):
        raise ToolError(why)
    with runner._factory() as session:
        if not there:
            root.mkdir()
        try:
            if Path(os.path.realpath(root)) != root:
                raise ValueError(f"{root} leads elsewhere")
            project = session.scalar(select(Project).where(Project.root_path == str(root)))
            new = project is None
            if project is None:
                project = Project(name=root.name, root_path=str(root))
                session.add(project)
                session.flush()
            conversation = session.get_one(Conversation, ctx.cid)
            moved(session, conversation, project.id)
            run, message = said_again(session, session.get_one(Run, ctx.run_id), project)
            conversation.updated_at = now()
            session.commit()
        except BaseException:
            if not there:
                with contextlib.suppress(OSError):  # (one that holds something by now stays)
                    root.rmdir()
            raise
        # (The chat is in the folder from here on: it stays, whatever fails.)
        runner._folder_run[ctx.run_id] = run.id
        project_id = project.id if new else None
        chat, turn, said = conversation_out(conversation), run_out(run), message_out(message)
        # (with its project: the page names the chat's tab at once)
        chat["project"] = ProjectOut.model_validate(project).model_dump(mode="json")
    runner.bus.emit(ctx.cid, None, "conversation.updated", chat)
    runner.bus.emit(ctx.cid, turn["id"], "run.started", turn)
    runner.bus.emit(ctx.cid, turn["id"], "message.created", said)
    return root, not there, project_id


def _first_commit(runner: "AgentRunner", project_id: str) -> None:
    """The new project's first commit, as opening it from the page makes it. Blocking."""
    from app.api import projects  # (it imports this package)

    if not projects.FIRST_ON_ADD:
        return
    with runner._factory() as session, contextlib.suppress(HTTPException):
        # (suppressed: another click makes it, and what that one says is kept)
        projects.first_commit(session.get_one(Project, project_id), runner.settings.runtime_root)
        session.commit()


def dropped(runner: "AgentRunner", run_id: str) -> None:
    """The user stopped this answer: their message does not go on in the folder by itself."""
    if (again := runner._folder_run.get(run_id)) is None:
        return
    with runner._factory() as session:
        run = session.get_one(Run, again)
        if run.status != "queued":
            return
        run.status, run.ended_at = "cancelled", now()
        session.commit()
        payload = run_out(run)
    runner.bus.emit(payload["conversation_id"], again, "run.finished", payload)
