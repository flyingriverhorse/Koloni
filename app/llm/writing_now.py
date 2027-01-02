"""What an agent's model writes right now, read off its CLI's own stream: that it thinks, says
something, or writes a call - which one, for which file, and how many lines of it so far. A CLI
tells of a call only once all of it is written, a minute and more for a long file. Shown while it is
so and kept nowhere (`AgentRunner._show_live`). Of what is written only the file's name or a
command's own short description, and the count, leave this module.

Claude Code says it in the pieces that `--include-partial-messages` adds to its stream, run either
way; they cost no token, only lines to read. Codex says that it thinks or writes its words, and its
patch as it grows.
shortcut: the flag and the shape of its pieces are read in Claude Code's own program and the API's
stream, not measured against a live run; measure once, and on the oldest version KOLONİ takes.
shortcut: Copilot is not read: in code and samples here a call of its comes only whole; read it once
an event of a call being written is seen. Nor is a model asked step by step, or over an API."""

import contextlib
import json
import re
from collections.abc import Awaitable, Callable
from pathlib import PurePosixPath

from app.judge.masking import masked
from app.llm.model_cli import ClaudeCliClient, _dict

Tell = Callable[[str, dict], Awaitable[None]]  # (`OnItem`)
PIECES = "--include-partial-messages"
HEAD = 4_000  # characters of a call, its first, in which its name is looked for
SHOWN = 120  # characters of a name or a description
OURS = "mcp__koloni__"  # (`model_session.PREFIX`, which reads this file)
# Whose lines are a new file's; an edit's are the old ones too.
WHOLE_FILES = ("Write", f"{OURS}write_file")
# Whose `description` is a few words for a person; another tool's may be anything.
DESCRIBED = ("Bash", "PowerShell", "Monitor", "Agent", "Task")
COMMANDS = ("Bash", "PowerShell", f"{OURS}run_command")
# A command that begins by writing a file, as it stands in the JSON: `cat > page.html <<'E'`, after
# a `cd` or `mkdir` at most. Nothing else of a command's text is looked at.
INTO = re.compile(
    r'"command"\s*:\s*"(?:(?:cd|mkdir)\s[^;&|<>]*&&\s*)*cat\s*'
    r"""(?:>\s*(?P<to>[^\s<>|;&]+)\s*<<|<<-?\s*[^\s<>|;&]+\s*>\s*(?P<after>[^\s<>|;&]+)\\n)"""
)
# What names a call, where its value is there to its end. (Quoted within another value it has a
# backslash before its quotes.)
NAMES = re.compile(r'"(file_path|notebook_path|path|description)"\s*:\s*("(?:[^"\\]|\\.)*")')


def _short(key: str, value: str) -> str:
    """A path by its last name, a description as it is; no secret in it."""
    if key != "description":
        value = PurePosixPath(value.replace("\\", "/")).name
    return masked(value)[:SHOWN]


def _named(tool: str, head: str) -> dict[str, str]:
    found = {}
    for key, quoted in NAMES.findall(head):
        if key == "description" and tool not in DESCRIBED:
            continue
        try:
            found.setdefault(key, _short(key, json.loads(quoted)))
        except ValueError:
            continue
    if tool in COMMANDS and (into := INTO.search(head)):
        path = (into["to"] or into["after"]).replace('\\"', "").strip("'")
        if (name := _short("path", path)) and "$" not in name:
            found["path"] = name
    return found


