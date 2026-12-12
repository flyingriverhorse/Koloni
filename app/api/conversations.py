"""Routes for chats (conversations): listing, creating, reading a snapshot, changing a chat's
settings, deleting archived chats, and sending a message, which starts a turn.
Raising a chat's level and most of its settings are taken only from the app's own page; a
message from elsewhere is taken only in a chat at Ask."""

import asyncio
import contextlib
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import bindparam, delete, func, literal_column, select, text, update
from sqlalchemy.orm import Session

from app.agent import NEW_CONVERSATION, TERMINAL, announce, folders_of, prune_commit_sides
from app.agent.chain import busy_runs, outlived
from app.agent.living_mixin import LivingMixin
from app.agent.words import AGENT_TERMINAL
from app.api.deps import (
    from_own_page,
    get_session,
    is_own_page,
    require_origin,
    require_own_origin,
)
from app.api.projects import checked_folders
from app.api.providers import apply_choice
from app.api.stories import branch_of
from app.api.teams import chat_rows
from app.api.usage import over_budget
from app.db.models import (
    Agent,
    AllowedCommand,
    AllowedWeb,
    Attachment,
    AwayRun,
    BacklogTask,
    Base,
    BoardPost,
    ChannelMessage,
    Command,
    Compare,
    Conversation,
    ConversationTeam,
    Discussion,
    DiscussionPost,
    FileChange,
    Merge,
    Message,
    Project,
    Question,
    Role,
    Run,
    Story,
    ToolCall,
    Topic,
    WebRequest,
    new_chat,
    now,
    project_of,
)
from app.db.settings_models import app_settings
from app.judge import injection, push_ask
from app.llm.model_native import forget_session
from app.nights import away
from app.shapes.schemas import (
    ConversationIn,
    ConversationListed,
    ConversationOut,
    ConversationPatch,
    ConversationsDeletedOut,
    ConversationsDeleteIn,
    NewChatIn,
    SnapshotOut,
    TopicOut,
    TopicPatch,
    WarningOut,
)
from app.shapes.schemas_at_work import MessageIn, PostMessageOut
from app.shapes.serialize import (
    agent_out,
    allowed_command_out,
    allowed_web_out,
    attachment_out,
    board_post_out,
    channel_message_out,
    command_out,
    conversation_out,
    discussion_out,
    discussion_post_out,
    file_change_out,
    merge_out,
    message_out,
    question_out,
    run_out,
    tool_call_out,
    topic_out,
    web_request_out,
)
from app.shell.commands import rules_here, search_reason, web_rules_here
from app.teams import candidates_chat
from app.teams.roles import ALL_TOOLS, LEAD, tools_off
from app.teams.team import quoted
from app.todo import backlog, topics
from app.todo.topics import title_from
from app.workspace import attachments, named_folders, project_map

router = APIRouter(prefix="/api", tags=["conversations"])
# The permission levels, from the one that asks most to the one that asks nothing.
LEVELS = ("ask", "auto_edit", "full_auto")
# Each level as the page names it under the message box (`chat/levels.ts` LEVELS).
LEVEL_NAMES = {
    "ask": "Ask before changes",
    "auto_edit": "Auto-edit files",
    "full_auto": "Full auto",
}
# A chat above the level the box showed as the user acted (`refuse_above_shown`).
ABOVE_SHOWN = (
    "Nothing was done: this chat is at {now} now, and the box showed {shown}. "
    "Look at the level under the message box, then try again."
)
# A level raised while what a message from no page started is open (`_no_page_turn_open`).
NO_PAGE_TURN_OPEN = (
    "The permission level cannot be raised yet: a message in this chat did not come from "
    "KOLONİ's own page, and what it started is not over - its turn, the plan it wrote, or that "
    "plan's work. Stop it, turn the plan down, or let it end; then raise the level."
)


