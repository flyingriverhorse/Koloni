"""Show in folder and Open, from the Workspace window: a file of the project in the system's file
manager, selected - or, a document only, opened with the system's own program.

The path is one of the project's, vetted as the Workspace window reads it (`project_files._where`:
no drive, no way up, no backslash, no `:`, no part that ends in a dot or a space, no link, no
secret of KOLONİ's, no place it never opens), must be there, and in none of KOLONİ's or git's own
folders (`.koloni`: the agents' working copies, before Take in) - but for the browser's screenshots
(`_own_shot`). What is handed to the system is
built here - a list, or on Windows Explorer's own one line - never through a shell, and only of
characters that no program reads as something else. Open runs nothing of the file but by its
suffix's own program: only a document's suffix on `OPENED` - a file an agent wrote could be a
program. Unknown is no."""

import os
import re
import stat
import sys
import unicodedata
from pathlib import Path, PurePath
from subprocess import DEVNULL, Popen

from app.workspace import has_other_names, standing_names
from app.workspace.project_files import _where
from app.workspace.views import Refused

# Documents that run no code by being opened, by their last suffix (in any case: Windows opens by
# the suffix whatever its case): PDF, Office's own macro-free formats and pictures - nothing else.
# Not .svg, .html or .xml (a browser runs their script; Office hands an .xml to Word), not ODF
# (it has no macro-free suffix), not .csv (a spreadsheet works out its formulas as it opens), not
# .md, .json, .yaml or .toml (no stock program: whatever the user installed), not .txt or .log (the
# Workspace shows them), nor a macro-enabled or old Office file, a program or an archive.
PICTURES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"})
OPENED = PICTURES | {".pdf", ".docx", ".xlsx", ".pptx"}
# A part of a path handed to the system: letters and digits of any script and these alone - no
# comma (explorer's `/select,` splits there), quote, `%`, `&`, `^`, `!`, `;`, `=`; nor a part that
# starts with `-` (read as an option).
SAFE_PART = re.compile(r"[\w .()\[\]+@#~-]+")
# Where a path starts: a drive, or `/` - not a network share.
ANCHOR = re.compile(r"[A-Za-z]:\\|/")
CANNOT = "its path holds a character KOLONİ does not hand to the system (a comma, a quote, %, &…)"
SHARE = "it is on a network share: KOLONİ hands the system only a path on this computer's own disks"
ONLY_DOCUMENTS = (
    "KOLONİ opens only PDF, Word, Excel and PowerPoint files and pictures: a file an agent wrote "
    "could be a program - Show in folder, and open it yourself"
)
# KOLONİ's own in the project's `.koloni/` - its worktrees, the agents' copies, their browser's
# profile (`standing_names`) - and git's: neither shown in their folder nor opened, but for a
# picture right in `SHOTS`, where KOLONİ's browser saves its screenshots for the user.
OWN_FOLDERS = frozenset({".koloni", ".git"})
SHOTS = (".koloni", "browser", "shots")
OWN_FOLDER = (
    "KOLONİ did not do this: the file is in a folder that KOLONİ or git keeps for its own work, "
    "and KOLONİ hands none of its files to other programs."
)
OTHER_NAMES = (
    "KOLONİ did not do this: the file has a second name somewhere on the disk (a hard link), so it "
    "may belong to something outside this project."
)

# What starts a program: stood in by every test (`tests/conftest.py`).
popen = Popen
startfile = getattr(os, "startfile", None)


def safe(parts) -> bool:
    """Whether every part may be handed to the system as it is. (Read in NFC: macOS keeps "ç" as
    "c" and a combining cedilla - the path handed on is not changed.)"""
    return all(
        SAFE_PART.fullmatch(unicodedata.normalize("NFC", part)) and not part.startswith("-")
        for part in parts
    )


def refusal(path: PurePath) -> str | None:
    """Why a whole path is not handed to the system - on a network share (not from a drive or
    `/`), or a part not `safe` - or None."""
    if not ANCHOR.fullmatch(path.anchor):
        return SHARE
    return None if safe(path.parts[1:]) else CANNOT


