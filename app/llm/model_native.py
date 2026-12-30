"""Codex in native mode: it works in the project with its own tools.
KOLONİ does not run Codex's file and shell tools here. Codex runs as its app-server and asks before
each command and patch; KOLONİ answers as it answers Claude Code's prompts (`AgentRunner._approve`).
It watches Codex's events and hands what it sees to the agent runner, which records it, and it gives
Codex one MCP server with KOLONİ's collaboration tools (opening sub-agents, creating roles, asking
the user).
"""

import asyncio
import contextlib
import functools
import hashlib
import itertools
import json
import logging
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
from collections.abc import Awaitable, Callable
from dataclasses import replace
from pathlib import Path, PureWindowsPath
from typing import Any

from app.checked.ledger import TESTS
from app.llm import claude_skills, codex_listing, codex_own, copilot_own, mcp_bridge, own_check
from app.llm.claude_shells import goes_on, output_file, printed_more, shell_over, shells_gone
from app.llm.claude_skills import PLUGIN, agents_line, claude_names, claude_plugin, own_names
from app.llm.codex_logins import CODEX_LOGINS
from app.llm.context_fill import _filled, ask_fill, last_fill, list_cost
from app.llm.copilot_own_agents import APPROVE_ONCE, OwnAgents
from app.llm.delivery import NOT_SENT, Deliveries, Delivery, steer_asked
from app.llm.kept_sessions import (
    CODEX_COMPACTED,
    RESUMED,
    SESSION_ANEW,
    SESSION_ID,
    Acted,
    NotResumed,
    SessionLine,
    _drop_rollouts,
    copilot_compacted,
    resumable,
    session_line,
)
from app.llm.load_first import marked, uncut
from app.llm.model_cli import (
    CLAUDE_EXIT,
    HOMES,
    RESULT_TEXT,
    ClaudeCliClient,
    CliStepClient,
    CodexCliClient,
    Exited,
    _brief,
    _cache_tokens,
    _codex_config,
    _dict,
    _events,
    _input_tokens,
    _reason,
    classed,
    claude_content,
    codex_model,
    codex_skills_off,
    complaints,
    conversation,
    error_words,
    image_copies,
    levels_of,
    own_error,
    since_its_last_word,
)
from app.llm.model_client import Commentary, ModelUnavailable, OwnStop, count_of
from app.llm.model_session import (
    COPILOT_PREFIX,
    LET_GO,
    PREFIX,
    SERVER,
    TOOL_WAIT_MS,
    CallTool,
    ClaudeSessionClient,
    CopilotSessionClient,
    SessionResult,
    ToolServer,
    _sum,
    _unsaid,
    bridge_file,
    build_session_prompt,
    copilot_counts,
    copilot_error,
    copilot_since,
    only_new,
    raise_if_not_on_account,
    why_picked,
)
from app.llm.raw import feed
from app.shell.commands import only_looks
from app.workspace import far_or_device
from app.workspace.homes import given_to
from app.workspace.views import DEVICES

log = logging.getLogger(__name__)

# Measured on Windows (6 Oct 2026): Codex's sandbox started its shell in the root of the
# drive when it could not enter the project folder it was given, without saying so.
WHERE = (
    'The project folder is "{root}". Your shell should start there; if it starts anywhere '
    "else, go there first. Relative paths are read from it, and the project's files are the ones "
    "in it: read and write those there, also where another path to the project is named."
)

NATIVE_RULES = """You are working as an agent inside KOLONİ, a workspace where several agents
work for one user. The input is a JSON document with "instructions" (who you are and how
to work) and "conversation" (everything so far, oldest first). Carry on from the end of
the conversation: do what the last user message asks.

Do the work in this project folder with your own tools (shell, file edits and the rest),
as you normally would. KOLONİ shows the user what you do as you do it.

The "koloni" MCP server gives you what your own tools cannot:
- spawn_agent hands a separate part of the job to another agent and returns its report;
- ask_user asks and waits (the Orchestrator asks the user; any other agent, the Orchestrator);
- add_skill, where you have it, adds a skill for every agent;
- watch_ci, where you have it, watches GitHub's checks after a push: call it rather than wait with
  gh yourself - it answers at once and their end reaches you as a note or a new answer;
- start_server, where you have it, starts a server the user wants left on: it goes on after your
  answer. Never detach one from your shell yourself: KOLONİ could not show or stop it;
- the browser_* tools, where you have them, show you a page you built: look before you say it works;
- the computer_* tools, where you have them, do the same for a desktop program.
Use them when the instructions call for it. Where the instructions or the conversation
mention tools such as read_file, edit_file or run_command, use your own equivalents.

When the work is done, close as the instructions say."""
# After the rules, for a CLI KOLONİ started read-only for its role ("read_only" withheld).
READ_ONLY_RULES = """KOLONİ started you read-only for this role, whatever is said above: your own
file edits are refused, and so are your own commands unless your role runs commands (then
they run where only temporary files can be written). Read files with the koloni server's
read_file, list_dir and search, and write a file only with its write_file or edit_file, where your
role has them. A refused command of your own is no reason to stop: read with those tools."""

# Called for everything Codex does with tools of its own: the event's phase
# ("started" or "completed") and the item as Codex reported it.
OnItem = Callable[[str, dict], Awaitable[None]]
# Words to a CLI while its turn runs; what came of them, once known (`app.llm.delivery`).
Steer = Callable[[str], Awaitable[Delivery]]
# Handed the run's steer once its turn is under way, and None when it no longer is.
OnLive = Callable[[Steer | None], None]
STEER_SECONDS = 5.0
# Why KOLONİ declined a request of Codex's, steered into its turn (as `AGENT_STEERED`).
DECLINED_WHY = "KOLONİ declined that request of yours: {why}\n\n(KOLONİ's words - not the user's.)"
# Its own way to ask the user, by its schema's name. Declined, with the way to KOLONİ's
# card said in its turn (`DECLINED_WHY`) and in the no's message.
# shortcut: not measured - whether Codex sends it inside KOLONİ, and what it does with the note;
# measure one short turn natively and as a session, and answer it as typed if it keeps asking.
# shortcut: an MCP elicitation that is no tool-call approval is taken for a server's question
# (every server but KOLONİ's is off on its line) and declined as before, with no note; read
# from its schema, not measured - point it to ask_user too if Codex is seen asking so.
ASKS_USER = "item/tool/requestUserInput"
# (Where ask_user refuses too - a trigger's turn, the user's message waiting - it decides: else
# it would go back to its own tool, and a session stop on it.)
ASK_WITH_KOLONI = (
    "ask only with the koloni server's ask_user tool, which waits for the answer (the "
    "user's, or the Orchestrator's for an agent under it); where it is not offered or refuses, "
    "decide yourself and say what you decided."
)
# ...and its row in the chat, native (a session keeps no row of a CLI's own requests). A tool's
# result, replayed to models later: "the user", not "you".
ASKED_ON_CARD = (
    "KOLONİ declined {label}'s own way to ask the user and told it to ask with "
    "KOLONİ's ask_user instead"
)


def _pointed_to_card() -> dict:
    """KOLONİ's no to `ASKS_USER`: an error, with the way said in it and in `why`."""
    no = f"KOLONİ declines this request: {ASK_WITH_KOLONI}"
    return {"error": {"code": -32601, "message": no}, "why": ASK_WITH_KOLONI}


# A write its read-only sandbox refused, by what PowerShell says of it - Codex calls the
# command completed, exit code 0 (a non-terminating error), so it is told by its output.
# Matched on its words with their spaces made one (PowerShell wraps its error to the console's
# width); never of a command that only reads or lists (`only_looks`: a refused read says the
# same), nor of a test run (`ledger.TESTS`: its result is its own, counted as one).
# shortcut: this one message, measured with codex 0.164.0 on Windows (`Set-Content`); a command
# that only prints such a line (`python -c` reading a log) is marked too, and other shells'
# words are not known - add them once measured.
WRITE_REFUSED = re.compile(r"Access to the path .{1,500}? is denied")
WRITE_BLOCKED = "blocked: its read-only sandbox refused a write"
# One let run never seen at work (no start, no output, no end) after CALL_SECONDS never
# started, and ends its turn, failed; so does a command of its own past `command_most` (the Longest
# command and a minute; none where none is set), a patch past CALL_SECONDS. Not sooner: a
# command may print nothing for minutes (its `outputDelta` is not measured). shortcut: one past the
# bound ends Codex's whole turn; interrupt it and go on in its thread once measured live.
CALL_SECONDS = 660.0
NEVER_STARTED = "never started: nothing came of it {seconds:g} seconds after it was allowed"
RAN_TOO_LONG = "ended by KOLONİ: still at work after {seconds:g} seconds"
TOOL_WAIT_SECONDS = 24 * 60 * 60
# Codex (live, 24 Nov 2026, as a session): its turn completed while a call of KOLONİ's tools was
# still running - its MCP item begun, never ended, then its final answer ("It is still running")
# and turn/completed. KOLONİ then ended the turn and with it the call: its command killed at 29 of
# 120 seconds, the call "interrupted", the turn Done. Now the turn waits for such a call (each ends
# by its own bound: a command at its time limit, a sub-agent with its own run) - Stop ends the
# wait - and says so with Codex's answer: its call is not ended under it, and nothing of it is
# left running past its turn unowned. Not for a question (`QUESTIONS`): let go of with the turn.
# shortcut: why Codex answered before its call ended is not known (its MCP time limit here is a
# day: `tool_timeout_sec`); nor whether it sends notifications/cancelled for such a call, which
# ends it all the same (`model_session._given_up`). Read a live turn's lines when one comes again.
CALLS_OUTLIVED = (
    "KOLONİ: {label} ended its answer before a call of KOLONİ's tools had finished; KOLONİ waits "
    "for that call to end - what it comes to is on the record, not in this answer."
)
# A report that did not keep to its schema is asked for once more, with what was
# wrong - the schema itself is not written out again (it is on its command line).
REPORT_AGAIN = (
    "Your report did not keep to its schema: {errors}. Hand it in again with "
    "StructuredOutput, corrected; do no other work."
)
# shortcut: Claude Code's result subtype for "its own schema retries ran out", as the Agent
# SDK names it, not measured; a report is then its text, as without a schema.
SCHEMA_GAVE_UP = "error_max_structured_output_retries"

# What Codex's app-server asks before it acts (measured on 0.163.0, 24 Oct 2026; the
# schema of 0.164.0 says the same): the two it asks about everything with, at "untrusted".
RUN_ASKED = "item/commandExecution/requestApproval"
PATCH_ASKED = "item/fileChange/requestApproval"
# The no of a request whose answer the schema types; any other is answered with an error.
# shortcut: how Codex takes an error answer (does its turn go on?) is not measured; measure
# item/tool/requestUserInput and item/permissions/requestApproval live and answer as typed.
DECLINED = {
    RUN_ASKED: {"decision": "decline"},
    PATCH_ASKED: {"decision": "decline"},
    "mcpServer/elicitation/request": {"action": "decline"},
    "execCommandApproval": {"decision": "denied"},
    "applyPatchApproval": {"decision": "denied"},
}
# Its own item types, as `codex exec --json` named them: what `_work` and the agent read.
EXEC_ITEMS = {
    "agentMessage": "agent_message",
    "commandExecution": "command_execution",
    "fileChange": "file_change",
    "mcpToolCall": "mcp_tool_call",
    "webSearch": "web_search",
}


# How Codex runs a command on Windows (measured on 0.164.0, 24 Oct 2026): this line around
# it, the command between single quotes, PowerShell's way (a quote in it written twice) -
# or, one that holds a single quote, between double quotes (seen live, 24 Oct).
# shortcut: one in double quotes with a backtick escape stays the whole line (a shell: no
# rule covers it, every check sees all of it); read PowerShell's escapes if Codex sends one.
POWERSHELL_LINE = re.compile(
    r'"?[A-Za-z]:\\[^"]*\\(?:powershell|pwsh)\.exe"? -Command '
    r'(?:\'(.*)\'|"((?:[^"`]|"")*)")',
    re.S | re.I,
)
# Seen live, 29 Oct: the same argv joined as a POSIX shell's words instead - the path's
# `\` written `\\`, a `!` or `$` in single quotes (`-g '"'!.git'"'`) - with `-NoProfile` too.
POSIX_JOINED = re.compile(r'"[A-Za-z]:\\\\')
SHELL_EXE = re.compile(r"[A-Za-z]:\\.*\\(?:powershell|pwsh)\.exe", re.S | re.I)


def _unwrapped(command: str) -> str:
    """The command Codex runs, without the PowerShell line it runs it in: what the
    deleting and secret rules and the judge read."""
    if POSIX_JOINED.match(command):
        with contextlib.suppress(ValueError):  # (unbalanced quotes: the whole line)
            words = shlex.split(command)
            if (
                len(words) >= 3
                and SHELL_EXE.fullmatch(words[0])
                and words[-2].lower() == "-command"
                and all(
                    w.lower() in ("-noprofile", "-nologo", "-noninteractive") for w in words[1:-2]
                )
            ):
                return words[-1]
        return command
    found = POWERSHELL_LINE.fullmatch(command)
    if not found:
        return command
    return found[1].replace("''", "'") if found[1] is not None else found[2].replace('""', '"')


def _files(changes: object) -> list[tuple[str, str, object]]:
    """(path, "add" | "update" | "delete" | "move from <path>", diff) of each file a patch
    of Codex's touches: a file it moves at both of its paths."""
    found = []
    for change in changes if isinstance(changes, list) else []:
        change = _dict(change)
        kind = change.get("kind")
        how = str(_dict(kind).get("type") if isinstance(kind, dict) else kind)
        path = str(change.get("path") or "")
        found.append((path, how, change.get("diff")))
        if isinstance(kind, dict) and kind.get("move_path"):
            found.append((str(kind["move_path"]), f"move from {path}", None))
    return found


# Seen live: Codex sent its patch as a command, `apply_patch <<'EOF'` with the patch in a
# heredoc, and it came as a command card. Only the whole command is one: the
# delimiter quoted (nothing in it is expanded), no line of the patch ending the heredoc early,
# nothing before or after it, and every path in the folder it runs in (none whole, none up).
# shortcut: whether its shell runs it is not measured - PowerShell, Codex's shell on Windows, has
# no heredoc: such a run fails, writes nothing, and is on record as a failed patch.
# (No CR anywhere - Git Bash drops each one, so `EO\rF` would end the heredoc there and
# run what follows - and only ASCII blanks: what a shell might read as one is not judged here.)
HEREDOC_PATCH = re.compile(
    r"apply_patch <<(['\"])([A-Za-z_]\w*)\1\n(\*\*\* Begin Patch\n.*\n\*\*\* End Patch)\n\2"
    r"[ \t\n]*",
    re.S | re.A,
)
PATCH_FILE = re.compile(r"\*\*\* (Add|Update|Delete) File: (.+)")
# A control character a console would act on - Ctrl+C ending the line it is in, Esc -
# never reaches a shell as a patch: CR, NUL and the rest of C0, and DEL.
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# What a hook asks its runner (`call_tool`), and no tool either: one of KOLONİ's tools is used by a
# sub-agent of the CLI's own (`agent_type`), before that call comes, which is put under it.
USED_INSIDE = "used_inside"


def _odd_path(text: str) -> bool:
    """Whether a patch's path is any but a plain one in the folder it runs in.
    Not plain: whole or up; a blank only Unicode calls one at an end (the card would name another
    file than is written); a stream (`b.py:x`) or a device (NUL, con.txt); a name Windows cuts
    (`.git.`, `.git `: its last dots and blanks go); a home (`~`). Read as Windows reads it on every
    system: off Windows a backslash is a name's own character, and a name holding one is no plain
    one there."""
    named = PureWindowsPath(text.strip(" \t"))
    return (
        text.strip() != text.strip(" \t")
        or bool(named.anchor)
        or not named.parts
        or any(
            part == ".."
            or ":" in part
            or part.startswith("~")
            or part[-1] == "."
            or part[-1].isspace()
            or DEVICES.fullmatch(part) is not None
            for part in named.parts
        )
    )


def _heredoc_patch(command: str, cwd: str) -> list[dict] | None:
    """The changes of an `apply_patch` heredoc command, as Codex says a patch's (`_files`
    reads them), its paths taken from `cwd`; None where the command is anything more."""
    found = None if CONTROL.search(command) else HEREDOC_PATCH.fullmatch(command.strip(" \t\n"))
    if found is None:
        return None
    lines = found[3].split("\n")[1:-1]
    if found[2] in lines:
        return None  # (the heredoc would end there, and what follows run as commands)
    return _patch_lines(lines, cwd)


def _tool_patch(text: str, cwd: str) -> list[dict] | None:
    """The changes of Copilot's own apply_patch (its arguments are the patch's text).
    They are read as `_heredoc_patch` reads a patch's lines. None where it is anything more, holds a
    control character (CR too: its grammar ends lines with LF) or names a path its file tools'
    would not be (`_tool_path`: a whole one is judged where it leads, `_approve`'s `inside`)."""
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()  # (its grammar's last LF is its own)
    if (
        CONTROL.search(text)
        or len(lines) < 2
        or (lines[0], lines[-1]) != ("*** Begin Patch", "*** End Patch")
    ):
        return None
    return _patch_lines(lines[1:-1], cwd, lambda path: _tool_path(path, Path(cwd)) is None)


def _patch_lines(lines: list[str], cwd: str, odd: Callable[[str], bool] = _odd_path) -> list | None:
    """The changes a patch's lines say (between its Begin and End), as Codex says a patch's
    (`_files` reads them), its paths taken from `cwd`; None where a line is no patch's."""
    changes: list[dict] = []
    for line in lines:
        header = PATCH_FILE.fullmatch(line)
        moved = (
            line.startswith("*** Move to: ")
            and bool(changes)
            and (changes[-1]["kind"]["type"] == "update")
        )
        text = header[2] if header else line[13:] if moved else ""
        named = Path(text.strip(" \t"))
        if (header or moved) and odd(text):
            return None  # (a path out of the folder it runs in stays a command's)
        if header:
            changes.append(
                {
                    "path": str(Path(cwd) / named),
                    "kind": {"type": header[1].lower(), "move_path": None},
                    "diff": "",
                }
            )
        elif not changes:
            return None
        elif moved:
            changes[-1]["kind"]["move_path"] = str(Path(cwd) / named)
        elif (
            line.lstrip().startswith("***")
            or changes[-1]["kind"]["type"] == "delete"
            or (changes[-1]["kind"]["type"] == "add" and not line.startswith("+"))
        ):
            return None
        else:  # (a new file's lines without their "+": what it will hold, as Codex says it)
            new = changes[-1]["kind"]["type"] == "add"
            changes[-1]["diff"] += (line[1:] if new else line) + "\n"
    return changes or None


def _edits_patch(edits: list[dict]) -> list[tuple[str, dict]]:
    """Each file of a write that names several (Copilot's apply_patch) asked as its own, as
    Claude Code's prompts are: what it will hold as its Write, a file that goes as its Edit.
    [] where any one moves a file, is named twice or says no whole content: none of it is
    answered yes."""
    questions: list[tuple[str, dict]] = []
    seen: set[str] = set()
    for edit in edits:
        before, after = _dict(edit.get("before")), _dict(edit.get("after"))
        path = after.get("path") if after else before.get("path")
        if (
            not isinstance(path, str)
            or not path
            or os.path.normcase(path) in seen
            or (before and before.get("path") != path)
            or (after and not isinstance(after.get("content"), str))
        ):
            return []
        seen.add(os.path.normcase(path))
        questions.append(
            ("Write", {"file_path": path, "content": after["content"]})
            if after
            else ("Edit", {"file_path": path, "kind": "delete"})
        )
    return questions


def _patch_questions(changes: object, given: dict) -> list[tuple[str, dict]]:
    """Each file of a patch asked as Claude Code's prompts are: a new one as its Write (its
    diff is what it will hold), any other as its Edit."""
    return [
        ("Write", {"file_path": path, "content": diff, "kind": how, **given})
        if how == "add" and isinstance(diff, str)
        else ("Edit", {"file_path": path, "kind": how, "diff": diff, **given})
        for path, how, diff in _files(changes)
    ]


class _Asked:
    """What a run of Codex's app-server asked KOLONİ.
    It holds the item ids it asked about; each patch's changes, as it last said them, until it asks;
    each patch's files that were asked about (path -> the id each was asked under); the requests
    already answered (item id, approval id); the commands that were patches (`_heredoc_patch`), by
    item id; how many of its requests were declined, and how many times in a row it asked the user
    with its own tool (`CodexSessionClient._decide`). `thread`: how its thread was started; what
    its own review said (`codex_own.Reviews`)."""

    def __init__(self, root: Path | None = None, thread=codex_own.SESSION) -> None:
        self.root, self.thread = root, thread
        self.reviews = codex_own.Reviews()
        self.items: set[str] = set()
        self.patches: dict[str, object] = {}
        self.paths: dict[str, dict[str, str]] = {}
        self.answered: set[tuple[str, object]] = set()
        self.heredocs: dict[str, list[dict]] = {}
        self.declined = 0
        self.own_asks = 0


def _note_patch(method: object, params: dict, item: dict, asked: _Asked) -> None:
    # A patch's changes as Codex last said them (`CodexNativeClient._converse`).
    if method == "item/started" and item.get("type") == "fileChange":
        asked.patches[str(item.get("id"))] = item.get("changes")
    if method == "item/fileChange/patchUpdated":
        # What is asked about is the patch as it now stands.
        asked.patches[str(params.get("itemId"))] = params.get("changes")


def _note_reply(
    request: dict, params: dict, reply: dict, busy: set[str], allowed: dict[str, float]
) -> None:
    # KOLONİ's answer to a request of Codex's, kept before it is sent
    # (`CodexNativeClient._converse`).
    item = str(params.get("itemId"))
    if _dict(reply.get("result")).get("decision") == "decline":
        busy.discard(item)  # it may never say it is done
    # One said at work already (`item/started`) has started: only its time at work is bounded.
    if (
        request.get("method") == RUN_ASKED
        and item not in busy
        and _dict(reply.get("result")).get("decision") == "accept"
    ):
        # (Before it is sent: its end may be read before this call goes on.)
        allowed[item] = time.monotonic()


def _overdue(
    busy: set[str], asking: set[str], since: dict, allowed: dict, at: float, most, commands: set
) -> tuple[str | None, str | None, str]:
    # One let run that never started, the first of its own at work too long (`_converse`).
    # (With no limit set Codex's heredoc patch has no bound either: it is a shell command.)
    at_work = [key for key in busy - asking if not key.startswith("asked ")]
    for key in at_work:
        since.setdefault(key, at)
    late = next((key for key, yes in allowed.items() if at - yes > CALL_SECONDS), None)
    bound = {key: most if key in commands else CALL_SECONDS for key in at_work}
    over = late or next((k for k in at_work if bound[k] and at - since[k] > bound[k]), None)
    seconds = CALL_SECONDS if late else bound.get(over or "") or 0
    return late, over, (NEVER_STARTED if late else RAN_TOO_LONG).format(seconds=seconds)


def _as_exec(method: str, params: dict, asked: _Asked, read_only: bool = False) -> list[dict]:
    """One notification of Codex's app-server as the events `codex exec --json` printed.
    A command or a patch is on record from when it is asked about (`AgentRunner._approve`): its
    start is only that it is at work. One it never asked about is `unasked`; of a patch, `parts` are
    the ids its files were asked about under (`CodexNativeClient._decide`) and `unasked` the paths
    that were not. `read_only`: in its read-only sandbox, a command whose write it refused is
    `blocked`. On its own review it asks KOLONİ nothing: a command is on record from its start."""
    phase = {"item/started": "started", "item/completed": "completed"}.get(method)
    item = _dict(params.get("item"))
    if item.get("type") == "imageView" and phase == "completed":
        # An image it looked at with its own tool (seen: {"type":"imageView","path":…}),
        # on record as a tool of its own (`AgentRunner._own_look`). shortcut: only its end is
        # read, and its id as any item's - neither was seen; read its start if one comes.
        return [
            {
                "type": "item.completed",
                "item": {
                    "type": "mcp_tool_call",
                    "id": str(item.get("id") or ""),
                    "server": "codex",
                    "tool": "imageView",
                    "arguments": {"path": item.get("path")},
                    "status": "completed",
                },
            }
        ]
    what = EXEC_ITEMS.get(str(item.get("type")))
    if phase is None or what is None:
        return []  # its reasoning, deltas and the rest: as `codex exec` was read, nothing
    item_id = str(item.get("id") or "")
    # A patch it ran as a command (`_heredoc_patch`): on record as the patch it was asked as.
    heredoc = asked.heredocs.get(item_id) if what == "command_execution" else None
    if heredoc is not None:
        what = "file_change"
    if phase == "started" and what in ("command_execution", "file_change"):
        busy: dict = {"type": "busy", "id": item_id, "on": True}
        if what == "file_change" or asked.thread is not codex_own.OWN_REVIEW:
            return [busy]
        ran = {"type": what, "id": item_id, "command": _unwrapped(str(item.get("command") or ""))}
        return [busy, {"type": "item.started", "item": ran}]
    # What was declined did not happen; it is on record as KOLONİ's no.
    status = {"inProgress": "in_progress", "declined": "failed"}.get(
        str(item.get("status")), item.get("status")
    )
    if heredoc is not None and item.get("exitCode") not in (0, None):
        status = "failed"
    told = {**item, "type": what, "id": item_id, "status": status}
    if what == "command_execution":
        command = _unwrapped(str(item.get("command") or ""))
        told |= {
            "command": command,
            "aggregated_output": item.get("aggregatedOutput"),
            "exit_code": item.get("exitCode"),
            "unasked": item_id not in asked.items,
        }
        if (
            read_only
            and WRITE_REFUSED.search(" ".join(str(item.get("aggregatedOutput") or "").split()))
            and not (only_looks(command) or TESTS.search(command))
        ):
            told["blocked"] = WRITE_BLOCKED
    if what == "file_change":
        files = _files(item.get("changes") if heredoc is None else heredoc)
        ids = asked.paths.get(item_id, {})
        declined = item.get("status") == "declined"  # (then nothing of it was written)
        return [
            {"type": "busy", "id": item_id, "on": False},
            {
                "type": "item.completed",
                "item": {
                    "type": what,
                    "id": item_id,
                    "status": status,
                    "declined": declined,
                    "changes": [{"path": p, "kind": how, "said": d} for p, how, d in files],
                    "parts": [ids[path] for path, _how, _diff in files if path in ids],
                    "unasked": []
                    if declined
                    else [path for path, _how, _diff in files if path not in ids],
                },
            },
        ]
    return [{"type": f"item.{phase}", "item": told}]


