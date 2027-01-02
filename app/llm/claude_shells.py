"""The commands Claude Code runs in the background with its own shell (`run_in_background`), as
`ClaudeNativeClient` follows them: how one ended, and whether one still prints. Measured on 2.1.358
(24 and 25 Dec 2026)."""

import os
import re
import sys
import tempfile
from pathlib import Path

from app.llm.model_cli import _dict
from app.workspace import far_or_device

# Its tools whose command in the background holds its answer open (Bash: measured, 2.1.358).
# shortcut: Monitor's events are not measured: it ends with the answer, as before; hold it too once
# they are recorded.
CLAUDE_SHELL = ("Bash", "PowerShell")
# How such a one ended, at the end of its notification's words (what comes before is its model's).
BACKGROUND_EXIT = re.compile(r"exit code (-?\d+)\)?\s*$")


def in_background(event: dict, use: dict, ended: set[str], shells: dict[str, dict]) -> None:
    """Keep a command that goes on in the background in `shells`: put there by its model, as its
    start says (`task_started`), or moved there by Claude Code itself (past the command's own time
    limit, or for a word sent now), as its result says.
    shortcut: of one moved, the result's words and its file's name were seen on 2.1.358 (2 Jan
    2027); the field `backgroundTaskId` was read in its program, not in a stream: record one."""
    told, file = _dict(event.get("tool_use_result")), output_file(event)
    task = told.get("backgroundTaskId") or (file and file.stem)
    if event.get("is_backgrounded") is True:
        task = event.get("task_id")
    elif not task:
        return
    if use.get("name") in CLAUDE_SHELL and use["id"] not in ended:
        command = _dict(use.get("input")).get("command")
        shells.setdefault(use["id"], {"command": command, "task": task})  # (its start's id stays)


def shell_over(
    event: dict, using: dict[str, dict], ended: set[str], shells: dict[str, dict]
) -> list[dict]:
    """A command of its in the background is over, as its notification says; nothing where the
    event names none. How one neither completed nor failed (stopped, say) ended is not known."""
    named = str(event.get("tool_use_id") or "")
    if (shell := shells.pop(named, None)) is None:
        return []
    if named in using:  # (over before its tool returned, which is then only that)
        ended.add(named)
    status, said = str(event.get("status") or ""), str(event.get("summary") or "")
    known = status in ("completed", "failed")
    code = BACKGROUND_EXIT.search(said) if known else None
    item = {
        "type": "command_execution",
        "id": named,
        "command": str(shell["command"] or ""),
        "aggregated_output": said,
        "exit_code": int(code.group(1)) if code else None,
        "status": status if known else "unknown",
    }
    return [{"type": "item.completed", "item": item}]


def shells_gone(
    event: dict, using: dict[str, dict], ended: set[str], shells: dict[str, dict]
) -> list[dict]:
    """Its commands no longer in its list of what is at work, with no word of how they ended: not
    known, and waited for no more."""
    if not isinstance(tasks := event.get("tasks"), list):
        return []
    left = {None, *(_dict(task).get("task_id") for task in tasks)}  # (one with no id: not told)
    gone = [named for named, shell in shells.items() if shell["task"] not in left]
    return [
        item for named in gone for item in shell_over({"tool_use_id": named}, using, ended, shells)
    ]


# Whose word a turn was on, where Claude Code began it by itself on a task's end.
TASK_SAID = "task-notification"


def goes_on(event: dict, turn: dict[str, bool]) -> bool | None:
    """Whether this line is a result Claude Code takes one more turn after, by itself: a command
    ended in that turn ("owed") with no tool's result given to it since, which it would have been
    told of it with (measured: that turn begins 1.7 to 2.8 s later). "over": no turn runs now.
    None: a result that ends no turn of ours. A session gone on with says it first, of a command
    left at work in it, in a turn no model took; the message sent is read after it (2.1.358).
    shortcut: a sub-agent's end just so is not measured: the turn on it may go unread."""
    if event.get("parent_tool_use_id"):
        return False
    if event.get("type") == "assistant":
        turn["over"] = False
    elif event.get("type") == "result":
        if event.get("num_turns") == 0 and _dict(event.get("origin")).get("kind") == TASK_SAID:
            return None
        follows = turn["owed"]
        turn.update(over=True, owed=False)
        return follows
    elif event.get("type") == "user" and any(
        _dict(block).get("type") == "tool_result"
        for block in _dict(event.get("message")).get("content") or []
    ):
        turn["owed"] = False
    return False


def output_file(event: dict) -> Path | None:
    """The file a command just put in the background prints to, as the CLI's own result of its
    launch names it: only one in Claude Code's folder under this machine's temporary one (any
    other is not looked at, and the command's silence is then the CLI's)."""
    told = _dict(event.get("tool_use_result")).get("backgroundOutputPath")
    if not isinstance(told, str) or "\x00" in told or far_or_device(told):
        return None
    file = Path(told)
    if not file.is_absolute() or file.suffix != ".output":
        return None
    file = file.resolve()
    # (its own on Linux and macOS is /tmp, whatever TMPDIR says)
    roots = [tempfile.gettempdir(), *([] if sys.platform == "win32" else ["/tmp"])]  # NOSONAR
    for root in (Path(one).resolve() for one in roots):
        if file.is_relative_to(root) and file.relative_to(root).parts[0].startswith("claude"):
            return file
    return None


def printed_more(files: dict[Path, int]) -> bool:
    """Whether one of these files grew since the last look, by its size alone."""
    grew = False
    for file, before in files.items():
        try:
            files[file] = os.stat(file).st_size
        except OSError:
            continue
        grew = grew or files[file] > before
    return grew