def _conversation(session: Session, conversation_id: str) -> Conversation:
    """The conversation row, or 404."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "conversation not found")
    return conversation


def _listed(session: Session, *where) -> list[dict]:
    """The conversations that match `where`, latest first, each with whether a kept working copy
    waits (`kept`), whether the user wrote in it (`wrote`) and its To-do task (`backlog_task`)."""
    found = session.scalars(
        select(Conversation).where(*where).order_by(Conversation.updated_at.desc())
    ).all()
    # The ones with a working copy that was kept and is still to be applied or discarded.
    kept = set(
        session.scalars(
            select(Run.conversation_id)
            .join(Merge, Merge.run_id == Run.id)
            .where(Merge.status == "interrupted", Merge.kept_in.is_not(None))
            .where(Run.conversation_id.in_([one.id for one in found]))
        )
    )
    # The ones the user wrote in: the first steps are done once one is.
    wrote = set(
        session.scalars(
            select(Run.conversation_id)
            .where(Run.unattended.is_(False))
            .where(Run.conversation_id.in_([one.id for one in found]))
        )
    )
    # shortcut: a task started again names its new chat only - the old one loses its mark;
    # keep each chat's task on the conversation if the old chats should keep theirs.
    tasks = list(
        session.scalars(
            select(BacklogTask).where(BacklogTask.conversation_id.in_([one.id for one in found]))
        )
    )
    waits = backlog.waiting(session, tasks) | backlog.not_in(session, tasks)
    # (A chat holds many: its mark is the one at work, else the first queued, else
    # the latest it worked on - the last of each chat's in this order wins.)
    tasks.sort(
        key=lambda task: (task.status == "doing", task.place is not None, -(task.place or 0))
    )
    of = {
        task.conversation_id: {"id": task.id, "status": task.status, "waiting": task.id in waits}
        for task in tasks
    }
    return [
        {
            **conversation_out(one),
            "kept": one.id in kept,
            "wrote": one.id in wrote,
            # (its agents' reports no answer read yet - one put away wakes none: `_wake`)
            "reports": len(LivingMixin._waiting_notes(session, one.id, None)),
            "backlog_task": of.get(one.id),
        }
        for one in found
    ]


@router.get("/conversations", response_model=list[ConversationListed])
async def list_every_conversation(session: Session = Depends(get_session)):
    """The chats of every folder, and those of none, the latest first."""
    return _listed(session)


@router.get("/projects/{project_id}/conversations", response_model=list[ConversationListed])
async def list_conversations(project_id: str, session: Session = Depends(get_session)):
    """The chats of one folder, the latest first."""
    return _listed(session, Conversation.project_id == project_id)


def _made(
    request: Request, session: Session, project_id: str | None, body: NewChatIn | None
) -> dict:
    """A new chat as Settings › How agents work › A new chat starts with says (`new_chat`) - its
    level only where the request is from the app's own page: one that says nothing of where it
    is from (a command an agent runs against the app's address) is not the user's, and its chat
    starts at Ask before changes (as `_back` and `_users_own_message`; raising a chat's level is
    the user's alone, `patch_conversation`). What the page picked for it (`NewChatIn`) is taken
    in place of Settings'; from elsewhere only Plan first on, which narrows."""
    project = session.get(Project, project_id) if project_id is not None else None
    if project_id is not None and project is None:
        raise HTTPException(404, "project not found")
    own = is_own_page(request)
    conversation = new_chat(session, project, own)
    if body is not None:
        _picked(session, conversation, body, own)
    session.commit()
    return conversation_out(conversation)


def _picked(session: Session, conversation: Conversation, body: NewChatIn, own: bool) -> None:
    """Apply what the page picked for a new chat; from elsewhere only Plan first on counts."""
    if body.plan_first is not None and (own or body.plan_first):
        conversation.plan_first = body.plan_first
    if not own:
        return
    if body.permission_mode is not None:
        conversation.permission_mode = body.permission_mode
    if "lead_effort" in body.model_fields_set:
        conversation.lead_effort = body.lead_effort
    apply_choice(session, conversation, body)  # (refused as a chat's own choice is: no chat)


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=201,
    dependencies=[Depends(require_origin)],
)
async def create_chat(
    request: Request, body: ConversationIn | None = None, session: Session = Depends(get_session)
):
    """A chat in a folder that is known, or with none: a plain chat."""
    return _made(request, session, body.project_id if body else None, body)


@router.post(
    "/projects/{project_id}/conversations",
    response_model=ConversationOut,
    status_code=201,
    dependencies=[Depends(require_origin)],
)
async def create_conversation(
    project_id: str,
    request: Request,
    body: NewChatIn | None = None,
    session: Session = Depends(get_session),
):
    """A chat in the folder `project_id`."""
    return _made(request, session, project_id, body)


def _waits_in(session: Session, runs: list[Run]) -> set[str]:
    """Of a chat's older turns, those that hold what still waits for the user, whatever its age:
    a plan, a message not sent (a restart), a comparison to choose from, a card to take in, a
    question or a command not answered, a change or a request asked about, and what was decided
    for them not OK'd yet - the page counts and answers each."""
    ids = [run.id for run in runs]
    unsent = {
        run.id
        for run in runs
        if run.status == "interrupted" and run.started_at is None and run.by_user
    }
    held = unsent | {
        run.id
        for run in runs
        if run.status not in TERMINAL or (run.plan or {}).get("status") == "proposed"
    }
    held |= set(
        session.scalars(
            select(Run.id)
            .join(Compare, Compare.id == Run.compare_id)
            .where(Run.id.in_(ids), Compare.status == "open")
        )
    )
    for table, status in (
        (Merge, ("pending", "interrupted")),
        (Question, ("pending",)),
        (Command, ("proposed", "parked")),
        (FileChange, ("proposed",)),
        (WebRequest, ("proposed",)),
    ):
        held |= set(
            session.scalars(
                select(table.run_id).where(table.run_id.in_(ids), table.status.in_(status))
            )
        )
    # (and an agent at work, its answer over or not: its Stop is on the page, whatever its age)
    held |= set(
        session.scalars(
            select(Agent.run_id).where(Agent.run_id.in_(ids), Agent.status.not_in(AGENT_TERMINAL))
        )
    )
    held |= set(
        session.scalars(
            select(Question.run_id).where(
                Question.run_id.in_(ids),
                Question.status == "answered",
                Question.lead_why.is_not(None),
                Question.seen_at.is_(None),
            )
        )
    )
    judged = session.execute(
        select(Command.run_id, Command.judged).where(
            Command.run_id.in_(ids), func.json_type(Command.judged) == "object"
        )
    )
    return held | {
        run_id
        for run_id, said in judged
        if said.get("verdict") in ("run", "refuse", "unasked") and not said.get("seen")
    }


def _page(
    session: Session, runs: list[Run], turns: int, before: str | None
) -> tuple[list[Run], int, str | None]:
    """A long chat's page (`?turns=`): its newest `turns` turns - before run `before`, where given -
    and, on the first page, every older one that holds what still waits (`_waits_in`). How many
    turns before the page are not sent, and the run the next page is read before."""
    ids = [run.id for run in runs]
    if before is not None and before not in ids:
        raise HTTPException(404, "no such turn in this chat")
    end = ids.index(before) if before is not None else len(ids)
    start = max(0, end - turns)
    waiting = _waits_in(session, runs[:start]) if before is None and start else set()
    shown = [run for run in runs[:start] if run.id in waiting] + runs[start:end]
    return shown, start, runs[start].id if start else None


@router.get("/conversations/{conversation_id}", response_model=SnapshotOut)
async def snapshot(
    conversation_id: str,
    request: Request,
    session: Session = Depends(get_session),
    turns: int | None = Query(None, ge=1, le=1000),
    before: str | None = Query(None, max_length=32),
):
    """A chat as it is: every turn - or, of `turns` (the page opening a long chat), its newest that
    many, every older one that still waits for the user, and how many are left out (`older`):
    `before` reads the page before that run. What needs the whole history (search, the decision
    log, the night's report) reads it on the server, not here."""
    conversation = _conversation(session, conversation_id)
    # Read the cursor first: an event landing during the reads below is then seen in
    # both the snapshot and the stream, and applying it twice is harmless.
    last_event_id = request.app.state.bus.last_id(conversation_id)
    runs = list(
        session.scalars(
            select(Run)
            .where(Run.conversation_id == conversation_id)
            .order_by(Run.created_at, literal_column("runs.rowid"))
        )
    )
    older, older_from = 0, None
    if turns is not None:
        runs, older, older_from = _page(session, runs, turns, before)
    run_ids = [run.id for run in runs]
    topic_rows = session.scalars(
        select(Topic)
        .where(Topic.conversation_id == conversation_id)
        .order_by(Topic.created_at, literal_column("topics.rowid"))
    ).all()
    messages = session.scalars(
        select(Message)
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == conversation_id,
            *([Message.run_id.in_(run_ids)] if turns is not None else []),
        )
        .order_by(
            Run.created_at,
            literal_column("runs.rowid"),
            Message.created_at,
            literal_column("messages.rowid"),
        )
    ).all()
    calls = session.scalars(
        select(ToolCall).where(ToolCall.run_id.in_(run_ids)).order_by(ToolCall.run_id, ToolCall.seq)
    ).all()
    changes = session.scalars(
        select(FileChange)
        .where(FileChange.run_id.in_(run_ids))
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    ).all()
    commands = session.scalars(
        select(Command)
        .where(Command.run_id.in_(run_ids))
        .order_by(Command.created_at, literal_column("commands.rowid"))
    ).all()
    rules = session.scalars(
        rules_here(conversation).order_by(
            AllowedCommand.created_at, literal_column("allowed_commands.rowid")
        )
    ).all()
    asked = session.scalars(
        select(WebRequest)
        .where(WebRequest.run_id.in_(run_ids))
        .order_by(WebRequest.created_at, literal_column("web_requests.rowid"))
    ).all()
    web_rules = session.scalars(
        web_rules_here(conversation).order_by(
            AllowedWeb.created_at, literal_column("allowed_web.rowid")
        )
    ).all()
    agents = session.scalars(
        select(Agent)
        .where(Agent.run_id.in_(run_ids))
        .order_by(Agent.created_at, literal_column("agents.rowid"))
    ).all()
    channel = session.scalars(
        select(ChannelMessage)
        .where(ChannelMessage.run_id.in_(run_ids))
        .order_by(ChannelMessage.created_at, literal_column("channel_messages.rowid"))
    ).all()
    questions = session.scalars(
        select(Question)
        .where(Question.run_id.in_(run_ids))
        .order_by(Question.created_at, literal_column("questions.rowid"))
    ).all()
    discussions = session.scalars(
        select(Discussion)
        .where(Discussion.run_id.in_(run_ids))
        .order_by(Discussion.created_at, literal_column("discussions.rowid"))
    ).all()
    posts = session.scalars(
        select(DiscussionPost)
        .where(DiscussionPost.discussion_id.in_([talk.id for talk in discussions]))
        .order_by(DiscussionPost.created_at, literal_column("discussion_posts.rowid"))
    ).all()
    notes = session.scalars(
        select(BoardPost)
        .where(BoardPost.run_id.in_(run_ids))
        .order_by(BoardPost.created_at, literal_column("board_posts.rowid"))
    ).all()
    # Who has read a note is what the record says: the agents it was handed to.
    read_by: dict[str, list[str]] = {}
    for message in messages:
        if message.board_post_id and message.agent_id:
            read_by.setdefault(message.board_post_id, []).append(message.agent_id)
    merges = session.scalars(
        select(Merge)
        .where(Merge.run_id.in_(run_ids))
        .order_by(Merge.created_at, literal_column("merges.rowid"))
    ).all()
    project = project_of(session, conversation)
    # A search's card says it is asked for a secret only where its scope reaches one,
    # as the card said it live (`command_out`: while it waits).
    # shortcut: by the project folder, also for a working copy's command; the copy's own
    # if a copy is ever seen to hold a secret the project does not.
    folder = Path(project.root_path).resolve() if project is not None else None
    held = await asyncio.to_thread(
        lambda: {
            c.id
            for c in commands
            if folder is not None
            and c.status == "proposed"
            and search_reason(c.command, folder, c.cwd or ".")
        }
    )
    # A change in the project whose file is not there now: deleted by hand since.
    root = Path(project.root_path) if project else None
    gone = await asyncio.to_thread(
        lambda: {
            c.id
            for c in changes
            if root
            and c.status in ("applied", "merged")
            and c.kind != "delete"
            and not os.path.lexists(root / c.path)
        }
    )
    claims = request.app.state.runner.claims_of(project.root_path) if project else []
    live = request.app.state.runner.live_messages(conversation_id)
    outputs = request.app.state.runner.commands.live_outputs(conversation_id)
    message_payloads = []
    for message in messages:
        payload = message_out(message)
        if message.id in live:
            payload["content"] = live[message.id]
        message_payloads.append(payload)
    return {
        "conversation": conversation_out(conversation),
        "messages": message_payloads,
        "runs": [run_out(run) for run in runs],
        "topics": [topic_out(topic) for topic in topic_rows],
        "tool_calls": [tool_call_out(call) for call in calls],
        "file_changes": [
            {**file_change_out(change), "gone": change.id in gone} for change in changes
        ],
        "commands": [
            command_out(command, outputs.get(command.id), command.id in held)
            for command in commands
        ],
        "allowed_commands": [allowed_command_out(rule) for rule in rules],
        "web_requests": [web_request_out(one) for one in asked],
        "allowed_web": [allowed_web_out(rule) for rule in web_rules],
        "agents": [agent_out(agent) for agent in agents],
        "channel_messages": [channel_message_out(message) for message in channel],
        "pending_roles": request.app.state.runner.pending_roles(conversation_id),
        "pending_skills": request.app.state.runner.pending_skills(conversation_id),
        "questions": [question_out(question) for question in questions],
        "discussions": [discussion_out(session, talk) for talk in discussions],
        "discussion_posts": [discussion_post_out(post) for post in posts],
        "board_posts": [board_post_out(note, read_by.get(note.id, ())) for note in notes],
        "claims": claims,
        "merges": [merge_out(merge) for merge in merges],
        "attachments": [
            attachment_out(one)
            for one in session.scalars(
                select(Attachment)
                .where(Attachment.conversation_id == conversation_id)
                .order_by(Attachment.created_at, literal_column("attachments.rowid"))
            )
        ],
        "away": [
            away.report(session, card)
            for card in session.scalars(
                select(AwayRun)
                .where(AwayRun.conversation_id == conversation_id)
                .order_by(AwayRun.created_at)
            )
        ],
        "warnings": injection.listed(session, conversation_id),
        "last_event_id": last_event_id,
        "older": older,
        "older_from": older_from,
    }


