"""Settings › Your data, Delete old backups (27 Dec 2026): of KOLONİ's own copies of its database all
but the newest go, for good. It is asked with the numbers of a list and that list's mark; where the
list is another one by then, or the one that stays is not sound, nothing goes. Only temporary folders
and databases here."""

import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest
from alembic.script import ScriptDirectory

from app import old_backups
from app.db import session
from app.db.session import STAMP, back_up_daily, backup_made, upgrade_db
from tests.keyed import NO_ORIGIN, OWN

URL = "/api/storage/delete-old-backups"
DAY = datetime(2026, 11, 14, 9, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def sound(tmp_path_factory) -> bytes:
    """A KOLONİ database as SQLite's online backup leaves it."""
    db = tmp_path_factory.mktemp("sound") / "koloni.db"
    upgrade_db(db)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")  # (as KOLONİ runs it, and its copies keep)
    back_up_daily(db, DAY)
    (copy,) = (db.parent / "backups").iterdir()
    return copy.read_bytes()


@pytest.fixture
def db(tmp_path, sound) -> Path:
    """Where a database is, with three backups beside it: a migration's, an update's, the day's."""
    folder = tmp_path / "data" / "backups"
    folder.mkdir(parents=True)
    (folder / "koloni-0180-20261110T080000.db").write_bytes(b"x" * 2**20)
    (folder / "koloni-20261111T080000.db").write_bytes(b"x" * 2**20)
    (folder / "daily-koloni-20261114T090000.db").write_bytes(sound)
    return folder.parent / "koloni.db"


def there(db: Path) -> set[str]:
    return {one.name for one in (db.parent / "backups").iterdir()}


NEWEST = "daily-koloni-20261114T090000.db"


def delete(db: Path) -> dict:
    asked = old_backups.shown(db)
    assert asked is not None
    return old_backups.delete_old(db, asked["mark"])


def link(at: Path, to: Path) -> None:
    """A link to a folder: a junction on Windows, where a symlink needs a right."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(to), str(at))
    else:
        os.symlink(to, at, target_is_directory=True)


# --- the names -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "place",
    [
        PureWindowsPath("C:/Users/A b/KOLONİ [1]/data"),
        PurePosixPath("/home/a/koloni (1)/data"),
        PurePosixPath("/Users/a/Library/koloni/data"),
    ],
)
def test_only_the_names_koloni_gives_are_its_own_wherever_the_folder_is(place):
    db = place / "koloni.db"
    at = datetime(2026, 11, 14, 9, 0, 1, tzinfo=UTC)
    assert backup_made(db, "daily-koloni-20261114T090001.db") == at
    assert backup_made(db, "koloni-0186-20261114T090001.db") == at
    # (the update script's: this machine's time)
    here = datetime(2026, 11, 14, 9, 0, 1).astimezone(UTC)
    assert backup_made(db, "koloni-20261114T090001.db") == here
    for other in [
        "koloni.db",
        "koloni-mine.db",
        "koloni-keep-20261114T090001.db",
        "koloni-old-20261114T090001.db",
        "koloni-test_2-20261114T090001.db",
        "daily-koloni-mine.db",
        "koloni-before the move-20261114T090001.db",
        "my-koloni-20261114T090001.db",
        "koloni-0186-20261114T090001.db.part",
        "daily-koloni-20261114T090001.db.part",
        "daily-koloni-20261114T090001.db-wal",
        "daily-koloni-20261114T090001.db\n",
        "daily-other-20261114T090001.db",
        "koloni-0186-20261314T090001.db",  # (no such month)
        "koloni-00000000T000000.db",
        "../koloni-0186-20261114T090001.db",
        "kolonixdb-20261114T090001.db",
    ]:
        assert backup_made(db, other) is None, other
    # (a name with signs of its own is taken as it is, no pattern)
    assert backup_made(place / "k.l+n.db", "k.l+n-20261114T090001.db") is not None
    assert backup_made(place / "k.l+n.db", "kol+n-20261114T090001.db") is None


def test_what_koloni_writes_is_known_as_its_own(tmp_path):
    from alembic import command

    from tests.test_migration_0002 import _config

    db = tmp_path / "koloni.db"
    command.upgrade(_config(db), "0066")
    upgrade_db(db)  # (one before the migration)
    back_up_daily(db)
    names = there(db)
    assert len(names) == 2
    assert all(backup_made(db, name) for name in names), names
    # (a schema of another form would be no copy of KOLONİ's by its name: neither counted nor tidied)
    schemas = ScriptDirectory.from_config(_config(db)).walk_revisions()
    assert not [one.revision for one in schemas if not re.fullmatch("[0-9]+", one.revision)]


def test_the_update_scripts_name_theirs_so():
    scripts = Path(__file__).resolve().parent.parent / "scripts"
    windows = (scripts / "update.ps1").read_text("utf-8")
    assert "data/backups/koloni-$(Get-Date -Format 'yyyyMMddTHHmmss').db" in windows
    assert "data/backups/koloni-$(date +%Y%m%dT%H%M%S).db" in (scripts / "update.sh").read_text(
        "utf-8"
    )


# --- what goes, and what stays ---------------------------------------------------------------


def test_all_but_the_newest_of_both_kinds_go(db):
    asked = old_backups.shown(db)
    assert asked is not None
    assert (asked["count"], asked["mb"], asked["kept_at"]) == (2, 2.0, DAY)
    whole = (db.parent / "backups" / NEWEST).stat().st_size
    assert (asked["kept_mb"], asked["largest_mb"]) == (round(whole / 2**20, 1), 1.0)
    assert old_backups.delete_old(db, asked["mark"]) == {"deleted": 2, "left": 0}
    assert there(db) == {NEWEST}  # (and nothing left beside it by the look at it)
    assert old_backups.shown(db) is None  # (one alone: nothing to ask)


def test_the_newest_may_be_the_one_before_a_migration(db, sound):
    newest = "koloni-0185-20261115T000000.db"
    (db.parent / "backups" / newest).write_bytes(sound)
    assert delete(db) == {"deleted": 3, "left": 0}
    assert there(db) == {newest}


def test_a_newest_that_may_hold_less_is_told_by_its_size(db):
    """The database was lost and a new one made: its backup is the newest, and nearly empty."""
    folder = db.parent / "backups"
    (folder / "koloni-20261111T080000.db").write_bytes(b"x" * 5 * 2**20)
    (folder / NEWEST).write_bytes(b"x" * 300_000)
    asked = old_backups.shown(db)
    assert asked is not None
    assert (asked["kept_mb"], asked["largest_mb"], asked["mb"]) == (0.3, 5.0, 6.0)
    (folder / NEWEST).write_bytes(b"x" * 3_000)
    asked = old_backups.shown(db)
    assert asked is not None and asked["kept_mb"] == 0.1  # (never 0 of one that holds something)


def test_none_or_one_is_nothing_to_delete(tmp_path, sound):
    db = tmp_path / "koloni.db"
    assert old_backups.shown(db) is None
    (tmp_path / "backups").mkdir()
    assert old_backups.shown(db) is None
    (tmp_path / "backups" / NEWEST).write_bytes(sound)
    assert old_backups.shown(db) is None
    assert old_backups.delete_old(db, "0" * 64) == {"refused": "changed"}
    assert there(db) == {NEWEST}


def test_a_folder_that_cannot_be_read_has_none(db, monkeypatch):
    def shut(_folder):
        raise PermissionError(13, "not yours")

    monkeypatch.setattr(os, "listdir", shut)
    assert old_backups.shown(db) is None
    assert old_backups.delete_old(db, "0" * 64) == {"refused": "changed"}


def test_nothing_else_in_the_folder_is_counted_or_touched(db, tmp_path):
    folder = db.parent / "backups"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "koloni-0100-20260101T000000.db").write_bytes(b"theirs")
    others = {
        "notes.txt",
        "koloni-mine.db",
        "koloni-keep-20260101T000000.db",
        "koloni-0099-20261116T000000.db.part",
        "daily-koloni-20261116T000000.db.part",
        "other-20260101T000000.db",
    }
    for name in others:
        (folder / name).write_bytes(b"not ours")
    # A folder, and a link to one, of a backup's name - older than all, and newer.
    for name in ("koloni-0001-20250101T000000.db", "koloni-0001-20261117T000000.db"):
        (folder / name).mkdir()
        (folder / name / "in.txt").write_text("in")
        others.add(name)
    for name in ("koloni-0002-20250101T000000.db", "koloni-0002-20261117T000000.db"):
        link(folder / name, outside)
        others.add(name)
    asked = old_backups.shown(db)
    assert asked is not None and (asked["count"], asked["kept_at"]) == (2, DAY)
    assert old_backups.delete_old(db, asked["mark"]) == {"deleted": 2, "left": 0}
    assert there(db) == {NEWEST, *others}
    assert (outside / "koloni-0100-20260101T000000.db").read_bytes() == b"theirs"
    assert (folder / "koloni-0001-20250101T000000.db" / "in.txt").exists()


def test_a_link_to_a_file_is_no_backup(db, tmp_path):
    theirs = tmp_path / "theirs.db"
    theirs.write_bytes(b"theirs")
    at = db.parent / "backups" / "koloni-0002-20250101T000000.db"
    try:
        os.symlink(theirs, at)
    except OSError:
        pytest.skip("no right to make a link here")
    assert delete(db) == {"deleted": 2, "left": 0}
    assert at.is_symlink() and theirs.read_bytes() == b"theirs"


def test_a_backups_folder_that_is_a_link_is_not_followed(db):
    real = db.parent / "elsewhere"
    (db.parent / "backups").rename(real)
    link(db.parent / "backups", real)
    assert old_backups.shown(db) is None
    assert old_backups.delete_old(db, "0" * 64) == {"refused": "changed"}
    assert len(list(real.iterdir())) == 3


def test_one_named_later_than_now_is_neither_the_one_that_stays_nor_deleted(db):
    # (A clock that was ahead: it is not the newest. Or one that is behind now: it is.)
    ahead = f"daily-koloni-{(datetime.now(UTC) + timedelta(days=2)).strftime(STAMP)}.db"
    (db.parent / "backups" / ahead).write_bytes(b"ahead")
    asked = old_backups.shown(db)
    assert asked is not None and (asked["count"], asked["kept_at"]) == (2, DAY)
    assert delete(db) == {"deleted": 2, "left": 0}
    assert there(db) == {NEWEST, ahead}


# --- the one that stays has to be sound --------------------------------------------------------


def _cut(copy: Path) -> None:
    whole = copy.read_bytes()
    copy.write_bytes(whole[: len(whole) // 2])


def _no_koloni(copy: Path) -> None:
    copy.unlink()
    with closing(sqlite3.connect(copy)) as conn:
        conn.execute("CREATE TABLE mine (x)")
        conn.commit()


def _of_a_newer(copy: Path) -> None:
    with closing(sqlite3.connect(copy)) as conn:
        conn.execute("UPDATE alembic_version SET version_num = '9999'")
        conn.commit()


@pytest.mark.parametrize(
    "spoil",
    [
        _cut,
        _no_koloni,
        _of_a_newer,
        lambda copy: copy.write_bytes(b""),
        lambda copy: copy.write_bytes(b"not a database" * 1000),
        # (what a copy cut short leaves beside it: its pages are not all its own yet)
        lambda copy: copy.with_name(copy.name + "-journal").write_bytes(b"x"),
        lambda copy: copy.with_name(copy.name + "-wal").write_bytes(b"x"),
    ],
)
def test_where_the_newest_is_not_sound_nothing_goes(db, spoil):
    spoil(db.parent / "backups" / NEWEST)
    before = there(db)
    assert delete(db) == {"refused": "not_sound"}
    assert there(db) == before


def test_a_backup_being_written_is_safe_and_so_are_the_others(db):
    """`_back_up` writes under the copy's own name: half of it there, it is the newest."""
    folder = db.parent / "backups"
    asked = old_backups.shown(db)
    assert asked is not None
    half = folder / "koloni-0185-20261116T000000.db"
    seen: list[dict] = []

    def between(*_):
        if not seen:
            # what was asked before it began, then what is asked now
            seen.append(old_backups.delete_old(db, asked["mark"]))
            seen.append(delete(db))

    with closing(sqlite3.connect(folder / NEWEST)) as whole, closing(sqlite3.connect(half)) as copy:
        whole.backup(copy, pages=50, progress=between)
    assert seen == [{"refused": "changed"}, {"refused": "not_sound"}]
    assert {half.name, "koloni-20261111T080000.db"} <= there(db)
    assert delete(db) == {"deleted": 3, "left": 0}
    assert half.name in there(db)


# --- what was asked about is what goes ----------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        lambda f: (f / "koloni-0170-20261101T000000.db").write_bytes(b"one more"),
        lambda f: (f / "koloni-0170-20261115T000000.db").write_bytes(b"a newer one"),
        lambda f: (f / "koloni-20261111T080000.db").unlink(),
        lambda f: (f / "koloni-20261111T080000.db").write_bytes(b"another"),
        lambda f: (f / NEWEST).unlink(),
        lambda f: (f / NEWEST).write_bytes(b"the one that stays, of another size"),
    ],
)
def test_a_list_that_changed_since_the_question_deletes_nothing(db, change):
    asked = old_backups.shown(db)
    assert asked is not None
    change(db.parent / "backups")
    before = there(db)
    assert old_backups.delete_old(db, asked["mark"]) == {"refused": "changed"}
    assert there(db) == before
    again = old_backups.shown(db)
    assert again is not None and again["mark"] != asked["mark"]