def _own_shot(root: Path, rel: str, real: Path) -> bool:
    """Whether a path is a picture right in KOLONİ's `SHOTS`, as it is written and as it really
    is, letter for letter: no other case, short name, link or folder leads there."""
    parts = tuple(rel.split("/"))
    return (
        parts[:-1] == SHOTS
        and real.relative_to(root).parts == parts
        and real.suffix.lower() in PICTURES
        and stat.S_ISREG(real.lstat().st_mode)
    )


def located(root_path: str, rel: str) -> Path:
    """A file or folder of the project by its path in it, as it really is: refused (`Refused`)
    as the Workspace window refuses to read it, where it is not there, and where its path holds
    what cannot be handed to the system."""
    root = Path(root_path).resolve()
    if not rel or not safe(rel.split("/")):
        raise Refused(400, CANNOT if rel else "no such file")
    at = _where(root, rel, to_user=True)
    try:
        real = at.resolve(strict=True)
    except (OSError, RuntimeError):
        raise Refused(404, "no such file") from None
    if real == root or not real.is_relative_to(root):
        raise Refused(404, "not in the project")
    # (as written and as it really is: a short name of `.koloni` is its long one there)
    named = standing_names(rel.split("/")) + standing_names(real.relative_to(root).parts)
    if OWN_FOLDERS & set(named) and not _own_shot(root, rel, real):
        raise Refused(404, OWN_FOLDER)
    if why := refusal(real):
        raise Refused(400, why)
    if real.is_file() and has_other_names(real):  # (as the window: another name may be anywhere)
        raise Refused(404, OTHER_NAMES)
    return real


def document(root_path: str, rel: str) -> Path:
    """`located`, and a plain file whose last suffix is a document's (`OPENED`) - else refused."""
    real = located(root_path, rel)
    if not stat.S_ISREG(real.stat().st_mode):
        raise Refused(400, "only a file is opened")
    if real.suffix.lower() not in OPENED:
        raise Refused(400, ONLY_DOCUMENTS)
    return real


def explorer_exe() -> str:
    """Explorer by its full path - Windows looks for a bare name in the server's own folder
    first -, there or refused (409): nothing else is started in its place."""
    program = os.path.join(os.environ.get("SYSTEMROOT") or "C:\\Windows", "explorer.exe")
    if '"' in program or not os.path.isfile(program):
        raise Refused(409, "your system's file manager (explorer.exe) was not found")
    return program


def reveal_command(path: PurePath, platform: str) -> str | list[str]:
    """What shows `path` in the system's file manager: selected (Windows, macOS), or its folder
    (Linux: xdg-open selects nothing). On Windows one line as Explorer documents it,
    `"<explorer.exe>" /select,"<path>"`, handed to CreateProcess as it is - no shell: Explorer
    reads its own line, not C's argument rules. Built only for a path with no `refusal` (no quote,
    `%`, `^`, `&`, comma …), so nothing in it can end the quotes or mean anything else."""
    if platform == "win32":
        if why := refusal(path):
            raise Refused(400, why)
        return f'"{explorer_exe()}" /select,"{path}"'
    if platform == "darwin":
        return ["open", "-R", str(path)]
    return ["xdg-open", str(path.parent)]


def open_command(path: PurePath, platform: str) -> list[str] | None:
    """What opens a document with the system's own program; None on Windows (`os.startfile`)."""
    if platform == "win32":
        return None
    return ["open" if platform == "darwin" else "xdg-open", str(path)]


def start(command: str | list[str]) -> None:
    """Started and let go: nothing read from it, nothing waited for. Refused (409) where the
    system cannot start it (no xdg-open, say)."""
    try:
        popen(command, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)  # noqa: S603 (a list built here, of a vetted path)
    except OSError as exc:
        raise Refused(409, f"your system could not start it: {exc.strerror or exc}") from None


def reveal(path: Path, platform: str | None = None) -> None:
    start(reveal_command(path, platform or sys.platform))


def open_document(path: Path, platform: str | None = None) -> None:
    """Opened with its suffix's own program; refused (409) where the system has none for it."""
    command = open_command(path, platform or sys.platform)
    if command is not None:
        return start(command)
    if startfile is None:
        raise Refused(409, "your system has no way to open it here")
    try:
        startfile(str(path))  # (a document, by `document`: its suffix's own program)
    except OSError as exc:
        raise Refused(
            409, f"your system has no program to open it: {exc.strerror or exc}"
        ) from None
