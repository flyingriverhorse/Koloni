"""Migration 0208 (0.1.12): Settings › Limits' Candidates at most and Evolve rounds - the app's row
from before gets 3 and 4, a row made later takes them too; going back drops both and keeps the
row's other values."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _names(db) -> list[str]:
    with sqlite3.connect(db) as conn:
        return [row[1] for row in conn.execute("PRAGMA table_info(app_settings)")]


def test_the_row_from_before_gets_3_and_4_and_going_back_drops_them(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0207")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET spawn_max_agents = 9")
    command.upgrade(cfg, "0208")
    with sqlite3.connect(db) as conn:
        got = conn.execute(
            "SELECT candidates_most, evolve_rounds, spawn_max_agents FROM app_settings"
        ).fetchall()
        assert got == [(3, 4, 9)]
        conn.execute("DELETE FROM app_settings")
        conn.execute("INSERT INTO app_settings (id) VALUES (1)")
        made = conn.execute("SELECT candidates_most, evolve_rounds FROM app_settings").fetchall()
        assert made == [(3, 4)]
        conn.execute("UPDATE app_settings SET spawn_max_agents = 9")
    command.downgrade(cfg, "0207")
    names = _names(db)
    assert "candidates_most" not in names and "evolve_rounds" not in names
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, spawn_max_agents FROM app_settings").fetchall() == [(1, 9)]