def _left_in(session: Session, cid: str) -> str | None:
    """What of a chat holds a path in its folder - how a message says it ("changed files
    in"), or None: a change of a file that was made or still may be, a working copy kept
    or waiting, a backlog task."""
    runs = select(Run.id).where(Run.conversation_id == cid)
    if session.scalar(
        select(FileChange.id)
        .where(
            FileChange.run_id.in_(runs),
            FileChange.status.not_in(("rejected", "discarded", "failed")),
        )
        .limit(1)
    ):
        return "changed files in"
    if _copy_waits(session, runs):
        return "has a working copy of"
    if session.scalar(
        select(Compare.id).where(Compare.conversation_id == cid, Compare.status == "open").limit(1)
    ):
        return "has a comparison waiting in"
    if session.scalar(select(BacklogTask.id).where(BacklogTask.conversation_id == cid).limit(1)):
        return "works on a To-do task of"
    return None


def _move(session: Session, request: Request, conversation: Conversation, to: str | None):
    """The chat's folder changes (None: no folder, a plain chat). The user's to
    do from the app's own page; not while anything of it is at work, nor once it left
    something that holds a path in its folder - undoing a change would then write it into
    the new one."""
    require_own_origin(request)
    new = session.get(Project, to) if to is not None else None
    if to is not None and new is None:
        raise HTTPException(404, "project not found")
    cid = conversation.id
    busy = session.scalar(select(Run.id).where(Run.conversation_id == cid, busy_runs()).limit(1))
    if why := outlived(session, Run.conversation_id == cid):
        raise HTTPException(409, why)
    if busy or request.app.state.runner.commands.live_outputs(cid):
        raise HTTPException(
            409, "this chat is at work: change its folder once its turn and commands are over"
        )
    if left := _left_in(session, cid):
        old = project_of(session, conversation)
        raise HTTPException(
            409,
            f"this chat {left} {old.name if old else 'no folder'}; open "
            f"a new chat for {new.name if new else 'no folder'}",
        )
    conversation.project_id = to
    if to is not None:
        # A site the chat kept with no folder becomes the folder's, one rule a site: Ask first
        # where either says so - never unasked for being moved.
        for own in session.scalars(
            select(AllowedWeb).where(AllowedWeb.conversation_id == cid, AllowedWeb.kind == "page")
        ).all():
            held = session.scalar(
                select(AllowedWeb).where(
                    AllowedWeb.project_id == to,
                    AllowedWeb.kind == "page",
                    AllowedWeb.host == own.host,
                )
            )
            if held is None:
                own.conversation_id, own.project_id = None, to
            else:
                held.ask_first = held.ask_first or own.ask_first
                session.delete(own)
    # "Always run in this chat" was said of pages in the other folder: asked again here.
    conversation.page_scripts = False
    conversation.part = None  # (a part of the other folder's map)