# shortcut: a plan's first 30 steps, 200 characters each; show more if a longer one is seen.
PLAN_STEPS, PLAN_WORDS = 30, 200
PLAN_STATUSES = ("pending", "inProgress", "completed")


def _plan(steps: object) -> dict:
    """Codex's plan as it sent it (`turn/plan/updated`): each step's words - data, never orders -
    and how far it is."""
    # shortcut: its fields are read off 0.164.0's binary, never seen live (its model did not
    # plan in the measured turn); check them when a turn with a plan is seen.
    told = [_dict(one) for one in steps][:PLAN_STEPS] if isinstance(steps, list) else []
    return {
        "type": "live",
        "plan": [
            {
                "step": str(one.get("step") or "")[:PLAN_WORDS],
                "status": one["status"] if one.get("status") in PLAN_STATUSES else "pending",
            }
            for one in told
        ],
    }


def schema_errors(value: object, schema: dict, at: str = "report") -> list[str]:
    """Where `value` does not keep to `schema`, each said in a few words.
    shortcut: only the words a report schema uses (type object / array / string / boolean,
    enum, required; no property beyond those named); widen it for a schema that uses more."""
    if "enum" in schema:
        return (
            [] if value in schema["enum"] else [f"{at} is not one of {', '.join(schema['enum'])}"]
        )
    kind = schema.get("type")
    if kind == "string":
        return [] if isinstance(value, str) else [f"{at} is not a string"]
    if kind == "boolean":
        return [] if isinstance(value, bool) else [f"{at} is not true or false"]
    if kind == "array":
        if not isinstance(value, list):
            return [f"{at} is not a list"]
        return [
            error
            for number, one in enumerate(value)
            for error in schema_errors(one, schema["items"], f"{at}[{number}]")
        ]
    if not isinstance(value, dict):
        return [f"{at} is not an object"]
    known = schema.get("properties", {})
    return [
        *(f"{at}.{name} is missing" for name in schema.get("required", ()) if name not in value),
        *(f"{at}.{name} is not in the schema" for name in value if name not in known),
        *(
            error
            for name, one in value.items()
            if name in known
            for error in schema_errors(one, known[name], f"{at}.{name}")
        ),
    ]


def how_it_ended(label: str, code: int | None, reason: str) -> str:
    """What is said of a CLI that ended without finishing its turn.
    An exit code nobody knows (it could not be waited for) is not called 0."""
    if code is None:
        return (
            f"{label} ended, exit code not known: {reason}"
            if reason
            else f"{label} ended without finishing (exit code not known)"
        )
    return (
        f"{label} exited with code {code}: {reason}"
        if reason
        else f"{label} ended without finishing (exit code {code})"
    )


