"""Show in folder and Open, from the Workspace window: a file of the project in the system's file
manager, selected - or, a document only, opened with the system's own program.

The path is one of the project's, vetted as the Workspace window reads it (`project_files._where`:
no drive, no way up, no backslash, no `:`, no part that ends in a dot or a space, no link, no
secret, no place KOLONİ never opens), and must be there. What is handed to the system is built here
as a list, never a shell's line, and only of characters that no program reads as something else.
Open runs nothing of the file but by its suffix's own program: only a document's suffix on
`OPENED` - a file an agent wrote could be a program. Unknown is no."""

import ntpath
import os
import re
import stat
import sys
from pathlib import Path, PurePath
from subprocess import DEVNULL, Popen

from app.workspace import has_other_names
from app.workspace.project_files import _where
from app.workspace.views import Refused

# Documents that run no code by being opened, by their last suffix (in any case: Windows opens by
# the suffix whatever its case). Not .svg or .html (a browser runs their script), nor a
# macro-enabled or old Office file (.pptm, .xlsm, .docm, .xls, .doc, .ppt), nor an archive.
OPENED = frozenset(
    {
        ".pdf",
        ".pptx",
        ".xlsx",
        ".docx",
        ".odt",
        ".ods",
        ".odp",
        ".csv",
        ".txt",
        ".md",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".xml",
        ".log",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".bmp",
    }
)
# A part of a path handed to the system: letters and digits of any script and these alone - no
# comma (explorer's `/select,` splits there), quote, `%`, `&`, `^`, `!`, `;`, `=`; nor a part that
# starts with `-` (read as an option).
SAFE_PART = re.compile(r"[\w .()\[\]+@#~-]+")
# Where a path starts: a drive, or `/` - not a network share.
ANCHOR = re.compile(r"[A-Za-z]:\\|/")
CANNOT = "its path holds a character KOLONİ does not hand to the system (a comma, a quote, %, &…)"
ONLY_DOCUMENTS = (
    "KOLONİ opens only documents (PDF, Office, pictures, text): a file an agent wrote could be "
    "a program - Show in folder, and open it yourself"
)

# What starts a program: stood in by every test (`tests/conftest.py`).
popen = Popen
startfile = getattr(os, "startfile", None)


def safe(parts) -> bool:
    """Whether every part may be handed to the system as it is."""
    return all(SAFE_PART.fullmatch(part) and not part.startswith("-") for part in parts)


def safe_path(path: PurePath) -> bool:
    """Whether a whole path may be handed to the system: from a drive or `/` (no network share),
    every part `safe`."""
    return bool(ANCHOR.fullmatch(path.anchor)) and safe(path.parts[1:])


def located(root_path: str, rel: str) -> Path:
    """A file or folder of the project by its path in it, as it really is: refused (`Refused`)
    as the Workspace window refuses to read it, where it is not there, and where its path holds
    what cannot be handed to the system."""
    root = Path(root_path).resolve()
    if not rel or not safe(rel.split("/")):
        raise Refused(400, CANNOT if rel else "no such file")
    at = _where(root, rel)
    try:
        real = at.resolve(strict=True)
    except (OSError, RuntimeError):
        raise Refused(404, "no such file") from None
    if real == root or not real.is_relative_to(root):
        raise Refused(404, "not in the project")
    if not safe_path(real):
        raise Refused(400, CANNOT)
    if real.is_file() and has_other_names(real):  # (as the window: another name may be anywhere)
        raise Refused(404, "not shown")
    return real


def document(root_path: str, rel: str) -> Path:
    """`located`, and a plain file whose last suffix is a document's (`OPENED`) - else refused."""
    real = located(root_path, rel)
    if not stat.S_ISREG(real.stat().st_mode):
        raise Refused(400, "only a file is opened")
    if real.suffix.lower() not in OPENED:
        raise Refused(400, ONLY_DOCUMENTS)
    return real


def reveal_command(path: PurePath, platform: str) -> list[str]:
    """What shows `path` in the system's file manager: selected (Windows, macOS), or its folder
    (Linux: xdg-open selects nothing). Explorer by its full path: Windows looks for a bare name
    in the server's own folder first."""
    if platform == "win32":
        explorer = ntpath.join(os.environ.get("SYSTEMROOT", "C:\\Windows"), "explorer.exe")
        return [explorer, f"/select,{path}"]  # (`/select,` and the path one argument)
    if platform == "darwin":
        return ["open", "-R", str(path)]
    return ["xdg-open", str(path.parent)]


def open_command(path: PurePath, platform: str) -> list[str] | None:
    """What opens a document with the system's own program; None on Windows (`os.startfile`)."""
    if platform == "win32":
        return None
    return ["open" if platform == "darwin" else "xdg-open", str(path)]


def start(command: list[str]) -> None:
    """Started and let go: nothing read from it, nothing waited for. Refused (409) where the
    system cannot start it (no xdg-open, say)."""
    try:
        popen(command, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)  # noqa: S603 (a list built here, of a vetted path)
    except OSError as exc:
        raise Refused(
            409, f"your system could not start {command[0]}: {exc.strerror or exc}"
        ) from None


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