@router.post(
    "/conversations/delete",
    response_model=ConversationsDeletedOut,
    dependencies=[Depends(require_own_origin)],  # what is gone for good is the user's word
)
def delete_conversations(
    body: ConversationsDeleteIn, request: Request, session: Session = Depends(get_session)
):
    """Archived conversations deleted for good: their turns and all that hangs off
    them - messages, agents, their calls, changes and notes, events, and recall's index of
    what was said. The project's files and git are not touched, nor its memory: a record of
    one only stops pointing at it. One that is not archived, has a turn at work, or has
    changes still the user's to apply or discard is not deleted, and says why; the others
    are."""
    deleted, refused = [], []
    ids = list(dict.fromkeys(body.ids))
    # A write first, that changes nothing: no other writer commits until this does, so what
    # is checked below (archived, no turn at work) stays so until they are gone.
    session.execute(
        update(Conversation)
        .where(Conversation.id.in_(ids))
        .values(archived_at=Conversation.archived_at)
    )
    for cid in ids:
        conversation = session.get(Conversation, cid)
        why = "not found" if conversation is None else _kept_from_deleting(session, conversation)
        if why:
            refused.append({"id": cid, "title": conversation and conversation.title, "why": why})
        else:
            deleted.append(cid)
    if deleted:
        kept = _cli_sessions(session, deleted)
        _delete_for_good(session, deleted)
        session.commit()
        _forget_files(request, session, deleted, kept)
    return {"deleted": deleted, "refused": refused}


def _cli_sessions(session: Session, ids: list[str]) -> list:
    """The Claude Code sessions their agents kept, to go with them (`_forget_files`)."""
    return list(
        session.scalars(
            select(Agent.cli_session)
            .join(Run, Run.id == Agent.run_id)
            .where(Run.conversation_id.in_(ids), Agent.cli_session.is_not(None))
        )
    )


def _forget_files(request: Request, session: Session, ids: list[str], kept: list) -> None:
    """KOLONİ's own files of conversations deleted, once their rows are gone: their CLI
    sessions, their attachments, and what was kept of their taken files for a
    commit. Never a project's."""
    root = request.app.state.settings.runtime_root
    for one in filter(None, kept):  # (a JSON null is no session)
        with contextlib.suppress(Exception):
            forget_session(one, root)
    for cid in ids:
        attachments.forget(root, cid)
    prune_commit_sides(root, session)


def _kept_from_deleting(session: Session, conversation: Conversation) -> str | None:
    """Why a conversation is not deleted (not archived, a turn at work, changes still to take
    in, Away jobs running, an open story's branch), or None."""
    if conversation.archived_at is None:
        return "archive it first: only an archived conversation is deleted"
    runs = select(Run.id).where(Run.conversation_id == conversation.id)
    if session.scalar(runs.where(Run.status.not_in(TERMINAL)).limit(1)):
        return "a turn of it is at work or waits to start"
    if why := outlived(session, Run.conversation_id == conversation.id):
        return why
    if _copy_waits(session, runs):
        return "it has changes that are still yours to take in or discard"
    if session.scalar(
        select(AwayRun.id)
        .where(AwayRun.conversation_id == conversation.id, AwayRun.status == "running")
        .limit(1)
    ):
        return "its jobs are being worked on while you're away: stop it first"
    return _story_branch_here(session, conversation)


def _story_branch_here(session: Session, conversation: Conversation) -> str | None:
    """Why a chat holding an open story's branch is not deleted - its turns' records say
    where the story's work is (`stories.branch_lead`), which Close the story goes on from."""
    for story in session.scalars(
        select(Story).where(Story.project_id == conversation.project_id, Story.closed_at.is_(None))
    ):
        found = branch_of(session, story.id)
        if found is not None and found[0].conversation_id == conversation.id:
            return (
                f"it holds the work of the story {quoted(story.title)} on its branch {found[1]}: "
                "close the story, or delete it, first"
            )
    return None


def _copy_waits(session: Session, runs) -> bool:
    """A working copy of these turns waits for the user, or was kept for them to decide."""
    return (
        session.scalar(
            select(Merge.id)
            .where(
                Merge.run_id.in_(runs),
                (Merge.status == "pending")
                | ((Merge.status == "interrupted") & Merge.kept_in.is_not(None)),
            )
            .limit(1)
        )
        is not None
    )