class CodexNativeClient(CliStepClient):
    """Codex native, on its own sandbox and review (`app.llm.codex_own`): at Full access, or started
    read-only, KOLONİ is asked about each command and patch it asks leave for (`_decide`).
    Unasked: `app.llm.providers.NOT_WATCHED`; its image view is recorded only when done."""

    command = "codex"
    label = "Codex"
    native = True
    efforts = levels_of("codex_cli")
    # Whose word the `cwd` of a command it asks about is (`AgentRunner._approve`): "cli" - the
    # CLI's own report (Codex's protocol field, Copilot's resolvedWorkingDirectory; none given:
    # not known where it runs); "model" - an argument the model wrote (agy's Cwd): judged there
    # and as not known, the stricter; "root" / "none" - the CLI names none, and a `cwd` in the
    # model's tool input is no report: each command starts at the root, or it is not known.
    cwd_from = "cli"
    # Whether the CLI asks KOLONİ for leave before a tool of its own acts, or can be held to its
    # role's tools another way: Codex is, by how its thread is started (`_converse`).
    asks = True
    # Whether it looks at files only by running commands (Codex: measured on Windows, 24 Oct
    # 2026): asking first or not, it is of no use to a role that may not run them.
    looks_by_running = True
    # Whether the CLI itself refuses whatever would change something, so that it only reads.
    reads = False
    # Whether it can be started read-only for a role not allowed both to write and run
    # (`team.reads_only`) - its own writes refused, KOLONİ's write tools over the bridge - and
    # whether its commands then run in a sandbox that writes nothing (Codex's "read-only").
    starts_read_only = True
    read_only_commands = True
    # Whether it is given KOLONİ's tools to work with other agents and the user.
    collaborates = True
    # Whether a sub-agent run by it is started in a working copy of the project
    # (`app.workspace.copies`). Measured for Codex and Claude Code (9 Oct 2026), Copilot (13 Dec
    # 2026); native agy too, not measured (`app.llm.model_agy`).
    own_copy = True
    # Measured (25 Dec 2026): told to report later, it let one of its own die with its answer.
    rules = NATIVE_RULES + (
        "\n\nWhat your own shell starts ends with your answer, and nobody is told of it: wait for "
        "a long command before you finish, or start it with start_command, where you have it."
    )
    # Why the run stops where a command of its own comes though it has no shell.
    no_shell_ran = codex_own.NO_SHELL_RAN
    key_folder: Path | None = None  # the page key's (`NativeMixin`): shut to it, `codex_own.cage`

    @property
    def own_check(self) -> bool:
        """Whether its own check decides on its tools: no judge and no card of KOLONİ's
        (`AgentRunner._approve`). Each CLI's run Native; not as a session, nor agy reading only."""
        return self.native and not self.reads

    @property
    def resumes(self) -> bool:
        """Whether its session is kept for the agent's next turn to go on in (`run_native`).
        Otherwise KOLONİ compacts what each turn is sent (`AgentRunner._idle_after`). Codex's
        thread is kept in its home: KOLONİ's (`home`), or the user's own ~/.codex, where KOLONİ
        removes none (the user, 22 Dec 2026). Not on a model server, whose home is made anew.
        Measured on 0.164.0: thread/resume in a new app-server remembers, and its first one takes
        this turn's approvalPolicy and cwd."""
        return self.command == "codex" and not self.server

    def _under(
        self,
        model_id: str,
        root: str,
        withheld: tuple[str, ...],
        linked: tuple[str, ...],
        also: tuple[str, ...],
        level: str | None,
    ) -> str:
        """What its thread is started under (as `ClaudeNativeClient._under`). Its sign-in folder
        (its provider's own), the model, the folder it works in, its permission level and what is
        withheld (its sandbox's mode with it: `no_shell`, read-only); another of any starts a new
        thread, so that none goes on with more leave, elsewhere or as another account."""
        return hashlib.sha256(
            json.dumps(
                [
                    "codex",
                    str(self.home),
                    self._model,
                    model_id,
                    root,
                    sorted(withheld),
                    list(linked),
                    list(also),
                    level,
                ]
            ).encode()
        ).hexdigest()

    async def _kept_thread(
        self,
        conversed: Callable[..., Awaitable[SessionResult]],
        anew: Callable[[], Awaitable[None]] | None,
        given: object,
        told: list[dict] | None,
        resume: str | None,
        kept: dict | None,
        under: str,
        on_item: OnItem,
    ) -> SessionResult:
        """Codex's turn where its thread is kept (`run_native`, and as a session `run_session`).
        The thread is gone on in (thread/resume in this new app-server, given this turn's settings),
        sent `told` (what came since its last answer; None: nothing did). Otherwise, or where it
        cannot go on (`NotResumed`: said once on the agent's record), a new thread is kept on disk,
        sent the whole conversation (`given`)."""
        if resume and told:
            try:
                spent = (kept or {}).get("spent") or {}
                return self._kept(await conversed(told, None, resume, True), under, spent)
            except NotResumed as exc:
                said = SESSION_ANEW.format(label=self.label, why=exc)
                await on_item("completed", session_line("session", said, server="codex"))
                if anew:
                    await anew()
        return self._kept(await conversed(given, None, None, True), under, None)

    def _kept(self, result: SessionResult, under: str, spent: dict | None) -> SessionResult:
        """A kept thread's turn: its own counts - the thread's total less what it had spent
        before (`copilot_since`; measured on 0.164.0: a resumed thread's total goes on from where
        it was) - and its thread, with what it has spent in all, for the topic's next turn. One
        that names none (its turn outran a call: `_converse`) is not kept, nor left on disk
        (`_drop_thread`)."""
        counted, totals = copilot_since(result, spent)
        number = str((result.session or {}).get("id"))
        if result.session and result.session.get("kept") and SESSION_ID.fullmatch(number):
            return replace(
                counted,
                session={
                    "id": number,
                    "under": under,
                    **({"home": str(self.home)} if self.home else {}),
                    "spent": totals,
                    "cli": "codex",
                    **{one: result.session.get(one) for one in ("temp", "local")},  # (False: none)
                },
            )
        self._drop_thread(number)
        return replace(counted, session=None)

    def _drop_thread(self, number: object) -> None:
        """A thread of its kept on disk that no turn goes on in removed: its rollout file in its
        home of KOLONİ's (`_drop_rollouts`); in the user's own it stays."""
        if self.home is not None and SESSION_ID.fullmatch(str(number)):
            _drop_rollouts(self.home, str(number))

    logins: frozenset[str] | None = CODEX_LOGINS

    def _translator(self) -> Callable[[dict], list[dict]]:
        """Turns one line of this CLI's stream into the events read below (Codex's own).
        A new one for every run: a CLI whose stream needs memory keeps it there."""
        return lambda event: [event]

    def _native_env(self, workdir: Path) -> dict[str, str]:
        return {}

    def _asked_by(self, env: dict[str, str], call_tool: CallTool) -> CallTool:
        """`call_tool` for one started with `env` (and its account's folder, which `_start` adds):
        what it would do is looked at with the folders its own commands have (`given_to`).
        shortcut: that a CLI hands these on to its shell is not measured, only taken so; a name one
        keeps back could be left out."""

        async def call(name: str, arguments: str) -> tuple[bool, str]:
            if name != "approve":  # (KOLONİ's own tools run in KOLONİ's environment)
                return await call_tool(name, arguments)
            account = self._home if self.server else self.home
            with given_to({**env, **({HOMES[self.command]: str(account)} if account else {})}):
                return await call_tool(name, arguments)

        return call

    def _settings_model(self) -> str | None:
        # Codex's settings say which model Codex uses, not the CLIs built on this class.
        return codex_model(self._env) if self.command == "codex" else None

    async def _startable(self, command: list[str], shim: bool) -> None:
        # Codex's own skills and its line; not the CLIs built on this class. (The folder
        # it will work in is not known yet: a longer path there is said at its start.)
        if self.command == "codex":
            await asyncio.to_thread(
                self._would_start,
                command,
                shim,
                lambda folder: self._native_arguments(folder, folder / "b.json"),
            )

    def _hide(self, text: str) -> str:
        """What the CLI said, without anything that must not be repeated (a key).
        Applied to the whole text, before it is cut short for an error message."""
        return text

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None, effort=None):
        """Always raises OwnStop: it runs a whole turn with tools of its own, not one step."""
        raise OwnStop("Codex runs here with its own tools, not step by step")

    def talker(self) -> CliStepClient:
        """The same Codex, one step at a time with its own tools off: how it speaks in
        a discussion, where nobody may change anything."""
        return CodexCliClient(
            self._executable,
            self._model,
            self._timeout,
            self._which,
            self._launcher,
            self._env,
            self.server,
            self._homes,
            self.home,
        )

    def _native_arguments(
        self,
        root: Path,
        bridge_config: Path,
        withheld: tuple[str, ...] = (),
        linked: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
    ) -> list[str]:
        # (Not `linked`: a copy's dependency folders, which would be made writable.)
        for path in (sys.executable, mcp_bridge.__file__, str(bridge_config)):
            if "'" in path:
                raise OwnStop(f"a path with an apostrophe ({path[:60]}) cannot be given to Codex")
        # Its folder, model and the folders it also works in go in thread/start and
        # turn/start (`_converse`). The user's own MCP servers are off: a tool of theirs is
        # not one Codex asks KOLONİ about (as `limits._AppServer` has them).
        theirs = [
            name
            for name in CodexCliClient(env=self._env, server=self.server)._own_mcp_servers()
            if name != SERVER
        ]
        return [
            *(one for name in theirs for one in ("-c", f"mcp_servers.{name}.enabled=false")),
            # One more MCP server: KOLONİ's collaboration tools.
            "-c",
            f"mcp_servers.{SERVER}.command='{sys.executable}'",
            "-c",
            f"mcp_servers.{SERVER}.args=['{mcp_bridge.__file__}','{bridge_config}']",
            # Whatever the user's own config says about a server of this name.
            "-c",
            f"mcp_servers.{SERVER}.enabled=true",
            # An answer from the user, or a whole sub-agent, can take a long time.
            "-c",
            f"mcp_servers.{SERVER}.tool_timeout_sec={TOOL_WAIT_SECONDS}",
            # None of its own sub-agents, as step by step: they work past KOLONİ's records,
            # and each would start a bridge of its own, which the tool server turns away. The
            # feature (an older Codex's) and `CodexCliClient.NO_AGENTS` (0.172.0's, measured).
            "-c",
            "features.multi_agent=false",
            *CodexCliClient.NO_AGENTS,
            # The user's own skills are not an agent of KOLONİ's to use - nor its plugins'
            # (a Debugger read a plugin's SKILL.md), as Claude Code's `--setting-sources` and
            # step by step (`DISABLED`). shortcut: `plugins` among Codex 0.164's feature names,
            # not measured natively; measure it.
            *codex_skills_off(self._env),
            "-c",
            "features.plugins=false",
            # Its memories ("stable", off by default on 0.172.0, measured 24 Nov 2026) off, as step
            # by step (`CodexCliClient.DISABLED`): nothing of a turn kept past it but its thread.
            "-c",
            "features.memories=false",
            # No Search the web (the role's tile, or its switch on the Tools page): none of its own.
            # shortcut: the key is measured with `codex exec` (0.164.0: `CodexCliClient.DISABLED`),
            # not with this app-server; measure it before relying on it.
            *(("-c", "web_search='disabled'") if "search" in withheld else ()),
            # Its apps (the ChatGPT account's connectors) off, as Claude Code's: one read GitHub
            # unasked, one made a deck online, not in the project. Taken by 0.179.0, measured.
            *("-c", "features.apps=false"),
            # Read-only for a role that may not run commands, no shell of its own at all:
            # its read-only sandbox keeps writes, not reads, and a command its own allow rules cover
            # runs unasked (0.172.0 asked of `Get-Content readme.txt` and of `.env` at "untrusted":
            # measured 27 Nov 2026). It reads with KOLONİ's tools. shortcut: Codex 0.164 takes both
            # names (`--disable shell_tool` / `unified_exec` measured), but that they take its shell
            # away is not; one that comes all the same ends the turn (`_converse`). Measure it live.
            *(
                ("-c", "features.shell_tool=false", "-c", "features.unified_exec=false")
                if codex_own.no_shell(withheld)
                else ()
            ),
            # In a home KOLONİ made (the user's own has its sandbox as their config.toml says).
            *(codex_own.MXC if codex_own.WINDOWS and (self.home or self.server) else ()),
            *self._server_settings(),
            # Before the subcommand: it takes the settings given to `codex` (`limits`).
            "app-server",
        ]

    async def run_native(  # noqa: C901
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None,
        root: str,
        call_tool: CallTool,
        on_text: Callable[[str], Awaitable[None]],
        on_item: OnItem,
        withheld: tuple[str, ...] = (),
        linked: tuple[str, ...] = (),
        git_env: Callable[[dict[str, str]], dict[str, str]] | None = None,
        also: tuple[str, ...] = (),
        effort: str | None = None,
        pass_env: str | None = None,
        planted: dict[str, str] | None = None,
        skills: dict[str, str] | None = None,
        skills_told: str = "",
        on_live: OnLive | None = None,
        inside: dict[str, dict] | None = None,
        report_schema: dict | None = None,
        on_end: Callable[[Callable[[BaseException], None]], None] | None = None,
        session: dict | None = None,
        level: str | None = None,
        keep: bool = False,
    ) -> SessionResult:
        """Run the CLI natively in the project for one turn and return its `SessionResult`.
        `keep`: its session is kept for a later turn (`resumes`) - and the result says it; else it
        is kept nowhere, as before. `session`: what the agent's last run of it left
        (`SessionResult.session`), which it goes on in with only what is new where it is started
        under the same now (`_under`, with the permission `level`).
        `on_live`: given the run's `Steer` while its turn runs (Claude Code's, Codex's), then None.
        `on_end`: given what ends its turn, with why (Stop on a command of its own, whose process
        KOLONİ does not hold).
        `inside`: roles offered to Claude Code or Copilot as sub-agents of their own, by the name
        each is offered by (`inside_name`): `--agents`, `OwnAgents.given`.
        `report_schema`: the shape its report is handed back in, for Claude Code (`_control`); a CLI
        that is not told one reports in words.
        `skills`: its skills, by name, where KOLONİ keeps each - for a CLI that takes them as
        skills of its own (Claude Code, `claude_plugin`). `skills_told`: what its instructions say
        of them where it does not (`AgentRunner._skills_told`): Claude Code
        lists those given as its own itself.
        `withheld`: what the agent may not do ("write", "run", …: `NativeMixin._native_work`), for a
        CLI that can be told to leave such tools of its own alone. `linked`: where `root` is a
        working copy, the project's folders that are linked into it, by where they really are -
        for a CLI that has to be told it may read there.
        `git_env`: there too, what git is given, from the CLI's environment: how far up it may look
        for a repository, and no hook of the one it finds (`app.workspace.copy_git.git_env`).
        `also`: outside a copy, the folders outside the project it also works in. `pass_env`: the
        secret variables its commands are given all the same (`Project.pass_env`)."""
        codex = self.command == "codex"
        # Codex and Copilot ask over a protocol of their own (`_converse`), Claude Code over
        # its control protocol (`_control`). (No approve tool is offered to any.)
        conversing = self.command in ("codex", "copilot")
        # Claude Code goes on in the session its
        # last turn left only where started under all the same now (`_under`): resuming carries
        # the conversation, never the rights - those are this run's own line, hook and
        # settings, as for a new one. Copilot too, in the home its session is kept in,
        # its session.resume given all session.create is (`CopilotNativeClient._converse`); and
        # Codex, its thread/resume given all thread/start is
        # (`_converse`). As a session each does the same (`CliSessionClient._kept_turn`,
        # `CodexSessionClient.run_session`); step by step none does.
        under = (
            self._under(model_id, root, withheld, linked, also, level)
            if keep and self.resumes
            else None
        )
        resume = resumable(session, under)
        acted = Acted()
        if resume:
            call_tool, on_text = acted.noted(call_tool), acted.noted(on_text)
            on_item = acted.noted(on_item)
        server = ToolServer(marked(self.command, tools), call_tool)
        if on_end:
            on_end(server._end)
        workdir: Path | None = None
        temp: Path | None = None
        try:
            workdir = Path(tempfile.mkdtemp(prefix="koloni-cli-"))
            await server.start()
            bridge_config = bridge_file(server, workdir)
            command, shim = self._command()
            # (In a thread: Codex's line is built from a walk of the user's skills.)
            arguments = await asyncio.to_thread(
                self._native_arguments, Path(root), bridge_config, withheld, linked, also
            )
            if isinstance(self, ClaudeNativeClient):
                # KOLONİ's own tools need no leave.
                if ours := ",".join(PREFIX + tool["name"] for tool in server.describe()):
                    arguments += ["--allowedTools", ours]
                arguments += ["--permission-mode", own_check.mode_of(level)]
            thread = codex_own.thread_of(self.own_check, level, "read_only" in withheld)
            if codex and thread is codex_own.OWN_REVIEW:
                arguments = [*codex_own.OURS_APPROVED, *arguments]
            # (Its session, kept in its sign-in folder for its next turn to resume; Copilot's in a
            # home of its own, `CliSessionClient._kept_turn`)
            if under and not conversing:
                arguments.remove("--no-session-persistence")
            # (Not with the user's own setup, which goes as it is: their commands are on.)
            if (
                skills
                and isinstance(self, ClaudeNativeClient)
                and "--disable-slash-commands" in arguments
                and (given := await self._skills_given(workdir / "plugin", skills, Path(root)))
                is not None
            ):
                held, left = given
                if held:
                    arguments = [
                        *(one for one in arguments if one != "--disable-slash-commands"),
                        "--plugin-dir",
                        str(workdir / "plugin"),
                    ]
                # Claude Code lists its own skills, each with its line; it is told of none it was
                # not given, and KOLONİ's tools for them go (its own reads them, runs the scripts).
                theirs = claude_skills.SKILL_TOOLS
                tools = [one for one in tools or () if one["function"]["name"] not in theirs]
                server._tools = marked(self.command, tools)
                skills_told = claude_skills.told_own(tools, bool(inside)) if held else ""
                for name, why in left.items():  # pyrefly: ignore[missing-attribute]  # (`given` is reused below)
                    await on_item(
                        "completed", {"type": "skill_not_given", "name": name, "why": why}
                    )
            claude = isinstance(self, ClaudeNativeClient) and self.command == "claude"
            if claude and report_schema:
                # (Compact, and with nothing a .cmd shim's interpreter acts on: `_fits`.)
                arguments += ["--json-schema", json.dumps(report_schema, separators=(",", ":"))]
            web = "fetch" not in withheld
            if claude and (inside or web):  # (after the schema: `_fits` measures the whole line)
                # Before it, a tool of one is not known to name its role to the hook: it
                # would be held to its Lead's rights only.
                known = await self._from(INSIDE_FROM)  # pyrefly: ignore[missing-attribute]  # (`claude`: Claude's)
                arguments += await agents_line(
                    inside or {},
                    web,
                    ""
                    if known
                    else f"{self.label} is older than {'.'.join(map(str, INSIDE_FROM))}",
                    lambda more: self._fits(
                        [*command, *self._leveled([*arguments, *more], effort)], shim
                    ),
                    on_item,
                )
            # (Codex's level goes in turn/start.)
            argv = [*command, *(arguments if codex else self._leveled(arguments, effort))]
            # (With the secret variables the user passes: `_start` gives it the rest.)
            # (and what KOLONİ plants for the turn: its test key, judged at its hook)
            env = {**self._inherited(pass_env), **(planted or {}), **self._native_env(workdir)}
            if git_env:
                env = {**env, **await asyncio.to_thread(git_env, env)}
            if codex and thread is codex_own.READS and not codex_own.no_shell(withheld):
                temp = codex_own.temp_folder(self._env)
            instructions = (
                "\n\n".join(m["content"] for m in messages if m["role"] == "system") + skills_told
            )
            document = {"instructions": instructions, "conversation": conversation(messages)}
            rules = f"{self.rules}\n\n{READ_ONLY_RULES}" if "read_only" in withheld else self.rules
            if "read_only" in withheld and "run" not in withheld:
                rules += f" {codex_own.READ_ONLY_RUNS}"
            prompt = f"{rules}\n\n{WHERE.format(root=root)}\n\n" + json.dumps(
                document, ensure_ascii=False
            )
            # Going on in its session (it holds the rest): only what came since its last answer
            # there, with its rules and instructions as they stand now (they say this run's leave).
            new = since_its_last_word(messages) if resume else []
            told = (
                f"{rules}\n\n{RESUMED}\n\n{WHERE.format(root=root)}\n\n"
                + json.dumps(
                    {"instructions": instructions, "conversation": conversation(new)},
                    ensure_ascii=False,
                )
                if new
                else ""
            )
            where = workdir

            async def anew() -> None:
                """A new tool server for it, where it starts anew after its session could not go
                on: the one before may have served its bridge (its file gone, its key taken)."""
                nonlocal server
                await server.close()
                server = ToolServer(marked(self.command, tools), call_tool)
                if on_end:
                    on_end(server._end)
                await server.start()
                bridge_file(server, where)

            if conversing:
                # Codex's turn takes the prompt, and each picture as it is.
                copies = await asyncio.to_thread(image_copies, messages, workdir) if codex else []
                given = codex_own.turn_input(prompt, copies) if codex else prompt

                async def conversed(
                    sent: object,
                    home: Path | None = None,
                    resumed: str | None = None,
                    kept: bool = False,
                    plain: bool = False,
                    shut: bool = False,
                ) -> SessionResult:
                    before = (session or {}) if resumed else {}
                    at = None if plain or before.get("temp") is False else temp
                    shut = shut or before.get("local") is False or not self.key_folder
                    line = codex_own.with_proxy(argv, at, shut)
                    its_env = env | codex_own.temp_env(at)
                    its_env |= {"COPILOT_HOME": str(home)} if home else {}
                    try:
                        return await self._converse(
                            line,
                            shim,
                            sent,
                            Path(root),
                            server,
                            on_text,
                            on_item,
                            its_env,
                            self._asked_by(its_env, call_tool),
                            also,
                            effort,
                            bridge_config,
                            on_live=on_live,
                            read_only="read_only" in withheld,
                            no_shell=codex_own.no_shell(withheld),
                            resume=resumed,
                            keep=kept,
                            asks=thread,
                            temp=at,
                            **({"inside": inside} if inside else {}),
                            **(
                                {"mode": copilot_own.mode_of(level)}
                                if isinstance(self, CopilotNativeClient)
                                else {}
                            ),
                        )
                    except NotResumed as exc:
                        if resumed or at is None:
                            raise
                        less = "temp folder" if line is argv else "way to this computer's servers"
                        log.warning("Codex is started again with no %s: %s", less, exc)
                    await anew()
                    return await conversed(sent, home, None, kept, line is argv, shut=True)

                if isinstance(self, CopilotNativeClient) and under:
                    return await self._session._kept_turn(
                        conversed, anew, given, told, resume, session, under, on_item
                    )
                if codex and under:
                    # (What is new, and the pictures of only that, as its turn's input.)
                    fresh = await asyncio.to_thread(image_copies, new, workdir) if told else []
                    return await self._kept_thread(
                        conversed,
                        anew,
                        given,
                        codex_own.turn_input(told, fresh) if told else None,
                        resume,
                        session,
                        under,
                        on_item,
                    )
                # (A session no turn goes on in: none is said, its home goes with `workdir`.)
                return replace(await conversed(given), session=None)
            if isinstance(self, ClaudeNativeClient):  # over its control protocol

                def with_session(result: SessionResult) -> SessionResult:
                    kept = under and result.session and SESSION_ID.fullmatch(result.session["id"])
                    return replace(
                        result,
                        session={
                            **result.session,
                            "under": under,
                            **({"home": str(self.home)} if self.home else {}),
                        }
                        if kept and result.session
                        else None,
                    )

                off = self._plugins_off
                if new:
                    acted.yes = False  # (what was said above, a skill not given, is not its)
                    try:
                        return with_session(
                            await self._control(
                                [*argv, self.resume_flag, str(resume)],
                                shim,
                                await asyncio.to_thread(claude_content, told, new)
                                if claude
                                else told,
                                Path(root),
                                server,
                                on_text,
                                on_item,
                                env,
                                self._asked_by(env, call_tool),
                                on_live,
                                report_schema,
                            )
                        )
                    except (OwnStop, ModelUnavailable) as exc:
                        # It could not go on in that session (gone, another sign-in): anew, once.
                        # Never where it said or did anything (that would be done twice), was
                        # stopped, or loaded what it was not given (`_control`'s `leaked`) - nor,
                        # where its own words for a session it lacks are measured (`NO_SESSION`),
                        # on any other failure.
                        # shortcut: Claude Code's are not measured; any failure before a word or
                        # a tool is taken for that.
                        if (
                            acted.yes
                            or server.ended
                            or self._plugins_off != off
                            or (self.NO_SESSION and not self.NO_SESSION.search(str(exc)))
                        ):
                            raise
                        said = SESSION_ANEW.format(label=self.label, why=str(exc).rstrip("."))
                        await on_item(
                            "completed", session_line("session", said, server=self.command)
                        )
                    await anew()
                content = (
                    await asyncio.to_thread(claude_content, prompt, messages) if claude else prompt
                )
                return with_session(
                    await self._control(
                        argv,
                        shim,
                        content,
                        Path(root),
                        server,
                        on_text,
                        on_item,
                        env,
                        self._asked_by(env, call_tool),
                        on_live,
                        report_schema,
                    )
                )
            return await self._work(argv, shim, prompt, Path(root), server, on_text, on_item, env)
        finally:
            await server.close()
            if workdir:
                shutil.rmtree(workdir, ignore_errors=True)
            if temp:  # (in a thread: tests may leave much in it)
                await asyncio.to_thread(codex_own.removed, temp)

    async def _work(  # noqa: C901
        self,
        argv,
        shim,
        prompt,
        root: Path,
        server: ToolServer,
        on_text,
        on_item: OnItem,
        env: dict[str, str] | None = None,
        *,
        ready: Callable[[], Awaitable[str | None]] | None = None,
        translate: Callable[[dict], list[dict]] | None = None,
        goes_on: bool = False,
        leaves: Callable[[asyncio.subprocess.Process], Awaitable[None]] | None = None,
    ) -> SessionResult:
        """Run the CLI for one turn and hand on its events. `ready`: awaited once it has started,
        before its prompt; it may stop the run, or give another prompt (agy). `translate`: its
        stream's translator, if not a new one. `goes_on`: its stdin stays open for another turn.
        `leaves`: awaited once its turn is complete, before what is left of it is ended (agy)."""
        try:
            process, job = await self._start(argv, shim, root, env)
        except OSError as exc:
            raise OwnStop(f"{self.label} could not be started: {exc.strerror or exc}") from None
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped
        stderr = asyncio.ensure_future(complaints(errors, (server.key,)))
        usage: dict | None = None
        reported: str | None = None  # the model it says it is using
        translating = translate or self._translator()
        failure: str | None = None
        limited = None  # what it said of its plan's limit, if it turned this run away
        own_word: tuple | None = None  # what its own word says a failure is (`own_error`)
        heard = time.monotonic()
        busy: set[str] = set()  # ids of its own commands that are still running
        said = False  # whether the last thing it did was say something

        def end_now() -> None:
            if job:
                job.terminate()
            with contextlib.suppress(ProcessLookupError):
                process.kill()

        server.on_end = end_now

        async def talk() -> None:  # noqa: C901
            nonlocal usage, failure, heard, said, reported, limited, own_word, prompt
            if ready:
                prompt = await ready() or prompt
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                stdin.write(prompt.encode("utf-8"))
                await stdin.drain()
            if not goes_on:
                stdin.close()
            async for raw in stdout:
                heard = time.monotonic()
                written = raw.decode("utf-8", errors="replace")
                feed("stdout", written, (server.key,))
                for event in (told for line in _events(written) for told in translating(line)):
                    kind = event.get("type")
                    item = _dict(event.get("item"))
                    if kind == "model":
                        reported = str(event.get("model") or "") or reported
                        continue
                    if kind == "rate_limit_event":
                        limited = self._limit_event(event)
                        continue
                    if kind == "own_error":
                        own_word = event["failure"] or own_word
                        continue
                    if kind == "text":  # (a piece of what it is saying, as it says it)
                        await on_text(str(event.get("text") or ""))
                        continue
                    if kind == "goes_on":
                        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                            stdin.write(event["text"].encode("utf-8"))
                            await stdin.drain()
                        continue
                    if kind == "busy":  # (a tool of its own at work, or done: not silence)
                        (busy.add if event.get("on") else busy.discard)(str(event.get("id")))
                        if event.get("on"):  # (it wants this tool: leave may now be asked for it)
                            await on_item(
                                "announced",
                                {"id": str(event.get("id")), "parent": event.get("parent")},
                            )
                        continue
                    if kind in ("error", "turn.failed"):
                        error = _dict(event.get("error")) or event
                        failure = _reason(self._hide(str(error.get("message"))))
                        if event.get("result_text"):
                            limited = limited or RESULT_TEXT
                        stdin.close()
                    elif kind == "turn.completed":
                        usage = _dict(event.get("usage"))
                        return  # it has finished; whatever lingers is ended below
                    elif kind in ("item.started", "item.completed"):
                        said = await self._heard(kind, item, said, busy, on_text, on_item)
                if server.ended:
                    return
            await process.wait()

        talking = asyncio.ensure_future(talk())
        try:
            # The limit is on silence: neither a tool KOLONİ runs for it nor a command of its own
            # still going is any. A CLI that is gone is not at work (`Exited`): said below.
            gone = Exited(process, job)
            while not talking.done():
                await asyncio.wait({talking}, timeout=min(1.0, self._timeout / 4))
                quiet = time.monotonic() - max(heard, server.last_reply)
                working = server.in_flight > 0 or bool(busy)
                if not talking.done() and await gone():
                    break
                if not talking.done() and not working and quiet > self._timeout:
                    raise ModelUnavailable(
                        f"{self.label} sent nothing for {self._timeout:g} seconds"
                    )
            if talking.done():
                try:
                    talking.result()
                except ValueError:
                    raise ModelUnavailable(f"{self.label} sent a line too long to read") from None
            if leaves and usage is not None:
                await leaves(process)
        finally:
            talking.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.shield(asyncio.wait({talking}, timeout=2))
            await self._end(process, job)
            complaint = b""
            with contextlib.suppress(Exception):
                complaint = await asyncio.wait_for(asyncio.shield(stderr), 2)
            stderr.cancel()
        if server.ended:
            raise server.ended
        if usage is None:
            reason = _brief(self._hide(complaint.decode("utf-8", errors="replace")))
            failed = ModelUnavailable(
                f"{self.label} reported an error: {failure}"
                if failure
                else how_it_ended(self.label, process.returncode, reason)
            )
            failed.failure = classed(limited, own_word)
            raise failed
        sent, made = usage.get("input_tokens"), usage.get("output_tokens")
        return SessionResult(
            sent if isinstance(sent, int) else None,
            made if isinstance(made, int) else None,
            reported,
            # (Codex's names; what it wrote to the cache, only a translated stream says.)
            count_of(usage.get("cached_input_tokens")),
            count_of(usage.get("cache_creation_input_tokens")),
        )

    async def _heard(
        self,
        kind: str,
        item: dict,
        said: bool,
        busy: set[str],
        on_text,
        on_item: OnItem,
    ) -> bool:
        """One thing it began or ended (exec's "item.started" / "item.completed"): what it
        says goes to `on_text`, what it does to `on_item`. Returns whether the last thing it
        did was to say something."""
        phase = kind.split(".")[1]
        what = item.get("type")
        if what == "agent_message":
            if phase == "completed" and item.get("text"):
                # Two messages in a row are two paragraphs.
                words = ("\n\n" if said else "") + str(item["text"])
                # Codex names what it says between its steps (seen live on 26 Dec 2026, gpt-6-luna,
                # Codex 0.179.0, Native: "commentary", plain sentences to the user, its answer
                # "final_answer"): told as Claude Code's between its steps is, never as its answer.
                await on_text(Commentary(words) if item.get("phase") == "commentary" else words)
                return True
            return said
        if what == "mcp_tool_call" and item.get("server") == SERVER:
            return False  # KOLONİ's own tool: recorded where it is run
        if what in (*EXEC_ITEMS.values(), "sub_agent", "own_refusal"):
            if what == "command_execution" and item.get("id") is not None:
                (busy.add if phase == "started" else busy.discard)(str(item["id"]))
            await on_item(phase, item)
            return False
        return said

    async def _converse(  # noqa: C901
        self,
        argv,
        shim,
        prompt,
        root: Path,
        server: ToolServer,
        on_text,
        on_item: OnItem,
        env: dict[str, str],
        call_tool: CallTool,
        also: tuple[str, ...],
        effort: str | None,
        bridge_config: Path | None = None,
        on_live: OnLive | None = None,
        read_only: bool = False,
        no_shell: bool = False,
        resume: str | None = None,
        keep: bool = False,
        asks: codex_own.Thread = codex_own.SESSION,
        temp: Path | None = None,
    ) -> SessionResult:
        """Codex's app-server for one turn, started and ended as `_work` starts and ends
        `codex exec`. It starts a thread as `asks` says (`codex_own.thread_of`), takes the prompt
        (its turn's input: `run_native`) as its one turn, has each request of its own answered by
        KOLONİ (`_decide`), and hands on what it does as `_work` hands on exec's events. A Codex
        that cannot be started so - its start or its thread's refused or never answered - is
        stopped, never run with less of a check.
        `keep`: its thread is kept on disk (not `ephemeral`) for the topic's next turn, and its
        result names it ("kept": its turn did not outrun a call of KOLONİ's), with the window it
        said.
        `resume`: the kept thread it goes on in - thread/resume given all thread/start would be
        (measured: the first in a new app-server takes them; a second in the same does not, so one
        app-server is never asked twice); NotResumed where it refused it or the thread came back
        other than asked, before its turn started.
        `temp`: all a read-only one may write in (`cage`); NotResumed where not held to that."""
        if asks is not codex_own.READS:
            config = None if self.server else _codex_config(self._env)
            trust = await asyncio.to_thread(codex_own.trusted, root, config, shim)
            argv = [*argv[:-1], *trust, argv[-1]]
        try:
            process, job = await self._start(argv, shim, root, env)
        except OSError as exc:
            raise OwnStop(f"{self.label} could not be started: {exc.strerror or exc}") from None
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped
        stderr = asyncio.ensure_future(complaints(errors, (server.key,)))
        loop = asyncio.get_running_loop()
        replies: dict[int, asyncio.Future] = {}  # the ids of KOLONİ's requests -> answers
        asked = _Asked(root, asks)
        thread_id: object = None  # its thread's: its turn's end is told by that
        answering: set[asyncio.Future] = set()
        writing = asyncio.Lock()
        heard = time.monotonic()
        # Its commands and patches at work, and its requests KOLONİ is answering (a card
        # can be open for long): none of that is silence.
        busy: set[str] = set()
        # When each of those was first seen at work; and each command it was let run,
        # from its yes until it is heard of again.
        since: dict[str, float] = {}
        asking: set[str] = set()  # (the items a card is open for: not at work yet)
        allowed: dict[str, float] = {}
        commands: set[str] = set()  # (its items that are commands)
        said = False
        usage: dict | None = None
        failure: str | None = None
        unasked: str | None = None  # why it could not be started asking first
        broke: BaseException | None = None  # what answering a request of its own ended in
        started = False  # its turn is under way
        turn_id: object = None  # its turn's, while it runs: what a steer is sent into
        deliveries = Deliveries()  # (what is steered into it, till each is settled)
        numbers = itertools.count(4)  # (1 to 3: its start and its turn's)
        window: object = None  # the window its thread says it is held to
        marks = {"outran": False}
        not_resumed: str | None = None  # why it did not go on in the thread `resume` names
        local = codex_own.PROXY[1] in argv  # (it is to reach this computer's own servers)

        def end_now() -> None:
            if job:
                job.terminate()
            with contextlib.suppress(ProcessLookupError):
                process.kill()

        server.on_end = end_now

        async def send(message: dict) -> None:
            async with writing:
                stdin.write((json.dumps({"jsonrpc": "2.0", **message}) + "\n").encode())
                await stdin.drain()

        async def ask(number: int, method: str, params: dict) -> tuple[dict, str | None]:
            """What it answered, and why it said no (None: it did not)."""
            replies[number] = loop.create_future()
            await send({"id": number, "method": method, "params": params})
            told = await replies[number]
            if "result" in told:
                return _dict(told["result"]), None
            error = told.get("error")
            return {}, _reason(self._hide(str(_dict(error).get("message") or error)))

        async def steer(text: str) -> Delivery:
            """Send `text` into its turn, as measured 25 Oct (`turn/steer`, mid-command): taken
            where Codex answers with its turn, not sent where it says no (-32600 once its
            turn is over) - `steer_asked`. Never into a thread of its own agents', and never an
            error that ends the run."""
            if turn_id is None:
                return Delivery(text, NOT_SENT)
            steering = {"threadId": thread_id, "expectedTurnId": turn_id}
            input_ = [{"type": "text", "text": text, "text_elements": []}]
            number = next(numbers)
            request = ask(number, "turn/steer", {**steering, "input": input_})
            return await steer_asked(deliveries, text, request, number, STEER_SECONDS)

        async def answer(request: dict) -> None:
            nonlocal heard, broke
            key = f"asked {request.get('id')}"
            item = str(_dict(request.get("params")).get("itemId"))
            busy.add(key)
            asking.add(item)
            try:
                params = _dict(request.get("params"))
                reply = await self._decide(
                    str(request.get("method")), params, asked, call_tool, on_item
                )
                why = reply.pop("why", "")
                if why and params.get("threadId") == thread_id:
                    # Told only "rejected", a Lead put its own refused patch down to a
                    # Coder. Before the no: after it its turn may be over, and this lost.
                    await steer(DECLINED_WHY.format(why=why))
                _note_reply(request, params, reply, busy, allowed)
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    await send({"id": request.get("id"), **reply})
            except Exception as exc:  # a stop of KOLONİ's own, or a bug: its work ends here
                broke = broke or exc
                end_now()
            finally:
                busy.discard(key)
                asking.discard(item)
                since.pop(item, None)  # (its time at work starts once it is answered)
                heard = time.monotonic()

        async def read() -> None:  # noqa: C901
            nonlocal heard, said, usage, failure, turn_id, broke, window
            try:
                async for raw in stdout:
                    heard = time.monotonic()
                    written = raw.decode("utf-8", errors="replace")
                    messages = _events(written)
                    # Whose account it is (account/updated) is kept nowhere.
                    if not [m for m in messages if str(m.get("method")).startswith("account/")]:
                        feed("stdout", written, (server.key,))
                    for message in messages:
                        method, params = message.get("method"), _dict(message.get("params"))
                        item = _dict(params.get("item"))
                        if "id" not in message:  # (its output, its end: it has started)
                            allowed.pop(str(params.get("itemId") or item.get("id")), None)
                        if item.get("type") == "commandExecution":
                            commands.add(str(item.get("id")))
                        if method is None:  # an answer to a request of KOLONİ's
                            number = message.get("id")
                            future = replies.get(number) if isinstance(number, int) else None
                            deliveries.answered(number, message)  # (a steer's, now)
                            if future is not None and not future.done():
                                future.set_result(message)
                        elif "id" in message:  # a request of its own
                            task = asyncio.ensure_future(answer(message))
                            answering.add(task)
                            task.add_done_callback(answering.discard)
                        elif method == "account/rateLimits/updated":
                            if self.on_limits:  # (keeping it never breaks the run)
                                with contextlib.suppress(Exception):
                                    self.on_limits(params)
                        elif method == "thread/tokenUsage/updated":
                            told = _dict(params.get("tokenUsage"))
                            usage = _dict(told.get("total"))
                            # Its last request's input (cached included) is what its
                            # context holds; not a thread of its own agents'.
                            last = _dict(told.get("last")).get("inputTokens")
                            filled = _filled(last, told.get("modelContextWindow"))
                            if params.get("threadId") == thread_id:
                                window = told.get("modelContextWindow") or window
                                if filled:
                                    await on_item("live", filled)
                        elif method == "turn/plan/updated":
                            if params.get("threadId") == thread_id:
                                await on_item("live", _plan(params.get("plan")))
                        elif method == "error" and not params.get("willRetry"):
                            error = _dict(params.get("error"))
                            failure = _reason(self._hide(str(error.get("message"))))
                        elif method == "item/autoApprovalReview/completed":
                            asked.reviews.heard(params)
                        elif method == "turn/started" and params.get("threadId") == thread_id:
                            turn_id = _dict(params.get("turn")).get("id") or turn_id
                        elif method == "turn/completed":
                            if params.get("threadId") != thread_id:
                                continue  # (another thread's: one of its own agents', say)
                            for left in asked.reviews.left():
                                await on_item("completed", left["item"])
                            server.let_go(LET_GO)  # (nor waits behind one: `asks_open`)
                            turn_id, marks["outran"] = (
                                None,
                                server.outrun(),
                            )  # (none steered now)
                            turn = _dict(params.get("turn"))
                            if turn.get("status") == "completed":
                                usage = {} if usage is None else usage
                            else:
                                error = _dict(turn.get("error")).get("message")
                                error = error or f"its turn ended {turn.get('status')}"
                                failure = failure or _reason(self._hide(str(error)))
                                usage = None
                            return  # it has finished; whatever lingers is ended below
                        else:
                            item = _dict(params.get("item"))
                            if (
                                method == "item/completed"
                                and item.get("type") == "contextCompaction"
                                and params.get("threadId") == thread_id
                            ):
                                # On the agent's record (measured on 0.164.0: the item, of
                                # thread/compact/start; that its own compaction says the same is
                                # not measured).
                                line = session_line("compaction", CODEX_COMPACTED, server="codex")
                                await on_item("completed", line)
                            if (why := self._unwanted(item, no_shell)) is not None:
                                broke = broke or OwnStop(why)  # (asked or not)
                                end_now()
                                return
                            _note_patch(method, params, item, asked)
                            seen = _as_exec(str(method), params, asked, read_only)
                            if asks is codex_own.OWN_REVIEW:
                                seen = [one for event in seen for one in asked.reviews.told(event)]
                            for event in seen:
                                if event["type"] == "busy":
                                    (busy.add if event["on"] else busy.discard)(event["id"])
                                else:
                                    one = event["item"]
                                    if (
                                        one.get("phase") == "commentary"
                                        and params.get("threadId") != thread_id
                                    ):
                                        continue  # (one of its own agents', as Claude Code's)
                                    said = await self._heard(
                                        event["type"], one, said, busy, on_text, on_item
                                    )
                    if server.ended:
                        return
                await process.wait()
            finally:
                deliveries.over()  # (a steer it did not answer is unknown, not refused)
                for future in replies.values():  # nothing more will answer them
                    if not future.done():
                        future.set_result({"error": {"message": "it ended"}})

        async def going_on(given: dict) -> tuple[dict, str | None]:
            """thread/resume of the thread `resume` names, given all thread/start would be; why
            it did not go on in that one, as asked (None: it did).
            shortcut: `excludeTurns` (its earlier turns left out of the answer, which would
            otherwise hold them all) is read off its schema (0.164.0), not measured; one it
            refuses starts a new thread each turn, said on the record."""
            thread, no = await ask(
                2, "thread/resume", {**given, "threadId": resume, "excludeTurns": True}
            )
            if no is None and _dict(thread.get("thread")).get("id") != resume:
                no = "it went on in another thread than the one asked"
            return thread, no or codex_own.not_as_asked(thread, root, also, asks, temp, local)

        async def talk() -> None:
            nonlocal unasked, started, failure, thread_id, turn_id, not_resumed, local
            reading = asyncio.ensure_future(read())
            thread: dict = {}
            try:
                _, no = await ask(
                    1, "initialize", {"clientInfo": {"name": "koloni", "version": "0"}}
                )
                if no is None:
                    await send({"method": "initialized"})
                    if local:
                        listed = ask(next(numbers), "experimentalFeature/list", {"limit": 1000})
                        local = codex_own.proxied((await listed)[0])
                    given = {
                        "cwd": str(root),
                        "approvalPolicy": asks.policy,
                        "approvalsReviewer": asks.reviewer,
                        **codex_own.cage(asks, temp, self.key_folder if local else None),
                        **({"model": self._model} if self._model else {}),
                    }
                    if resume is not None:
                        thread, not_resumed = await going_on(given)
                        if not_resumed is not None:
                            return
                    else:
                        # (A thread kept for the topic's next turn is written to disk.)
                        thread, no = await ask(2, "thread/start", {**given, "ephemeral": not keep})
                        no = no or codex_own.not_as_asked(thread, root, also, asks, temp, local)
                        if no is not None and temp:
                            not_resumed, thread_id = no, _dict(thread.get("thread")).get("id")
                            return
                if no is not None:
                    if not reading.done():  # (one that ended says so below, as exec's did)
                        unasked = no
                    return
                started = True
                thread_id = _dict(thread.get("thread")).get("id")
                asking = {
                    "threadId": thread_id,
                    **({"effort": self.effort_words.get(effort, effort)} if effort else {}),
                    # The folders outside the project it also works in.
                    # shortcut: as --add-dir was, not measured with the real CLI; check
                    # that a command writing there is not refused by its sandbox.
                    **(
                        {"sandboxPolicy": {"type": "workspaceWrite", "writableRoots": list(also)}}
                        if also and asks.tag == "workspaceWrite"
                        else {}
                    ),
                }
                # The level sent is seen in its raw stream beside what it answers (the
                # prompt left out: it is the turn's own, and long).
                feed("stdin", json.dumps({"method": "turn/start", "params": asking}), (server.key,))
                turn, no = await ask(3, "turn/start", {**asking, "input": prompt})
                if no is not None:
                    failure = failure or no
                    return
                if not reading.done():  # (a turn already over takes nothing more)
                    turn_id = turn_id or _dict(turn.get("turn")).get("id")
                if on_live:
                    on_live(steer)
                await reading
            except (BrokenPipeError, ConnectionResetError):
                return  # it is gone: how it ended is said below, as exec's was
            finally:
                reading.cancel()
                with contextlib.suppress(BaseException):
                    await asyncio.shield(asyncio.wait({reading}, timeout=2))

        try:
            talking = asyncio.ensure_future(talk())
            try:
                # The limit is on silence, as for `_work`; not a word before it was asked to
                # start its turn is a Codex that could not be asked first.
                gone = Exited(process, job)
                while not talking.done():
                    await asyncio.wait({talking}, timeout=min(1.0, self._timeout / 4))
                    at = time.monotonic()
                    quiet = at - max(heard, server.last_reply)
                    working = server.in_flight > 0 or bool(busy)
                    if not talking.done() and await gone():
                        break  # (said as it ended, `_turn_outcome`)
                    # (Not a card: the user may take hours over it.)
                    # shortcut: nor the wait after the user's yes for the agent's place
                    # (`AgentRunner._users_word`) - a 26-minute wait there was a lock, fixed;
                    # bound that wait too if one is seen to last again.
                    late, over, why = _overdue(
                        busy, asking, since, allowed, at, self.command_most, commands
                    )
                    if not talking.done() and over:
                        command = bool(late) or over in commands
                        if command:  # (on record as failed, with why; a patch is closed below)
                            await on_item(
                                "completed",
                                {
                                    "type": "command_execution",
                                    "id": over,
                                    "status": "failed",
                                    "exit_code": None,
                                    "aggregated_output": why,
                                    "never_started": bool(late),
                                },
                            )
                        raise ModelUnavailable(
                            f"{self.label}'s own {'command' if command else 'patch'} {why}"
                        )
                    if not talking.done() and not working and quiet > self._timeout:
                        if not started:
                            unasked = f"it did not answer for {self._timeout:g} seconds"
                            break
                        raise ModelUnavailable(
                            f"{self.label} sent nothing for {self._timeout:g} seconds"
                        )
                if talking.done():
                    try:
                        talking.result()
                    except ValueError:
                        raise ModelUnavailable(
                            f"{self.label} sent a line too long to read"
                        ) from None
            finally:
                if on_live:
                    on_live(None)
                deliveries.over()  # (what it did not answer by now is unknown)
                for task in (talking, *answering):
                    task.cancel()
                with contextlib.suppress(BaseException):
                    await asyncio.shield(asyncio.wait({talking, *answering}, timeout=2))
                await self._end(process, job)
                complaint = b""
                with contextlib.suppress(Exception):
                    complaint = await asyncio.wait_for(asyncio.shield(stderr), 2)
                stderr.cancel()
            if not started and codex_own.PROXY[1] in argv:  # (its proxy may be why: again without)
                not_resumed = not_resumed or unasked or "it ended before its thread started"
            if not_resumed is not None and broke is None and not server.ended:
                raise NotResumed(not_resumed)

            # Read as its turn completed too (the CLI's end takes seconds). shortcut: a call the
            # bridge brings after turn/completed and over before the CLI ends is seen by neither.
            marks["outran"] = marks["outran"] or server.outrun()
            if unasked is not None and asks.not_here and broke is None and not server.ended:
                stop = codex_own.not_here(asks, unasked, self.home)
                raise OwnStop(f"{stop} (Codex {await self._version()}: {unasked})")
            waited = usage is not None and broke is None and not server.ended and marks["outran"]
            if waited:
                note = CALLS_OUTLIVED.format(label=self.label)
                await on_text(("\n\n" if said else "") + note)  # pyrefly: ignore[redundant-condition]  # (set in `read`)
            await server.let_go_done(waited)  # (nothing in line cut by the server closing)
            result = await self._turn_outcome(
                broke, server, unasked, usage, failure, complaint, process
            )
            if not keep:
                return result
            # (A thread its turn outran a call in never saw that call's end: not gone on in.)
            return replace(
                result,
                session={"id": thread_id, "kept": not waited, "temp": bool(temp), "local": local}
                if isinstance(thread_id, str)
                else None,
                context_window=count_of(window),
            )
        except BaseException:
            # (A thread kept on disk for a turn that failed or was stopped: its id never
            # reaches its agent's record, so nothing else would remove it.)
            if keep:
                self._drop_thread(thread_id)
            raise

    def _unwanted(self, item: dict, no_shell: bool) -> str | None:
        """Why an item it began or ended ends its turn at once (`_converse`), or None.
        That is a command of its own where it has no shell."""
        return self.no_shell_ran if no_shell and item.get("type") == "commandExecution" else None

    async def _turn_outcome(
        self,
        broke: BaseException | None,
        server: ToolServer,
        unasked: str | None,
        usage: dict | None,
        failure: str | None,
        complaint: bytes,
        process,
    ) -> SessionResult:
        # What `_converse`'s turn came to, once it is over.
        if broke is not None:
            raise broke
        if server.ended:
            raise server.ended
        if unasked is not None:
            raise OwnStop(
                f"{self.label} {await self._version()} could not be asked before it "
                f"acts ({unasked}){'; run it as a session instead' if self.native else ''}"
            )
        if usage is None:
            reason = _brief(self._hide(complaint.decode("utf-8", errors="replace")))
            raise ModelUnavailable(
                f"{self.label} reported an error: {failure}"
                if failure
                else how_it_ended(self.label, process.returncode, reason)
            )
        # (The whole thread's: it is this turn's alone. Of what it wrote to its cache it says
        # nothing that exec said, so nothing is said.)
        return SessionResult(
            count_of(usage.get("inputTokens")),
            count_of(usage.get("outputTokens")),
            None,
            count_of(usage.get("cachedInputTokens")),
            None,
        )

    async def _version(self) -> str:
        """Its version, as `--version` says it; that it is not known, if it does not."""
        with contextlib.suppress(Exception):
            _code, said, _errors = await self.run_status(["--version"], 10)
            # ("codex-cli 0.164.0", "GitHub Copilot CLI 1.0.91.", "2.1.310 (Claude Code)": the
            # number is the version.)
            found = re.search(r"\d+(?:\.\d+)+(?:-[\w.]*\w)?", said)
            if found or said.strip():
                return found[0] if found else _brief(said.strip())
        return "(version not known)"

    async def _decide(
        self,
        method: str,
        params: dict,
        asked: _Asked,
        call_tool: CallTool,
        on_item: OnItem,
    ) -> dict:
        """KOLONİ's answer to a request of Codex's: what `AgentRunner._approve` says, asked
        as Claude Code's prompts are - a command as its Bash; each file of a patch as its
        Write (a new file, whose diff is what it will hold) or its Edit, and the patch
        accepted only if every file is. A call of one of KOLONİ's own tools is let through:
        those are held to KOLONİ's rules where they run. Anything else is declined, and that
        is on record."""
        item_id = str(params.get("itemId") or "")
        meta = _dict(params.get("_meta"))
        if method == "mcpServer/elicitation/request" and (
            meta.get("codex_approval_kind") == "mcp_tool_call"
        ):
            # (Measured on 0.164.0: every MCP tool call, at "untrusted". Nothing is kept
            # for later: no `persist`. A server's of its own fails, and is on record so.)
            return {
                "result": {"action": "accept", "content": {}}
                if params.get("serverName") == SERVER
                else DECLINED[method]
            }
        why = (
            f"KOLONİ declined this request of {self.label}'s: only a command or a patch "
            "it said it was making is answered"
        )
        questions: list[tuple[str, dict]] = []
        given = {key: params[key] for key in ("reason", "cwd") if params.get(key)}
        again = (item_id, params.get("approvalId")) in asked.answered
        command = _unwrapped(str(params.get("command") or ""))
        runs = (
            not again
            and method == RUN_ASKED
            and params.get("kind") in (None, "command")
            and not params.get("networkApprovalContext")
        )
        # (A patch it runs as a command is asked file by file as the patch it is; its end is
        # that patch's: `_as_exec`.)
        heredoc = (
            _heredoc_patch(command, str(params.get("cwd") or asked.root or "")) if (runs) else None
        )
        patch = heredoc is not None or method == PATCH_ASKED
        if again:
            why = (
                f"KOLONİ declined this request of {self.label}'s: it asked again for "
                "what was answered"
            )
        elif runs and heredoc is None:
            questions = [("Bash", {"command": command, **given})]
        elif heredoc is not None or (method == PATCH_ASKED and not params.get("grantRoot")):
            if heredoc is not None:
                asked.heredocs[item_id] = heredoc
            questions = _patch_questions(
                heredoc if heredoc is not None else asked.patches.pop(item_id, None), given
            )
        if not item_id or not questions:
            # Input to a terminal, network or a whole folder for good, a patch it never said
            # it was making, a question of its own: none of it is answered yes. (Of one
            # about whose account it is, only its name is kept.)
            whose = method.startswith(("account/", "attestation/"))
            await on_item(
                "completed",
                {
                    "type": "mcp_tool_call",
                    "server": "codex",
                    "tool": method,
                    "arguments": {} if whose else params,
                    "status": "declined",
                    "error": {
                        "message": ASKED_ON_CARD.format(label=self.label)
                        if method == ASKS_USER
                        else why
                    },
                },
            )
            return (
                {"result": DECLINED[method]}
                if method in DECLINED
                else _pointed_to_card()
                if method == ASKS_USER
                else {"error": {"code": -32601, "message": "KOLONİ declines this request"}}
            )
        first = item_id not in asked.items  # (else it ran in its sandbox, and asks to leave it)
        asked.items.add(item_id)
        asked.answered.add((item_id, params.get("approvalId")))
        for number, (tool, question) in enumerate(questions):
            # A patch's files by the ids its record names as its `parts` (`_as_exec`).
            # shortcut: commands under one item id told apart by `approvalId` (its zsh
            # bridge's; not on Windows) are each asked, and the record is the last one's.
            use_id = f"{item_id}:{number}" if patch else item_id
            if patch:
                asked.paths.setdefault(item_id, {})[question["file_path"]] = use_id
            await on_item("announced", {"id": use_id})
            asks = {"tool_name": tool, "input": question, "tool_use_id": use_id}
            said = await codex_own.leave(asked.thread, asks, call_tool, on_item, first)
            if said.get("behavior") != "allow":
                # Its decision has no room for a reason (0.164.0): KOLONİ's own words go into
                # its turn - never what it or anything else wrote (`deny(fixed=True)`).
                return {
                    "result": DECLINED[method],
                    "why": str(said.get("message") or "") if said.get("koloni") else "",
                }
        return {"result": {"decision": "accept"}}


