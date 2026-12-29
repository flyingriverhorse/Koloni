"""The database engine, its sessions, its migrations, and the routine copies and tidying done at
the start."""

import json
import logging
import re
import sqlite3
from contextlib import closing, suppress
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import REPO_ROOT
from app.judge import whole

log = logging.getLogger(__name__)

# The escape of half a surrogate pair (d800-dfff) in a JSON column's text: `json.dumps` keeps a
# lone one so.
SURROGATE_ESCAPE = re.compile(r"\\u[dD][89a-fA-F][0-9a-fA-F]{2}")


def _whole_json(value: object) -> object:
    """A loaded JSON value, each of its strings - keys too - with a lone surrogate the
    replacement character (`judge.whole`)."""
    if isinstance(value, str):
        return whole(value)
    if isinstance(value, list):
        return [_whole_json(one) for one in value]
    if isinstance(value, dict):
        return {_whole_json(key): _whole_json(one) for key, one in value.items()}
    return value


def json_loads(text: str) -> object:
    """A JSON column as it is read: a lone surrogate kept in it - a model's lone "\\ud83d" from
    before its parser replaced it, an agent's tool arguments (a card's options) - is the
    replacement character: a reply that holds one fails whole (the chat, To-do, the decision
    log). Walked once loaded, not replaced in the text: an escaped pair is one character only
    once loaded. Text with no such escape - nearly all - is only loaded."""
    loaded = json.loads(text)
    return _whole_json(loaded) if SURROGATE_ESCAPE.search(text) else loaded


def make_engine(db_path: Path) -> Engine:
    """A SQLite engine for the file at `db_path` (its folder is made): usable from any thread,
    WAL journal, foreign keys on, JSON columns loaded through `json_loads`. Nobody waits for a
    connection: past the 5 kept open one more is opened, and closed after its use."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        json_deserializer=json_loads,
        # A route on the event loop that waits for one stops the loop - and only the loop can give
        # one back: at 16 requests at once the default ceiling (15) froze the server, 30 s for each
        # that waited. (`NullPool` has no ceiling either, but opens a connection each time:
        # a small read 1.5 ms, not 0.06.)
        max_overflow=-1,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions on `engine` whose objects stay loaded after a commit."""
    return sessionmaker(engine, expire_on_commit=False)


BACKUPS_KEPT = 5
DAILY_KEPT = 3
STAMP = "%Y%m%dT%H%M%S"


def backup_made(db_path: Path, name: str) -> datetime | None:
    """When the copy of that name in `backups/` was made, by its name; None for a name that is none
    of KOLONİ's: `daily-<db>-<time>.db` (`back_up_daily`), `<db>-<schema>-<time>.db` (`_back_up`;
    a schema is a number: `koloni-keep-<time>.db` is the user's), and `<db>-<time>.db`
    (scripts/update.ps1 and .sh: the machine's own time, the others UTC)."""
    db = re.escape(db_path.stem)
    kinds = rf"(?:(daily-{db})|{db}(?:-(\d+))?)-(\d{{8}}T\d{{6}})\.db"
    if (its := re.fullmatch(kinds, name, re.ASCII)) is None:
        return None
    daily, schema, at = its.groups()
    try:
        made = datetime.strptime(at, STAMP)
        return made.replace(tzinfo=UTC) if daily or schema else made.astimezone(UTC)
    except (ValueError, OSError, OverflowError):  # (no such day; a year the system has no zone for)
        return None


class NewerData(Exception):
    """The database was last used by a newer KOLONİ; the message says so, and what to do."""


def upgrade_db(db_path: Path) -> None:
    """Bring the database at `db_path` to the newest schema (Alembic `head`); where one exists
    already and is to be changed, `_back_up` copies it first. `NewerData`, with nothing copied or
    changed, where its schema is not known to this KOLONİ."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    if db_path.exists():
        _back_up(db_path, ScriptDirectory.from_config(cfg))
    command.upgrade(cfg, "head")


def _back_up(db_path: Path, schemas: ScriptDirectory) -> None:
    """A copy of a database about to be moved to a newer schema, beside it in `backups/`, so a
    migration that goes wrong loses nothing; the last BACKUPS_KEPT are kept. It holds what the
    database holds - API keys too - and stays on this machine like the database itself."""
    with closing(sqlite3.connect(db_path)) as conn:
        try:
            (at,) = conn.execute("SELECT version_num FROM alembic_version").fetchone() or (None,)
        except sqlite3.OperationalError:
            at = None  # no schema yet: nothing of the user's to keep
        if at is None or at == schemas.get_current_head():
            return
        try:
            schemas.get_revision(at)
        except CommandError:
            raise NewerData(
                f"This data was last used by a newer KOLONİ: {db_path.parent.parent} "
                f"(database version {at}, which this one does not know). Nothing in it was "
                "changed. Start the newer KOLONİ, or update this one."
            ) from None
        backups = db_path.parent / "backups"
        backups.mkdir(exist_ok=True)
        _copy(conn, backups / f"{db_path.stem}-{at}-{datetime.now(UTC).strftime(STAMP)}.db")
    ours = [p for p in backups.glob(f"{db_path.stem}-*.db") if backup_made(db_path, p.name)]
    old = sorted(ours, key=lambda p: p.stat().st_mtime)
    for gone in old[:-BACKUPS_KEPT]:
        gone.unlink(missing_ok=True)  # (Delete old backups may have had it: `app.old_backups`)


def _copy(conn: sqlite3.Connection, to: Path) -> None:
    """Copy the database `conn` is open on to `to`, with SQLite's own online backup."""
    # SQLite's own online backup: a consistent copy, the WAL's pages included.
    with closing(sqlite3.connect(to)) as copy:
        conn.backup(copy)


