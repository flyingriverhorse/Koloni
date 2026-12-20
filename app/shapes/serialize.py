"""A database row as a JSON-ready dict: API responses and event payloads share these shapes."""

import functools
from collections.abc import Callable
from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.orm import object_session

from app.db.models import (
    Agent,
    AllowedCommand,
    AllowedWeb,
    Attachment,
    ChannelMessage,
    Command,
    Conversation,
    FileChange,
    Merge,
    Message,
    Question,
    Role,
    Run,
    ToolCall,
    Topic,
    WebRequest,
)
from app.shapes.schemas import (
    AgentOut,
    AllowedCommandOut,
    AllowedWebOut,
    AttachmentOut,
    ChannelMessageOut,
    CommandOut,
    ConversationOut,
    FileChangeOut,
    MergeOut,
    MessageOut,
    QuestionOut,
    RoleOut,
    RunOut,
    ToolCallOut,
    TopicOut,
    WebRequestOut,
)
from app.shell.cards import CHECK_ON_CARD, PLANTED_SAYS, PR_SHOWN_HEAD
from app.shell.commands import SEARCHES_FOLDER, danger, harms, suggest_prefix, with_cwd
from app.workspace import unified_diff


def conversation_out(conversation: Conversation) -> dict:
    """A conversation row as the API gives it: a JSON-ready dict."""
    return ConversationOut.model_validate(conversation).model_dump(mode="json")


def run_out(run: Run) -> dict:
    """A turn (run) row as the API gives it: a JSON-ready dict."""
    return RunOut.model_validate(run).model_dump(mode="json")


def topic_out(topic: Topic) -> dict:
    """A topic row as the API gives it: a JSON-ready dict."""
    return TopicOut.model_validate(topic).model_dump(mode="json")


def message_out(message: Message) -> dict:
    """A message row as the API gives it: a JSON-ready dict."""
    return MessageOut.model_validate(message).model_dump(mode="json")


def attachment_out(attachment: Attachment) -> dict:
    """An attachment row as the API gives it: a JSON-ready dict."""
    return AttachmentOut.model_validate(attachment).model_dump(mode="json")


def tool_call_out(call: ToolCall) -> dict:
    """A tool call row as the API gives it: a JSON-ready dict."""
    return ToolCallOut.model_validate(call).model_dump(mode="json")


def file_change_out(change: FileChange) -> dict:
    """A file change with its diff: three lines around each change. Its stored before/after
    text is read whole only by asking for that change (`GET /api/file-changes/{id}/diff`)."""
    diff, additions, deletions = unified_diff(
        change.before_content, change.after_content, change.path
    )
    return FileChangeOut.model_validate(
        {
            "id": change.id,
            "run_id": change.run_id,
            "agent_id": change.agent_id,
            "origin": change.origin,
            "tool_call_id": change.tool_call_id,
            "path": change.path,
            "kind": change.kind,
            "status": change.status,
            "diff": diff,
            "additions": additions,
            "deletions": deletions,
            "created_at": change.created_at,
            "decided_at": change.decided_at,
            # (KOLONİ keeps an attached file under its id: `attachments.keep`)
            "attachment_id": PurePath(change.after_from).name if change.after_from else None,
        }
    ).model_dump(mode="json")


def command_out(command: Command, live_output: str | None = None, held: bool = False) -> dict:
    """A command record as a JSON-ready dict; `live_output` replaces the stored output while it
    is running. `held`: the caller looked and found its search reaches a secret file of its folder
    (`search_reason`); a proposed command's `danger` then says so. It never looks itself: a caller
    that did not look passes False and the card says nothing of it."""
    asked = _why_asked(command)
    # (G84: take_in's push and its gh are two rows of one call, which keeps one why - the pull
    # request's words, asked last, are gh's row's alone; the push's says its harm, as before)
    why = "" if asked.startswith(PR_SHOWN_HEAD) and not command.command.startswith("gh ") else asked
    return CommandOut.model_validate(
        {
            "id": command.id,
            "run_id": command.run_id,
            "agent_id": command.agent_id,
            "origin": command.origin,
            "tool_call_id": command.tool_call_id,
            "command": command.command,
            "cwd": command.cwd,
            "location": command.location,
            "image": command.image,
            "status": command.status,
            "exit_code": command.exit_code,
            "output": command.output if live_output is None else live_output,
            "output_truncated": command.output_truncated,
            "timeout_seconds": command.timeout_seconds,
            # (none where an agent wrote its program, or a file it reads - it would not
            # cover it, and runs once; nor on Full auto's judge's card: a rule would not let it by
            # the judge; nor where KOLONİ's gate gave its call a reason - a copy's, a branch's, a
            # night's, an install's: asked at every level, no rule lets it by - but "no rule
            # covers it"'s)
            "suggested_prefix": ""
            if command.keep_running
            or command.web_off
            or command.asked_reason == "judge"
            or asked.startswith(PLANTED_SAYS)
            or asked == CHECK_ON_CARD
            or (bool(asked) and command.asked_reason != "rule")
            else _read(suggest_prefix, command.command),
            "web_off": command.web_off,
            # The card's reason, a send-off's too (else `danger` alone left a push's empty), and
            # one its call was given (a branch switch, a copy's link - `why_asked`).
            # (Said on its card alone, while it waits: so a live event and a reload say the same.)
            # (take_in's pull request: what it sends is shown, its card says - `PR_SHOWN_HEAD`)
            "danger": (why if why.startswith(PR_SHOWN_HEAD) else "")
            or _read(harms, with_cwd(command.command, command.cwd))
            or why
            or (SEARCHES_FOLDER if held and command.status == "proposed" else ""),
            "keep_running": command.keep_running,
            "preview_url": command.preview_url,
            "judged": command.judged,
            "disposable": command.disposable,
            "created_at": command.created_at,
            "started_at": command.started_at,
            "ended_at": command.ended_at,
        }
    ).model_dump(mode="json")