# What Codex as a session is told (`CodexSessionClient`): as `SESSION_RULES`, but without how
# its MCP tools are named (not measured for Codex) and with its patch tool's refusal.
PATCH_REFUSED = (
    "Your own apply_patch is refused by KOLONİ: write and edit files only with "
    "the koloni server's write_file and edit_file."
)
CODEX_SESSION_RULES = f"""You are an agent that another program, KOLONİ, runs. The input is a JSON
document with "instructions" (who you are and how to work) and "conversation" (everything so
far, oldest first). Carry on from the end of the conversation: do what the last user message
asks.

Your only tools are the ones of the "koloni" MCP server, which the instructions and the
conversation name. You have no other way to read files, run commands or reach the network,
and that is expected. {PATCH_REFUSED} A tool result that says the user declined something is
their decision, not an error to work around.

The folder you are started in is a temporary one of KOLONİ's, not the project: the project
folder is the one the instructions name.

When the work is done, close as the instructions say."""


class CodexSessionClient(CodexNativeClient):
    """Codex as one session per agent, with KOLONİ's tools only.
    It is its app-server, as natively (`_converse`) - one process, one thread and one turn for each
    `run_session`, as the other session CLIs run one process for each of an agent's turns - but in a
    folder of KOLONİ's, its own tools off and KOLONİ's whole tool set over the bridge
    (`ToolServer`).

    Measured 7 Nov 2026 (codex-cli 0.164.0, gpt-6-luna, a temp folder, one short turn): the feature
    flags below take its shell, image, web, apps, agents and plugins away; its apply_patch has no
    flag (openai/codex #8161) and is asked about first at "untrusted" - declined, Codex wrote with
    KOLONİ's write_file instead, and with no hint it never tried it. Every MCP tool call is asked
    first (`mcpServer/elicitation/request`).
    shortcut: not measured - a long session of many steps, a model
    server of the user's, a turn in the read-only sandbox Codex gives where its own is not set up
    (`codex_own.not_as_asked`; else it is `workspace-write` in KOLONİ's empty folder, as measured:
    Codex writes nothing there). Measure them live.
    shortcut: what its Codex home says still comes in, as step by step and natively: its AGENTS.md,
    developer_instructions, model_instructions_file and notify; and whether features.hooks=false
    keeps a hooks file of the user's from running is not measured."""

    native = False
    session = True
    asks = False
    looks_by_running = False
    no_shell_ran = (
        "Codex ran a command of its own though its shell was switched off, so the "
        "session was stopped"
    )
    # Its own tools, off as step by step does (`CodexCliClient.DISABLED`) - but its code-mode
    # host: without it no MCP tool is reached at all (measured: "Code Mode is unavailable
    # because code-mode host is disabled"). Code mode itself reaches no file,
    # command or network (measured: asked to read a file without KOLONİ's tools, it could not).
    # With the host on, these flags are the only switch: also off are the tool-like keys among
    # 0.164's feature names that the user's own config could turn on (js_repl reaches the
    # project through Node).
    # shortcut: those names are read off 0.164's binary, what each adds is not measured; an
    # unknown one would make Codex refuse to start, said at once - drop it then.
    OFF = (
        *(one for one in CodexCliClient.DISABLED if one != "code_mode_host"),
        "js_repl",
        "js_repl_tools_only",
        "request_permissions_tool",
        "standalone_web_search",
        "web_search_request",
        "search_tool",
        "codex_git_commit",
        "artifact",
    )
    # The items it may begin in a session: its words, thoughts, plan and compaction; a patch
    # (asked about, and declined, before it is applied); an MCP call (another server's is asked
    # about and declined). Any other item - a tool of its own, whatever turned it on - ends the
    # session as soon as it is seen (`_unwanted`): before it acts where Codex begins it first.
    # shortcut: an item it sends only once done (imageView, webSearch) is caught after it acted,
    # and js_repl may send no item at all: for those the flags in `OFF` are the guard.
    # shortcut: by the item types of 0.164's protocol; one code mode sends around an MCP call is
    # not measured - it would end every session: add it here once seen live.
    # Seen live, 8 Nov, gpt-6-luna: a lead began collabAgentToolCall with multi_agent off -
    # an item, not a request, so nothing to decline: the session stops (`_lead_ended`). The flag
    # that turns it off is `CodexCliClient.NO_AGENTS` (measured 27 Nov 2026, 0.172.0).
    ITEMS = frozenset(
        {
            "userMessage",
            "agentMessage",
            "reasoning",
            "plan",
            "contextCompaction",
            "fileChange",
            "mcpToolCall",
        }
    )
    # Requests declined in one turn before it is ended: a model that keeps trying its patch tool
    # counts no step, keeps the silence limit off and spends tokens all the while.
    # shortcut: a guess (the measured turn asked once, then used write_file); tune it live.
    DECLINES_AT_MOST = 3

    def _unwanted(self, item: dict, no_shell: bool) -> str | None:
        kind = item.get("type")
        if kind is None or (isinstance(kind, str) and kind in self.ITEMS):
            return None
        return super()._unwanted(item, no_shell) or (
            f"{self.label} began a tool of its own ({str(kind)[:40]}); the session was stopped"
        )

    # (Said of a line too long for Windows: `_fits`.)
    line_also = (
        f". As a session its line also switches {len(OFF)} tools of Codex's own off: "
        "Native has a shorter one"
    )

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None, effort=None):
        """Always raises OwnStop: a session client runs a whole session, not one step."""
        raise OwnStop(f"{self.label} runs as a session, not step by step")

    def _native_arguments(
        self,
        root: Path,
        bridge_config: Path,
        withheld: tuple[str, ...] = (),
        linked: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
    ) -> list[str]:
        # Native's line (the user's MCP servers, skills and plugins off, KOLONİ's server, its web
        # search and apps off), then the rest of its own tools off, before "app-server".
        line = super()._native_arguments(root, bridge_config, ("search", "fetch"))
        return [
            *line[:-1],
            *(one for name in self.OFF for one in ("-c", f"features.{name}=false")),
            line[-1],
        ]

    async def _decide(
        self,
        method: str,
        params: dict,
        asked: _Asked,
        call_tool: CallTool,
        on_item: OnItem,
    ) -> dict:
        """A call of KOLONİ's own tools is let through (held to KOLONİ's rules where it runs);
        everything else is declined - a patch with why, and its own question with the way to
        KOLONİ's card, steered into its turn (`_converse`).
        Never `call_tool`: here that is the agent's, and would put a call on its record."""
        if (
            method == "mcpServer/elicitation/request"
            and params.get("serverName") == SERVER
            and _dict(params.get("_meta")).get("codex_approval_kind") == "mcp_tool_call"
        ):
            # (It went to KOLONİ's tools - ask_user, as told, or other work: each a counted step.)
            asked.own_asks = 0
            return {"result": {"action": "accept", "content": {}}}
        # shortcut: a decline is in the log and the raw stream, not on the agent's record (a
        # session keeps no record of a CLI's own tools); record it if it is missed there.
        log.info("%s as a session: declined %s", self.label, method)
        if method == ASKS_USER:
            # The model asking the user is no forbidden act: not one of those declines. But
            # nothing else would stop one that keeps asking so, with no KOLONİ tool between
            # (no step is counted, and each answer is no silence): a limit of its own.
            asked.own_asks += 1
            if asked.own_asks >= self.DECLINES_AT_MOST:
                raise OwnStop(
                    f"{self.label} used its own tool to ask the user {asked.own_asks} "
                    "times in a row, though told to ask with ask_user, so the session "
                    "was stopped"
                )
            return _pointed_to_card()
        asked.declined += 1
        if asked.declined >= self.DECLINES_AT_MOST:
            raise OwnStop(
                f"{self.label} asked {asked.declined} times for what KOLONİ declines "
                "(its own patch tool, or another tool of its own), so the session was "
                "stopped"
            )
        if method == PATCH_ASKED:
            return {"result": DECLINED[method], "why": PATCH_REFUSED}
        return (
            {"result": DECLINED[method]}
            if method in DECLINED
            else {"error": {"code": -32601, "message": "KOLONİ declines this request"}}
        )

    async def run_session(
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None,
        call_tool: CallTool,
        on_text: Callable[[str], Awaitable[None]],
        on_message: Callable[[object], None] | None = None,
        effort: str | None = None,
        on_live: Callable[[dict], None] | None = None,
        on_line: OnItem = _unsaid,
        session: dict | None = None,
        keep: tuple[str, str] | None = None,
    ) -> SessionResult:
        """As `CliSessionClient.run_session`; its thread kept and gone on in as natively
        (`_kept_thread`).
        Each tool call is a step of its own (it names no message: `on_message` is not told).
        Its thread goes on in another folder each time (a new empty one of KOLONİ's), given in
        thread/resume (measured, 22 Dec 2026) - where Codex does not take it, a new thread is
        started, said on the record."""

        async def run(
            sent: Any, _home: None = None, resume: str | None = None, kept: bool = False
        ) -> SessionResult:
            server = ToolServer(tools or [], call_tool)
            workdir: Path | None = None
            listed = codex_listing.Listed()  # (its line as sent, and its listings let through)

            async def on_item(phase: str, item: dict) -> None:
                # Its context and plan are shown live; a tool of its own that did anything (a
                # patch applied, another server's tool, a web search) ends the session.
                if phase == "live":
                    if on_live:
                        on_live(item)
                elif isinstance(item, SessionLine):  # (KOLONİ's word, no tool of its own)
                    await on_line(phase, item)
                elif phase == "completed" and item.get("status") not in ("failed", "declined"):
                    if listed.let_through(self, item):
                        return  # (KOLONİ's MCP resources listed, none: logged)
                    server._end(
                        OwnStop(
                            f"{self.label} used a tool of its own "
                            f"({item.get('tool') or item.get('type')}); the session "
                            "was stopped"
                        )
                    )

            try:
                workdir = Path(tempfile.mkdtemp(prefix="koloni-cli-"))
                await server.start()
                bridge_config = bridge_file(server, workdir)
                command, shim = self._command()
                arguments = await asyncio.to_thread(self._native_arguments, workdir, bridge_config)
                listed.line.extend(arguments)
                copies = await asyncio.to_thread(image_copies, sent, workdir)
                rules = f"{CODEX_SESSION_RULES}\n\n{RESUMED}" if resume else CODEX_SESSION_RULES
                text = build_session_prompt(sent, rules)
                given = [
                    {"type": "text", "text": text, "text_elements": []},
                    *({"type": "localImage", "path": copy} for copy in copies),
                ]
                return await self._converse(
                    [*command, *arguments],
                    shim,
                    given,
                    workdir,
                    server,
                    on_text,
                    on_item,
                    {},
                    call_tool,
                    (),
                    effort,
                    bridge_config,
                    no_shell=True,
                    resume=resume,
                    keep=kept,
                )
            finally:
                await server.close()
                if workdir:
                    shutil.rmtree(workdir, ignore_errors=True)

        if keep is None or not self.resumes:
            return await run(messages)
        root, level = keep
        under = f"session {self._under(model_id, root, (), (), (), level)}"  # (never Native's)
        resume = resumable(session, under)
        told = only_new(messages) if resume else None
        return await self._kept_thread(run, None, messages, told, resume, session, under, on_line)


CLAUDE_RULES = """You are working as an agent inside KOLONİ, a workspace where several agents
work for one user. The input is a JSON document with "instructions" (who you are and how
to work) and "conversation" (everything so far, oldest first). Carry on from the end of
the conversation: do what the last user message asks.

Do the work in this project folder with your own tools, as you normally would. KOLONİ
shows the user what you do. Your own permission mode decides on your tools; KOLONİ refuses
only what your role may not do and what reaches KOLONİ's own data and records. A refusal is
a decision, not an error to work around: say what was not done, and the user asks again in
words if they want it.

The "koloni" MCP server gives you what your own tools cannot: spawn_agent, message_agent and
discuss reach the other agents of this turn, ask_user asks (the Orchestrator the user; any
other agent, the Orchestrator), add_skill, where you have it, adds a skill for every agent,
post_note and read_notes write and read the turn's shared notebook. watch_ci, where you have it,
watches GitHub's checks after a push: call it rather than wait with gh yourself - it answers at
once and their end reaches you as a note or a new answer. Notes the others leave reach you only
with the result of one of these tools. Use them when the instructions call for it.
A command you run in the background keeps your answer open until it ends, and you are told then;
once it printed nothing for about 15 minutes it is ended with your answer, so stop one you no
longer need before you finish. A server the user wants left on is started with start_server,
where you have it, never detached by hand: it goes on after your answer, and the user can stop it.
Where the instructions or the conversation mention tools such as read_file, edit_file or
run_command, use your own equivalents.

When the work is done, close once, as the instructions say - in the language of the last user
message of the conversation, even after a sub-agent of your own has reported back in another."""
# (Live: a Turkish question got its last answer in English, after its own
# background sub-agent's English report.)
# Claude Code's own tools, by what they can do. Others are asked about in words.
CLAUDE_WRITES = ("Write", "Edit", "MultiEdit", "NotebookEdit")
# (Monitor runs a command and reads what it prints: its init `tools` on 2.1.310.)
CLAUDE_RUNS = ("Bash", "PowerShell", "Monitor")
# Those whose background command holds its answer open (`_task_started`; Bash: measured, 2.1.358).
# shortcut: Monitor's events and a command it moves to the background by itself are not measured:
# they end with the answer, as before; hold them too once their events are recorded.
CLAUDE_SHELL = ("Bash", "PowerShell")
# What only reads or ends a command it was let run in the background (Task…: 2.1.358's names).
CLAUDE_SHELL_OUTPUT = ("BashOutput", "KillShell", "KillBash", "TaskOutput", "TaskStop")
# What a role without the run tool is not given at all (Task…: for a sub-agent of its own too).
CLAUDE_SHELLS = (*CLAUDE_RUNS, *CLAUDE_SHELL_OUTPUT[:3], "REPL")
# Its tools that reach out of this machine: not given where nobody can be asked about them.
CLAUDE_REACHES = ("WebFetch", "WebSearch")
# The one hook KOLONİ registers with it, by the id its requests name (`_control`).
HOOK = "koloni_pre_tool_use"
# The tool that starts one of its own sub-agents: Agent (measured on 2026-10-06), Task in
# the init `tools` of 2.1.310.
CLAUDE_AGENTS = ("Agent", "Task")
# How such a one gives its report back (live on 2.1.358): it changes nothing, for any role.
HANDS_BACK = "SubagentHandback"
# Its tools never given: they act later or elsewhere (a worktree, a schedule, a remote
# trigger, a push), ask the user themselves (KOLONİ's ask_user does; leaving its plan mode), or run
# a workflow of its own whose steps are not known (2.1.310's init `tools`); nor those that reach its
# other sessions or designs (2.1.311's: measured 27 Oct 2026).
CLAUDE_NEVER = (
    "EnterPlanMode",
    "ExitPlanMode",
    "EnterWorktree",
    "ExitWorktree",
    "CronCreate",
    "CronDelete",
    "ScheduleWakeup",
    "RemoteTrigger",
    "PushNotification",
    "AskUserQuestion",
    "Workflow",
    "DesignSync",
    "SendMessage",
    "ListAgents",
)
# How long it may stay silent before it has taken the hook (`_control`).
START_SECONDS = 30.0
# How long it may stay silent after a turn's end that came before it read a steer (`_control`).
LATE_SECONDS = 30.0
# The longest prompt it is asked to echo (`--replay-user-messages`): half the line KOLONİ reads;
# and the version its echo was measured on (27 Nov 2026): an older one is not asked for it.
REPLAY_AT_MOST, REPLAY_FROM = 2**23, (2, 1, 332)
# What of its init line is its own (where its memory, its socket and its session are):
# kept nowhere.
CLAUDE_OWN = frozenset({"memory_paths", "messaging_socket_path", "session_id"})
# Its tools that only look: the only ones a role limited to reading may use.
CLAUDE_READS = frozenset(
    {
        "Read",
        "Glob",
        "Grep",
        "LS",
        "NotebookRead",
        "TodoWrite",
        "TodoRead",
        "ToolSearch",
    }
)
# The first version whose setting sources alone keep the user's own plugins and skills out
# (measured on 2.1.311, 27 Oct 2026: 2.1.310 let them in), so KOLONİ's can be given.
SKILLS_FROM = (2, 1, 311)
# A role offered to Claude Code as one of its own sub-agents (`--agents`) is named so; its
# tools reach KOLONİ's hook with that name as their `agent_type` (measured on 2.1.311, 27 Oct).
INSIDE = "koloni-"
# The version that was measured to do so: an older one is offered no role.
INSIDE_FROM = (2, 1, 311)
# A role's tools (KOLONİ's names) as Claude Code's own: never its Agent, nor KOLONİ's tools.
# shortcut: the names are those of the constants above, not measured in an `--agents` tools
# list (LS and NotebookRead may be gone from 2.1.311); and a role run so gets none of the skills,
# MCP servers. Measure and give them once a live run shows the need.
# agy's `--agent` and a Lead on an API model offer no role so; Copilot: `OwnAgents`.
CLAUDE_OF = {
    "read_file": ("Read", "NotebookRead"),
    "list_dir": ("LS", "Glob"),
    "search": ("Grep", "Glob"),
    "write_file": ("Write",),
    "edit_file": ("Edit", "MultiEdit", "NotebookEdit"),
    "run_command": (*CLAUDE_SHELLS, *CLAUDE_SHELL_OUTPUT[3:]),
    "web_search": ("WebSearch",),
    "http_request": ("WebFetch",),
    "read_page": ("WebFetch",),
}


def claude_without(withheld: tuple[str, ...]) -> list[str]:
    """Claude Code's own tools a run is started without (`--disallowedTools`)."""
    without: list[str] = list(CLAUDE_NEVER)
    if "write" in withheld:
        without += CLAUDE_WRITES
    if "run" in withheld:
        without += CLAUDE_SHELLS
    # (none may be opened, or its model is closed to agents, and none reads a page for it: where one
    # does, any other is refused as it asks - `AgentRunner._own_reach`)
    if "fetch" in withheld and {"spawn", "agents"} & {*withheld}:
        without += CLAUDE_AGENTS
    # Its web tools without a tile, and the Tools page's switches (`approvals_mixin.claude_off`).
    web = dict(zip(("fetch", "search"), CLAUDE_REACHES, strict=True))
    own = {one for tools in CLAUDE_OF.values() for one in tools}
    without += [web.get(one, one) for one in withheld if web.get(one, one) in own]
    return list(dict.fromkeys(without))


def claude_tools(tools: list[str], withheld: tuple[str, ...] = ()) -> list[str]:
    """A role's tools as Claude Code's own, less what its parent agent's run is started without."""
    off = {*claude_without(withheld), *(CLAUDE_SHELL_OUTPUT if "run" in withheld else ())}
    return list(
        dict.fromkeys(one for tool in tools for one in CLAUDE_OF.get(tool, ()) if one not in off)
    )


