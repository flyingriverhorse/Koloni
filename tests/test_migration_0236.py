"""Migration 0236 (0.2.1, k-tmp-sil): the disposable deletes go - `app_settings.disposable_deletes`
and `commands.disposable` leave; every other value stays. Going back adds both again as 0235 had
them: the switch off, no command's note."""

import shutil
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

_AT_0235: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0235 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0235") / "old.db"
    command.upgrade(_config(db), "0235")
    _AT_0235["db"] = db


def _columns(db, table: str) -> dict[str, tuple]:
    """Each column of a table: its type, NOT NULL and default."""
    with sqlite3.connect(db) as conn:
        return {
            name: (kind, notnull, default)
            for _cid, name, kind, notnull, default, _pk in conn.execute(
                f"PRAGMA table_info({table})"
            )
        }


def test_the_switch_and_the_commands_note_go_the_rest_stays_and_going_back_adds_them(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0235["db"], db)
    cfg = _config(db)
    settings, commands = _columns(db, "app_settings"), _columns(db, "commands")
    assert "disposable_deletes" in settings and "disposable" in commands
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET away_minutes = 15, disposable_deletes = 1")

    command.upgrade(cfg, "0236")

    assert _columns(db, "app_settings") == {
        name: one for name, one in settings.items() if name != "disposable_deletes"
    }
    assert _columns(db, "commands") == {
        name: one for name, one in commands.items() if name != "disposable"
    }
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT away_minutes FROM app_settings").fetchone() == (15,)

    command.downgrade(cfg, "0235")
    assert _columns(db, "app_settings") == settings  # (types, NOT NULL, defaults; not order)
    assert _columns(db, "commands") == commands
    with sqlite3.connect(db) as conn:  # (what it held is not kept: its default)
        assert conn.execute(
            "SELECT away_minutes, disposable_deletes FROM app_settings"
        ).fetchone() == (15, 0)

    command.upgrade(cfg, "0236")
    assert "disposable" not in _columns(db, "commands")
