"""Routes for chats (conversations): listing, creating, reading a snapshot, changing a chat's
settings, deleting archived chats, and sending a message, which starts a turn.
Raising a chat's level, most of its settings and a message are taken only from the app's own
page."""

import asyncio
import contextlib
import os
import re
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import bindparam, delete, func, literal_column, select, text, update
from sqlalchemy.orm import Session

from app import canvas, canvas_sent, levels
from app.agent import NEW_CONVERSATION, TERMINAL, best_way, folders_of, prune_commit_sides
from app.agent.chain import busy_runs, outlived, roots_of
from app.agent.living_mixin import reports_waiting
from app.agent.words import AGENT_TERMINAL, ByVoice
from app.api.deps import (
    get_session,
    is_own_page,
    require_origin,
    require_own_origin,
    require_own_page_message,
)
from app.api.projects import checked_folders
from app.api.providers import apply_choice
from app.api.usage import over_budget
from app.db.models import (
    Agent,
    AllowedWeb,
    Attachment,
    BacklogTask,
    Base,
    BoardPost,
    ChannelMessage,
    Command,
    Conversation,
    Discussion,
    DiscussionPost,
    FileChange,
    Merge,
    Message,
    Project,
    Provider,
    Question,
    Run,
    ToolCall,
    Topic,
    WebRequest,
    new_chat,
    now,
    project_of,
)
from app.db.turn_models import CiWatch
from app.judge import injection, push_ask
from app.levels import FULL_ACCESS, refuse_elevated
from app.llm.kept_sessions import forget_session
from app.llm.providers import list_providers, start_level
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
from app.shapes.schemas_at_work import ANSWER_MOST, MessageIn, PostMessageOut
from app.shapes.serialize import (
    agent_out,
    allowed_web_out,
    attachment_out,
    board_post_out,
    channel_message_out,
    ci_watch_out,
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
from app.shell.commands import search_reason, web_rules_here
from app.teams import board
from app.todo import backlog, topics
from app.todo.topics import title_from
from app.workspace import attachments, named_folders, project_map

router = APIRouter(prefix="/api", tags=["conversations"])
# The permission levels, from the narrowest up (0.2.1: Auto-edit is gone; Full access above).
LEVELS = ("full_auto", "full_access")
# Each level as the page names it under the message box (`chat/levels.ts` LEVELS).
LEVEL_NAMES = {"full_auto": "Full auto", "full_access": "Full access"}
# A level changed while an agent works with a CLI's own tools: that CLI's session holds the
# level it began at (`native_mixin`), and its next tool would be answered at another.
LEVEL_WHILE_NATIVE = (
    "An agent is working with its own tools, and its CLI keeps the level it started at. Stop the "
    "turn before changing the permission level."
)
# A chat above the level the box showed as the user acted (`refuse_above_shown`).
ABOVE_SHOWN = (
    "Nothing was done: this chat is at {now} now, and the box showed {shown}. "
    "Look at the level under the message box, then try again."
)


def _conversation(session: Session, conversation_id: str) -> Conversation:
    """The conversation row, or 404."""
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(404, "conversation not found")
    return conversation


def _listed(session: Session, *where) -> list[dict]:
    """The conversations that match `where`, latest first, each with whether a kept working copy
    waits (`kept`), whether the user was answered in it (`answered`) and its `backlog_task`."""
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
    # The ones the user was answered in: the first steps are done once one is.
    answered = set(
        session.scalars(
            select(Run.conversation_id)
            .where(Run.unattended.is_(False), Run.status == "completed")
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
    # (A chat holds many: its mark is one marked doing, a label - the last of each chat's wins.)
    tasks.sort(key=lambda task: task.status == "doing")
    of = {
        task.conversation_id: {"id": task.id, "status": task.status, "waiting": task.id in waits}
        for task in tasks
    }
    reports = reports_waiting(session, [one.id for one in found])
    return [
        {
            **conversation_out(one),
            "kept": one.id in kept,
            "answered": one.id in answered,
            # (its agents' reports no answer read yet - one put away wakes none: `_wake`)
            "reports": reports.get(one.id, 0),
            "backlog_task": of.get(one.id),
        }
        for one in found
    ]


# (Both plain `def`: read in the thread pool, every other request of the page goes on meanwhile.)
@router.get("/conversations", response_model=list[ConversationListed])
def list_every_conversation(session: Session = Depends(get_session)):
    """The chats of every folder, and those of none, the latest first."""
    return _listed(session)


@router.get("/projects/{project_id}/conversations", response_model=list[ConversationListed])
def list_conversations(project_id: str, session: Session = Depends(get_session)):
    """The chats of one folder, the latest first."""
    return _listed(session, Conversation.project_id == project_id)


def _made(
    request: Request, session: Session, project_id: str | None, body: NewChatIn | None
) -> dict:
    """A new chat as Settings › How agents work › A new chat starts with says (`new_chat`) - its
    level only where the request is from the app's own page: one that says nothing of where it
    is from (a command an agent runs against the app's address) is not the user's, and its chat
    starts at the lowest level, Full auto (raising a chat's level is the user's alone,
    `patch_conversation`; a message, too, `post_message`). What the page picked for it (`NewChatIn`)
    is taken in place of Settings'; from elsewhere only Plan first on, which narrows."""
    project = session.get(Project, project_id) if project_id is not None else None
    if project_id is not None and project is None:
        raise HTTPException(404, "project not found")
    own = is_own_page(request)
    conversation = new_chat(session, project, own)
    if body is not None:
        _picked(session, conversation, body, own)
    if own and (body is None or body.permission_mode is None):
        # (its model's provider's own default, read this once: over Settings', CLI plan §5a)
        # (no provider chosen: the Models page's first, the one its agents run on)
        chosen = (
            session.get(Provider, conversation.provider_id)
            if conversation.provider_id
            else next(iter(list_providers(session)), None)
        )
        conversation.permission_mode = start_level(chosen) or conversation.permission_mode
    # (a default never starts a chat at Full access where KOLONİ runs elevated)
    if conversation.permission_mode == FULL_ACCESS and levels.elevated():
        conversation.permission_mode = "full_auto"
    session.commit()
    return conversation_out(conversation)


def _picked(session: Session, conversation: Conversation, body: NewChatIn, own: bool) -> None:
    """Apply what the page picked for a new chat; from elsewhere only Plan first on counts."""
    if body.plan_first is not None and (own or body.plan_first == "plan"):
        conversation.plan_first = body.plan_first
    if not own:
        return
    if body.permission_mode is not None:
        refuse_elevated(body.permission_mode)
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
    a plan, a message not sent (a restart), a card to take in, a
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
    for table, status in (
        (Merge, ("interrupted",)),
        (Question, ("pending",)),
        (Command, ("proposed",)),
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
    # (the judge's unlooked-at run, not OK'd: its row waits - a refusal is said on its own row and
    # in the answer since 0.2.1, and an old record of the words check, gone in 0.2.0, has no row
    # left to OK it)
    return held | {
        run_id
        for run_id, said in judged
        if said
        and said.get("kind") == "risk"
        and said.get("verdict") == "unasked"
        and not said.get("seen")
    }


def _page(
    session: Session, runs: list[Run], turns: int, before: str | None
) -> tuple[list[Run], int, str | None]:
    """A long chat's page (`?turns=`): its newest `turns` turns - before run `before`, where given -
    and every older one that holds what still waits (`_waits_in`) - with the other answers of the
    messages shown (`Run.woken_by`), one picture on the canvas. How many turns are on neither this
    page nor those read before it, and the run the next page is read before."""
    ids = [run.id for run in runs]
    if before is not None and before not in ids:
        raise HTTPException(404, "no such answer in this chat")
    end = ids.index(before) if before is not None else len(ids)
    start = max(0, end - turns)
    waiting = _waits_in(session, runs[:start]) if start else set()
    roots = roots_of({run.id: run.woken_by for run in runs if run.woken_by})
    heads = {run_id: roots.get(run_id, run_id) for run_id in ids}
    here = {heads[run_id] for run_id in {*waiting, *ids[start:end]}}
    shown = [run for run in runs[:start] if heads[run.id] in here] + runs[start:end]
    # (the pages read before this one, from `before` on, brought the whole of their requests too)
    known = here | {heads[run_id] for run_id in ids[end:]}
    while start and heads[ids[start - 1]] in known:
        start -= 1
    older = sum(heads[run_id] not in known for run_id in ids[:start])
    return shown, older, ids[start] if start else None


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
    log) reads it on the server, not here."""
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
        "web_requests": [web_request_out(one) for one in asked],
        "allowed_web": [allowed_web_out(rule) for rule in web_rules],
        "agents": [agent_out(agent) for agent in agents],
        "channel_messages": [channel_message_out(message) for message in channel],
        "questions": [
            question_out(question, request.app.state.runner.goes_on_at.get(question.id))
            for question in questions
        ],
        "discussions": [discussion_out(session, talk) for talk in discussions],
        "discussion_posts": [discussion_post_out(post) for post in posts],
        "board_posts": [board_post_out(note) for note in notes if not board.of_its_end(note)],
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
        "warnings": injection.listed(session, conversation_id),
        "plan_wait": request.app.state.runner.plan_wait(conversation_id),
        "ci_watches": [
            ci_watch_out(one)
            for one in session.scalars(
                select(CiWatch)
                .where(CiWatch.conversation_id == conversation_id, CiWatch.status == "watching")
                .order_by(CiWatch.created_at)
            )
        ],
        "canvas_seq": canvas.last_seq(session, conversation_id),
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
    live = bool(request.app.state.runner.commands.live_outputs(conversation.id))
    if why := why_stays(session, conversation, live, new.name if new else "no folder"):
        raise HTTPException(409, why)
    moved(session, conversation, to)


def why_stays(
    session: Session, conversation: Conversation, live: bool, new: str, but: str | None = None
) -> str | None:
    """Why a chat's folder does not change to `new` now, or None: anything of it is at work (`live`:
    a command), or it left something that holds a path in its folder. `but`: the turn that asks
    (`app.agent.open_folder`), which is no reason itself - nor are the messages queued behind it."""
    cid = conversation.id
    if why := outlived(session, Run.conversation_id == cid):
        return why
    others = (Run.id != but, Run.status != "queued") if but else ()
    at_work = select(Run.id).where(Run.conversation_id == cid, busy_runs(), *others)
    if live or session.scalar(at_work.limit(1)):
        return "this chat is at work: change its folder once its answer and commands are over"
    if left := _left_in(session, cid):
        old = project_of(session, conversation)
        return f"this chat {left} {old.name if old else 'no folder'}; open a new chat for {new}"
    return None


def moved(session: Session, conversation: Conversation, to: str | None) -> None:
    """The chat put in another folder (None: none), with what goes with it. (Not committed.)"""
    cid = conversation.id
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
    """The CLI sessions their agents kept, to go with them (`_forget_files`)."""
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
    in), or None."""
    if conversation.archived_at is None:
        return "archive it first: only an archived conversation is deleted"
    runs = select(Run.id).where(Run.conversation_id == conversation.id)
    if session.scalar(runs.where(Run.status.not_in(TERMINAL)).limit(1)):
        return "an answer in it is at work or waits to start"
    if why := outlived(session, Run.conversation_id == conversation.id):
        return why
    if _copy_waits(session, runs):
        return "it has changes that are still yours to put in or throw away"
    return None


def _copy_waits(session: Session, runs) -> bool:
    """A working copy of these turns waits for the user, or was kept for them to decide."""
    return (
        session.scalar(
            select(Merge.id)
            .where(
                Merge.run_id.in_(runs),
                Merge.status == "interrupted",
                Merge.kept_in.is_not(None),
            )
            .limit(1)
        )
        is not None
    )


def _delete_for_good(session: Session, ids: list[str]) -> None:
    """Delete the conversations and everything that hangs off them; a To-do task worked on in
    them is todo again, and what points at them by id alone is kept, pointing nowhere."""
    for task in session.scalars(select(BacklogTask).where(BacklogTask.conversation_id.in_(ids))):
        if task.status == "doing":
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
    """Apply Plan first and page scripts of a patch: Plan first needs the app's own page only to
    leave it (off, or Spec and plan), page scripts only to turn them on."""
    if body.plan_first is not None:
        if conversation.plan_first == "plan" and body.plan_first != "plan":
            # Left, the next turns act unplanned: leave given, as a level raised is - the
            # user's from the app's own page, not an agent's command against its address.
            require_own_origin(request)
        conversation.plan_first = body.plan_first
    if body.page_scripts is not None:
        if body.page_scripts:
            # Pages that run their scripts unasked - the user's leave, from the app's
            # own page, not a framed page's or an agent's command against its address.
            require_own_origin(request)
        conversation.page_scripts = body.page_scripts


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
    mine: list[str] = []  # (what this patch adds, one there already too: the user's own listing)
    for name in lists:
        given, had = getattr(body, name), getattr(conversation, name)
        added = [f for f in given if f not in had]
        if added or name == "read_in" and any(f not in given for f in had):
            # Where its agents go unasked: the user's to add in "This chat's folders",
            # from the app's own page - not a command's that an agent runs against the
            # app's address. So is taking off one to read in: inside one to write in, it
            # would be written in. Taking off one to write in only narrows: anybody's.
            require_own_origin(request)
        checked = checked_folders(added, project.root_path if project else None)
        # (the panel sends its lists whole, the one added after them: one there already is twice)
        # (... and that is the user's only from the app's own page, as an added one is)
        mine += [*checked, *(f for f in given if given.count(f) > 1 and is_own_page(request))]
        kept = [f for f in given if f in had]
        setattr(conversation, name, list(dict.fromkeys([*kept, *checked])))
    if lists:  # (one in both lists is one to write in)
        conversation.read_in = [f for f in conversation.read_in if f not in conversation.also_in]
        # (one taken off, or made one to write in: added to read in again, it is the user's listing)
        conversation.named_in = [
            f for f in conversation.named_in if f in conversation.read_in and f not in mine
        ]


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


def set_level(request: Request, conversation: Conversation, level: str, why: str = "") -> None:
    """The chat's level, however it is changed. Up or down, 409 (`why` first) while an agent of it
    works with a CLI's own tools: its session holds the level it began at."""
    moved = level != conversation.permission_mode
    if moved and request.app.state.runner.native_active(conversation.id):
        raise HTTPException(409, why + LEVEL_WHILE_NATIVE)
    conversation.permission_mode = level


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
    change is 403 from there."""
    conversation = _conversation(session, conversation_id)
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
            refuse_elevated(body.permission_mode)
        set_level(request, conversation, body.permission_mode)
    _change_switches(request, conversation, body)
    _change_effort(request, conversation, body)
    _change_folders(session, request, conversation, body)
    await _change_part(session, request, conversation, body)
    if body.archived is not None:
        # What the user keeps in view is theirs to say, from the app's own page.
        require_own_origin(request)
        conversation.archived_at = (conversation.archived_at or now()) if body.archived else None
        if body.archived:  # (put away: what it left serving stops)
            request.app.state.runner.commands.stop_all(conversation_id)
    if {"provider_id", "model_id"} & body.model_fields_set:
        # The model that drives its agents - and the server its words go to: the user's to
        # choose, from the app's own page, not a command's an agent runs against its address.
        require_own_origin(request)
    apply_choice(session, conversation, body)
    # Putting it away, or back, is no activity of its: its place by last activity stays.
    if body.model_fields_set - {"archived"}:
        conversation.updated_at = now()
    session.commit()
    request.app.state.runner.check_waits()  # (put away, or on another model: none waits)
    payload = conversation_out(conversation)
    request.app.state.bus.emit(conversation_id, None, "conversation.updated", payload)
    return payload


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


def said_again(session: Session, asked: Run, project: Project) -> tuple[Run, Message]:
    """The user's message that started `asked`, again in a turn of the project its chat has moved to
    (`app.agent.open_folder`), right behind `asked` and before what is queued: theirs as it was,
    with all a message sent there has. The page shows it once (`Message.again`). Not committed."""
    conversation = session.get_one(Conversation, asked.conversation_id)
    first = session.scalars(
        select(Message)
        .where(Message.run_id == asked.id, Message.role == "user")
        .order_by(Message.created_at, literal_column("messages.rowid"))
        .limit(1)
    ).one()
    run, message = new_turn(
        session,
        conversation.id,
        asked.topic_id,
        first.content,
        spoken=asked.spoken,
        plan_turn=conversation.plan_first == "plan" or _asked_first(first.content) == "plan",
        created_at=asked.created_at + timedelta(microseconds=1),
    )
    message.typed, message.pasted = first.typed, first.pasted
    message.blocks = {**(first.blocks or {}), "again": first.id}
    _users_own_message(project, conversation, run, first.typed or "")
    return run, message


def requeued(
    session: Session,
    turn: Run,
    words: list[Message],
    spoken: list[dict | None],
    joined: str | None,
) -> list[Run]:
    """Words the user sent now into a turn none of whose steps read them (its Stop, its
    failure, a turn that never came to its loop: `AtWorkMixin._shut_door`), each into a turn of
    its own - queued, as After this turn would have put it: in the turn's topic, planned first
    where the chat plans first, or into work that goes on (`joined`: `work_joined`), with what it
    asked of a spoken answer (`spoken`, by word), the user's own, whoever's the turn was (a word is
    sent now only from their own page). Not committed."""
    conversation = session.get_one(Conversation, turn.conversation_id)
    plans = conversation.plan_first == "plan" and project_of(session, conversation) is not None
    runs = []
    for word, asked in zip(words, spoken, strict=True):
        run = Run(
            conversation_id=turn.conversation_id,
            topic_id=turn.topic_id,
            by_user=True,
            status="queued",
            plan_turn=plans and not joined,
            woken_by=joined,
            spoken=asked,
        )
        session.add(run)
        session.flush()
        word.run_id = run.id
        runs.append(run)
    return runs


def on_its_own(session: Session, run: Run) -> None:
    """A turn of the user's not begun yet leaves the work it was to go into (`work_joined`), where
    it went into one: planned first where the chat plans first. Not committed."""
    if run.woken_by and not run.woken:
        conversation = session.get_one(Conversation, run.conversation_id)
        run.woken_by = None
        run.plan_turn = (
            conversation.plan_first == "plan" and project_of(session, conversation) is not None
        )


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


def _users_own_message(
    project: Project | None, conversation: Conversation, run: Run, typed: str
) -> None:
    """For a message from the user's own page (`require_own_page_message`): in a chat with a
    folder, folders their own words name (`typed`, `_typed`) are read in from now on; the chat is
    no longer archived and its turn counts as the user's - but an approved plan's work, which they
    wrote into (Send now): it stays their click's, as its first message holds the plan, a model's
    words. There their word is found by itself (`sent_into_work`)."""
    # A folder the user names in their own message is one this conversation reads in from here
    # on, with no card. (What anybody else names opens nothing.) A name in a message is no leave
    # to change files there, nor a word that nobody may (`named_in`): a write is judged as anywhere
    # outside.
    # shortcut: one KOLONİ never opens is left out without a word here (the agent's call says
    # why); say so under the message if that leaves the user guessing.
    # (Not in a plain chat: a folder named there opens nothing - a file named there is read on a
    # card, once.)
    if project is not None:
        # The project itself is never one of its own: listed, a command from an agent's working
        # copy that names it would be offered the project to write in.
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
            for folder in named_folders(typed)
            if not any(folder == f or folder.is_relative_to(f) for f in opened)
        ]
        conversation.read_in = list(dict.fromkeys([*conversation.read_in, *named]))
        conversation.named_in = list(dict.fromkeys([*conversation.named_in, *named]))
    # The user writes in it again, from the app's own page: it is back.
    conversation.archived_at = None
    # A role named here is the user's word for it, though off.
    if not run.users_click:
        run.by_user = True


def _typed(body: MessageIn) -> str:
    """What the user typed of the message (`Message.typed`): the whole message - or, where the
    page wrote it around their words (Fix it), those words alone, only a part of the message as
    sent (the chat shows what the fix rounds read), else none ("")."""
    if body.typed is None:
        return body.content.strip()
    words = body.typed.strip()
    return words if words in body.content else ""


def _pasted(body: MessageIn) -> list[list[int]] | None:
    """Which of `Message.typed` the user pasted, as the page marked it over the words it sent as
    theirs (`typed`, else `content`; `push_ask.ranges`). None unmarked, or marked so it cannot be
    read: for the push question all of it is pasted (`push_words`)."""
    # shortcut: the page's key, kept in its localStorage, and its Origin are the one wall between
    # the page's own requests and anything else on the machine that can read that key (older than
    # the gate): such a program can type as the user can, and run a card as the user can
    if body.pasted is None:
        return None
    return push_ask.ranges(body.content if body.typed is None else body.typed, body.pasted)


def _attached(session: Session, added, message: Message) -> None:
    """The files added to a message, with their frames, on it. (Not committed.)"""
    if added:
        session.flush()  # (the message's id)
        ids = [one.id for one in added]
        for one in session.scalars(
            select(Attachment).where(Attachment.id.in_(ids) | Attachment.frame_of.in_(ids))
        ):
            one.message_id = message.id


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


# `/plan` or `/spec` with the job after it: that job is agreed on first, whatever the chat's own
# choice. Read off the message, wherever it was typed: neither gives leave for anything.
AGREED_FIRST = re.compile(r"/(plan|spec)\s+\S", re.IGNORECASE)


def _asked_first(content: str) -> str | None:
    """Which of the two a message asks for: "plan", "spec"; None: neither."""
    found = AGREED_FIRST.match(content)
    return found[1].lower() if found else None


def _users_turn(
    request: Request,
    session: Session,
    conversation: Conversation,
    project: Project | None,
    topic_id: str,
    body: MessageIn,
    content: str,
) -> tuple[Run, Message, str | None, str]:
    """`post_message`'s turn, and its message, `content` (not committed): Send now (`now`) - the
    user's own word (an agent's would be taken for theirs) - into the turn at work where it takes
    one (`takes_word`: from there to `word_came` nothing is awaited), else a turn of its own, with
    why where it was sent now. (run, message, the open turn's id or None, why or "").
    `/plan <job>` plans in a turn of its own, the chat's choice left as it is; `/spec <job>` turns
    Spec and plan on, as its switch does: it takes several messages. Neither goes into work that
    goes on, as any other message does (`work_joined`), nor does `/best`.
    shortcut: `/spec` stays on after its job; put the choice before it back once a chat keeps it."""
    if body.now:
        require_own_origin(request)
    first = _asked_first(body.content.strip())
    if first == "spec":  # (their own page's, as leaving Plan first has to be: `post_message`)
        conversation.plan_first = "spec"
    into, why = (
        request.app.state.runner.takes_word(conversation.id, topic_id)
        if body.now and not first
        else (None, "")
    )
    if into is not None:
        message = Message(
            conversation_id=conversation.id, run_id=into, role="user", content=content
        )
        session.add(message)
        open_run = session.get_one(Run, into)
        if body.spoken:  # (an answer begun in writing is said aloud from here on)
            open_run.spoken = body.spoken.model_dump()
        return open_run, message, into, ""
    joined = (
        request.app.state.runner.work_joined(session, conversation.id, topic_id)
        if not first and body.best is None
        else None
    )
    run, message = new_turn(
        session,
        conversation.id,
        topic_id,
        content,
        woken_by=joined,
        spoken=body.spoken.model_dump() if body.spoken else None,
        # Only here, from the user's own message: a trigger's turn and the work turn of an
        # approved plan never plan first - nor a plain chat, with no project to plan in; `/best`
        # with Plan first on plans too, each of its ways (`best_way`).
        plan_turn=(conversation.plan_first == "plan" or first == "plan")
        and project is not None
        and not joined,
    )
    if body.best is not None:  # (ordinary agents: the wish is the runner's, in memory)
        best_way.asked(request.app.state.runner, run.id, conversation.id, body.best.most)
    return run, message, None, why


# How the page begins a message to a role the user picked (`Composer.tsx`'s `sentOf`): its own
# words, marked as pasted from the first character - a job for a sub-agent, no question's answer.
FOR_A_ROLE = re.compile(r"Ask a sub-agent in the .+ role to do this:")


async def _as_answer(
    request: Request, session: Session, conversation: Conversation, body: MessageIn
) -> Run | None:
    """The turn whose Orchestrator's own question (`question_here`) the user's words, sent now, just
    answered, as its card's answer does; None where they go as a message: sent for after this
    answer, no question waits in that topic, it closed meanwhile, or the message carries what an
    answer has no place for - files, a wish, a new topic, the user's word to go on over the budget,
    more than a card takes (`ANSWER_MOST`). What they pasted answers too, marked so on record
    (`Question.pasted`): an answer may ask for a push, and what is pasted may not (`push_ask`). Not
    words the page did not mark (KOLONİ's own text of a decision's Change), or put its own around
    (`typed`; a role picked: `FOR_A_ROLE`), nor a drawing. Whether they answer it is the
    Orchestrator's to read, never read here."""
    content = body.content.strip()
    if not body.now or not content or len(content) > ANSWER_MOST or body.drawing is not None:
        return None
    if body.attachments or body.best or body.new_topic or body.over_budget:
        return None
    if _asked_first(content):  # (a job of its own)
        return None
    pasted = _pasted(body)
    if body.typed is not None or pasted is None:
        return None
    role = FOR_A_ROLE.match(content)
    if role and pasted and pasted[0][0] == 0 and pasted[0][1] >= role.end():
        return None
    topic_id = body.topic_id
    if topic_id is None and (last := topics.latest_of_user(session, conversation.id)):
        topic_id = last.id
    runner = request.app.state.runner
    asked = runner.question_here(conversation.id, topic_id) if topic_id else None
    if asked is None:
        return None
    said = ByVoice(content) if body.by_voice else content
    taken = await runner.take_answer(asked, said, pasted)
    session.rollback()  # (nothing written yet: what was read before the wait is read again)
    if taken:
        return session.get_one(Run, session.get_one(Question, asked).run_id)
    refuse_above_shown(conversation, body.shown_level)
    return None


def _written(session: Session, conversation_id: str, body: MessageIn) -> tuple[str, dict | None]:
    """A message's `content` and `blocks`: the user's words, and how they came. One sent from the
    Canvas begins with KOLONİ's own sentence (what the user typed is `_typed`'s alone), its drawing
    apart (`Message.from_canvas`); 422 with why it is not taken."""
    words = body.content.strip()
    marks: dict[str, object] = {}
    if body.by_voice:
        marks = {"by_voice": True, "goes_on": body.goes_on}
    if body.drawing is not None:
        try:
            drawn = canvas_sent.drawing(session, conversation_id, body.drawing)
        except canvas.NotTaken as exc:
            raise HTTPException(422, str(exc)) from None
        words = f"{drawn.said}\n\n{words}".strip()
        marks["canvas"] = drawn.data
    return words, marks or None


def _wish_refused(
    request: Request, session: Session, conversation: Conversation, body: MessageIn
) -> None:
    """A message that asks for ways fans out agent runs: taken only from the app's own page
    (never read from its text: `body.best`), in a chat with a folder, as a turn of its own,
    with no more than Settings' Ways at most, for an Orchestrator that opens agents. 403 or
    422, before anything is written."""
    wish = body.best
    if wish is None:
        return
    require_own_origin(request)
    plans = conversation.plan_first == "plan"  # (its turn plans: `best_way_plans`)
    why = (
        best_way.NOT_NOW if body.now else best_way.refused(session, conversation, wish.most, plans)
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
    files added to it. A message that does not say it is from the app's own page is 403 at every
    level: nothing else may start a turn. 422 for an empty message, a topic refused, or
    a file that is not one added to this conversation's next message; 409 where the chat is
    above the level the box showed (`shown_level`), or where KOLONİ is over its monthly budget
    or the Lead's provider over its limit, unless `over_budget` is set (which needs the app's
    own page). With `now` (the app's own page only) it goes into the turn at work where one
    takes it - or, while the Orchestrator's own question waits in that topic, answers it, what was
    pasted marked so (`_as_answer`: no message of its own, `message` is null)."""
    conversation = _conversation(session, conversation_id)
    require_own_page_message(request)
    refuse_above_shown(conversation, body.shown_level)  # (before anything is written or marked)
    _wish_refused(request, session, conversation, body)
    content, marks = _written(session, conversation_id, body)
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
    if answers := await _as_answer(request, session, conversation, body):
        return {"message": None, "run": run_out(answers), "queued_why": None}
    # (A message queued behind a turn is asked here, when it is sent: not again when its own
    # turn starts, maybe over the budget by then - the user sent it before that.)
    project = project_of(session, conversation)
    # (The budget is KOLONİ's: a plain chat is held by it too, and by a provider's limit.)
    if over := over_budget(session, conversation):
        if not body.over_budget:
            raise HTTPException(409, f"KOLONİ is {over}: say to go on over it")
        # Spending past the user's own limit is the user's word: not an agent's request.
        require_own_origin(request)
    named = body.content.strip() or content or ", ".join(one.name for one in added)
    _titled(session, conversation, named)
    try:
        topic, new = topics.for_message(
            session,
            conversation_id,
            named,
            body.topic_id,
            body.new_topic,
        )
    except topics.Refused as exc:
        raise HTTPException(422, str(exc)) from None
    run, message, into, why = _users_turn(
        request, session, conversation, project, topic.id, body, content
    )
    _attached(session, added, message)
    _users_own_message(project, conversation, run, _typed(body))
    message.typed, message.pasted = _typed(body), _pasted(body)
    message.blocks = marks
    conversation.updated_at = now()
    session.commit()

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
        spoken = body.spoken.model_dump() if body.spoken else None
        request.app.state.runner.word_came(into, message.id, content, spoken)
    elif run.status == "running":
        request.app.state.runner.start(run.id)
    return {"message": message_payload, "run": run_payload, "queued_why": why or None}
