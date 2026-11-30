"""Migration 0205 (night mode slice 2): `away_runs.word`, Go away's "Your word for tonight" - a night
from before has none; going back drops the column and keeps the night."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def test_the_word_is_added_empty_and_going_back_drops_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0204")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO away_runs (id, project_id, conversation_id, run_id, status, jobs, "
            "kept_out, tried, created_at) VALUES ('a1', 'p', 'c', 'r', 'ended', '[]', '[]', '[]', "
            "'2026-11-30 10:00:00')"
        )
    command.upgrade(cfg, "0205")
    with sqlite3.connect(db) as conn:  # (a night from before has none)
        assert conn.execute("SELECT status, word FROM away_runs").fetchall() == [("ended", None)]
    command.downgrade(cfg, "0204")
    with sqlite3.connect(db) as conn:
        names = [row[1] for row in conn.execute("PRAGMA table_info(away_runs)")]
        assert "word" not in names and "status" in names
        assert conn.execute("SELECT id FROM away_runs").fetchall() == [("a1",)]
