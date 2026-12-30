"""Where the user's Desktop really is: OneDrive moves it on Windows, and on Linux it may have
another name. Asked of the system's own record alone: no program is started, no share looked at."""

import ctypes
import functools
import os
import re
import sys
import uuid
from pathlib import Path

from app.workspace import far_or_device
from app.workspace.homes import _home

DESKTOP = uuid.UUID("B4BFCC3A-DB2C-424C-B029-7FE99A87C641")  # (FOLDERID_Desktop)
DONT_VERIFY = 0x4000  # (KF_FLAG_DONT_VERIFY: a Desktop on a share is not dialled to be told of)


def _known_folder() -> str | None:
    """Windows' own record of where the Desktop is; None where it gives none, or elsewhere."""
    if sys.platform != "win32":
        return None
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")  # pyrefly: ignore[missing-attribute]  # (Windows only)
    said = ctypes.c_wchar_p()
    try:
        failed = shell32.SHGetKnownFolderPath(
            ctypes.create_string_buffer(DESKTOP.bytes_le, 16), DONT_VERIFY, None, ctypes.byref(said)
        )
        return None if failed else said.value
    finally:
        ole32.CoTaskMemFree(said)


def xdg_desktop(dirs: str, home: Path) -> Path | None:
    """The Desktop a Linux desktop's `user-dirs.dirs` holds; None where it names none."""
    found = re.search(r'^\s*XDG_DESKTOP_DIR="(\$HOME)?(/.*)"\s*$', dirs, re.MULTILINE)
    if found is None:
        return None
    named = re.sub(r"\\(.)", r"\1", found[2])
    return Path(f"{home}{named}" if found[1] else named)


def _recorded(home: Path) -> Path | None:
    if sys.platform == "win32":
        known = _known_folder()
        return Path(known) if known else None
    if sys.platform == "darwin":
        return None
    config = os.environ.get("XDG_CONFIG_HOME") or home / ".config"
    try:
        dirs = Path(config, "user-dirs.dirs").read_text(encoding="utf-8", errors="replace")
        return xdg_desktop(dirs, home)
    except OSError:
        return None


@functools.cache
def desktop() -> Path | None:
    """The user's Desktop; None where there is none on this computer (a server, one on a share).
    Asked once a run of KOLONİ: it is in a chat's instructions, the prompt cache's first part.
    shortcut: one moved while KOLONİ runs is known after a restart; ask again if that is missed."""
    home = _home()
    found = _recorded(home) or home / "Desktop"
    # (A Linux desktop with no such folder has the home folder itself on record.)
    return None if far_or_device(str(found)) or found == home or not found.is_dir() else found


def desktop_told() -> str | None:
    """...as a model is told of it: in the home folder with "~", which keeps the user's name out of
    what goes to its provider."""
    if (found := desktop()) is None:
        return None
    home = _home()
    return f"~{os.sep}{found.relative_to(home)}" if found.is_relative_to(home) else str(found)


def on_desktop(named: str) -> str:
    """A path on the home folder's Desktop, where there is no such folder, as the same on the real
    one; any other as it is."""
    usual, real = _home() / "Desktop", desktop()
    path = Path(named)
    if real is None or not path.is_relative_to(usual) or ".." in path.parts or usual.is_dir():
        return named
    return str(real / path.relative_to(usual))