class WritingNow:
    """One run's. `tell`: the run's `on_item`, told only what is new."""

    def __init__(self, tell: Tell) -> None:
        self._tell = tell
        self._said: dict | None = None
        self._tool, self._head, self._cut, self._lines = "", "", "", 0
        self._names: dict[str, str] = {}

    async def _now(self, now: dict | None) -> None:
        if now != self._said:
            self._said = now
            await self._tell("live", {"type": "live", "now": now})

    async def claude(self, line: bytes) -> bool:
        """Whether a line of Claude Code's is only such a piece: read here, and on no record. One of
        a sub-agent of its own is no word of this agent's. Its word that it asks its model again
        ends what was half written, and stays a line of its stream."""
        # shortcut: that line's shape is not measured (nor Codex's `error`, below); if another,
        # the half-written line stands till the next word, as before: measure one when it comes.
        if b'"api_retry"' in line and self._said:
            with contextlib.suppress(ValueError):
                if _dict(json.loads(line)).get("subtype") == "api_retry":
                    self._tool = ""
                    await self._now(None)
        if b'"stream_event"' not in line:
            return False
        try:
            said = _dict(json.loads(line))
        except ValueError:
            return False
        if said.get("type") != "stream_event":
            return False
        if not said.get("parent_tool_use_id"):
            await self._piece(_dict(said.get("event")))
        return True

    async def _piece(self, event: dict) -> None:
        kind, block = event.get("type"), _dict(event.get("content_block"))
        if kind == "content_block_delta" and self._tool:
            await self._more(str(_dict(event.get("delta")).get("partial_json") or ""))
        elif kind == "content_block_start":
            what, self._tool = str(block.get("type")), ""
            name = str(block.get("name") or "")
            if name and name != ClaudeCliClient.OWN_TOOL:
                self._tool, self._head, self._cut = name, "", ""
                self._lines, self._names = 0, {}
                await self._now(self._call())
            else:
                await self._now({"does": "thinks" if "thinking" in what else "says"})
        elif kind in ("content_block_stop", "message_start", "message_stop"):
            # (The call itself comes now.)
            self._tool = ""
            await self._now(None)

    async def _more(self, piece: str) -> None:
        # (A backslash at the end belongs to what comes next.)
        text = self._cut + piece
        self._cut = "\\" if (len(text) - len(text.rstrip("\\"))) % 2 else ""
        whole = text.removesuffix(self._cut).replace("\\\\", "")
        self._lines += whole.count("\\n") if self._tool in WHOLE_FILES + COMMANDS else 0
        # (A command may say its description first and its file after.)
        if not self._names.keys() - {"description"} and len(self._head) < HEAD:
            self._head += piece[:HEAD]
            self._names = _named(self._tool, self._head)
        await self._now(self._call())  # (how often a page hears it: `_show_live`)

    def _call(self) -> dict:
        ours = self._tool.startswith(OURS)
        now = {
            "tool": self._tool.removeprefix(OURS) if ours else f"claude__{self._tool}",
            "origin": "koloni" if ours else "cli",
            "arguments": json.dumps(self._names, ensure_ascii=False),
        }
        # (The line of a command that says which file is none of the file's.)
        lines = self._lines - (self._tool in COMMANDS and "path" in self._names)
        return now | ({"lines": lines} if lines > 0 else {})

    async def codex(self, method: object, params: dict) -> None:
        """One notification of Codex's app-server, of this agent's own thread."""
        item = _dict(params.get("item"))
        changes = item.get("changes") if "item" in params else params.get("changes")
        patch = (
            [one for one in changes if isinstance(one, dict)] if isinstance(changes, list) else []
        )
        if method == "item/agentMessage/delta":
            await self._now({"does": "says"})
        elif method == "item/fileChange/patchUpdated" or (
            method == "item/started" and item.get("type") == "fileChange"
        ):
            if patch:  # (the last of its files is the one being written)
                kind = patch[-1].get("kind")
                new = (kind.get("type") if isinstance(kind, dict) else kind) == "add"
                path = {"path": _short("path", str(patch[-1].get("path")))}
                tool = "write_file" if new else "edit_file"
                await self._now({"tool": tool, "origin": "koloni", "arguments": json.dumps(path)})
        elif method in ("item/started", "item/completed", "error"):  # (it asks its model again)
            thinks = method == "item/started" and item.get("type") == "reasoning"
            await self._now({"does": "thinks"} if thinks else None)