def inside_name(role: str) -> str:
    """The name a role is offered to Claude Code by (lower-case letters, digits and -)."""
    return INSIDE + (re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-") or "role")


def only_given(tool: str, given_input: dict, skills_given: set[str], plugin: str | None) -> bool:
    """A use that only reads what KOLONİ gave this run - one of its skills, as KOLONİ's own
    use_skill reads one, or a file of one by its full path - and so meets no limit of its role's.
    shortcut: Skill's `skill` field is the Agent SDK's name for it; one named otherwise goes
    to KOLONİ as any other tool, so check it live."""
    if tool == "Skill":
        return given_input.get("skill") in skills_given
    path = given_input.get("file_path")
    if tool != "Read" or not plugin or not isinstance(path, str) or not Path(path).is_absolute():
        return False
    if "\x00" in path or far_or_device(path):  # (3.13+ resolve() takes a NUL; a share is dialled)
        return False
    return Path(plugin, "skills").resolve() in Path(path).resolve().parents


def _control_line(
    line: dict,
    replies: dict[str, asyncio.Future],
    answering: dict[object, asyncio.Future],
    answer: Callable[[object, dict], Awaitable[None]],
) -> bool:
    # `_control`'s read of a control line of the protocol's; False: the line is none.
    if line.get("type") == "control_response":
        response = _dict(line.get("response"))
        future = replies.get(str(response.get("request_id")))
        if future is not None and not future.done():
            future.set_result(response)
        return True
    if line.get("type") == "control_cancel_request":
        # It no longer waits for that answer: its card is closed, as
        # Stop closes one (`AgentRunner._native_work`), never a yes.
        withdrawn = answering.get(line.get("request_id"))
        if withdrawn is not None:
            withdrawn.cancel()
        return True
    if line.get("type") == "control_request":
        number = line.get("request_id")
        answering[number] = asyncio.ensure_future(answer(number, _dict(line.get("request"))))
        return True
    return False


class ClaudeNativeClient(CodexNativeClient):
    """Claude Code working natively: its own tools and sub-agents, in the project folder, checked by
    its own permission mode (`app.llm.own_check`). It loads the project's own settings only;
    the user's personal setup (skills, plugins, hooks, MCP servers) only where the provider says so
    (`own_setup`). It runs over its stream-json control protocol (`_control`): one PreToolUse hook
    comes before every tool of its own - reads too (measured on 2.1.353 under `auto` and
    `bypassPermissions`) -, where KOLONİ records it and refuses what its code limits keep."""

    command = "claude"
    label = "Claude Code"
    asks = True
    # Measured on 14 Nov 2026 (Claude Code 2.1.325, Windows, `-p
    # --output-format stream-json`, 4 short runs): a `cd sub` in one Bash call does not carry to
    # the next - each result ends "Shell cwd was reset to <project>", the next `pwd` is the
    # project; with CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR=1 and without. KOLONİ sets it
    # (`_native_env`), so the reset is the CLI's contract: a command of its Bash tool is judged
    # at the root. Of that tool alone (`AgentRunner._approve_command`): its PowerShell tool is
    # said by the CLI itself to keep its folder between calls, its Monitor is not measured -
    # where theirs run is not known. The same day, over KOLONİ's control protocol (a live run
    # at Full auto, same version): after `cd .koloni/tmp/w2; python a.py` the next call's `pwd`
    # was the project, with "Shell cwd was reset to <project>".
    # shortcut: not measured in interactive mode, with `--add-dir` folders, on Linux or macOS;
    # measure there if a kept `cd` is ever seen.
    # shortcut: under `--setting-sources project,local` (`_arguments`) a project's own
    # .claude/settings.json `env` may set that variable otherwise (not measured which wins);
    # writing that file is asked at every level. Pass it by `--settings` if it is seen to.
    cwd_from = "root"
    looks_by_running = False  # it has a Read of its own
    # Its own writes are asked as they come (measured with a Spec writer): left as it is.
    starts_read_only = False
    rules = CLAUDE_RULES
    efforts = levels_of("claude_cli")
    # Its own sign-in's secret variables, as its documentation names them (Settings,
    # environment variables). shortcut: named from that page as known, not read here (no
    # network); Bedrock's, Vertex's and Foundry's sign-ins are held back - keep theirs once
    # one is used.
    logins = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"})

    def __init__(self, *args, own_setup: bool = False, **more):
        super().__init__(*args, **more)
        self._own_setup = own_setup
        # Whether its run shows which steered lines it took (`_control`, `steer`).
        # shortcut: its last started run's, shared by agents at once (they differ only by a prompt
        # past REPLAY_AT_MOST); hand it with the door if a note is seen to be read twice.
        self.echoes = False
        # It loaded commands KOLONİ did not give once (`_control`): no skill is given again.
        self._plugins_off = False

    @property
    def resumes(self) -> bool:
        """Whether its sessions are kept, to be resumed, in its sign-in folder: KOLONİ's (`home`)
        or the user's own ~/.claude, whose `claude --resume` lists them and where KOLONİ removes
        none (the user, 22 Dec 2026). Not on a model server, whose home is made anew.
        shortcut: the kept ones pile up in `home`: clear them if needed."""
        return self.command == "claude" and not self.server

    resume_flag = "--resume"
    # What it says of a session it does not have, where measured: only that falls back to a new
    # one (`run_native`); None: any failure before it said or did anything.
    NO_SESSION: re.Pattern | None = None

    def _under(
        self,
        model_id: str,
        root: str,
        withheld: tuple[str, ...],
        linked: tuple[str, ...],
        also: tuple[str, ...],
        level: str | None,
    ) -> str:
        """What a session of it is started under - its sign-in folder, model, setup, folders,
        permission level and what is withheld: another of any of these starts a new session,
        so that none goes on with more leave, elsewhere or as another account than it began."""
        return hashlib.sha256(
            json.dumps(
                [
                    str(self.home),
                    self._model,
                    model_id,
                    self._own_setup,
                    root,
                    sorted(withheld),
                    list(linked),
                    list(also),
                    level,
                ]
            ).encode()
        ).hexdigest()

    async def _skills_given(
        self, folder: Path, given: dict[str, str], root: Path
    ) -> tuple[list[str], dict[str, str]] | None:
        """The agent's skills as a plugin in `folder` (`claude_plugin`: those it holds, and why each
        other is not given). This is for a version that keeps the user's own out by its setting
        sources alone (asked each run), in a project with no skills or commands of its own - they
        would load with KOLONİ's, unasked (a cloned repo's, a line of which can run as it loads).
        None: none given so (it opens them with KOLONİ's use_skill)."""
        if self._plugins_off:
            return None
        try:
            if await asyncio.to_thread(claude_names, root / ".claude"):
                return None
        except OSError:
            return None
        if not await self._from(SKILLS_FROM):
            return None
        return await asyncio.to_thread(claude_plugin, folder, given)

    async def _from(self, version: tuple[int, int, int]) -> bool:
        """Whether its version (`--version`, asked each time) is this one or later."""
        found = re.match(r"(\d+)\.(\d+)\.(\d+)", await self._version())
        return bool(found) and tuple(map(int, found.groups())) >= version

    def talker(self) -> CliStepClient:
        """The same Claude Code as a session with its own tools off: how it speaks where
        nobody may change anything (a discussion, an answer to another agent)."""
        session = ClaudeSessionClient(
            self._executable,
            self._model,
            self._timeout,
            self._which,
            self._launcher,
            self._env,
            self.server,
            self._homes,
            self.home,
        )
        session.on_limits = self.on_limits  # it says its plan's limits that way too
        return session

    def _native_env(self, workdir: Path) -> dict[str, str]:
        # An approval, or a whole sub-agent, can take a long time. And each Bash call starts in
        # the project (`cwd_from`): KOLONİ's value, over the user's own.
        kept = {"CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR": "1"}
        return {"MCP_TOOL_TIMEOUT": TOOL_WAIT_MS, **kept, **uncut()}

    def _native_arguments(
        self,
        root: Path,
        bridge_config: Path,
        withheld: tuple[str, ...] = (),
        linked: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
    ) -> list[str]:
        config = bridge_config.parent / "mcp.json"
        config.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        SERVER: {
                            "command": sys.executable,
                            "args": [mcp_bridge.__file__, str(bridge_config)],
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        arguments = [
            "-p",
            # Its control protocol (`_control`): KOLONİ's hook before every tool, and its
            # permission prompts on stdin and stdout.
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            # What its own check would still ask a person comes to KOLONİ, which refuses it.
            "--permission-prompt-tool",
            "stdio",
            "--mcp-config",
            str(config),
            # (Taken off by `run_native` for a run whose session is kept.)
            "--no-session-persistence",
        ]
        # Measured on 9 Oct 2026: in a working copy its own Read refuses to go through
        # a link to a folder of the project's ("outside the allowed working directories").
        # Its Read, Grep and Glob in an --add-dir folder reach the hook too (`_approve`
        # judges the path they name; a link in it is followed as Claude Code sees fit).
        for folder in (*linked, *also):
            arguments += ["--add-dir", folder]
        if not self._own_setup:
            # Measured on 10 Oct 2026: without this it starts with the user's own skills,
            # plugins and their hooks, which KOLONİ neither shows nor approves.
            # On a model server none at all: a project's settings `env` or
            # `apiKeyHelper` could send its prompts or a key elsewhere. KOLONİ's own hook,
            # MCP server and settings come by `initialize`, --mcp-config and --settings.
            # shortcut: the project's CLAUDE.md and allow rules are not loaded there either
            # (not measured); measure that with the real CLI before relying on it.
            arguments += ["--setting-sources", "" if self.server else "project,local"]
            # Measured on 2.1.310 (24 Oct 2026): the user's own commands and skills are in
            # its answer to `initialize` whatever the setting sources; this keeps them out -
            # and every skill with them: a project's own too, unprefixed, which nothing else
            # would show. Only a run given KOLONİ's skills goes without it, from 2.1.311
            # (`run_native`, `_skills_given`), and `_control` stops one that loads others.
            arguments.append("--disable-slash-commands")
            # Measured on 2.1.311 (27 Oct 2026): a project's own .claude/settings.json hooks
            # (SessionStart, UserPromptSubmit, ...) run their commands unasked under the
            # setting sources above - a cloned repo's would. This keeps them off; KOLONİ's own
            # hook comes over `initialize` and still holds every tool (measured the same day).
            arguments += ["--settings", json.dumps({"disableAllHooks": True})]
        # Not the user's own setup: no MCP server but KOLONİ's. (Its hook is asked first all the
        # same: measured on 2.1.310, a project's allow rules do not pass it by.)
        if not self._own_setup:
            arguments.append("--strict-mcp-config")  # only the server of --mcp-config
        arguments += ["--disallowedTools", ",".join(claude_without(withheld))]
        if self._model:
            arguments += ["--model", self._model]
        return arguments  # the prompt comes on stdin

    async def _control(  # noqa: C901
        self,
        argv,
        shim,
        prompt,
        root: Path,
        server: ToolServer,
        on_text,
        on_item: OnItem,
        env: dict[str, str],
        call_tool: CallTool,
        on_live: OnLive | None = None,
        report_schema: dict | None = None,
    ) -> SessionResult:
        """Claude Code over its stream-json control protocol, started and ended as `_work` does.
        The names are those of Anthropic's Agent SDK. Before it is given the prompt it takes one
        PreToolUse hook for every tool (and says it applied it). The hook lets through the tools
        KOLONİ offered it (they are held to KOLONİ's rules where they run); of every other it says
        "deny" where a code limit of KOLONİ's keeps it (`AgentRunner._approve`), else nothing: its
        own check decides (`_control_reply`) - an "allow" would skip it. A Claude Code that does not
        take the hook, or says it runs in another mode than asked, is stopped, never run without
        it; a tool it runs past the hook is on record as unasked."""
        running = own_check.Running(argv)
        # Where it was given KOLONİ's skills (`_skills_given`), its commands are on: those
        # skills, and the names of the user's own it must not have loaded (`own_names`).
        plugin = argv[argv.index("--plugin-dir") + 1] if "--plugin-dir" in argv else None
        ours_skills = (
            {f"{PLUGIN}:{p.name}" for p in Path(plugin, "skills").iterdir()} if plugin else set()
        )
        own = await asyncio.to_thread(own_names, self._env) if plugin else set()
        # Its echo of each user line it takes (`steer`) - not where the prompt's own echo could
        # pass the line read (pictures), nor older than measured: what it is steered is unknown.
        self.echoes = len(json.dumps(prompt)) < REPLAY_AT_MOST and await self._from(REPLAY_FROM)
        if self.echoes:
            argv = [*argv, "--replay-user-messages"]
        try:
            process, job = await self._start(argv, shim, root, env)
        except OSError as exc:
            raise OwnStop(f"{self.label} could not be started: {exc.strerror or exc}") from None
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped
        stderr = asyncio.ensure_future(complaints(errors, (server.key,)))
        loop = asyncio.get_running_loop()
        replies: dict[str, asyncio.Future] = {}  # the ids of KOLONİ's requests -> answers
        answering: dict[object, asyncio.Future] = {}  # its requests' ids -> their answering
        writing = asyncio.Lock()
        # KOLONİ's tools this run gave it: its tool server's (the client is every run's).
        ours = frozenset(PREFIX + tool["name"] for tool in server.describe())
        asked: set[str] = set()  # the tool uses KOLONİ was asked about
        roles_of: dict[str, str] = {}  # tool uses inside a sub-agent of its -> its kind
        # Its tools at work, and its requests KOLONİ is answering: none of it is silence.
        busy: set[str] = set()
        translate = self._translator(ours)
        heard = time.monotonic()
        said = False
        usage: dict | None = None
        earlier: dict | None = None  # its turns' usage while a sub-agent of it works on
        reported: str | None = None  # the model it says it is using
        failure: str | None = None
        limited = None  # what it said of its plan's limit, if it turned this run away
        own_word: tuple | None = None  # what its own word says a failure is (`own_error`)
        held = ""  # its own words with that error: an answer only if it goes on after them
        unhooked: str | None = None  # why it did not take the hook
        leaked: str | None = None  # the user's own plugins' commands it loaded
        broke: BaseException | None = None  # what answering a request of its own ended in
        opened = False  # it took the hook and was given the prompt
        live = False  # its turn runs: a steer is read in it
        deliveries = Deliveries()  # (what is steered into it, till its echo or its result)
        late = False  # a turn has ended since: it may take one more on them
        resting = False  # its turn is over; it may take one more, or a command of its goes on
        printing: dict[Path, int] = {}  # the files such commands print to -> their size
        stopped = False  # KOLONİ ends it before its turn is over (Stop, say)
        measured: object = None  # the message of its own its context was last asked after
        measuring = itertools.count(1)
        measures: set[asyncio.Future] = set()  # (at most one at a time)
        handed: object = None  # what its last result handed back in its schema
        asked_again = False  # its report was asked for once more
        settled = False  # what it handed back was said
        session_id: str | None = None  # its session, as it says it (kept nowhere else)
        # What it last said it cost: a resumed session's turn says its own alone (22 Dec 2026).
        # shortcut: that a second result of one run (a late steer's, a background sub-agent's)
        # holds the first's is not measured: never added up here.
        cost: float | None = None

        def end_now() -> None:
            if job:
                job.terminate()
            with contextlib.suppress(ProcessLookupError):
                process.kill()

        server.on_end = end_now

        async def send(message: dict) -> None:
            async with writing:
                stdin.write((json.dumps(message) + "\n").encode())
                await stdin.drain()

        async def hand_back(may_ask: bool) -> bool:
            """Once its turns are over: what it last handed back in its schema is
            its report, or why not. True: it did not keep to the schema and is asked for it once
            more (`may_ask`), with what was wrong - the schema is on its command line."""
            nonlocal asked_again, settled
            assert report_schema is not None  # (asked only where one was given)
            errors = None if handed is None else schema_errors(handed, report_schema)[:5]
            if errors and may_ask and not asked_again:
                asked_again = True
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    await send(prompt_line(REPORT_AGAIN.format(errors="; ".join(errors))))
                await on_item("completed", {"type": "structured_report", "asked_again": errors})
                return True
            settled = True
            await on_item(
                "completed",
                {
                    "type": "structured_report",
                    **(
                        {"report": handed}
                        if handed is not None and not errors
                        else {"errors": errors or []}
                    ),
                },
            )
            return False

        def prompt_line(content: object) -> dict:
            # shortcut: as the Agent SDK's client sends a prompt; check the session id live.
            return {
                "type": "user",
                "message": {"role": "user", "content": content},
                "parent_tool_use_id": None,
                "session_id": "default",
            }

        async def steer(text: str) -> Delivery:
            """Send `text` as a user line while its turn runs (measured: read in that turn) -
            taken where it echoes it by the run's end. Never an error that ends the run."""
            sent = Delivery(text, NOT_SENT)
            try:
                async with asyncio.timeout(STEER_SECONDS):
                    async with writing:
                        sent = deliveries.sent(text) if live else sent
                        if sent.outcome is None:  # (open before the write: its echo may come)
                            stdin.write((json.dumps(prompt_line(text)) + "\n").encode())
                            await stdin.drain()
            except TimeoutError:
                pass  # (written, it waits for room in the pipe: it is on its way)
            except Exception:
                deliveries.settle(sent, NOT_SENT)  # (its pipe is gone)
            return sent

        async def ask_it(request: dict) -> dict:
            number = f"mode_{next(measuring)}"
            replies[number] = loop.create_future()
            try:
                await send({"type": "control_request", "request_id": number, "request": request})
                return await asyncio.wait_for(replies[number], 10)
            finally:
                replies.pop(number, None)

        async def answer(number: object, request: dict) -> None:
            nonlocal heard, broke
            key = f"asked {number}"
            busy.add(key)
            try:
                reply = await self._control_reply(
                    request,
                    call_tool,
                    on_item,
                    ours,
                    ours_skills,
                    plugin,
                    roles_of,
                    asked,
                    report_schema,
                    running.mode,
                    functools.partial(running.refuses, ask_it),
                )
                if reply is None:
                    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                        await send(
                            {
                                "type": "control_response",
                                "response": {
                                    "subtype": "error",
                                    "request_id": number,
                                    "error": f"KOLONİ does not answer {request.get('subtype')}",
                                },
                            }
                        )
                    return
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    await send(
                        {
                            "type": "control_response",
                            "response": {
                                "subtype": "success",
                                "request_id": number,
                                "response": reply,
                            },
                        }
                    )
                if running.other:
                    end_now()
            except Exception as exc:  # a stop of KOLONİ's own, or a bug: its work ends here
                broke = broke or exc
                end_now()
            finally:
                busy.discard(key)
                answering.pop(number, None)
                heard = time.monotonic()

        async def read() -> None:  # noqa: C901
            nonlocal \
                heard, \
                said, \
                usage, \
                earlier, \
                failure, \
                reported, \
                limited, \
                own_word, \
                held, \
                live, \
                late, \
                resting, \
                measured, \
                handed, \
                session_id, \
                cost
            try:
                async for raw in stdout:
                    heard = time.monotonic()
                    written = raw.decode("utf-8", errors="replace")
                    lines = _events(written)
                    if deliveries.echoed(lines):  # (its echo of a line of KOLONİ's, `steer`)
                        continue  # (not its stream's: the prompt again, and long)
                    # What it and KOLONİ say to each other is kept nowhere: its answer to
                    # `initialize` can say whose account it is, a hook where its transcripts are.
                    # Nor where its own memory, socket and session are (its init line).
                    if not [m for m in lines if str(m.get("type")).startswith("control_")]:
                        feed(
                            "stdout",
                            "\n".join(
                                json.dumps(
                                    {k: v for k, v in m.items() if k not in CLAUDE_OWN},
                                    ensure_ascii=False,
                                )
                                for m in lines
                            )
                            if any(CLAUDE_OWN & m.keys() for m in lines)
                            else written,
                            (server.key,),
                        )
                    for line in lines:
                        if line.get("type") in ("system", "result") and isinstance(
                            line.get("session_id"), str
                        ):
                            session_id = line["session_id"]
                        if not running.heard(line):
                            end_now()
                            return
                        if _control_line(line, replies, answering, answer):
                            continue
                        ends = ("task_notification", "background_tasks_changed")
                        cut = stopped and line.get("subtype") in ends
                        if cut and line.get("status") != "completed":
                            continue  # (whatever it says: "failed", 2.1.358; one done was done)
                        resting = resting and line.get("type") != "assistant"
                        if file := output_file(line):
                            printing[file] = 0
                        if (
                            line.get("type") == "assistant"
                            and not measures
                            and not line.get("parent_tool_use_id")
                            and _dict(line.get("message")).get("id") != measured
                        ):
                            measured = _dict(line.get("message")).get("id")  # once a step
                            task = asyncio.ensure_future(
                                ask_fill(send, replies, f"context_{next(measuring)}", on_item)
                            )
                            measures.add(task)
                            task.add_done_callback(measures.discard)
                        for event in translate(line):
                            kind, item = event.get("type"), _dict(event.get("item"))
                            if held and kind not in ("error", "model", "rate_limit_event"):
                                words, held = {"type": "agent_message", "text": held}, ""
                                said = await self._control_item(
                                    "item.completed",
                                    words,
                                    said,
                                    asked,
                                    asked_again,
                                    busy,
                                    on_text,
                                    on_item,
                                )
                            if kind == "model":
                                reported = str(event.get("model") or "") or reported
                            elif kind == "rate_limit_event":
                                limited = self._limit_event(event)
                            elif kind == "own_error":
                                own_word, held = (
                                    event["failure"] or own_word,
                                    event.get("message") or "",
                                )
                            elif kind == "own_refusal":
                                await on_item("completed", event)
                            elif kind == "busy":
                                (busy.add if event.get("on") else busy.discard)(str(event["id"]))
                                if event.get("on"):
                                    await on_item(
                                        "announced",
                                        {"id": str(event["id"]), "parent": event.get("parent")},
                                    )
                            elif kind == "error":
                                failure = _reason(self._hide(str(event.get("message"))))
                                if event.get("result_text"):
                                    limited = limited or RESULT_TEXT
                                # Its last word: it lives on for as long as its stdin is open
                                # (measured on 2.1.356). What it handed back before stands.
                                usage = usage if asked_again else None
                                return
                            elif kind == "turn.completed":
                                cost = event["list_cost"] or cost
                                # Each result's usage is per turn, measured on 2.1.311 (27 Oct).
                                told = _dict(event.get("usage"))
                                told = {
                                    key: told.get(key)
                                    if earlier is None
                                    else _sum(earlier.get(key), told.get(key))
                                    for key in told
                                }
                                if event.get("structured") is not None:  # (the last kept)
                                    handed = event["structured"]
                                spent = {"type": "turn_over", "usage": told}  # (till it ends)
                                if event.get("more"):
                                    # Its sub-agent or command works on in the background, and it
                                    # will take another turn on its end - or on the user's word
                                    # meanwhile: read on, its door open (again: a late turn's).
                                    earlier, resting = told, not busy  # (a sub-agent at work is)
                                    late, usage, live, deliveries.closed = False, None, True, False
                                    await on_item("completed", spent)
                                    continue
                                live = False  # (a steer now could start a turn nobody reads)
                                unread = deliveries.closing()
                                usage = told
                                if event.get("follows") or unread and not late:
                                    # Measured 27 Nov 2026: a line it did not echo before
                                    # its result it echoes after it, and takes one more turn on
                                    # (as on a command over since its last tool result): that
                                    # turn is read on to its end (or LATE_SECONDS with none
                                    # begun) - this run's, never one nobody reads.
                                    earlier, late, resting = told, True, True
                                    await on_item("completed", spent)
                                    continue
                                if report_schema is not None and await hand_back(True):
                                    # Read on to its answer, or to LATE_SECONDS of silence:
                                    # then what it handed first stands (its usage so far too).
                                    earlier, late, resting = told, True, True
                                    heard = time.monotonic()
                                    continue
                                return  # it has finished; whatever lingers is ended below
                            elif kind in ("item.started", "item.completed"):
                                said = await self._control_item(
                                    kind, item, said, asked, asked_again, busy, on_text, on_item
                                )
                    if server.ended:
                        return
                await process.wait()
            finally:
                for future in replies.values():  # nothing more will answer them
                    if not future.done():
                        future.set_result({"subtype": "error", "error": "it ended"})

        async def talk() -> None:
            nonlocal unhooked, opened, leaked, live
            reading = asyncio.ensure_future(read())
            try:
                replies["init"] = loop.create_future()
                await send(
                    {
                        "type": "control_request",
                        "request_id": "init",
                        "request": {
                            "subtype": "initialize",
                            # (No `timeout`: it waits - 75 s measured on 2.1.354 -; with one it
                            # withdraws the hook and does not run the tool.)
                            "hooks": {"PreToolUse": [{"matcher": None, "hookCallbackIds": [HOOK]}]},
                        },
                    }
                )
                told = await replies["init"]
                if (
                    told.get("subtype") != "success"
                    or _dict(told.get("response")).get("hooks_applied") is not True
                ):
                    if not reading.done():  # (one that ended says so below, in its words)
                        unhooked = _brief(
                            self._hide(str(told.get("error") or ("it did not apply KOLONİ's hook")))
                        )
                    return
                listed = _dict(told.get("response")).get("commands")
                names = [
                    one if isinstance(one, str) else str(_dict(one).get("name") or "")
                    for one in (listed if isinstance(listed, list) else ())
                ]
                theirs = sorted(
                    {
                        name
                        for name in names
                        if name in own or ":" in name and name not in ours_skills
                    }
                )
                if theirs and plugin:
                    # A plugin's command or skill (`plugin:name`) KOLONİ did not give, or one
                    # named as the user's own: what KOLONİ neither shows nor approves (none
                    # of the project's: a project with any is given no skills). No run of
                    # this client is given skills again: its commands stay off.
                    self._plugins_off = True
                    leaked = ", ".join(theirs[:5])
                    return
                opened = True
                await send(prompt_line(prompt))
                live = True
                if on_live:
                    on_live(steer)
                await reading
                if usage is not None:
                    await last_fill(stdout, send, replies, "context_last", on_item)
            except (BrokenPipeError, ConnectionResetError):
                return  # it is gone: how it ended is said below
            finally:
                reading.cancel()
                with contextlib.suppress(BaseException):
                    await asyncio.shield(asyncio.wait({reading}, timeout=2))

        talking = asyncio.ensure_future(talk())
        try:
            # The limit is on silence, as for `_work`; not a word before it took the hook is
            # a Claude Code that could not be asked first.
            gone = Exited(process, job)
            while not talking.done():
                await asyncio.wait({talking}, timeout=min(1.0, self._timeout / 4))
                if resting and printing and await asyncio.to_thread(printed_more, printing):
                    heard = time.monotonic()  # (what it runs in the background is not silent)
                quiet = time.monotonic() - max(heard, server.last_reply)
                working = server.in_flight > 0 or bool(busy)
                if not talking.done() and await gone():
                    break  # (said below as it ended)
                limit = self._timeout if opened else min(self._timeout, START_SECONDS)
                if late and not working and quiet > (LATE_SECONDS if resting else limit):
                    break  # no turn came on what was steered (or asked again): it has finished
                if resting and not working and quiet > limit:
                    # Only a command goes on (a sub-agent is `busy`), silent too - a server, say:
                    # its answer is given, and the command ended with it.
                    await on_item("completed", {"type": "commands_cut", "minutes": limit / 60})
                    break
                if not talking.done() and not working and quiet > limit:
                    if not opened:
                        unhooked = f"it did not answer for {limit:g} seconds"
                        break
                    raise ModelUnavailable(
                        f"{self.label} sent nothing for {self._timeout:g} seconds"
                    )
            if talking.done():
                try:
                    talking.result()
                except ValueError:
                    raise ModelUnavailable(f"{self.label} sent a line too long to read") from None
            if resting and failure is None:
                usage = usage or earlier  # (its command cut off, not its answer: `_settle_watch`)
            if (
                report_schema is not None
                and usage is not None
                and not settled
                and broke is None
                and not server.ended
            ):
                await hand_back(False)  # (no turn came after its last result: it stands)
        finally:
            if on_live:
                on_live(None)
            deliveries.over()  # (what it did not echo by its end is unknown)
            stopped = True
            if opened and usage is None:
                # A turn not finished (Stop, say) is asked to stop first; ended below if not.
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(
                        asyncio.shield(
                            send(
                                {
                                    "type": "control_request",
                                    "request_id": "stop",
                                    "request": {"subtype": "interrupt"},
                                }
                            )
                        ),
                        2,
                    )
                    stdin.close()
                    await asyncio.wait_for(asyncio.shield(process.wait()), 2)
            left = {talking, *answering.values(), *measures}
            for task in left:
                task.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.shield(asyncio.wait(left, timeout=2))
            await self._end(process, job)
            complaint = b""
            with contextlib.suppress(Exception):
                complaint = await asyncio.wait_for(asyncio.shield(stderr), 2)
            stderr.cancel()
        if broke is not None:
            raise broke
        if server.ended:
            raise server.ended
        reason = _brief(self._hide(complaint.decode("utf-8", errors="replace")))
        if leaked:
            raise OwnStop(
                f"{self.label} {await self._version()} loaded commands or skills "
                f"KOLONİ did not give ({leaked}): it was stopped before it acted. Its "
                "next run has its commands and skills off"
            )
        if running.other:
            raise OwnStop(running.other)
        if not opened:
            why = unhooked or how_it_ended("it", process.returncode, reason)
            raise OwnStop(
                f"{self.label} {await self._version()} could not be asked before it "
                f"acts ({why}); run it as a session instead"
            )
        if usage is None:
            failure = failure or _reason(self._hide(held))
            failed = ModelUnavailable(
                f"{self.label} reported an error: {failure}"
                if failure
                else f"{self.label} ended before its answer was over: what it still had at "
                "work in the background was cut off"
                if earlier is not None
                else how_it_ended(self.label, process.returncode, reason)
            )
            failed.failure = classed(limited, own_word)
            raise failed
        sent, made = usage.get("input_tokens"), usage.get("output_tokens")
        return SessionResult(
            sent if isinstance(sent, int) else None,
            made if isinstance(made, int) else None,
            reported,
            count_of(usage.get("cached_input_tokens")),
            count_of(usage.get("cache_creation_input_tokens")),
            {"id": session_id} if session_id else None,
            list_cost=None if self.server else cost,  # (a local model has no list price)
        )

    async def _control_reply(
        self,
        request: dict,
        call_tool: CallTool,
        on_item: OnItem,
        ours: frozenset[str],
        ours_skills: set[str],
        plugin: str | None,
        roles_of: dict[str, str],
        asked: set[str],
        report_schema: dict | None,
        mode: str,
        unlooked: Callable[[str, object], Awaitable[tuple[str, str] | None]],
    ) -> dict | None:
        # `_control`'s answer to a control request of its own; None: one it does not answer.
        given = _dict(request.get("input"))
        if request.get("subtype") == "hook_callback":
            tool = str(given.get("tool_name") or "")
            # A role run inside it is held to its own tools by `_approve`, which
            # is asked about every one - KOLONİ's too, which would be its Lead's.
            kind = str(given.get("agent_type") or "")
            use_id = str(given.get("tool_use_id") or request.get("tool_use_id") or "")
            if kind:  # (any sub-agent's: a role's is held to its tools, none spends an Allow)
                roles_of[use_id] = kind
            if not kind.startswith(INSIDE) and tool in ours:  # (the Lead's own too: id "")
                await call_tool(
                    USED_INSIDE,
                    json.dumps(
                        {
                            "tool": tool.removeprefix(PREFIX),
                            "input": given.get("tool_input"),
                            "id": use_id if kind else "",
                        }
                    ),
                )
            if tool in ours and not kind.startswith(INSIDE):
                return own_check.says("allow")
            asked.add(use_id)
            if tool == HANDS_BACK:
                return {}
            # (Its StructuredOutput only hands back the report; what KOLONİ gave it is only read.)
            if not kind.startswith(INSIDE) and (
                report_schema
                and tool == ClaudeCliClient.OWN_TOOL
                or only_given(tool, _dict(given.get("tool_input")), ours_skills, plugin)
            ):
                return {}
            if use_id:  # (only it writes here: no model can make such a request up)
                await on_item("announced", {"id": use_id})
            asks = {"tool_name": tool, "input": given.get("tool_input"), "tool_use_id": use_id}
            asks |= {"agent_type": kind} if kind else {}
            asks["permission_mode"] = given.get("permission_mode") or mode  # (its row says)
            verdict = _dict(json.loads((await call_tool("approve", json.dumps(asks)))[1]))
            if verdict.get("behavior") != "allow":
                return own_check.says("deny", str(verdict.get("message") or "KOLONİ refused it"))
            if not verdict.get("full_access") and (
                no := await unlooked(mode, given.get("permission_mode"))
            ):
                row = own_check.refused(use_id, tool, asks["input"], said=no[1])
                await on_item("completed", row)
                return own_check.says("deny", no[0])
            return {}  # (no word: its own check decides)
        if request.get("subtype") == "can_use_tool":  # (what its check would ask a person)
            use_id, tool = request.get("tool_use_id"), request.get("tool_name")
            if tool in ours and not roles_of.get(str(use_id), "").startswith(INSIDE):
                return {"behavior": "allow", "updatedInput": request.get("input")}
            why = request.get("decision_reason") or "it asks a person first"
            await on_item("completed", own_check.refused(use_id, tool, request.get("input"), why))
            return {"behavior": "deny", "message": own_check.ASKED_NOBODY}
        return None

    async def _control_item(
        self,
        kind: str,
        item: dict,
        said: bool,
        asked: set[str],
        asked_again: bool,
        busy: set[str],
        on_text,
        on_item: OnItem,
    ) -> bool:
        # `_control`'s read of one of its tool uses, or words; what `_heard` makes of `said`.
        use_id = str(item.get("id") or "")
        if (
            kind == "item.completed"
            and use_id
            and use_id not in asked
            and item.get("status") != "failed"
        ):
            # It ran this without asking KOLONİ: past its hook. (One
            # that failed, or its own rules refused, did not run.)
            item["unasked"] = (
                [change.get("path") for change in item.get("changes") or []]
                if item.get("type") == "file_change"
                else True
            )
        if asked_again and item.get("type") == "agent_message":
            return said  # (Its words on handing it again are not
            # its report - those of its answer before stand)
        return await self._heard(kind, item, said, busy, on_text, on_item)

    def _translator(self, ours: frozenset[str] = frozenset()) -> Callable[[dict], list[dict]]:
        """`ours`: KOLONİ's tools this run gave it (`_control`), recorded where they run; another
        under KOLONİ's server name is a server of the user's, recorded as any of the CLI's own."""
        using: dict[str, dict] = {}  # tool_use id -> the tool_use block, until its result
        # Its own sub-agents, by the id of the Agent tool use that started each: whether
        # KOLONİ has been told it started, whether it has been seen at work, and the last
        # thing it said. And for a tool use made inside one, which one.
        subs: dict[str, dict] = {}
        inside: dict[str, str] = {}
        # Those said to be done: what still comes from one is put down to it all the same.
        ended: set[str] = set()
        # Its commands at work in the background, by their tool use: the command and its task's id.
        shells: dict[str, dict] = {}
        turn = {"over": False, "owed": False}  # (`goes_on`)

        def translate(event: dict) -> list[dict]:
            kind = event.get("type")
            follows = goes_on(event, turn)
            if kind == "system" and event.get("subtype") == "init":
                return [{"type": "model", "model": event.get("model")}]
            if kind == "rate_limit_event":
                return [event]  # what it says of its plan's limits: read in `_work`
            if kind == "system" and event.get("subtype") == "permission_denied":
                use_id, why = str(event.get("tool_use_id") or ""), event.get("decision_reason")
                given = _dict(using.get(use_id)).get("input")
                return [
                    own_check.refused(
                        use_id, event.get("tool_name"), given, why, event.get("message")
                    )
                ]
            if kind == "system" and event.get("subtype") == "task_started":
                return _task_started(event, using, subs, inside, shells)
            if kind == "system" and event.get("subtype") == "task_notification":
                over = shell_over(event, using, ended, shells)
                turn["owed"] |= bool(over) and not turn["over"]
                return over or _task_notified(event, subs, inside, ended)
            if kind == "system" and event.get("subtype") == "background_tasks_changed":
                return shells_gone(event, using, ended, shells)
            if kind == "assistant":
                words = error_words(event)
                if words is not None and not event.get("parent_tool_use_id"):
                    # (Its last words where it ends so; said where it goes on: `_control`.)
                    return [{"type": "own_error", "failure": own_error(event), "message": words}]
                return _assistant(event, using, subs, inside, ended, ours)
            if kind == "user":
                return _tool_results(event, using, subs, inside, ended, shells)
            if kind == "result":
                return _turn_result(event, subs, shells, follows)
            return []

        return translate


# The parts of `ClaudeNativeClient._translator`: `using`, `subs`, `inside` and `ended` are its
# state, the same objects in each.
def _sub_begin(use_id: str, subs: dict[str, dict], inside: dict[str, str]) -> list[dict]:
    """The sub-agent is at work - told once, at the first sign of it: not when the
    tool is asked for, which is before leave for it is given."""
    sub = subs[use_id]
    if sub["started"]:
        return []
    sub["started"] = True
    return [
        {
            "type": "item.started",
            "item": {
                "type": "sub_agent",
                "id": use_id,
                "server": "claude",
                "tool": sub["tool"],
                "arguments": sub["given"],
                "parent": inside.get(use_id),
            },
        }
    ]


def _sub_end(
    use_id: str,
    status: str,
    said: str,
    subs: dict[str, dict],
    inside: dict[str, str],
    ended: set[str],
) -> list[dict]:
    """The sub-agent is done. What the CLI gives as its report (or the reason it
    failed) is what is kept; only without one, the last thing it was heard saying."""
    told = _sub_begin(use_id, subs, inside)
    sub = subs.pop(use_id)
    ended.add(use_id)
    return [
        *told,
        {"type": "busy", "id": use_id, "on": False},
        {
            "type": "item.completed",
            "item": {
                "type": "sub_agent",
                "id": use_id,
                "status": status,
                "text": said or sub["words"],
            },
        },
    ]


def _sub_within(
    event: dict, subs: dict[str, dict], inside: dict[str, str], ended: set[str]
) -> tuple[str | None, list[dict]]:
    """The sub-agent an event comes from, if it is one KOLONİ knows."""
    parent = str(event.get("parent_tool_use_id") or "")
    if parent in ended:
        return parent, []
    if parent not in subs:
        return None, []
    told = _sub_begin(parent, subs, inside)
    # Only what it says or asks for itself shows it at work: the task it was
    # handed may be in the stream before the tool that launched it has returned.
    subs[parent]["worked"] = subs[parent]["worked"] or event.get("type") == "assistant"
    return parent, told


def _result_text(content: object) -> str:
    if isinstance(content, list):
        return "".join(str(block.get("text") or "") for block in content if isinstance(block, dict))
    return "" if content is None else str(content)


def _tool_done(
    use: dict,
    block: dict,
    subs: dict[str, dict],
    inside: dict[str, str],
    ended: set[str],
    shells: dict[str, dict],
) -> list[dict]:
    """One of its own tools has finished: the item KOLONİ records for it."""
    name, given, use_id = str(use.get("name")), _dict(use.get("input")), str(use["id"])
    failed = bool(block.get("is_error"))
    said = _result_text(block.get("content"))
    off = [{"type": "busy", "id": use_id, "on": False}]
    if use_id in ended:
        return off  # already said to be done; this is only its tool returning
    sub = subs.get(use_id)
    if sub is not None and (sub["started"] or not failed):
        if failed:
            return [*off, *_sub_end(use_id, "failed", said, subs, inside, ended)]
        # In the foreground its tool returns when it is done; in the background
        # the tool only launched it, and it works on. Where the CLI did not say
        # which, one seen at work before its tool returned was in the foreground.
        foreground = sub["worked"] if sub["background"] is None else not sub["background"]
        if foreground:
            return [*off, *_sub_end(use_id, "completed", said, subs, inside, ended)]
        # One the CLI says is in the background is at work, not silent, until it is
        # said to be done, as one in the foreground is until its tool returns.
        return (
            _sub_begin(use_id, subs, inside)
            if sub["background"]
            else [*off, *_sub_begin(use_id, subs, inside)]
        )
    subs.pop(use_id, None)  # refused, or it never started: a tool like any other
    item: dict
    if name in CLAUDE_RUNS and given.get("command"):  # (a Monitor may watch another thing)
        # A failed one starts "Exit code N" (Bash and PowerShell alike); one that did
        # not fail says none - nothing is made up for it.
        code = CLAUDE_EXIT.match(said) if failed else None
        if failed:
            shells.pop(use_id, None)
        item = {
            "type": "command_execution",
            "id": use_id,
            "command": str(given.get("command") or ""),
            "aggregated_output": said,
            "exit_code": int(code.group(1)) if code else None,
            "status": "failed" if failed else "background" if use_id in shells else "completed",
        }
    elif name in CLAUDE_WRITES and not failed:
        change = {"path": given.get("file_path") or given.get("notebook_path"), "kind": "update"}
        item = {"type": "file_change", "id": use_id, "changes": [{**change, "said": given}]}
    else:
        item = {
            "type": "mcp_tool_call",
            "id": use_id,
            "server": "claude",
            "tool": name,
            "arguments": given,
            "status": "failed" if failed else "completed",
            "error": {"message": said} if failed else None,
            "result": {"content": [{"type": "text", "text": said}]},
        }
    item["parent"] = inside.pop(use_id, None)
    return [{"type": "busy", "id": use_id, "on": False}, {"type": "item.completed", "item": item}]


def _task_started(
    event: dict,
    using: dict[str, dict],
    subs: dict[str, dict],
    inside: dict[str, str],
    shells: dict[str, dict],
) -> list[dict]:
    # Leave was given and its sub-agent is at work; it says whether in the
    # background. (Measured 6 Oct 2026: tool_use_id, is_backgrounded.)
    named = str(event.get("tool_use_id") or "")
    use = using.get(named, {})
    given = _dict(use.get("input"))
    # (One in the foreground says it started too, once it ran some 3 s.)
    asked = use.get("name") in CLAUDE_SHELL and given.get("run_in_background") is True
    if asked and event.get("is_backgrounded") is True:
        shells[named] = {"command": given.get("command"), "task": event.get("task_id")}
    if named not in subs:
        return []
    if isinstance(event.get("is_backgrounded"), bool):
        subs[named]["background"] = event["is_backgrounded"]
    if subs[named]["background"] is True and named not in using:
        # Said after its launch returned: at work all the same.
        return [{"type": "busy", "id": named, "on": True}, *_sub_begin(named, subs, inside)]
    return _sub_begin(named, subs, inside)


def _task_notified(
    event: dict, subs: dict[str, dict], inside: dict[str, str], ended: set[str]
) -> list[dict]:
    # A sub-agent is done: named by the tool use that started it, with its
    # report as "summary". One that names no sub-agent of ours ends none: a
    # notice about something else must not close one still at work.
    named = str(event.get("tool_use_id") or "")
    if named not in subs:
        return []
    # Only what is said to be completed is; an ending KOLONİ does not know
    # is not called a success.
    status = str(event.get("status") or "")
    known = {"completed": "completed", "failed": "failed", "stopped": "failed"}
    return _sub_end(
        named, known.get(status, "unknown"), str(event.get("summary") or ""), subs, inside, ended
    )


def _assistant(
    event: dict,
    using: dict[str, dict],
    subs: dict[str, dict],
    inside: dict[str, str],
    ended: set[str],
    ours: frozenset[str],
) -> list[dict]:
    # One of Claude Code's own sub-agents speaking: not this agent's words.
    inner = bool(event.get("parent_tool_use_id"))
    parent, told = _sub_within(event, subs, inside, ended)
    if said_why := own_error(event):
        told.append({"type": "own_error", "failure": said_why})
    for block in _dict(event.get("message")).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and block.get("text"):
            if inner:
                if parent in subs:
                    subs[parent]["words"] = str(block["text"])
                continue
            told.append(
                {"type": "item.completed", "item": {"type": "agent_message", "text": block["text"]}}
            )
        elif block.get("type") == "tool_use" and block.get("id"):
            if block.get("name") == ClaudeCliClient.OWN_TOOL and not inner:
                continue  # its report, handed back: read off its result
            if block.get("name") in ours:
                # KOLONİ's own tool: recorded where it is run.
                told.append(
                    {"type": "item.completed", "item": {"type": "mcp_tool_call", "server": SERVER}}
                )
                continue
            use_id = str(block["id"])
            using[use_id] = block
            if parent:
                inside[use_id] = parent
            if block.get("name") in CLAUDE_AGENTS:
                subs[use_id] = {
                    "given": _dict(block.get("input")),
                    "words": "",
                    "started": False,
                    "worked": False,
                    "background": None,
                    "tool": block["name"],
                }
            told.append({"type": "busy", "id": use_id, "on": True, "parent": parent})
    return told


def _tool_results(
    event: dict,
    using: dict[str, dict],
    subs: dict[str, dict],
    inside: dict[str, str],
    ended: set[str],
    shells: dict[str, dict],
) -> list[dict]:
    _parent, told = _sub_within(event, subs, inside, ended)
    for block in _dict(event.get("message")).get("content") or []:
        if isinstance(block, dict) and block.get("type") == "tool_result":
            use = using.pop(str(block.get("tool_use_id")), None)
            if use is not None:
                told += _tool_done(use, block, subs, inside, ended, shells)
    return told


def _turn_result(
    event: dict, subs: dict[str, dict], shells: dict[str, dict], follows: bool
) -> list[dict]:
    if event.get("is_error") and event.get("subtype") != SCHEMA_GAVE_UP:
        reason = str(event.get("result") or event.get("errors") or "it failed")
        # (The text of its answer, not an error line of its own: `RESULT_TEXT`.)
        return [{"type": "error", "message": reason, "result_text": True}]
    usage = _dict(event.get("usage"))
    sent = _input_tokens(usage)
    # (Nothing sent: zeros from a CLI that does not count are not a count.)
    read, written = _cache_tokens(usage) if sent else (None, None)
    # A sub-agent or a command the CLI said is in the background and not yet done: this
    # result ends only the turn that launched it (measured on 2.1.311; a command's, 2.1.358).
    return [
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": sent or None,
                "output_tokens": usage.get("output_tokens"),
                "cached_input_tokens": read,
                "cache_creation_input_tokens": written,
            },
            "more": bool(shells) or any(sub["background"] is True for sub in subs.values()),
            "follows": follows,
            "structured": event.get("structured_output"),
            "list_cost": list_cost(event),
        }
    ]


