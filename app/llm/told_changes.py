"""What a native CLI said it wrote in a file, worked out as text: its own words (Codex's diff, the
input of Claude Code's or Copilot's edit) on the text a file held before. Where that gives the text
the file held after, the change is the CLI's to the last line and nobody else's: the user's save
beside it would make the two differ (`AgentRunner._mark_told`). Pure: no file is read here."""

import re
from collections.abc import Iterable
from io import StringIO

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import aliased

from app.db.models import FileChange
from app.workspace import sha256_text

# `FileChange.origin` of a change a look found that is exactly what its CLI said; "cli" is one only
# seen in the folder while it worked, which can hold the user's own save.
TOLD = "cli_told"
# ...and of one found in the project itself while a CLI worked in its own copy: by it (by a full
# path), the user or another agent - not known whose, so no record says the agent wrote it.
BESIDE = "beside"
# shortcut: a file's last reports alone are matched; raise it if a CLI is seen to make more edits of
# one file between two looks.
MOST_SAID = 20


def apart(changes: Iterable[FileChange]) -> tuple[list[FileChange], list[FileChange]]:
    """A turn's changes: those on record as somebody's, and those not known whose (`BESIDE`) - with
    them the same change where a CLI at work in the project itself was seen beside it too."""
    changes = list(changes)
    beside = {(one.path, one.after_sha) for one in changes if one.origin == BESIDE}
    sides: tuple[list[FileChange], list[FileChange]] = ([], [])
    for one in changes:
        seen = one.origin == "cli" and one.status == "applied"
        unknown = one.origin == BESIDE or seen and (one.path, one.after_sha) in beside
        sides[unknown].append(one)
    return sides


def on_record() -> ColumnElement[bool]:
    """`apart`'s first side, as a condition on `FileChange` in a query."""
    twin = aliased(FileChange)
    beside = select(twin.id).where(
        twin.run_id == FileChange.run_id,
        twin.path == FileChange.path,
        twin.after_sha == FileChange.after_sha,
        twin.origin == BESIDE,
    )
    seen = and_(FileChange.origin == "cli", FileChange.status == "applied")
    return and_(FileChange.origin != BESIDE, ~and_(seen, beside.correlate(FileChange).exists()))


NUMBERED = re.compile(r"@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


def edited(text: str, given: dict) -> str | None:
    """`text` after one replacement as Claude Code's Edit names it; None where it cannot be told -
    nor where what goes stands there more than once and not every one is meant."""
    old, new = given.get("old_string"), given.get("new_string")
    if not isinstance(old, str) or not isinstance(new, str) or not old:
        return None
    if old not in text and "\r\n" in text:
        # Claude Code matches as if the file had plain line ends, and keeps the file's.
        old, new = (s.replace("\r\n", "\n").replace("\n", "\r\n") for s in (old, new))
    if old not in text or not given.get("replace_all") and text.count(old) > 1:
        return None
    return text.replace(old, new)


def _hunks(diff: str) -> list[tuple[int | None, list[str], list[str]]] | None:
    """A diff's parts: where each begins (None: not said), the lines it takes, the lines it puts
    there. A unified diff's, or a patch's with no line numbers (Copilot's). None: not a diff."""
    hunks: list[tuple[int | None, list[str], list[str]]] = []
    last: list[list[str]] = []
    for line in StringIO(diff):  # (by "\n" alone: a CR is the line's own)
        if line.startswith("@@"):
            at = NUMBERED.match(line)
            hunks.append((int(at[1]) - (at[2] != "0") if at else None, [], []))
            continue
        if not hunks:
            if line.startswith(("--- ", "+++ ")):
                continue
            hunks.append((None, [], []))
        _at, gone, new = hunks[-1]
        if line.startswith("\\"):  # ("\ No newline at end of file": of the line before it)
            for side in last:
                side[-1] = side[-1].removesuffix("\n")
            continue
        if not line.strip("\r\n"):  # (an empty line that stays, written with no mark)
            line = f" {line}"
        sides = {" ": [gone, new], "-": [gone], "+": [new]}.get(line[0])
        if sides is None:
            return None
        last = sides
        for side in sides:
            side.append(line[1:])
    return hunks


def patched(text: str, diff: str) -> str | None:
    """`text` with a diff's hunks on it; None where one of them does not stand there, or, with no
    line number, fits in more than one place."""
    hunks = _hunks(diff)
    if hunks is None:
        return None
    lines, out, done = list(StringIO(text)), [], 0
    for at, gone, new in hunks:
        size = len(gone)
        if at is None:
            tries = range(done, len(lines) - size + 1)
            fits = [n for n in tries if lines[n : n + size] == gone]
            at = fits[0] if len(fits) == 1 else -1
        if at < done or lines[at : at + size] != gone:
            return None
        out += lines[done:at] + new
        done = at + size
    return "".join(out + lines[done:])


def after(text: str | None, change: dict) -> str | None:
    """What a file that held `text` (None: it was not there) holds after `change`, as its CLI said
    it: {"kind", "said": its diff, or its tool's input}, and for a whole text "on": the digest of
    what the file held as the CLI asked to write it. None where that cannot be told."""
    said, how = change.get("said"), change.get("kind")
    whole = said if how == "add" else None
    if isinstance(said, dict):
        whole = said.get("content", said.get("file_text"))
    if isinstance(whole, str):
        # A whole text can hold a line of the user's its CLI read there and no look saw: it is the
        # CLI's own only on the very text it was put over - or where there was no file.
        # shortcut: Codex at Full auto asks nothing (nor does a step of Copilot's that ran past
        # KOLONİ's hook), so a file the user made since the last look would count as its own; what
        # Codex reads it reads by a command, and a look follows each.
        if "on" in change:
            return whole if change["on"] == sha256_text(text) else None
        # shortcut: a new file a look met still empty reads as not known; take "" too if it is seen.
        return whole if how == "add" and text is None else None
    if text is None:
        return None
    if isinstance(said, dict):
        copilots = {"old_string": said.get("old_str"), "new_string": said.get("new_str", "")}
        return edited(text, copilots if "old_str" in said else said)
    # (Codex's own diff of a file that was there is a unified diff's hunks: seen live, luna, Native,
    # Full auto, 22 Dec 2026. One read otherwise fits no text, and stays "cli".)
    if how != "update" or not isinstance(said, str):
        return None
    got = patched(text, said)
    if got is None and "\r\n" in text:
        got = patched(text, said.replace("\r\n", "\n").replace("\n", "\r\n"))
    return got


def is_told(before: str | None, now: str, said: list[dict]) -> bool:
    """Whether the last of what a CLI said of a file (`said`, oldest first), alone or with those
    right before it, makes `now` of `before`: two edits one look saw as one are both its own. A new
    file's line ends are its CLI's to choose (Copilot's patch on Windows says LF, writes CRLF)."""
    for start in range(len(said) - 1, -1, -1):
        text = before
        for change in said[start:]:
            text = after(text, change)
            if text is None:
                break
        if text is not None and (
            text == now or before is None and text == now.replace("\r\n", "\n")
        ):
            return True
    return False