def _delete_for_good(session: Session, ids: list[str]) -> None:
    # (A To-do task waiting in their queue, or due its fix round there, is back on To-do.)
    """Delete the conversations and everything that hangs off them; a To-do task in their
    queue goes back on To-do, and what points at them by id alone is kept, pointing nowhere."""
    for task in session.scalars(select(BacklogTask).where(BacklogTask.conversation_id.in_(ids))):
        backlog.set_flow(task, place=None, fix=None, held=None)
        if task.status == "doing" and task.away_run_id is None:
            task.status = "todo"
    runs = select(Run.id).where(Run.conversation_id.in_(ids))
    agents = select(Agent.id).where(Agent.run_id.in_(runs))
    # What points at them by id alone (a memory record, a backlog task) is kept, pointing
    # nowhere: first, while the ids are still there to be found.
    for table in Base.metadata.sorted_tables:
        for name, gone in (("conversation_id", ids), ("run_id", runs), ("agent_id", agents)):
            column = table.c.get(name)
            if column is not None and column.nullable and not column.foreign_keys:
                session.execute(update(table).where(column.in_(gone)).values({name: None}))
    session.execute(
        text("DELETE FROM said_in_turns WHERE conversation_id IN :ids").bindparams(
            bindparam("ids", expanding=True)
        ),
        {"ids": ids},
    )
    _remove(session, Conversation.__table__, Conversation.id.in_(ids))


def _remove(session: Session, table, where) -> None:
    """The rows of `table` that `where` picks, after every row that points at them by a
    foreign key, and so on down: a new table that points at another is never left behind."""
    for child in Base.metadata.sorted_tables:
        for key in child.foreign_keys:
            # (One pointing at its own table - a sub-agent's parent - goes in the same delete.)
            if key.column.table is table and child is not table:
                _remove(session, child, key.parent.in_(select(key.column).where(where)))
    session.execute(delete(table).where(where))


def _change_switches(request: Request, conversation: Conversation, body: ConversationPatch) -> None:
    """Apply the Lead model switch, Plan first, After change and page scripts of a patch. The
    Lead model switch and After change need the app's own page either way; Plan first only to
    turn it off, page scripts only to turn them on."""
    if body.plan_first is not None:
        if conversation.plan_first and not body.plan_first:
            # Off, the next turns act unplanned: leave given, as a level raised is - the
            # user's from the app's own page, not an agent's command against its address.
            require_own_origin(request)
        conversation.plan_first = body.plan_first
    if "after_change" in body.model_fields_set:
        # Whether this chat's changes are checked - the user's word from the app's own
        # page, not an agent's command against its address (off, nothing checks its work).
        require_own_origin(request)
        conversation.after_change = body.after_change
    if body.page_scripts is not None:
        if body.page_scripts:
            # Pages that run their scripts unasked - the user's leave, from the app's
            # own page, not a framed page's or an agent's command against its address.
            require_own_origin(request)
        conversation.page_scripts = body.page_scripts


def _change_teams(
    session: Session, request: Request, conversation: Conversation, body: ConversationPatch
) -> None:
    """Apply the teams a patch picks (the user's, from the app's own page)."""
    if body.teams_mode is not None or body.teams is not None:
        # Which roles its agents may open: the user's to say, from the app's own page.
        require_own_origin(request)
        mode = body.teams_mode or conversation.teams_mode
        rows = chat_rows(session, mode, body.teams)
        if mode not in ("manual", conversation.teams_mode):
            conversation.teams = []  # (going to Manual, the Lead's picks stay, to be changed)
        conversation.teams_mode = mode
        if rows is not None:
            conversation.teams = [
                ConversationTeam(**row, picked_by="user", position=at)
                for at, row in enumerate(rows)
            ]


def _change_effort(request: Request, conversation: Conversation, body: ConversationPatch) -> None:
    """Apply the Lead's effort level (the user's, from the app's own page)."""
    if "lead_effort" in body.model_fields_set:  # null: the Lead role's level
        # A higher level costs more: the user's to set from the app's own page.
        require_own_origin(request)
        conversation.lead_effort = body.lead_effort


def _change_folders(
    session: Session, request: Request, conversation: Conversation, body: ConversationPatch
) -> None:
    """Apply the folders to write in and to read in of a patch; adding either, or taking off
    one to read in, needs the app's own page."""
    lists = [name for name in ("also_in", "read_in") if getattr(body, name) is not None]
    project = project_of(session, conversation) if lists else None
    for name in lists:
        given, had = getattr(body, name), getattr(conversation, name)
        added = [f for f in given if f not in had]
        if added or name == "read_in" and any(f not in given for f in had):
            # Where its agents go unasked: the user's to add in "This chat's folders",
            # from the app's own page - not a command's that an agent runs against the
            # app's address. So is taking off one to read in: inside one to write in, it
            # would be written in. Taking off one to write in only narrows: anybody's.
            require_own_origin(request)
        setattr(
            conversation,
            name,
            list(
                dict.fromkeys(
                    [
                        *(f for f in given if f in had),
                        *checked_folders(added, project.root_path if project else None),
                    ]
                )
            ),
        )
    if lists:  # (one in both lists is one to write in)
        conversation.read_in = [f for f in conversation.read_in if f not in conversation.also_in]