COPILOT_WRITES = ("edit", "create")
# Its file tool on models other than Claude (measured on 1.0.105, 20 Nov 2026: mai-code-2-flash,
# gpt-6-luna): its arguments are the patch's text, and it asks one write with a fileEdit a file.
COPILOT_PATCH = "apply_patch"
# Its tools that only read, list or end a shell it started - a command asked about as it started:
# KOLONİ's limits keep nothing of them, and one that ran unasked is no way past its hook (22 Dec
# 2026, live: it moved its command to the background for the user's word sent now, and read it).
# (Not write_powershell, which types into one: that is a step of its own, asked about.)
COPILOT_FOLLOWS = ("read_powershell", "stop_powershell", "list_powershell")
# What KOLONİ puts before each PowerShell command (`_hook_answer`): it starts in the
# project whatever Copilot's own shell does. Measured on 1.0.105: modifiedArgs is what runs, and
# the permission request after it shows the modified command; on 1.0.129 it runs too, but the
# request shows the arguments as Copilot's model wrote them (22 Dec 2026).
# Where it cannot go there, nothing after it runs: the command was read as run in the project.
# `exit 1`, not a stopping error: a `trap` in the command would pass that one; the
# module-qualified name, not an alias or function of that name.
ROOT_PREFIX = (
    "if (-not (Microsoft.PowerShell.Management\\Set-Location -LiteralPath '{}' "
    "-PassThru -ErrorAction Ignore)) {{ exit 1 }}; "
)
COPILOT_RUNS = ("powershell", "bash", "shell")
# ...and its tool that only says what it is about to do: none of these ran unasked.
# shortcut: by its name as remembered, not measured; add any other that never acts.
COPILOT_QUIET = ("report_intent", *COPILOT_FOLLOWS)
# The line Copilot ends a shell tool's output with; nothing before it is the exit code.
EXIT_CODE = re.compile(r"<shellId: \d+ completed with exit code (-?\d+)>\s*$")
# ... and a shell id said without it: the command is still at work (not failed).
STILL_RUNNING_SHELL = re.compile(r"<shellId: \d+(?!\d| completed with exit code)")
# ... and one it moved aside as a word came into its turn, still at work: its result's line, as four
# live runs had it (22 and 23 Dec 2026: MOVED_FOR, whoever's the word was - KOLONİ's record says it
# in its own words, MOVED_SAID). Its end may be cut off. How it ended is said by a read of that
# shell (EXIT_CODE: of these runs only its first words are kept, "<shellId: 0 co").
# shortcut: "You will be automatically notified when it completes", it tells its model: that event
# was not recorded, so one it never reads ends as not known; read its end there once measured.
MOVED = re.compile(r"<command with shellId: (\d+) moved( to background\b[^<>\n]*>)?")
MOVED_CUT = (
    " to background for a new user message. It is still running. You will be automatically "
    "notified when it completes. Read the new message and act on it"
)
MOVED_FOR = "for a new user message"
MOVED_SAID = "Copilot moved it to the background{why}: it goes on there"
MOVED_WHY = " as a message came in"
# ... and one its model started there: the whole of its result (live, 25 Dec 2026). It goes on past
# the answer's last words, and a read of its shell says how it ended, as of one moved.
STARTED_ASIDE = re.compile(r"<command started in background with shellId: (\d+)>")
STARTED_SAID = "Copilot started it in the background: it goes on there"
# The protocols of Copilot headless KOLONİ speaks (3: measured on 1.0.91, 24 Oct 2026; 4: 1.0.114,
# 20 Nov 2026, only through KOLONİ's preToolUse hook; `ping` and `status.get` say it). Any other
# runs the old way (`cli_surface.checked`); 3 has no permission mode, and is stopped.
PROTOCOLS = frozenset({3, 4})
# How long its turn's end waits for `account.getQuota`, in seconds.
QUOTA_SECONDS = 5.0
# How long its version is waited for (`CopilotNativeClient._version`), as `--version` was.
VERSION_SECONDS = 10.0
# How long, its turn over, what it did may still take to be put on record (`keep`) before the run
# fails saying so - a look over a large project takes seconds, never minutes.
RECORD_SECONDS = 300.0


def _sized(data: dict, kind: object, size: dict[str, int | None]) -> int | None:
    """How large its session is, from one of its events (`_converse`'s `size`), and the window it
    says it is held to (None: not said). Measured live on 1.0.114 (24 Nov 2026): usage_info, sent
    at each model call and never kept in its home, says {tokenLimit: 272000, currentTokens: 7306,
    systemTokens, conversationTokens, toolDefinitionsTokens, messagesLength, isInitial} - its
    window (272,000 for gpt-6-luna, 872,000 for claude-haiku-5.5; not models.list's
    maxPromptTokens, a price step's, nor the catalogue's model window) and its size now. Where it
    says none, its last model call's input (assistant.usage)."""
    if kind == "session.usage_info":
        size["info"] = count_of(data.get("currentTokens"))
        return count_of(data.get("tokenLimit"))
    # (inputTokens holds its cache read and write: 7,129 = 2,757 + 4,369 + 3, live 24 Nov 2026)
    size["call"] = count_of(data.get("inputTokens"))
    return None


HEADLESS = ["--headless", "--no-auto-update", "--log-level", "error", "--stdio"]
# Its own tools a session is given (`availableTools`): its shell and what goes with it, and
# its file tools (apply_patch: non-Claude models' only one; a name a model does
# not have is no error, measured on 1.0.105), each asked about as a command, a write or a
# read. Not grep or glob (a search reads a secret's lines with no card for the file),
# web_fetch or web_search, sql, skill, its workflow tools or its agent tools; task only where
# roles are given it as agents of its own (`OwnAgents.given`).
# shortcut: the tools Copilot 1.0.91 reports (measured 24 Oct 2026; no write_powershell
# then); check the list again after an update of Copilot's.
COPILOT_TOOLS = [
    "powershell",
    "read_powershell",
    "stop_powershell",
    "list_powershell",
    "view",
    "create",
    "edit",
    COPILOT_PATCH,
]
COPILOT_READS = ["view"]
MAX_MESSAGE = 2**26


async def _framed(stream: asyncio.StreamReader) -> dict | None:
    """One JSON-RPC message of Copilot's, Content-Length framed; None at its end.
    A frame that is not one raises ValueError, saying what was wrong with it."""
    length: int | None = None
    while True:
        line = await stream.readline()
        if not line:
            return None
        name, colon, value = line.decode("ascii", errors="replace").partition(":")
        if colon and name.strip().lower() == "content-length":
            try:
                length = int(value)
            except ValueError:
                raise ValueError(
                    f"a Content-Length that is not a number ({value.strip()[:20]})"
                ) from None
        elif not line.strip() and length is not None:
            break
    if length is None or length <= 0:
        raise ValueError("an empty message")
    if length > MAX_MESSAGE:
        raise ValueError(f"a message of {length} bytes, longer than {MAX_MESSAGE} KOLONİ reads")
    try:
        body = await stream.readexactly(length)
    except asyncio.IncompleteReadError:
        return None
    try:
        return _dict(json.loads(body))
    except ValueError:
        raise ValueError("a message that is not JSON") from None


def _kolonis(ours: dict[str, str], call_id: str, name: object) -> bool:
    """Whether a call is one of KOLONİ's own tools: its start said so (`ours`: by its server) under
    this very name, and no tool of Copilot's own has that name."""
    return (
        bool(call_id) and ours.get(call_id) == name and name not in (*COPILOT_TOOLS, *COPILOT_RUNS)
    )


def _at_root(root: Path) -> str | None:
    """ROOT_PREFIX for this project: its path single-quoted, a ' in it doubled.
    None where it holds a character PowerShell also reads as a single quote (U+2018-U+201B) or a
    control one: its commands then get no prefix, and are judged without the project-folder rule."""
    text = str(root)
    if CONTROL.search(text) or re.search("[\u2018-\u201b]", text):
        return None
    return ROOT_PREFIX.format(text.replace("'", "''"))