def test_one_made_while_the_newest_is_looked_at_stops_it_too(db, monkeypatch):
    look = old_backups._not_sound

    def slow(copy):
        (db.parent / "backups" / "koloni-0185-20261116T000000.db").write_bytes(b"made meanwhile")
        return look(copy)

    monkeypatch.setattr(old_backups, "_not_sound", slow)
    assert delete(db) == {"refused": "changed"}
    assert len(there(db)) == 4


def test_two_presses_at_once_delete_once(db, monkeypatch):
    asked = old_backups.shown(db)
    assert asked is not None
    look, inside, most = old_backups._not_sound, [], []

    def slow(copy):
        inside.append(copy)
        most.append(len(inside))
        time.sleep(0.05)
        try:
            return look(copy)
        finally:
            inside.pop()

    monkeypatch.setattr(old_backups, "_not_sound", slow)
    said: list[dict] = []
    presses = [
        threading.Thread(target=lambda: said.append(old_backups.delete_old(db, asked["mark"])))
        for _ in range(2)
    ]
    for one in presses:
        one.start()
    for one in presses:
        one.join()
    assert sorted(said, key=str) == [{"deleted": 2, "left": 0}, {"refused": "changed"}]
    assert most == [1] and there(db) == {NEWEST}


# --- a file that does not go ---------------------------------------------------------------------