async def _change_part(
    session: Session, request: Request, conversation: Conversation, body: ConversationPatch
) -> None:
    """Apply the part of the project's map whose AGENTS.md steers the agents: the user's, from
    the app's own page; 422 for a part of no folder or one the map does not have."""
    if "part" in body.model_fields_set:
        # Which AGENTS.md steers its agents: the user's to say from the app's
        # own page. One of the map's parts as it is now (in a thread: a scan may take seconds).
        require_own_origin(request)
        project = project_of(session, conversation)
        if (body.part or "").strip() not in ("", ".", "./") and project is None:
            raise HTTPException(422, "a chat with no folder has no parts")
        try:
            conversation.part = (
                await asyncio.to_thread(
                    project_map.part_of,
                    project.root_path,
                    body.part,
                )
                if project and body.part
                else None
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None


def _no_page_turn_open(
    session: Session, request: Request, conversation: Conversation, was: str
) -> None:
    """A level raised from `was` waits while a turn of a message sent from no page of the app is
    open in the chat (`post_message`), or the work of a plan such a turn wrote (`approve_plan`),
    or while that plan waits to be approved: taken at Ask, it would run above Ask - the level is
    read at each command, not when a message comes. (A turn is open only in this process: a
    restart interrupts it, and only the user's own is sent again. A plan waits on record.)"""
    if LEVELS.index(conversation.permission_mode) <= LEVELS.index(was):
        return
    marks, runner = request.app.state.from_no_page, request.app.state.runner
    mine = [run_id for run_id, chat in marks.items() if chat == conversation.id]
    # Open: on record so, or its task in the runner not done (its row may say it is over
    # first). Not held: the Scout's proposals after a turn's end - they only add to To-do.
    on_record = set(
        session.scalars(select(Run.id).where(Run.conversation_id == conversation.id, busy_runs()))
    )
    held = [run_id for run_id in mine if run_id in on_record or runner.is_active(run_id)]
    for run_id in set(mine) - set(held):
        del marks[run_id]
    # (Only the newest turn's plan can be approved: `approve_plan`.)
    newest = session.scalars(
        select(Run)
        .where(Run.conversation_id == conversation.id)
        .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        .limit(1)
    ).first()
    waits = (
        newest is not None
        and not newest.by_user
        and (newest.plan or {}).get("status") == "proposed"
    )
    if held or waits:
        raise HTTPException(409, NO_PAGE_TURN_OPEN)


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationOut,
    dependencies=[Depends(require_origin)],
)
async def patch_conversation(
    conversation_id: str,
    body: ConversationPatch,
    request: Request,
    session: Session = Depends(get_session),
):
    """Change a chat's title, folder, permission level, settings, archived mark or model.
    From a request that does not say it is from the app's own page only the title, a lower
    level, Plan first on, page scripts off and fewer folders to write in are taken; any other
    change is 403 from there. A level other than Full auto is 409 while an agent works with its
    own tools; a raised level is 409 while what a message from no page of the app started is
    open (its turn, the plan it wrote, or that plan's work)."""
    conversation = _conversation(session, conversation_id)
    was = conversation.permission_mode
    # (put away while an agent of it works on: stop it first, as for a move or a delete)
    if body.archived and (why := outlived(session, Run.conversation_id == conversation.id)):
        raise HTTPException(409, why)
    if body.title is not None:
        title = " ".join(body.title.split())
        if not title:
            raise HTTPException(422, "title is empty")
        conversation.title = title
    if "project_id" in body.model_fields_set and body.project_id != conversation.project_id:
        _move(session, request, conversation, body.project_id)
    if body.permission_mode is not None:
        if LEVELS.index(body.permission_mode) > LEVELS.index(conversation.permission_mode):
            # A level raised is leave given - at full auto nothing is asked about, a call
            # of an MCP server's tool neither: the user's to give from the app's own
            # page, not a command's that an agent runs against the app's address.
            require_own_origin(request)
        lowering = body.permission_mode != "full_auto"
        if lowering and request.app.state.runner.native_active(conversation_id):
            raise HTTPException(
                409,
                "An agent is working with its own tools, which KOLONİ cannot stop to ask "
                "about. Stop the turn before lowering the permission level.",
            )
        conversation.permission_mode = body.permission_mode
    _change_switches(request, conversation, body)
    _change_teams(session, request, conversation, body)
    _change_effort(request, conversation, body)
    _change_folders(session, request, conversation, body)
    await _change_part(session, request, conversation, body)
    # After the part's scan (a message may be taken while it is awaited), before anything stops.
    _no_page_turn_open(session, request, conversation, was)  # (no await from here to commit)
    if body.archived is not None:
        # What the user keeps in view is theirs to say, from the app's own page.
        require_own_origin(request)
        conversation.archived_at = (conversation.archived_at or now()) if body.archived else None
        if body.archived:  # (put away: what it left serving stops, and its tests gone on)
            request.app.state.runner.commands.stop_all(conversation_id)
            request.app.state.runner.stop_later(conversation_id)
    if {"provider_id", "model_id"} & body.model_fields_set:
        # The model that drives its agents - and the server its words go to: the user's to
        # choose, from the app's own page, not a command's an agent runs against its address.
        require_own_origin(request)
    apply_choice(session, conversation, body)
    # Putting it away, or back, is no activity of its: its place by last activity stays.
    if body.model_fields_set - {"archived"}:
        conversation.updated_at = now()
    session.commit()
    payload = conversation_out(conversation)
    request.app.state.bus.emit(conversation_id, None, "conversation.updated", payload)
    return payload


@router.post(
    "/conversations/{conversation_id}/teams/{team_id}/stop",
    response_model=ConversationOut,
    dependencies=[Depends(require_own_origin)],
)
async def stop_team(
    conversation_id: str, team_id: str, request: Request, session: Session = Depends(get_session)
):
    """The user's Stop on one of a chat's teams: its agents stop at their next
    step, its row says so; the other teams go on."""
    _conversation(session, conversation_id)
    if why := request.app.state.runner.stop_team(conversation_id, team_id):
        raise HTTPException(409, why)
    session.expire_all()
    return conversation_out(_conversation(session, conversation_id))


@router.post(
    "/conversations/{conversation_id}/warnings/{warning_id}/false-alarm",
    response_model=WarningOut,
    dependencies=[Depends(require_own_origin)],
)
def false_alarm(conversation_id: str, warning_id: int, session: Session = Depends(get_session)):
    """The user's "False alarm" on a warning of text that read like orders: counted
    for its rule, once."""
    warning = injection.false_alarm(session, conversation_id, warning_id)
    if warning is None:
        raise HTTPException(404, "no such warning in this conversation")
    return warning


@router.post(
    "/conversations/{conversation_id}/teams/{team_id}/finish",
    response_model=ConversationOut,
    dependencies=[Depends(require_own_origin)],
)
async def finish_team(
    conversation_id: str, team_id: str, request: Request, session: Session = Depends(get_session)
):
    """The user's Finish now on a chat team's running recipe: its loop goes round no
    more, and its work is at Ready for you with what was found so far."""
    _conversation(session, conversation_id)
    if why := request.app.state.runner.stop_team(conversation_id, team_id, finish=True):
        raise HTTPException(409, why)
    session.expire_all()
    return conversation_out(_conversation(session, conversation_id))


@router.patch("/topics/{topic_id}", response_model=TopicOut, dependencies=[Depends(require_origin)])
async def patch_topic(
    topic_id: str, body: TopicPatch, request: Request, session: Session = Depends(get_session)
):
    """Name a topic. The name is the user's from here on, on one line."""
    topic = session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(404, "topic not found")
    title = topics.one_line(body.title)
    if not title:
        raise HTTPException(422, "title is empty")
    topic.title = title
    session.commit()
    payload = topic_out(topic)
    request.app.state.bus.emit(topic.conversation_id, None, "topic.updated", payload)
    return payload


def new_turn(
    session: Session, conversation_id: str, topic_id: str | None, content: str, **fields
) -> tuple[Run, Message]:
    """A turn the user's words start, with that message: running, or queued behind a turn
    of the conversation that is not over yet. Not committed."""
    run = Run(conversation_id=conversation_id, topic_id=topic_id, **fields)
    queue_or_start(session, run)
    session.add(run)
    session.flush()
    message = Message(conversation_id=conversation_id, run_id=run.id, role="user", content=content)
    session.add(message)
    return run, message