def _hook_answer(params: dict, root: Path, kolonis: bool) -> dict:
    """KOLONİ's answer to a hook of Copilot's (`hooks.invoke`), at once - it waits for nothing.
    Before each tool (preToolUse): "allow" for one of KOLONİ's (`kolonis`: no look of its check at
    it, 2-3 s; it is held where it runs), else "ask", whatever its mode, so that every tool of its
    own comes as a permission request (`_permit`) - in `assisted` and `allow-all` a step it does not
    ask of may run with none. A PowerShell command is put in the project first (`_at_root`). Any
    other hook: nothing.
    shortcut: bash (Linux/macOS) gets no prefix; add `cd -- '<root>' &&` once measured there."""
    if params.get("hookType") != "preToolUse":
        return {}
    given = _dict(params.get("input"))
    args, prefix = given.get("toolArgs"), _at_root(root)
    output: dict = {"permissionDecision": "allow" if kolonis else "ask"}
    if (
        given.get("toolName") == "powershell"
        and isinstance(args, dict)
        and isinstance(args.get("command"), str)
        and prefix
    ):
        output["modifiedArgs"] = {**args, "command": prefix + args["command"]}
    return {"output": output}


# A path's start that says the folder itself or one above it, by this system's own separators.
UP = re.compile(r"^(?:\.\.?(?:[\\/]+|$))+" if sys.platform == "win32" else r"^(?:\.\.?(?:/+|$))+")


def _tool_path(text: object, root: Path, folder: bool = False) -> str | None:
    """The file a file tool of Copilot's names (its `path`: whole, or from the project, up from it
    too - where that leads is KOLONİ's limits' to say, `_approve`'s `inside`), whole; None where it
    is no plain one (`_odd_path`: up past a name, a stream, a device, a name Windows cuts, a home;
    or a whole one other than this system's own), so that its row names the file it acts on.
    `folder`: the project's own folder, one above it or a drive's is a name too (`view`)."""
    if not isinstance(text, str) or not text or text != text.strip() or CONTROL.search(text):
        return None
    anchor = PureWindowsPath(text).anchor
    whole = (
        bool(re.fullmatch(r"[A-Za-z]:\\", anchor))
        if sys.platform == "win32"
        else (anchor == "\\" and text.startswith("/"))
    )
    rest = text[len(anchor) :] if anchor else UP.sub("", text)
    if (anchor and not whole) or (_odd_path(rest) if rest else not folder):
        return None
    return str(Path(root, text))


def _subjects(request: dict, root: Path) -> list[str]:
    """What a permission request of Copilot's names, as `_permit` clears it once its hook's
    request was answered yes (protocol 4): its command as sent, the folder it says it runs in and
    each address it may reach (which its hook's never names), or each file it reads or writes,
    whole (in one case, where its system's names are). [] where it names nothing of those, or a
    share or a device (`far_or_device`: never resolved, a share would be dialled)."""
    kind = request.get("kind")
    word, named, paths = "write", [], list[object]()
    if kind == "shell":
        command, where = request.get("fullCommandText"), request.get("resolvedWorkingDirectory")
        if not isinstance(command, str) or not command:
            return []
        # shortcut: 1.0.129 sends its hook's request alone, which names no address: one its command
        # does not say is not known; read it there once a Copilot names it.
        urls = [str(_dict(one).get("url")) for one in request.get("possibleUrls") or []]
        word, named = "cwd", [f"shell {command}", *(f"url {url}" for url in urls)]
        paths = [where] if where else []
    elif kind == "read":
        word, paths = "read", [request.get("path")]
    elif kind == "write":
        paths = [
            request.get("fileName"),
            *([request["resolvedPath"]] if request.get("resolvedPath") else []),
            *_diff_paths(request.get("diff")),
            *(
                _dict(side).get("path")
                for edit in request.get("fileEdits") or []
                for side in (_dict(edit).get("before"), _dict(edit).get("after"))
                if side
            ),
        ]
    elif kind == "patch":
        changes = _tool_patch(str(request.get("patch")), str(root))
        paths = [path for path, _how, _diff in _files(changes)] if changes else []
    else:
        return []
    if not all(isinstance(path, str) and path and not far_or_device(path) for path in paths):
        return []
    try:
        return named + [
            f"{word} " + os.path.normcase(str(Path(root, str(path)).resolve())) for path in paths
        ]
    except (OSError, ValueError):
        return []


def _exit_code(said: str, data: dict) -> int | None:
    """A shell call's exit code: its completion's shellExecution (protocol 4 types it), or else
    its output's trailer (EXIT_CODE), which a command can print itself."""
    told = _dict(data.get("shellExecution")).get("exitCode")
    if type(told) is int:
        return told
    code = EXIT_CODE.search(said)
    return int(code[1]) if code else None


def _moved_aside(said: str) -> re.Match[str] | None:
    """The notice `MOVED` reads, where `said` ends with it: whole, or cut off (then in the words of
    the live runs', `MOVED_CUT`, as far as it goes). Found from the end, in one pass: `said` is a
    command's own output, any characters, any length."""
    line = said.rstrip()
    found = MOVED.match(line, max(line.rfind("<command with shellId: "), 0))
    if found is None or found[2]:
        return found if found and found.end() == len(line) else None
    rest = line[found.end() :]
    return found if MOVED_CUT.startswith(rest) or rest.startswith(MOVED_CUT) else None


def _ran(
    call_id: str, given: dict, said: str, data: dict, unasked: bool, moved: dict[str, str]
) -> dict:
    """A shell call of Copilot's as its tool returned. One moved to the background (`MOVED`), or
    started there (`STARTED_ASIDE`), goes on: its shell is kept in `moved`, for `_read_to_end`.
    Never one with an exit code: that line is then only what the command printed."""
    code = _exit_code(said, data)
    if code is None and (aside := _moved_aside(said)):
        moved[aside[1]] = call_id
        why = MOVED_WHY if MOVED_FOR in said[aside.start() :] else ""
        said, status = said[: aside.start()] + MOVED_SAID.format(why=why), "background"
    elif code is None and (aside := STARTED_ASIDE.fullmatch(said.strip())):
        moved[aside[1]] = call_id
        said, status = STARTED_SAID, "background"
    else:
        # Its shell ends what it ran with the code (EXIT_CODE): one it ran to its end with none
        # did not end as it should, and is no success on record. One still running - started
        # detached, or past its first wait, its shell id said without "completed" - is not known
        # yet, so not failed.
        # shortcut: an async one that says no `STARTED_ASIDE`, a detached one and "still running"
        # are read off the SDK's `mode` and a bare `<shellId: N` trailer, not measured; measure
        # them live.
        running = (
            given.get("mode") == "async"
            or bool(given.get("detach"))
            or (code is None and STILL_RUNNING_SHELL.search(said) is not None)
        )
        failed = data.get("success") is False or (code is None and not running)
        status = "failed" if failed else "completed"
    return {
        "type": "item.completed",
        "item": {
            "type": "command_execution",
            "id": call_id,
            "command": str(given.get("command") or ""),
            "aggregated_output": EXIT_CODE.sub("", said),
            "exit_code": code,
            "status": status,
            "unasked": unasked,
        },
    }


def _read_to_end(name: str, given: dict, said: str, moved: dict[str, str]) -> list[dict]:
    """The end of a command Copilot has in the background (`_ran`), where this is its read of that
    shell and says its exit code; [] for anything else. (A program that prints such a line itself
    ends no row: a read of a shell still at work ends with Copilot's own "<command with shellId: 0
    is still running after 5 seconds. ...>", after all it printed - measured, 25 Dec 2026.)"""
    shell, end = str(given.get("shellId", "")), EXIT_CODE.search(said)
    if name not in COPILOT_FOLLOWS or shell not in moved or end is None:
        return []
    if not end[0].startswith(f"<shellId: {shell} "):
        return []
    return [
        {
            "type": "item.completed",
            "item": {
                "type": "command_execution",
                "id": moved.pop(shell),
                "aggregated_output": EXIT_CODE.sub("", said),
                "exit_code": int(end[1]),
                "status": "completed",
            },
        }
    ]


def _written(name: str, call_id: str, given: object, failed: bool, unasked: bool) -> dict:
    """A file tool of Copilot's as it ended, on record as the change it is. {} where it is no file
    tool or its create or edit failed. For its own apply_patch: each file its patch's text names,
    by the ids its files were asked under (`_permit`); declined, those approved are closed."""
    if name in COPILOT_WRITES and not failed:
        path, how = _dict(given).get("path"), "add" if name == "create" else "update"
        return {
            "type": "item.completed",
            "item": {
                "type": "file_change",
                "id": call_id,
                "changes": [{"path": path, "kind": how, "said": given}],
                "unasked": [str(path)] if unasked and path else [],
            },
        }
    if name != COPILOT_PATCH or not isinstance(given, str):
        return {}
    # By the read its files were asked by (`_tool_patch`: a moved file's two ids too); one not
    # read so was asked by its fileEdits, and is named by its headers' lines.
    changes = _tool_patch(given, ".")
    named = (
        _files(changes)
        if changes
        else [
            (header[2].strip(), header[1].lower(), None)
            for header in (PATCH_FILE.fullmatch(line) for line in given.split("\n"))
            if header
        ]
    )
    return {
        "type": "item.completed",
        "item": {
            "type": "file_change",
            "id": call_id,
            "declined": failed,
            "status": "failed" if failed else "completed",
            "changes": [{"path": path, "kind": how, "said": said} for path, how, said in named],
            "parts": [f"{call_id}:{n}" for n in range(len(named))],
            "unasked": [path for path, _how, _said in named] if unasked else [],
        },
    }


def _diff_paths(diff: object) -> list[str]:
    """The paths a diff's own headers name ("--- a/x", "+++ b/x"; not /dev/null)."""
    found = []
    for line in str(diff or "").splitlines():
        if line.startswith(("--- ", "+++ ")):
            path = line[4:].split("\t")[0].strip()
            if path != "/dev/null":
                found.append(path[2:] if path[:2] in ("a/", "b/") else path)
    return found


def _all_named(root: Path, named: str, paths: list[str]) -> bool:
    """Whether every path is the file a write names: the same file, or (a diff's header,
    from the folder it works in) one its path ends with. Never where one is a share or a device."""
    if any(map(far_or_device, [named, *paths])):
        return False  # (never resolved: a share would be dialled)
    target = Path(root, named).resolve()
    whole = "/" + target.as_posix().casefold()
    return all(
        Path(root, one).resolve() == target
        or whole.endswith("/" + one.replace("\\", "/").casefold().lstrip("/"))
        for one in paths
    )


