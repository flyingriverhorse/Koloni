"""Migration 0206 (0.1.11): a command has no time limit by default - the column's default is 0,
and the app's row that said 10 says 0 (a row cannot tell a choice from the old default); any other
value stays; going back puts the default back and holds the row to the old 10 to 60 minutes (the
old version refuses every command at 0, and every one asking for none under its 2 minutes)."""

import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config


def _default(db) -> str:
    with sqlite3.connect(db) as conn:
        (found,) = [
            r[4]
            for r in conn.execute("PRAGMA table_info(app_settings)")
            if r[1] == "longest_command"
        ]
    return found


def _longest(db) -> int:
    with sqlite3.connect(db) as conn:
        return conn.execute("SELECT longest_command FROM app_settings").fetchone()[0]


@pytest.mark.parametrize(("before", "after"), [(10, 0), (25, 25), (60, 60)])
def test_the_old_default_becomes_no_limit_and_going_back_takes_it_back(tmp_path, before, after):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0205")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET longest_command = ?, lead_work = 'itself'", (before,))
    assert _default(db) == "'10'"
    command.upgrade(cfg, "0206")
    assert (_longest(db), _default(db)) == (after, "'0'")
    with sqlite3.connect(db) as conn:  # (nothing else of the row moves)
        assert conn.execute("SELECT lead_work FROM app_settings").fetchone() == ("itself",)
    command.downgrade(cfg, "0205")
    assert (_longest(db), _default(db)) == (before, "'10'")  # (0 back to 10; the rest stay)
    # (a row made after going back takes the old default)
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM app_settings")
        conn.execute("INSERT INTO app_settings (id) VALUES (1)")
    assert _longest(db) == 10


@pytest.mark.parametrize(("set_since", "back"), [(0, 10), (1, 10), (9, 10), (61, 60), (1440, 60)])
def test_going_back_holds_a_value_made_since_to_the_old_range(tmp_path, set_since, back):
    db = tmp_path / "new.db"
    cfg = _config(db)
    command.upgrade(cfg, "0206")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET longest_command = ?", (set_since,))
    command.downgrade(cfg, "0205")
    assert _longest(db) == back