def requeued(
    session: Session, turn: Run, words: list[Message], spoken: list[dict | None]
) -> list[Run]:
    """Words the user sent now into a turn none of whose steps read them (its Stop, its
    failure, a turn that never came to its loop: `AtWorkMixin._shut_door`), each into a turn of
    its own - queued, as After this turn would have put it: in the turn's topic, planned first
    where the chat plans first, with what it asked of a spoken answer (`spoken`, by word), the
    user's own as the turn was (a word is sent now only from their own page). Not committed."""
    conversation = session.get_one(Conversation, turn.conversation_id)
    plans = conversation.plan_first and project_of(session, conversation) is not None
    runs = []
    for word, asked in zip(words, spoken, strict=True):
        run = Run(
            conversation_id=turn.conversation_id,
            topic_id=turn.topic_id,
            by_user=turn.by_user,
            status="queued",
            plan_turn=plans,
            spoken=asked,
        )
        session.add(run)
        session.flush()
        word.run_id = run.id
        runs.append(run)
    return runs


def queue_or_start(session: Session, run: Run) -> None:
    """A turn the user sends: running, or queued behind a turn of its conversation that is
    not over yet (`new_turn`, `app.api.runs.send_again`)."""
    busy = session.scalar(
        select(Run.id)
        .where(Run.conversation_id == run.conversation_id, Run.status.not_in(TERMINAL))
        .limit(1)
    )
    if busy:
        run.status = "queued"
    else:
        run.status, run.started_at = "running", now()


def _back(request: Request, session: Session, project: Project | None, own: bool) -> bool:
    """Away: a message of the user's own (from the app's own page, `own`: not an agent's
    command) ends the project's Away, its summary in the chat they went away from. Whether it
    did."""
    if project is None or not own:
        return False
    if (said := away.back(session, project.id)) is None:
        return False
    request.app.state.bus.emit(said.conversation_id, None, "message.created", message_out(said))
    announce(
        request.app.state.session_factory, request.app.state.bus, project.id, "backlog.changed"
    )
    return True


def _queues_go_on(request: Request, session: Session, project_id: str | None, back: bool) -> None:
    """Back from Away (`_back`): the chats' To-do queues, which waited while the user was away,
    go on - after the user's message has its turn, which goes first in its chat."""
    if back and project_id is not None:
        state = request.app.state
        backlog.go_on(session, project_id, state.bus, state.runner.start)


def _users_own_message(
    project: Project | None, conversation: Conversation, run: Run, content: str, own: bool
) -> None:
    # (A request that says nothing of where it is from is not taken for the user: `own`, see
    # `from_own_page`.)
    """For a message from the user's own page: in a chat with a folder, folders it names are read
    in from now on; the chat is no longer archived and its turn counts as the user's."""
    if own:
        # A folder the user names in their own message is one this conversation reads in
        # from here on, with no card. (What anybody else names opens nothing.) A name in a
        # message is no leave to change files there: a write is asked as anywhere outside.
        # shortcut: one KOLONİ never opens is left out without a word here (the agent's call
        # says why); say so under the message if that leaves the user guessing.
        # (Not in a plain chat: a folder named there opens nothing - a file named there is
        # read on a card, once.)
        if project is not None:
            # The project itself is never one of its own: listed, a command from an
            # agent's working copy that names it would be offered the project to write in.
            opened = [
                Path(project.root_path).resolve(),
                *(
                    Path(f)
                    for access in ("write", "read")
                    for f in folders_of(project, conversation, access)
                ),
            ]
            named = [
                str(folder)
                for folder in named_folders(content)
                if not any(folder == f or folder.is_relative_to(f) for f in opened)
            ]
            conversation.read_in = list(dict.fromkeys([*conversation.read_in, *named]))
        # The user writes in it again, from the app's own page: it is back.
        conversation.archived_at = None
        # A role named here is the user's word for it, though off or out of the team.
        run.by_user = True


def _typed(body: MessageIn, own: bool) -> str | None:
    """What the user typed of the message (`Message.typed`): from the app's own page, the whole
    message - or, where the page wrote it around their words (Fix it), those words alone, only a
    part of the message as sent (the chat shows what the ladder reads), else none (""). From no
    page: None - not known as typed, and never quotable as their ask for a push (0.1.14,
    `push_words`)."""
    if body.typed is None:
        return body.content.strip() if own else None
    words = body.typed.strip()
    return words if own and words in body.content else ""


def _pasted(body: MessageIn, own: bool) -> list[list[int]] | None:
    """Which of `Message.typed` the user pasted, as the page marked it over the words it sent as
    theirs (`typed`, else `content`; `push_ask.ranges`). None from no page, unmarked, or marked
    so it cannot be read: for the push question all of it is pasted (`push_words`)."""
    # shortcut: `own` - the page's key, kept in its localStorage - is the one wall between the
    # page's own requests and anything else on the machine that can read that key (older than the
    # gate): such a program can type as the user can, and run a card as the user can
    if not own or body.pasted is None:
        return None
    return push_ask.ranges(body.content if body.typed is None else body.typed, body.pasted)


def _attached(session: Session, added, message: Message, keep: bool) -> None:
    """The files added to a message, with their frames, on it. (Not committed.)"""
    if added:
        session.flush()  # (the message's id)
        ids = [one.id for one in added]
        for one in session.scalars(
            select(Attachment).where(Attachment.id.in_(ids) | Attachment.frame_of.in_(ids))
        ):
            one.message_id, one.keep_in_project = message.id, keep


def _titled(session: Session, conversation: Conversation, said: str) -> None:
    """A chat named by its first message (`said`): not one named already - by the user, or by a
    PATCH before its first message. (Not committed.)"""
    first = (
        session.scalar(
            select(Message.id).where(Message.conversation_id == conversation.id).limit(1)
        )
        is None
    )
    if first and conversation.title == NEW_CONVERSATION:
        # (A message of nothing but what does not print leaves it as it was named.)
        conversation.title = title_from(said) or conversation.title


def refuse_above_shown(conversation: Conversation, shown: str | None) -> None:
    """The level the page's box showed as the user sent, or started work (`shown_level`): a chat
    above it takes nothing - it was raised meanwhile (a pick in flight, another tab). 409, before
    anything is written. Left out (a script, an older page): as before."""
    if shown and LEVELS.index(conversation.permission_mode) > LEVELS.index(shown):
        now_at = LEVEL_NAMES[conversation.permission_mode]
        raise HTTPException(409, ABOVE_SHOWN.format(now=now_at, shown=LEVEL_NAMES[shown]))