class CopilotNativeClient(CodexNativeClient):
    """GitHub Copilot CLI working natively, on the user's GitHub account or a model server of their
    own: its own file and shell tools in the project folder (a sub-agent: its worktree). It runs
    headless in its own permission mode (`app.llm.copilot_own`): its own check decides on each step,
    KOLONİ holds it to its code limits alone (`AgentRunner._approve`) and writes down what its
    events say it did."""

    command = "copilot"
    label = "GitHub Copilot CLI"
    asks = True
    looks_by_running = False  # it has a view tool of its own
    own_copy = True  # (real CLI, 13 Dec 2026: works there; its apply_patch out declined)
    check_reads_user = True  # (its check reads the user's messages alone: `_answer_steered`)
    # Read-only it is given only its view tool; its commands have no read-only
    # sandbox here, so a role that runs them is not had read-only.
    read_only_commands = False
    # Its levels, sent as the session's are (`CopilotSessionClient`): `_leveled` puts
    # --reasoning-effort first on the headless server's line (`run_native`).
    # shortcut: native effort sent as the CLI flag, not measured in a native run (whether the
    # headless server holds it for the sessions it makes, or session.create has a field of
    # its own); measure with one cheap call.
    efforts = CopilotSessionClient.efforts
    effort_flag = CopilotSessionClient.effort_flag
    effort_words = CopilotSessionClient.effort_words
    own_web = False  # no web tool of its own given: KOLONİ's are bridged (`NativeMixin`)
    # Seen live: it sent its patch as a command (`git apply`), refused, and gave up the
    # change. Its own file tools are file cards - create and edit, or apply_patch on models that
    # have no others; KOLONİ's write tools it has only read-only.
    rules = NATIVE_RULES + (
        "\n\nTo change a file, use your own file tool: create and edit, or apply_patch where that "
        "is yours (KOLONİ's write_file / edit_file where you have them), not a patch run as a "
        "shell command (git apply, a patch piped into apply_patch in the shell)."
    )

    def __init__(
        self,
        executable=None,
        model=None,
        timeout: float = 900.0,
        *,
        base_url=None,
        api_key=None,
        options=None,
        context=None,
        routing=None,
        sessions: Path | None = None,
        provider: str | None = None,
        **more,
    ):
        super().__init__(executable, model, timeout, **more)
        # The session client knows how Copilot is started, what it is told about the model server
        # and where its sessions are kept; natively only its tools differ.
        self._session = CopilotSessionClient(
            executable,
            model,
            timeout,
            base_url=base_url,
            api_key=api_key,
            options=options,
            context=context,
            routing=routing,
            sessions=sessions,
            provider=provider,
            **more,
        )
        # Its `auto` takes no level, as the session's (`level_in_name`).
        self.efforts, self.level_named = self._session.efforts, self._session.level_named

    def talker(self) -> CliStepClient:
        """Its session client, with KOLONİ's tools only: for a discussion, or to run the old way."""
        return self._session  # in a discussion: KOLONİ's reading tools only

    @property
    def resumes(self) -> bool:
        """Whether its session is kept for the agent's next turn in the topic to go on in. That is
        where it is given a folder of KOLONİ's for them (`app.llm.providers.Providers._build`).
        Measured on 1.0.114: session.resume in a new process remembers, takes this turn's tools,
        leave and MCP server anew, and its session is in its COPILOT_HOME alone.
        shortcut: measured on GitHub's plan; on a model server of the user's own not."""
        return self._session.resumes

    def _under(
        self,
        model_id: str,
        root: str,
        withheld: tuple[str, ...],
        linked: tuple[str, ...],
        also: tuple[str, ...],
        level: str | None,
    ) -> str:
        """What its session is started under (as `ClaudeNativeClient._under`): where its model
        comes from, the model and its tier, the folder it works in, its permission level and
        what is withheld - another of any starts a new session; and the provider it is of.
        shortcut: going on in another workingDirectory (a new copy) is not measured, so it never
        does. Nor is its sign-in: another token on the same provider goes on in the session,
        which is in KOLONİ's home, not the account's."""
        session = self._session
        return hashlib.sha256(
            json.dumps(
                [
                    # (0.2.1: one made before was given a sandbox, which session.resume keeps -
                    # measured on 1.0.129: never gone on in, a new one is made once)
                    "copilot, no sandbox",
                    session._provider,
                    session._base_url,
                    self._model,
                    model_id,
                    session._routing,
                    session._context,
                    root,
                    sorted(withheld),
                    list(linked),
                    list(also),
                    level,
                ]
            ).encode()
        ).hexdigest()

    async def _status(self) -> dict:
        """Its own `status.get` ({version, protocolVersion}) as KOLONİ runs it, started as a run
        starts it. {} where it does not say. In KOLONİ's empty COPILOT_HOME it runs its own
        package (status.get "1.0.105", 20 Nov 2026), while a plain `copilot --version` names the
        one Copilot updated itself to in the user's home (1.0.107 then), which KOLONİ never runs.
        shortcut: one more Copilot started before each native run (`app.llm.cli_surface.checked`),
        as `--version` was; keep the answer by its program file if that start is ever felt."""
        from app.llm.limits import _copilot_asked  # (it imports this module)

        with contextlib.suppress(Exception):
            told = await _copilot_asked(self, ("status.get",), "its version", VERSION_SECONDS)
            return _dict(told[0])
        return {}

    async def _version(self) -> str:
        """Its version as KOLONİ runs it (`_status`); not known if it does not say."""
        said = (await self._status()).get("version")
        return said.strip() if isinstance(said, str) and said.strip() else "(version not known)"

    def _leveled(self, arguments: list[str], effort: str | None) -> list[str]:
        return self._session._leveled(arguments, effort)

    def _command(self) -> tuple[list[str], bool]:
        return self._session._command()

    def _inherited(self, pass_env: str | None = None) -> dict[str, str]:
        return self._session._inherited(pass_env)

    def _hide(self, text: str) -> str:
        return self._session._hide(text)

    def _native_env(self, workdir: Path) -> dict[str, str]:
        # Copilot keeps its session state in its home (session.create's workspacePath,
        # `session-state`): KOLONİ's empty one, removed after the turn - or, where its session is
        # kept, that session's own home (`_kept_turn`), never read by KOLONİ.
        return self._session._session_env(workdir)

    def _native_arguments(
        self,
        root: Path,
        bridge_config: Path,
        withheld: tuple[str, ...] = (),
        linked: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
    ) -> list[str]:
        # Before --headless what holds for the whole server, as the SDK starts it; its
        # folder, model, KOLONİ's MCP server and the folders it also works in go in
        # session.create (`_converse`). No --allow-all-tools: it asks about each one.
        # shortcut: that these flags still hold headless is not measured; check that no
        # builtin MCP server and no custom instructions are loaded.
        secret = [
            one
            for one in self._session._account_arguments()
            if one.startswith("--secret-env-vars=")
        ]
        # shortcut: that a headless server takes --context for the sessions it makes (its
        # model goes in session.create) is not measured, nor whether session.create has a
        # field of its own for it; measure it live before trusting the long tier natively.
        return [
            "--disable-builtin-mcps",
            "--no-custom-instructions",
            *secret,
            *self._session.context_arguments(),
            *HEADLESS,
        ]

    def _translator(  # noqa: C901
        self,
        asked: set[str] | frozenset[str] = frozenset(),
        ours: dict[str, str] | None = None,
    ) -> Callable[[dict], list[dict]]:
        """Its events as `-p` printed them, as the events read by `_heard`.
        `asked`: the tool calls it asked KOLONİ about; one of the rest that ran is `unasked`.
        `ours`: its calls of KOLONİ's own tools, by id, under the name their start said
        (`_kolonis`)."""
        using: dict[str, dict] = {}  # tool call id -> what was started
        moved: dict[str, str] = {}  # its shell id -> the call of the command moved aside (MOVED)
        ours = {} if ours is None else ours

        def translate(event: dict) -> list[dict]:
            kind, data = event.get("type"), _dict(event.get("data"))
            if kind in ("model.call_start", "session.auto_mode_resolved"):
                return self._session._translate(event)  # (the model it picks under auto, and why)
            if kind == "assistant.message":
                text = str(data.get("content") or "")
                return (
                    [{"type": "item.completed", "item": {"type": "agent_message", "text": text}}]
                    if text
                    else []
                )
            if kind == "tool.execution_start":
                call_id = str(data.get("toolCallId") or "")
                if data.get("mcpServerName") == SERVER:
                    ours[call_id] = str(data.get("toolName"))  # (`_kolonis`)
                    return [
                        {
                            "type": "item.completed",
                            "item": {"type": "mcp_tool_call", "server": SERVER},
                        }
                    ]
                using[call_id] = data
                # A command is on record from when it is asked about (`_approve`), as Codex's.
                return [{"type": "busy", "id": call_id, "on": True}]
            if kind == "tool.execution_complete":
                call_id = str(data.get("toolCallId") or "")
                started = using.pop(call_id, None)
                if started is None:
                    return []
                name, given = str(started.get("toolName")), _dict(started.get("arguments"))
                said = str(_dict(data.get("result")).get("content") or "")
                failed = data.get("success") is False
                if failed and not said:
                    said = str(_dict(data.get("error")).get("message") or "")
                unasked = call_id not in asked and name not in COPILOT_QUIET
                done = [{"type": "busy", "id": call_id, "on": False}]
                done += _read_to_end(name, given, said, moved)
                if name in COPILOT_RUNS:
                    return [*done, _ran(call_id, given, said, data, unasked, moved)]
                if wrote := _written(name, call_id, started.get("arguments"), failed, unasked):
                    return [*done, wrote]
                return [
                    *done,
                    {
                        "type": "item.completed",
                        "item": {
                            "type": "mcp_tool_call",
                            "id": call_id,
                            "server": "copilot",
                            "tool": name,
                            "arguments": given,
                            "status": "failed" if failed else "completed",
                            "error": {"message": said} if failed else None,
                            "unasked": unasked,
                            "result": {"content": [{"type": "text", "text": said}]},
                        },
                    },
                ]
            if kind == "session.error":
                return [
                    {
                        "type": "error",
                        "message": self._hide(str(copilot_error(data) or "it failed")),  # pyrefly: ignore[unnecessary-type-conversion]  # (Copilot's JSON)
                    }
                ]
            return []

        return translate

    async def _converse(  # noqa: C901
        self,
        argv,
        shim,
        prompt,
        root: Path,
        server: ToolServer,
        on_text,
        on_item: OnItem,
        env: dict[str, str],
        call_tool: CallTool,
        also: tuple[str, ...],
        effort: str | None,
        bridge_config: Path | None = None,
        on_live: OnLive | None = None,  # (its door while its turn runs: `steer`)
        read_only: bool = False,
        no_shell: bool = False,  # (read-only its shell is not among availableTools at all)
        resume: str | None = None,
        keep: bool = False,  # (Codex's: a session of Copilot's is kept by its home, `_kept_turn`)
        asks: codex_own.Thread = codex_own.SESSION,  # (Codex's, and `temp`)
        temp: Path | None = None,
        inside: dict[str, dict] | None = None,  # (roles as agents of its own: `OwnAgents`)
        mode: str = copilot_own.ASSISTED,  # (its own permission mode: its level's)
    ) -> SessionResult:
        """Copilot headless for one turn, started and ended as Codex's app-server is.
        See `CodexNativeClient._converse`. It is one session that asks before it acts
        (requestPermission, KOLONİ's hook), the prompt as its one message, each permission request
        answered by KOLONİ's limits (`_permit`), then by its own check (`copilot_own.Step`), and its
        events read as `-p`'s were. One that cannot be started asking first - its start, ping or
        session refused, another protocol, or no answer -, or that is not in the `mode` asked
        (`copilot_own.Running.start`), is stopped before its prompt is sent.
        `resume`: the kept session it goes on in (`_kept_turn`), given all session.create would be;
        NotResumed where it does not. Its result names its session, to be gone on in, and the window
        it says it is held to."""
        try:
            process, job = await self._start(argv, shim, root, env)
        except OSError as exc:
            raise OwnStop(f"{self.label} could not be started: {exc.strerror or exc}") from None
        stdin, stdout, errors = process.stdin, process.stdout, process.stderr
        assert stdin is not None and stdout is not None and errors is not None  # all piped
        stderr = asyncio.ensure_future(complaints(errors, (server.key,)))
        loop = asyncio.get_running_loop()
        replies: dict[int, asyncio.Future] = {}  # the ids of KOLONİ's requests -> answers
        permits: set[int] = set()  # the ids of KOLONİ's answers to its permission requests
        numbers = iter(range(1, 10**9))
        asked: set[str] = set()  # the tool calls it asked about
        own = OwnAgents(asked)  # (its own sub-agents, KOLONİ's roles)
        answered: set[tuple[str, str]] = set()  # (tool call, kind) already answered
        ours: dict[str, str] = {}  # its calls of KOLONİ's own tools, by id (`_kolonis`)
        translate = own.translator(self._translator(asked, ours), ours)
        names: dict[str, str] = {}  # its tool calls' names, by id
        rooted: set[str] = set()  # its commands KOLONİ's hook put in the project
        session: str | None = None
        answering: set[asyncio.Future] = set()
        writing = asyncio.Lock()
        heard = time.monotonic()
        busy: set[str] = set()  # its tools at work, and its requests KOLONİ is answering
        # What `read` heard, for `keep`: (kind, item); a future to settle once all before it is on
        # record; None at the end.
        records: asyncio.Queue[tuple[str, dict] | asyncio.Future | None] = asyncio.Queue()
        reported: str | None = None  # the model it says it is using
        picked_why: str | None = None  # why Copilot's auto picked it, where it said so
        usage: dict | None = None  # its last session.usage_checkpoint
        window: int | None = None  # the window its session says it is held to
        # How large its session is: its usage_info's last word, else its last model call's.
        size: dict[str, int | None] = {"info": None, "call": None}
        not_resumed: str | None = None  # why it did not go on in the session `resume` names
        failure: str | None = None
        unasked: str | None = None  # why it could not be started asking first
        broke: BaseException | None = None  # what answering a request of its own ended in
        started = False  # its session is made
        sent = False  # its prompt is on its way: an idle now ends its turn
        idle = False  # its turn ended

        def end_now() -> None:
            if job:
                job.terminate()
            with contextlib.suppress(ProcessLookupError):
                process.kill()

        server.on_end = end_now

        async def send(message: dict) -> None:
            body = json.dumps({"jsonrpc": "2.0", **message}).encode("utf-8")
            async with writing:
                stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
                await stdin.drain()

        async def ask(method: str, params: dict, number: int = 0) -> tuple[dict, str | None]:
            """What it answered, and why it said no (None: it did not). `number`: its id."""
            number = number or next(numbers)
            replies[number] = loop.create_future()
            await send({"id": number, "method": method, "params": params})
            told = await replies[number]
            if "result" in told:
                return _dict(told["result"]), None
            error = told.get("error")
            return {}, _reason(self._hide(str(_dict(error).get("message") or error)))

        running = copilot_own.Running(mode, ask)
        # KOLONİ's tools this run gave it: its tool server's, never kept on the client, which every
        # run shares (live: a sub-agent started, and the Orchestrator's own were then refused).
        offered = [COPILOT_PREFIX + tool["name"] for tool in server.describe()]

        def kolonis(call: str, name: object) -> bool:
            """Whether a call is of a KOLONİ tool given to this run: by its exact name, and by its
            start where that was read (its hook may come before it: 1.0.129). Never a sub-agent's of
            its own."""
            return (
                name in offered
                and bool(call)
                and call not in own.hooks
                and (call not in names or _kolonis(ours, call, name))
            )

        async def answer(data: dict, step: copilot_own.Step, kept: asyncio.Future) -> None:
            nonlocal heard, broke
            request_id = str(data.get("requestId") or "")
            request = _dict(data.get("permissionRequest"))
            # shortcut: a request that names no tool call is told by its own id, and its
            # record does not join its tool's; check live that toolCallId is always there.
            use_id = str(request.get("toolCallId") or request_id)
            key = f"asked {request_id}"
            busy.add(key)
            try:
                await kept  # (what it did before it asked is on record first, as it was heard)
                told, asking = own.held(data, on_item, step.ask)  # (a sub-agent's: its task's)
                if use_id in own.refused:  # (a second request of a call refused: never let by)
                    result = {"kind": "reject", "feedback": copilot_own.REFUSED_AGAIN}
                else:
                    result = await own.gate(data, request, use_id, on_item)
                if result is None and (
                    request.get("kind") == "mcp"
                    and request.get("serverName") == SERVER
                    or request.get("kind") == "hook"
                    and kolonis(use_id, request.get("toolName"))
                ):
                    result = APPROVE_ONCE  # (held to KOLONİ's rules where it runs)
                else:
                    result = result or await self._permit(
                        request, use_id, root, asked, answered, told, asking, use_id in rooted
                    )
                    if result == APPROVE_ONCE:
                        result = await step.answer(told, own)
                if result["kind"] == "reject":
                    busy.discard(use_id)  # it may never say a rejected tool is done
                # (Its answer is not waited for: one that refuses KOLONİ's ends the run, `read`.)
                number = next(numbers)
                permits.add(number)
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    await send(
                        {
                            "id": number,
                            "method": "session.permissions.handlePendingPermissionRequest",
                            "params": {
                                "sessionId": session,
                                "requestId": request_id,
                                "result": result,
                            },
                        }
                    )
            except Exception as exc:  # a stop of KOLONİ's own, or a bug: its work ends here
                broke = broke or exc
                end_now()
            finally:
                busy.discard(key)
                heard = time.monotonic()

        async def keep() -> None:
            """What `read` heard, put on record in its order, apart from reading: a hook of its
            own is never left unread behind a slow record (a look over a large project) - 1.0.114
            lets a tool run whose preToolUse hook does not answer in time. One that fails ends
            the run, as one in `read` did."""
            nonlocal broke
            said = False
            while (told := await records.get()) is not None:
                if isinstance(told, asyncio.Future):
                    if not told.done():
                        told.set_result(None)
                    continue
                try:
                    said = await self._heard(told[0], told[1], said, busy, on_text, on_item)
                except Exception as exc:  # a stop of KOLONİ's own, or a bug: its work ends here
                    broke = broke or exc
                    end_now()
                    return

        async def read() -> None:  # noqa: C901
            nonlocal heard, reported, usage, failure, idle, broke, picked_why, window
            try:
                while (message := await _framed(stdout)) is not None:
                    heard = time.monotonic()
                    method, params = message.get("method"), own.hooked(_dict(message.get("params")))
                    if method is None:  # an answer to a request of KOLONİ's
                        number = message.get("id")
                        future = replies.get(number) if isinstance(number, int) else None
                        deliveries.answered(number, message)  # (a steer's, now)
                        if future is not None and not future.done():
                            future.set_result(message)
                        elif "error" in message or (
                            number in permits
                            and _dict(message.get("result")).get("success") is False
                        ):
                            # It did not take KOLONİ's answer: what it does next is not known.
                            error = _dict(message.get("error")).get("message") or "success false"
                            failure = failure or _reason(
                                self._hide(f"it did not take KOLONİ's answer: {error}")
                            )
                            end_now()
                        continue
                    if "id" in message and method == "hooks.invoke":
                        # KOLONİ's hook, answered at once (any session's).
                        given = _dict(params.get("input"))
                        call = str(given.get("toolCallId") or "")
                        said = _hook_answer(params, root, kolonis(call, given.get("toolName")))
                        # (not applied to a sub-agent's: `OwnAgents`)
                        if "modifiedArgs" in _dict(said.get("output")) and call not in own.hooks:
                            rooted.add(call)
                        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                            await send({"id": message["id"], "result": said})
                        continue
                    if "id" in message:  # a request of its own: declined, never left waiting
                        records.put_nowait(
                            (
                                "item.completed",
                                {
                                    "type": "mcp_tool_call",
                                    "server": "copilot",
                                    "tool": str(method),
                                    "arguments": {},
                                    "status": "declined",
                                    "error": {
                                        "message": (
                                            f"KOLONİ declined this request of {self.label}'s"
                                        )
                                    },
                                },
                            )
                        )
                        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                            await send(
                                {
                                    "id": message["id"],
                                    "error": {
                                        "code": -32601,
                                        "message": "KOLONİ declines this request",
                                    },
                                }
                            )
                        continue
                    # Only its session's events are kept (never an answer: session.create's names
                    # where its home is); its own sub-agents' come in it (`OwnAgents`).
                    # shortcut: a resumed one's only from its prompt on - whether session.resume
                    # replays its earlier events is not measured; none of them is this turn's.
                    if (
                        method != "session.event"
                        or (session and params.get("sessionId") != session)
                        or (resume and not sent)
                    ):
                        continue
                    event = _dict(params.get("event"))
                    feed("stdout", json.dumps(event, ensure_ascii=False), (server.key,))
                    kind = event.get("type")
                    if own.apart(event):  # (a sub-agent's words, usage, idle: not its Lead's)
                        continue
                    if kind == "session.usage_checkpoint":
                        # Measured on 1.0.103 `-p` (5 Nov 2026) and headless on 1.0.114 (23 Nov):
                        # the session's total so far, a resumed one counted on - so the last one
                        # stands, never summed; a kept session's turn is that less what it had
                        # spent before (`_keep`).
                        # shortcut: on a model server of the user's own not measured; with none
                        # its tokens stay unknown.
                        usage = _dict(event.get("data"))
                        continue
                    if kind in ("session.usage_info", "assistant.usage"):
                        window = _sized(_dict(event.get("data")), kind, size) or window
                        filled = _filled(size["info"] or size["call"], window)
                        if filled:  # (how full it is, while it works)
                            await on_item("live", filled)
                        continue
                    if kind == "session.compaction_complete":  # (said on the agent's record)
                        compacted = copilot_compacted(_dict(event.get("data")), self._hide)
                        records.put_nowait(("item.completed", compacted))
                        continue
                    if kind == "permission.requested":
                        data = {**_dict(event.get("data")), "agentId": event.get("agentId")}
                        if data.get("resolvedByHook"):
                            # KOLONİ gives it no hooks: one of its own decided, unasked.
                            broke = broke or OwnStop(
                                f"a hook of Copilot's own answered a permission request of "
                                f"{self.label}'s, not KOLONİ: the run was stopped"
                            )
                            end_now()
                            return
                        kept = loop.create_future()
                        records.put_nowait(kept)
                        # (its mode as this request was read: `Step`)
                        request = _dict(data.get("permissionRequest"))
                        use_id = str(request.get("toolCallId") or data.get("requestId") or "")
                        step = copilot_own.Step(running, data, use_id, call_tool)
                        task = asyncio.ensure_future(answer(data, step, kept))
                        answering.add(task)
                        task.add_done_callback(answering.discard)
                        continue
                    if kind == "user.message":  # (one steered in, taken into its work)
                        deliveries.took(key=_dict(event.get("data")).get("messageId"))
                    if kind == "session.idle" and sent:
                        if _dict(event.get("data")).get("aborted"):
                            failure = failure or "its turn was aborted"
                        idle = True
                        return  # it has finished; whatever lingers is ended below
                    data = _dict(event.get("data"))
                    call = str(data.get("toolCallId") or "")
                    if kind == "tool.execution_start":
                        names[call] = str(data.get("toolName"))
                    # It fails closed: a tool of its own that ran, KOLONİ not asked past
                    # its hook (a shell that said its exit code ran, whatever its success says),
                    # is on record so - and stops the turn.
                    past = (
                        kind == "tool.execution_complete"
                        and (
                            call not in asked
                            and not _kolonis(ours, call, names.get(call))
                            and names.get(call) not in COPILOT_QUIET
                        )
                        and (
                            data.get("success") is not False
                            or isinstance(data.get("shellExecution"), dict)
                        )
                    )
                    for told in map(running.told, translate(event)):
                        if told["type"] == "model":
                            picked_why = why_picked(told, reported, picked_why)
                            reported = str(told.get("model") or "") or reported
                        elif told["type"] == "error":
                            failure = _reason(str(told["message"]))
                        elif told["type"] == "busy":
                            (busy.add if told["on"] else busy.discard)(str(told["id"]))
                        else:
                            records.put_nowait((told["type"], told["item"]))
                    if past:
                        broke = broke or OwnStop(
                            f"{self.label} ran a tool of its own without KOLONİ being asked, "
                            "past KOLONİ's hook; the run was stopped"
                        )
                        end_now()
                        return
                    if server.ended:
                        return
                await process.wait()
            finally:
                deliveries.over()  # (a steer it did not answer is unknown, not refused)
                for future in replies.values():  # nothing more will answer them
                    if not future.done():
                        future.set_result({"error": {"message": "it ended"}})

        async def said_quota() -> None:
            """What is left of its plan, asked of this Copilot once its turn is over (no
            turn, no other process): QUOTA_SECONDS at most, never the run's failure. Read
            here, `read` having ended at its idle; whose account it is goes unkept.
            shortcut: measured only alone after a ping (1.0.91/1.0.103), not after a turn;
            check live that it answers there, and widen QUOTA_SECONDS if it is slower."""
            number = next(numbers)
            try:
                async with asyncio.timeout(QUOTA_SECONDS):
                    await send({"id": number, "method": "account.getQuota", "params": {}})
                    while (told := await _framed(stdout)) is not None:
                        if told.get("id") == number and "method" not in told:
                            if "result" in told and self.on_limits:
                                self.on_limits(
                                    {"quotaSnapshots": _dict(told["result"]).get("quotaSnapshots")}
                                )
                            return
            except Exception as exc:  # (TimeoutError among them) keeping it never breaks the run
                log.warning("Copilot's quota was not read: %s", type(exc).__name__)

        async def going_on(given: dict) -> tuple[dict, str | None]:
            """session.resume of the session `resume` names, given all session.create would be;
            why it did not go on in that one (None: it did).
            Measured on 1.0.114: it takes all session.create does, this turn's own tools, leave and
            KOLONİ's MCP server among them. And live through this client (24
            Nov 2026): the same id and home went on, it remembered, and no event of earlier turns
            came again. Any refusal starts anew (`_kept_turn`)."""
            made, no = await ask("session.resume", {**given, "sessionId": resume})
            said = made.get("sessionId")
            if no is None and isinstance(said, str) and said != resume:
                no = "it went on in another session than the one asked"
            return made, no

        door = on_live or (lambda _door: None)  # (`steer` while its turn runs)
        deliveries = Deliveries()  # (what is steered into it, till each is settled)

        async def steer(text: str) -> Delivery:
            """Send `text` into its running work, `mode` "immediate" as its own client sends it
            (measured 27 Nov 2026, 1.0.114: taken in that work; with none, after its turn) -
            taken where its user.message names the id it answered with before its idle
            (`steer_asked`). Never an error that ends the run."""
            number = next(numbers)
            asked = {"sessionId": session, "prompt": text, "mode": "immediate"}
            request = ask("session.send", asked, number)
            return await steer_asked(deliveries, text, request, number, STEER_SECONDS, "messageId")

        async def talk() -> None:
            nonlocal unasked, started, failure, session, sent, not_resumed
            reading = asyncio.ensure_future(read())
            try:
                pong, no = await ask("ping", {})
                protocol = pong.get("protocolVersion")
                if no is None and (type(protocol) is not int or protocol not in PROTOCOLS):
                    no = f"it speaks protocol {str(protocol)[:20]}, not one KOLONİ knows"
                if no is None:
                    running.speaks(protocol)
                if no is None:
                    flat = self._session_fields(root, bridge_config, read_only, offered)
                    given = own.given(copilot_own.grouped(flat), inside)
                    if resume is None:
                        made, no = await ask("session.create", given)
                    else:
                        made, not_resumed = await going_on(given)
                        if not_resumed is not None:
                            return
                    said = made.get("sessionId")
                    session = said if isinstance(said, str) else resume
                    no = no or (None if session else "it named no session")
                if no is not None:
                    if not reading.done():  # (one that ended says so below)
                        unasked = no
                    return
                await running.start(session)
                started = sent = True
                _, no = await ask("session.send", {"sessionId": session, "prompt": prompt})
                if no is not None:
                    failure = failure or no
                    return
                door(steer)
                await reading
                if idle and self.on_limits and not server.ended:
                    await said_quota()
            except (BrokenPipeError, ConnectionResetError):
                return  # it is gone: how it ended is said below
            finally:
                door(None)
                reading.cancel()
                with contextlib.suppress(BaseException):
                    await asyncio.shield(asyncio.wait({reading}, timeout=2))

        # shortcut: from here on as Codex's `_converse`, line for line; merge the two into
        # one loop when agy converses the same way.
        keeping = asyncio.ensure_future(keep())
        talking = asyncio.ensure_future(talk())
        try:
            # The limit is on silence, as for Codex; not a word before its session is made
            # is a Copilot that could not be asked first.
            gone = Exited(process, job)
            while not talking.done():
                await asyncio.wait({talking}, timeout=min(1.0, self._timeout / 4))
                quiet = time.monotonic() - max(heard, server.last_reply)
                working = server.in_flight > 0 or bool(busy)
                if not talking.done() and await gone():
                    break  # (said as it ended, `_session_result`)
                if not talking.done() and not working and quiet > self._timeout:
                    if not started:
                        unasked = f"it did not answer for {self._timeout:g} seconds"
                        break
                    raise ModelUnavailable(
                        f"{self.label} sent nothing for {self._timeout:g} seconds"
                    )
            if talking.done():
                try:
                    talking.result()
                except ValueError as exc:  # (`_framed`: what was wrong with the frame)
                    raise ModelUnavailable(
                        f"{self.label} sent what KOLONİ cannot read: {exc}"
                    ) from None
        finally:
            deliveries.over()  # (what it did not show taken by now is unknown)
            for task in (talking, *answering):
                task.cancel()
            with contextlib.suppress(BaseException):
                await asyncio.shield(asyncio.wait({talking, *answering}, timeout=2))
            await self._end(process, job)
            records.put_nowait(None)  # (all it was heard to do is on record before its end)
            with contextlib.suppress(BaseException):
                await asyncio.shield(asyncio.wait({keeping}, timeout=RECORD_SECONDS))
            if not keeping.done():
                keeping.cancel()
                broke = broke or ModelUnavailable(
                    f"{self.label}'s answer ended, but KOLONİ could not put all it did on record "
                    f"in {RECORD_SECONDS:g} seconds"
                )
            complaint = b""
            with contextlib.suppress(Exception):
                complaint = await asyncio.wait_for(asyncio.shield(stderr), 2)
            stderr.cancel()
        if not_resumed is not None and broke is None and not server.ended:
            raise NotResumed(not_resumed)
        result = await self._session_result(
            broke, server, unasked, failure, idle, complaint, process, reported, usage, picked_why
        )
        return replace(
            own.with_calls(result),  # (its own sub-agents' spend: `OwnAgents.with_calls`)
            session={"id": session} if session else None,
            context_window=window,
        )

    def _session_fields(
        self, root: Path, bridge_config: Path | None, read_only: bool, offered: list[str]
    ) -> dict:
        """What its session is made with, or goes on in, flat (`copilot_own.grouped`): its folder,
        its model, its tools and KOLONİ's (`offered`), and nothing of the repository's own."""
        return {
            "workingDirectory": str(root),
            "requestPermission": True,  # every tool of its own is asked about
            "mcpServers": {
                SERVER: {
                    "type": "local",
                    "command": sys.executable,
                    "args": [mcp_bridge.__file__, str(bridge_config)],
                    "tools": ["*"],
                }
            },
            **({"model": self._session.sent} if self._model else {}),
            # Only the tools KOLONİ judges: its own, and KOLONİ's by the names
            # Copilot gives an MCP server's tools (`CopilotSessionClient`). Read-only:
            # of its own only view - no shell, no edit (`_approve` refuses them too).
            "availableTools": [
                *(COPILOT_READS if read_only else COPILOT_TOOLS),
                *offered,
            ],
            # None of a repository's own hooks (they act unasked), config or
            # skills. No additionalDirectories: it would give it those folders,
            # with their hooks; a path outside is asked about (`_approve`).
            "enableFileHooks": False,
            "enableConfigDiscovery": False,
            "enableSkills": False,
            **self._session.capi(),
            # Nor the project's git context put in its prompt by Copilot itself (its
            # SDK has it from 1.0.91 on, flat; grouped under `git` at protocol 4).
            "enableHostGitOperations": False,
            "hooks": True,  # KOLONİ's preToolUse hook asks of every tool of its own
        }

    async def _session_result(
        self,
        broke: BaseException | None,
        server: ToolServer,
        unasked: str | None,
        failure: str | None,
        idle: bool,
        complaint: bytes,
        process,
        reported: str | None,
        usage: dict | None = None,
        picked_why: str | None = None,
    ) -> SessionResult:
        # What `_converse`'s session came to, once it is over.
        if broke is not None:
            raise broke
        if server.ended:
            raise server.ended
        # A model its account does not have, refused as its session is made or as its turn starts
        # (`raise_if_not_on_account`): the model, not the start.
        # shortcut: this was seen live ~4 min after the start; KOLONİ stops as session.create
        # answers (no retry, `test_a_model_not_on_the_account_is_named_as_the_cause`), so the
        # wait is taken to be Copilot's own before it answers - not measured. Time
        # session.create's request against its answer live; if it is the CLI, a check of the
        # model before the session (or on the Models page's Check) would say it at once.
        raise_if_not_on_account(unasked or failure or "", self._model, unasked is not None)
        if unasked is not None:
            # Live (1.0.114, 21 Nov 2026): a routing the plan lacks - 'Auto preference
            # "hydrafusion" is disabled: This tier is not available for the user's Copilot plan.;
            # choose ...' - is the routing's, not the model's (its row stays on: `_refused`).
            tier = re.search(r'Auto preference "[^"]+" is disabled: ([^;]+)', unasked)
            if tier:
                routing = self._session._routing or "its routing"
                # (Fusion's Standard sent as Auto's own balance is Standard on its row.)
                routing = ("standard" if routing == "auto-balance" else routing).capitalize()
                raise OwnStop(
                    f"Copilot refused {self._model} at {routing} ({tier[1].strip().rstrip('.')}): "
                    "pick another routing for it on the Models page or in the chat's model panel"
                )
            raise OwnStop(
                f"{self.label} {await self._version()} could not be asked before it "
                f"acts ({unasked}); run it as a session instead"
            )
        if failure or not idle:
            reason = _brief(self._hide(complaint.decode("utf-8", errors="replace")))
            raise ModelUnavailable(
                f"{self.label} reported an error: {failure}"
                if failure
                else how_it_ended(self.label, process.returncode, reason)
            )
        return replace(copilot_counts(usage), model=reported, picked_why=picked_why)

    async def _permit(  # noqa: C901
        self,
        request: dict,
        use_id: str,
        root: Path,
        asked: set[str],
        answered: set[tuple[str, str]],
        on_item: OnItem,
        call_tool: CallTool,
        at_root: bool,
    ) -> dict:
        """What KOLONİ's own limits (`AgentRunner._approve`) say to a permission request of
        Copilot's, before its own check's word counts (`copilot_own.Step`). It is asked as Codex's
        requests are (`CodexNativeClient._decide`) - a command as its Bash, a file it writes as its
        Write or Edit (each file of a patch), a file it reads as its Read. Anything else is
        rejected, and that is on record. One of kind "hook" (each of its own tools': KOLONİ's hook
        said ask) is read as the request its tool would have made (`_from_hook`); one that follows
        it for the same call passes where all it names was let by there. `at_root`: KOLONİ's hook
        put its command in the project (`_at_root`)."""
        kind = str(request.get("kind"))
        asked.add(use_id)  # (declined too: it was asked about, it did not run unasked)
        if kind == "hook" and (use_id, kind) not in answered:
            mapped = self._from_hook(request, root)
            if mapped is None:  # (one that acts on nothing KOLONİ limits)
                return APPROVE_ONCE
            request = mapped
        sent, prefix = request.get("fullCommandText"), _at_root(root)
        if isinstance(sent, str) and prefix and sent.startswith(prefix):
            request = {**request, "fullCommandText": sent[len(prefix) :]}  # (KOLONİ's own words)
        subjects = _subjects(request, root)
        if kind == "hook" and at_root and request.get("kind") == "shell":  # (KOLONİ put it there)
            subjects += _subjects({**request, "resolvedWorkingDirectory": str(root)}, root)
        if (
            kind != "hook"
            and (use_id, kind) not in answered
            and subjects
            and all((use_id, f"cleared {subject}") in answered for subject in subjects)
        ):
            answered.add((use_id, kind))
            return APPROVE_ONCE
        what = str(request.get("kind"))  # (a hook's: the kind of request it is read as)
        named = str(
            request.get(
                {
                    "shell": "fullCommandText",
                    "write": "fileName",
                    "read": "path",
                    "patch": "patch",
                }.get(what, "")
            )
            or ""
        )
        why = (
            f"KOLONİ declined this request of {self.label}'s: only a command, a file it "
            "writes or a file it reads is answered"
        )
        if request.get("toolName") in (*COPILOT_WRITES, *COPILOT_READS):  # (still a hook's)
            why = (
                f"KOLONİ declined this request of {self.label}'s: it cannot read which file it "
                "names, or what it does to it. Name the file by its whole path"
            )
        question: tuple[str, dict] | None = None
        questions: list[tuple[str, dict]] = []  # (a patch's: one a file)
        if (use_id, kind) in answered:
            why = (
                f"KOLONİ declined this request of {self.label}'s: it asked again for what "
                "was answered"
            )
        elif named and what == "shell":
            where = request.get("resolvedWorkingDirectory") or ("." if at_root else None)
            urls = [str(_dict(one).get("url")) for one in request.get("possibleUrls") or []]
            question = (
                "Bash",
                {"command": named, **({"cwd": str(where)} if where else {}), "urls": urls},
            )
        elif named and what == "write":
            # What it will write is its one fileEdit (newFileContents is no sure word: an
            # empty one is not a deletion); a write that names more files, or another one
            # (a move), is not what is asked about, so not answered yes.
            edits = [_dict(edit) for edit in request.get("fileEdits") or []]
            after = _dict(edits[0].get("after")) if len(edits) == 1 else {}
            diff = request.get("diff")
            if edits:
                paths = [
                    str(_dict(side).get("path"))
                    for edit in edits
                    for side in (edit.get("before"), edit.get("after"))
                    if side
                ]
            else:
                paths = [str(request["resolvedPath"])] if request.get("resolvedPath") else []
                paths += _diff_paths(diff)
            if len(edits) > 1:
                # Its apply_patch asks one write for a patch: each file on its own.
                # shortcut: a patch of several files taken to come as one request with a
                # fileEdit a file - one file's measured (1.0.105); measure a two-file one live.
                questions = _edits_patch(edits)
                why = (
                    f"KOLONİ declined this request of {self.label}'s: a file of it would "
                    "move, is named twice, or its content is not said"
                )
            elif not _all_named(root, named, paths):
                why = (
                    f"KOLONİ declined this request of {self.label}'s: it would change "
                    "another file than the one it names, or more than one"
                )
            elif isinstance(after.get("content"), str):
                question = ("Write", {"file_path": named, "content": after["content"]})
            elif edits:  # (no after: the file goes)
                question = ("Edit", {"file_path": named, "kind": "delete", "diff": diff})
            else:
                # As 1.0.91 asks (measured 24 Oct 2026: no fileEdits): in words, with its
                # diff - newFileContents is not taken as what the file will hold.
                question = ("Edit", {"file_path": named, "diff": diff})
        elif named and what == "read":
            question = ("Read", {"file_path": named})
        elif named and what == "patch":
            # Its own apply_patch at its hook: each file asked as its own, as a patch
            # sent as a command is (`_patch_questions`).
            changes = _tool_patch(named, str(root))
            why = (
                f"KOLONİ declined this request of {self.label}'s: a patch KOLONİ cannot read "
                "file by file. Name each file by its path in the project, or by its whole path"
            )
            questions = _patch_questions(changes, {}) if changes else []
        if question is not None:
            questions = [question]
        if not questions:
            await on_item(
                "completed",
                {
                    "type": "mcp_tool_call",
                    "server": "copilot",
                    "tool": f"permission {kind}",
                    "arguments": request,
                    "status": "declined",
                    "error": {"message": why},
                },
            )
            return {"kind": "reject", "feedback": why}
        answered.add((use_id, kind))
        for number, (tool, input_) in enumerate(questions):
            # (A patch's files by the ids its record names as its `parts`: `_translator`.)
            ask_id = f"{use_id}:{number}" if len(questions) > 1 else use_id
            await on_item("announced", {"id": ask_id})
            _ok, verdict = await call_tool(
                "approve", json.dumps({"tool_name": tool, "input": input_, "tool_use_id": ask_id})
            )
            verdict = _dict(json.loads(verdict))
            if verdict.get("behavior") != "allow":
                return {"kind": "reject", "feedback": str(verdict.get("message") or "rejected")}
        answered.update((use_id, f"cleared {subject}") for subject in subjects)
        return APPROVE_ONCE

    def _from_hook(self, request: dict, root: Path) -> dict | None:
        """A permission request of kind "hook" as the request its tool would have made, for
        `_permit` to read. None: one of a tool that only says what it is about to do, or reads or
        ends a shell it started. Any other stays a hook's request: declined, on record."""
        name, args = request.get("toolName"), request.get("toolArgs")
        call = str(request.get("toolCallId") or "")
        if name in COPILOT_QUIET:
            return None
        given = _dict(args)
        command = given.get("command")
        if name in ("powershell", "bash") and isinstance(command, str):
            return {"kind": "shell", "toolCallId": call, "fullCommandText": command}
        if name == COPILOT_PATCH and isinstance(args, str):
            return {"kind": "patch", "toolCallId": call, "patch": args}
        path = _tool_path(given.get("path"), root, folder=name == "view")
        text, old, new = given.get("file_text"), given.get("old_str"), given.get("new_str", "")
        if old is None and type(given.get("insert_line")) is int and "new_str" in given:
            old = ""  # (its edit that puts lines in at one: nothing goes)
        if path is None:
            return request
        if name == "view":
            return {"kind": "read", "toolCallId": call, "path": path}
        if name == "create" and isinstance(text, str):
            return {
                "kind": "write",
                "toolCallId": call,
                "fileName": path,
                "fileEdits": [{"after": {"path": path, "content": text}}],
            }
        if name == "edit" and isinstance(old, str) and isinstance(new, str):
            # (each line marked "- " or "+ ": none a diff's header, `_diff_paths`)
            return {
                "kind": "write",
                "toolCallId": call,
                "fileName": path,
                "diff": "".join(
                    f"{mark} {line}\n"
                    for mark, side in (("-", old), ("+", new))
                    for line in (side.split("\n") if side else ())
                ),
            }
        return request
