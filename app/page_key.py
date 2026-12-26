"""The page key, kept from one start to the next (`runtime/page-key`): an open tab and a bookmark
work after a restart. A file of its own, not a row of the database, whose copies go into exports
and backups and which a restore replaces; and beside `data/`, which a restore moves away. No agent
opens it (`own_data.HELD`, `workspace.never`)."""

import contextlib
import logging
import os
import re
import secrets
import stat
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)

NAME = "page-key"
_KEY = re.compile(r"[A-Za-z0-9_-]{43}")  # (what `secrets.token_urlsafe(32)` makes)


def at_start(runtime_root: Path) -> str:
    """The kept key; a new one, kept, where the file is missing, unreadable or holds no key. Where
    it cannot be written the log says so, and the new key is this start's only."""
    path = runtime_root / NAME
    if kept := _read(path):
        return kept
    try:
        return _keep(path)
    except OSError as exc:
        log.warning("the page's key cannot be kept (%s): the next start makes a new link", exc)
        return secrets.token_urlsafe(32)


def renew(runtime_root: Path) -> str:
    """A new key, kept in place of the one before; OSError where it cannot be written."""
    return _keep(runtime_root / NAME, over=True)


def _read(path: Path) -> str | None:
    """The key a file holds; None for no file, a link or a folder in its place, or anything that is
    no key."""
    try:
        if not stat.S_ISREG(path.lstat().st_mode):  # (a link is never followed)
            return None
        with path.open(encoding="ascii") as file:
            text = file.read(100).strip()
    except (OSError, ValueError):
        return None
    return text if _KEY.fullmatch(text) else None


def _keep(path: Path, over: bool = False) -> str:
    """A new key written whole or not at all, for the owner only (`mkstemp`); the key now kept:
    that of another start that was first, unless `over`."""
    key = secrets.token_urlsafe(32)
    handle, part = tempfile.mkstemp(dir=path.parent, prefix=f"{NAME}.")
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