def test_one_that_cannot_be_deleted_stops_none_of_the_others(db, monkeypatch, caplog):
    held = "koloni-0180-20261110T080000.db"  # (the oldest: the first tried)
    unlink = Path.unlink

    def refused(self, missing_ok=False):
        if self.name == held:
            raise PermissionError(13, "in use", str(self))
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", refused)
    assert delete(db) == {"deleted": 1, "left": 1}
    assert there(db) == {NEWEST, held}
    assert held in caplog.text
    monkeypatch.undo()
    assert delete(db) == {"deleted": 1, "left": 0}  # (asked again: it goes)


@pytest.mark.skipif(sys.platform != "win32", reason="an open file is deleted elsewhere")
def test_one_open_in_another_program_stays_on_windows(db):
    with (db.parent / "backups" / "koloni-0180-20261110T080000.db").open("rb"):
        assert delete(db) == {"deleted": 1, "left": 1}


def test_one_gone_by_itself_meanwhile_is_no_failure(db, monkeypatch):
    unlink = Path.unlink

    def beaten(self, missing_ok=False):
        os.unlink(self)  # (a start's own tidying was first)
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", beaten)
    assert delete(db) == {"deleted": 2, "left": 0}


def test_a_start_that_tidies_beside_it_is_not_stopped_by_one_already_gone(tmp_path, monkeypatch):
    from alembic import command

    from tests.test_migration_0002 import _config

    db = tmp_path / "koloni.db"
    command.upgrade(_config(db), "0066")
    (tmp_path / "backups").mkdir()
    for n in range(session.BACKUPS_KEPT + 1):
        (tmp_path / "backups" / f"koloni-0060-2026010{n + 1}T000000.db").write_bytes(b"old")
    unlink = Path.unlink

    def beaten(self, missing_ok=False):
        os.unlink(self)
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", beaten)
    upgrade_db(db)
    assert len(there(db)) == session.BACKUPS_KEPT