def _users_turn(
    request: Request,
    session: Session,
    conversation: Conversation,
    project: Project | None,
    topic_id: str,
    body: MessageIn,
) -> tuple[Run, Message, str | None, str]:
    """`post_message`'s turn, and its message (not committed): Send now (`now`) - the user's
    own word (an agent's would be taken for theirs) - into the turn at work where it takes one
    (`takes_word`: from there to `word_came` nothing is awaited), else a turn of its own, with
    why where it was sent now. (run, message, the open turn's id or None, why or "")."""
    if body.now:
        require_own_origin(request)
    content = body.content.strip()
    into, why = (
        request.app.state.runner.takes_word(conversation.id, topic_id) if body.now else (None, "")
    )
    if into is not None:
        message = Message(
            conversation_id=conversation.id, run_id=into, role="user", content=content
        )
        session.add(message)
        return session.get_one(Run, into), message, into, ""
    run, message = new_turn(
        session,
        conversation.id,
        topic_id,
        content,
        spoken=body.spoken.model_dump(exclude_none=True) if body.spoken else None,
        # Only here, from the user's own message: a trigger's turn and the work turn of an
        # approved plan never plan first - nor a plain chat, with no project to plan in, nor a
        # message that asked for candidates: with Plan first on, its candidates write the plans
        # (`candidates_plans`; not `/evolve`), and the turn's Orchestrator opens them.
        plan_turn=conversation.plan_first and project is not None and body.candidates is None,
    )
    if body.candidates is not None:  # (the turn holds it: `candidates_chat`)
        plans = conversation.plan_first and body.candidates.kind == "candidates"
        run.teams = [candidates_chat.entry(run.id, body.candidates, plans)]
    return run, message, None, why


def _wish_refused(
    request: Request, session: Session, conversation: Conversation, body: MessageIn
) -> None:
    """A message that asks for candidates fans out agent runs: taken only from the app's own page
    (never read from its text: `body.candidates`), in a chat with a folder, as a turn of its own,
    with no more than Settings' Candidates at most, for an Orchestrator that opens agents. 403 or
    422, before anything is written."""
    wish = body.candidates
    if wish is None:
        return
    require_own_origin(request)
    most = app_settings(session).candidates_most
    lead = session.scalar(select(Role).where(Role.name == LEAD))
    why = (
        candidates_chat.NEEDS_A_FOLDER
        if project_of(session, conversation) is None
        else candidates_chat.NOT_NOW
        if body.now
        else candidates_chat.ABOVE_SETTINGS.format(n=wish.most, most=most)
        if wish.most is not None and wish.most > most
        else candidates_chat.NO_SPAWN
        if "spawn_agent" not in (lead.tools if lead else ALL_TOOLS)
        or "spawn_agent" in tools_off(session)
        else None
    )
    if why:
        raise HTTPException(422, why)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=PostMessageOut,
    status_code=201,
    dependencies=[Depends(require_origin)],
)
async def post_message(
    conversation_id: str,
    body: MessageIn,
    request: Request,
    session: Session = Depends(get_session),
):
    """The user's message: it starts a turn (running, or queued behind one still open), with the
    files added to it. A message that does not say it is from the app's own page is 403 in a
    chat above Ask; at Ask it is taken, but it ends no Away, opens no folder it names, and holds
    the chat at Ask while what it started is open. 422 for an empty message, a topic refused, or
    a file that is not one added to this conversation's next message; 409 where the chat is
    above the level the box showed (`shown_level`), or where KOLONİ is over its monthly budget
    or the Lead's provider over its limit, unless `over_budget` is set (which needs the app's
    own page). With `now` (the app's own page only) it goes into the turn at work where one
    takes it."""
    conversation = _conversation(session, conversation_id)
    own = from_own_page(request, conversation.permission_mode)
    refuse_above_shown(conversation, body.shown_level)  # (before anything is written or marked)
    _wish_refused(request, session, conversation, body)
    content = body.content.strip()
    # The files added to it: this conversation's, and not on a message already.
    added = session.scalars(
        select(Attachment).where(
            Attachment.id.in_(body.attachments),
            Attachment.conversation_id == conversation_id,
            Attachment.message_id.is_(None),
            Attachment.frame_of.is_(None),
        )
    ).all()
    if len(added) != len(set(body.attachments)):
        raise HTTPException(
            422, "a file named is not one added to this conversation's next message: add it again"
        )
    if not content and not added:
        raise HTTPException(422, "message is empty")
    # (A message queued behind a turn is asked here, when it is sent: not again when its own
    # turn starts, maybe over the budget by then - the user sent it before that.)
    project = project_of(session, conversation)
    # (The budget is KOLONİ's: a plain chat is held by it too, and by a provider's limit.)
    if over := over_budget(session, conversation):
        if not body.over_budget:
            raise HTTPException(409, f"KOLONİ is {over}: say to go on over it")
        # Spending past the user's own limit is the user's word: not an agent's request.
        require_own_origin(request)
    _titled(session, conversation, content or ", ".join(one.name for one in added))
    try:
        topic, new = topics.for_message(
            session,
            conversation_id,
            content or ", ".join(one.name for one in added),
            body.topic_id,
            body.new_topic,
        )
    except topics.Refused as exc:
        raise HTTPException(422, str(exc)) from None
    back = _back(request, session, project, own)  # (a message refused above ends nothing)
    run, message, into, why = _users_turn(request, session, conversation, project, topic.id, body)
    _attached(session, added, message, body.save_to_project)
    _users_own_message(project, conversation, run, content, own)
    message.typed, message.pasted = _typed(body, own), _pasted(body, own)
    conversation.updated_at = now()
    session.commit()
    if not own:  # (its turn holds the chat at Ask while open: `_no_page_turn_open`)
        request.app.state.from_no_page[run.id] = conversation_id

    bus = request.app.state.bus
    run_payload, message_payload = run_out(run), message_out(message)
    if into is None:
        bus.emit(conversation_id, run.id, "run.started", run_payload)
    if new:
        bus.emit(conversation_id, None, "topic.created", topic_out(topic))
    bus.emit(conversation_id, run.id, "message.created", message_payload)
    for one in added:
        bus.emit(conversation_id, run.id, "attachment.updated", attachment_out(one))
    bus.emit(conversation_id, None, "conversation.updated", conversation_out(conversation))
    if into is not None:  # (in the same block as its record - nothing awaited since)
        spoken = body.spoken.model_dump(exclude_none=True) if body.spoken else None
        request.app.state.runner.word_came(into, message.id, content, spoken)
    elif run.status == "running":
        request.app.state.runner.start(run.id)
    _queues_go_on(request, session, conversation.project_id, back)
    return {"message": message_payload, "run": run_payload, "queued_why": why or None}
