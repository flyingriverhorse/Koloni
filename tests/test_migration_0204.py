"""Migration 0204 (command gate slice 4): a command Full auto's judge finds risky asks the user -
the column's default is "ask", and the app's row that said "refuse" says "ask" (a row cannot tell
a choice from the old default); going back puts the default back and leaves the row."""

import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config


def _default(db) -> str:
    with sqlite3.connect(db) as conn:
        (found,) = [
            r[4] for r in conn.execute("PRAGMA table_info(app_settings)") if r[1] == "judge_risky"
        ]
    return found


def _risky(db) -> str:
    with sqlite3.connect(db) as conn:
        return conn.execute("SELECT judge_risky FROM app_settings").fetchone()[0]


@pytest.mark.parametrize("before", ["refuse", "ask"])
def test_risky_asks_and_going_back_leaves_the_row(tmp_path, before):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0203")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET judge_risky = ?, lead_work = 'itself'", (before,))
    assert _default(db) == "'refuse'"
    command.upgrade(cfg, "0204")
    assert (_risky(db), _default(db)) == ("ask", "'ask'")
    with sqlite3.connect(db) as conn:  # (nothing else of the row moves)
        assert conn.execute("SELECT lead_work FROM app_settings").fetchone() == ("itself",)
    command.downgrade(cfg, "0203")
    assert (_risky(db), _default(db)) == ("ask", "'refuse'")
    # (a row made after going back takes the old default)
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM app_settings")
        conn.execute("INSERT INTO app_settings (id) VALUES (1)")
    assert _risky(db) == "refuse"