def back_up_daily(db_path: Path, at: datetime | None = None) -> None:
    """The routine copy, at the start (`app.main.run`): where none was made this UTC date, a copy
    in `backups/`, and the last DAILY_KEPT kept. Named `daily-…`, with its time: the copies
    before a migration (`_back_up`) neither count these nor are deleted here, and a copy's age
    is its name's, not the file's. One named later than now (a clock that was ahead) is no copy
    of today, and the first to go. One that fails is logged, and what it left is no copy
    (`.part`, deleted): KOLONİ starts all the same.
    shortcut: on the start path (0.5 s for 200 MB on an SSD), and only there - a KOLONİ left
    running makes none; run it in a thread, on the clock too, if a database grows past a few GB
    or a start is rare.
    shortcut: the rename is tried once (`backup._move` tries again for a virus scanner, but
    this module imports nothing of the app's); a copy lost to one is made at the next start."""
    at = at or datetime.now(UTC)
    backups = db_path.parent / "backups"
    name = f"daily-{db_path.stem}-{{}}.db".format
    made = backups / name(at.strftime(STAMP))
    part = made.with_name(made.name + ".part")
    try:
        for cut_short in backups.glob(name("*") + ".part"):  # (of a start that was killed)
            cut_short.unlink()
        kept = sorted(backups.glob(name("[0-9]" * 8 + "T" + "[0-9]" * 6)))
        past = [one for one in kept if one.name <= made.name]
        if past and past[-1].name.rpartition("T")[0] == made.name.rpartition("T")[0]:
            return
        backups.mkdir(exist_ok=True)
        with closing(sqlite3.connect(db_path)) as conn:
            _copy(conn, part)
        part.replace(made)
        ahead = [one for one in kept if one.name > made.name]
        for gone in [*ahead, *past, made][:-DAILY_KEPT]:
            gone.unlink()
    except (sqlite3.Error, OSError) as exc:  # (no room, a file held: nothing to stop a start for)
        log.warning("database not copied: %s", exc)
        with suppress(OSError):
            part.unlink(missing_ok=True)


# An event is kept for a page that reconnects (`EventBus.replay`, after the snapshot it loaded):
# the page itself is drawn from the tables, never from old events. Kept all the same: injection
# warnings (`injection` lists them all) and the newest, whose id SQLite would hand out again.
EVENTS_KEPT_DAYS = 30
OLD_EVENTS = (
    f"DELETE FROM events WHERE created_at < datetime('now', '-{EVENTS_KEPT_DAYS} days') "
    "AND type != 'injection.warned' AND id < (SELECT MAX(id) FROM events)"
)
# VACUUM only when this much of the file is free pages: it rewrites the whole file.
VACUUM_FREE_BYTES = 64 * 1024 * 1024
VACUUM_FREE_SHARE = 0.25


def tidy_db(db_path: Path) -> None:
    """At the start, nothing running yet: old events deleted, then the file compacted where much
    of it is free. Two pragmas when there is nothing to do."""
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            conn.execute(OLD_EVENTS)
        (pages,), (free,), (size,) = (
            conn.execute(f"PRAGMA {name}").fetchone()
            for name in ("page_count", "freelist_count", "page_size")
        )
        if free * size <= VACUUM_FREE_BYTES or free <= pages * VACUUM_FREE_SHARE:
            return
        before = db_path.stat().st_size
        conn.execute("VACUUM")
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # (else the WAL holds the new pages)
        log.info(
            "database compacted: %.0f MB -> %.0f MB", before / 2**20, db_path.stat().st_size / 2**20
        )
    except sqlite3.Error as exc:  # (busy, or no room for VACUUM's copy: KOLONİ starts all the same)
        log.warning("database not tidied: %s", exc)
    finally:
        conn.close()
