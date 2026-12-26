"""The page key, kept from one start to the next (`runtime/page/koloni.key`): an open tab and a
bookmark work after a restart. A file of its own, not a row of the database, whose copies go into
exports and backups and which a restore replaces; and beside `data/`, which a restore moves away.
No agent opens it (`workspace.never`; a command: `own_data`, by its folder, and by its name where a
line cannot be read, as the database)."""

import contextlib
import logging
import os
import re
import secrets
import stat
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

FOLDER, NAME = "page", "koloni.key"
_KEY = re.compile(r"[A-Za-z0-9_-]{43}")  # (what `secrets.token_urlsafe(32)` makes)


def at_start(runtime_root: Path) -> str:
    """The kept key; a new one, kept, where the file is missing, unreadable or holds no key. Where
    it cannot be written the log says so, and the new key is this start's only."""
    path = runtime_root / FOLDER / NAME
    if kept := _read(path):
        return kept
    try:
        return _keep(path)
    except OSError as exc:
        log.warning("the page's key cannot be kept (%s): the next start makes a new link", exc)
        return secrets.token_urlsafe(32)


def renew(runtime_root: Path) -> str:
    """A new key, kept in place of the one before; OSError where it cannot be written."""
    return _keep(runtime_root / FOLDER / NAME, over=True)


def _linked(folder: Path) -> bool:
    return folder.is_symlink() or folder.is_junction()


def _read(path: Path) -> str | None:
    """The key a file holds; None for no file, a link or a folder in its place, a link in its
    folder's, or anything that is no key."""
    try:
        if _linked(path.parent) or not stat.S_ISREG(path.lstat().st_mode):
            return None  # (a link is never followed)
        with path.open(encoding="ascii") as file:
            text = file.read(100).strip()
    except (OSError, ValueError):
        return None
    return text if _KEY.fullmatch(text) else None


def _keep(path: Path, over: bool = False) -> str:
    """A new key written whole or not at all, for the owner only (`mkstemp`); the key now kept:
    that of another start that was first, unless `over`."""
    key = secrets.token_urlsafe(32)
    if _linked(path.parent):
        raise OSError(f"{path.parent} is a link")
    path.parent.mkdir(mode=0o700, exist_ok=True)
    handle, part = tempfile.mkstemp(dir=path.parent, prefix="new-", suffix=NAME)
    try:
        with os.fdopen(handle, "w", encoding="ascii") as out:
            out.write(key)
            out.flush()
            os.fsync(out.fileno())
        if not over:
            with contextlib.suppress(OSError):  # (there is a file, or the disk has no hard links)
                os.link(part, path)  # never over another start's, as a replace is
                return key
            if theirs := _read(path):
                return theirs
        os.replace(part, path)  # (a link there goes itself, not what it leads to)
        return key
    finally:
        Path(part).unlink(missing_ok=True)