# What a long line's own reading says, kept: each poll of a chat read every command's again, and a
# 4,000-character line costs its parsers about 0.3 s (a run with four of them took 30 of its 38 s in
# `command_out` alone). shortcut: only past LONG_LINE characters, so a test that stands a parser
# aside sees short lines read anew; key it by the parsers' own state if one changes at run time.
LONG_LINE = 1000


@functools.lru_cache(maxsize=256)
def _read_long(read: Callable[[str], str], line: str) -> str:
    return read(line)


def _read(read: Callable[[str], str], line: str) -> str:
    """`read(line)`, kept for a long line (`_read_long`)."""
    return _read_long(read, line) if len(line) > LONG_LINE else read(line)


def _why_asked(command: Command) -> str:
    """The reason its tool call's card was given (`ToolCall.why_asked`), where the row is still
    in a session; "" for none. (Its call is in the session's identity map in a snapshot.)"""
    session = object_session(command)
    call = session.get(ToolCall, command.tool_call_id) if session and command.tool_call_id else None
    return (call.why_asked or "") if call else ""


def allowed_command_out(rule: AllowedCommand) -> dict:
    """An "Always run" rule as the API gives it, with its prefix's `danger`; not its folder."""
    return AllowedCommandOut.model_validate(
        {
            "id": rule.id,
            "conversation_id": rule.conversation_id,
            "prefix": rule.prefix,
            "danger": danger(rule.prefix),
            "created_at": rule.created_at,
        }
    ).model_dump(mode="json")


def web_request_out(asked: WebRequest) -> dict:
    """A web request row as the API gives it: a JSON-ready dict."""
    return WebRequestOut.model_validate(asked).model_dump(mode="json")


def allowed_web_out(rule: AllowedWeb) -> dict:
    """A web rule row as the API gives it: a JSON-ready dict."""
    return AllowedWebOut.model_validate(rule).model_dump(mode="json")


def command_event(command: Command) -> dict:
    """A command for an event payload: everything but output that was streamed.
    The output streams as command.output chunks and is stored once on the record;
    repeating up to 1 MiB of it in every stored event would double it.
    """
    payload = command_out(command)
    # A command that never started streamed nothing: its "output" is the reason, and
    # this event is the only way a connected client learns it.
    if command.status != "failed_to_start":
        del payload["output"]
    return payload


def agent_out(agent: Agent) -> dict:
    """An agent row as the API gives it (by alias): a JSON-ready dict."""
    return AgentOut.model_validate(agent).model_dump(mode="json", by_alias=True)


def merge_out(merge: Merge) -> dict:
    """A merge row as the API gives it: a JSON-ready dict."""
    return MergeOut.model_validate(merge).model_dump(mode="json")


def channel_message_out(message: ChannelMessage) -> dict:
    """A channel message row as the API gives it: a JSON-ready dict."""
    return ChannelMessageOut.model_validate(message).model_dump(mode="json")


def role_out(role: Role) -> dict:
    """A role row as the API gives it: a JSON-ready dict."""
    return RoleOut.model_validate(role).model_dump(mode="json")


def question_out(question: Question) -> dict:
    """A question row as the API gives it: a JSON-ready dict."""
    return QuestionOut.model_validate(question).model_dump(mode="json")


def discussion_out(session, discussion) -> dict:
    """A discussion with its members, in the order they speak."""
    from app.db.models import DiscussionMember
    from app.shapes.schemas import DiscussionOut

    members = session.scalars(
        select(DiscussionMember)
        .where(DiscussionMember.discussion_id == discussion.id)
        .order_by(DiscussionMember.position)
    ).all()
    return DiscussionOut.model_validate(
        {
            **{
                column.name: getattr(discussion, column.name)
                for column in discussion.__table__.columns
            },
            "members": [
                {"agent_id": m.agent_id, "status": m.status, "opened_here": m.opened_here}
                for m in members
            ],
        }
    ).model_dump(mode="json")


def discussion_post_out(post) -> dict:
    """A discussion post as the API gives it: a JSON-ready dict."""
    from app.shapes.schemas import DiscussionPostOut

    return DiscussionPostOut.model_validate(post).model_dump(mode="json")


def board_post_out(post, read_by=()) -> dict:
    """A note on the shared notebook, with the agents that were handed it."""
    from app.shapes.schemas import BoardPostOut

    return BoardPostOut.model_validate(
        {
            **{column.name: getattr(post, column.name) for column in post.__table__.columns},
            "read_by": list(read_by),
        }
    ).model_dump(mode="json")