# --- the route ------------------------------------------------------------------------------------


def test_the_page_is_told_the_numbers_and_sends_back_the_mark_alone(client, settings, sound):
    assert client.get("/api/storage").json()["old_backups"] is None
    folder = settings.db_path.parent / "backups"
    folder.mkdir(exist_ok=True)
    (folder / "koloni-0180-20261110T080000.db").write_bytes(b"x" * 2**20)
    (folder / NEWEST).write_bytes(sound)
    asked = client.get("/api/storage").json()["old_backups"]
    assert (asked["count"], asked["mb"]) == (1, 1.0)
    assert datetime.fromisoformat(asked["kept_at"]) == DAY
    # No name, no path, nothing but a mark; and only from the app's own page.
    for body in ({}, {"mark": asked["mark"], "path": str(folder)}, {"names": [NEWEST]}):
        assert client.post(URL, json=body, headers=OWN).status_code == 422
    assert client.post(URL, json={"mark": asked["mark"]}, headers=NO_ORIGIN).status_code == 403
    assert client.post(URL, json={"mark": NEWEST}, headers=OWN).json()["refused"] == "changed"
    assert len(there(settings.db_path)) == 2
    said = client.post(URL, json={"mark": asked["mark"]}, headers=OWN)
    assert said.json() == {"deleted": 1, "left": 0, "refused": None}
    assert there(settings.db_path) == {NEWEST}
    assert settings.db_path.exists()
