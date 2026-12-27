"""Settings › Your data, Delete old backups: of the copies of the database KOLONİ and its update
script made (`session.backup_made`), all but the newest go, for good. Nothing else in `backups/` is
touched, no link is followed, and the page names no file: it sends back the mark of the list it
showed, and where the list is not that one any more nothing is deleted. Nor is anything where the
one that would stay is not sound."""

import hashlib
import logging
import os
import sqlite3
import stat
import threading
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from alembic.script import ScriptDirectory
from alembic.util import CommandError

from app.config import REPO_ROOT
from app.db.session import backup_made
from app.workspace.copies import _is_link

log = logging.getLogger(__name__)

_one_at_a_time = threading.Lock()


class Backup(NamedTuple):
    """One of KOLONİ's copies as it is on disk now; they sort by when each was made."""

    made: datetime
    changed: int
    size: int
    path: Path


def backups(db_path: Path) -> list[Backup]:
    """KOLONİ's own copies, the newest last: plain files right in `backups/`, never through a link.
    One named later than now (a clock that was ahead, or is behind) is left out: whether it is the
    newest is not known, so it is neither the one that stays nor deleted."""
    folder, now, found = db_path.absolute().parent / "backups", datetime.now(UTC), []
    try:
        names = [] if _is_link(folder) else os.listdir(folder)
    except OSError:  # (none yet, or not ours to read)
        return []
    for name in names:
        made = backup_made(db_path, name)
        if made is None or made > now:
            continue
        try:  # (lstat, not scandir's: Windows lists an old size while a file is written)
            at = (folder / name).lstat()
        except OSError:  # (gone meanwhile)
            continue
        if stat.S_ISREG(at.st_mode):
            found.append(Backup(made, at.st_mtime_ns, at.st_size, folder / name))
    return sorted(found)


def shown(db_path: Path) -> dict | None:
    """What the page asks about (`OldBackupsOut`): how many go, their MB and the largest one's, when
    the one that stays was made and its MB (it may be the backup of a new, nearly empty database),
    and the list's mark. None where there is none to delete."""
    found = backups(db_path)
    if len(found) < 2:
        return None
    sizes = [one.size for one in found[:-1]]
    return {
        "count": len(sizes),
        "mb": _mb(sum(sizes)),
        "largest_mb": _mb(max(sizes)),
        "kept_at": found[-1].made,
        "kept_mb": _mb(found[-1].size),
        "mark": _mark(found),
    }


def _mb(size: int) -> float:
    return max(round(size / 2**20, 1), 0.1 if size else 0.0)  # (0 is said of an empty one alone)


def _mark(found: list[Backup]) -> str:
    told = [(one.path.name, one.size, one.changed) for one in found]
    return hashlib.sha256(repr(told).encode()).hexdigest()


def delete_old(db_path: Path, mark: str) -> dict:
    """Delete what `shown` told of with that mark, and say how it went (`BackupsDeletedOut`). A
    file that cannot be deleted stops none of the others."""
    with _one_at_a_time:
        found = backups(db_path)
        if len(found) < 2 or _mark(found) != mark:
            return {"refused": "changed"}
        if (why := _not_sound(found[-1].path)) is not None:
            log.warning("no old backup deleted: %s is not sound: %s", found[-1].path.name, why)
            return {"refused": "not_sound"}
        if backups(db_path) != found:  # (that look takes seconds for a large one)
            return {"refused": "changed"}
        deleted, left = 0, 0
        for one in found[:-1]:
            try:
                one.path.unlink(missing_ok=True)
                deleted += 1
            except OSError as exc:
                left += 1
                log.warning("old backup not deleted: %s", exc)
        log.info("%d old backups deleted; %s stays", deleted, found[-1].path.name)
        return {"deleted": deleted, "left": left}


def _not_sound(copy: Path) -> str | None:
    """Why the copy is no whole KOLONİ database this KOLONİ can open; None: it is. Only read:
    `immutable` leaves no -wal or -shm beside it. As that also looks past a journal, one with
    anything in it (a copy cut short, or being written) is not sound."""
    try:
        for end in ("-journal", "-wal"):
            beside = copy.with_name(copy.name + end)
            if beside.exists() and beside.stat().st_size:
                return f"{beside.name} is not empty"
        with closing(sqlite3.connect(f"{copy.as_uri()}?mode=ro&immutable=1", uri=True)) as conn:
            (at,) = conn.execute("SELECT version_num FROM alembic_version").fetchone() or (None,)
            if at is None:
                return "no schema"
            ScriptDirectory(str(REPO_ROOT / "alembic")).get_revision(at)
            (said,) = conn.execute("PRAGMA quick_check(1)").fetchone()
            return None if said == "ok" else said
    except (sqlite3.Error, OSError, CommandError) as exc:
        return str(exc)
