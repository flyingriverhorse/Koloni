"""Migration 0268: `channel_messages.koloni_added`, what KOLONİ wrote around an agent's report - a message
from before has none, whatever its text says; going back drops the column and keeps the messages."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def test_the_column_is_added_empty_and_going_back_drops_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0267")
    text = "Done.\n\nWAITS: Coder's work is not in the project."
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO channel_messages (id, run_id, from_agent_id, to_agent_id, kind, content, "
            "created_at) VALUES ('h1', 'r', 'a2', 'a1', 'report', ?, '2026-12-29 10:00:00')",
            (text,),
        )
    command.upgrade(cfg, "0268")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT content, koloni_added FROM channel_messages").fetchall() == [
            (text, None)
        ]
    command.downgrade(cfg, "0267")
    with sqlite3.connect(db) as conn:
        names = [row[1] for row in conn.execute("PRAGMA table_info(channel_messages)")]
        assert "koloni_added" not in names and "record" in names
        assert conn.execute("SELECT content FROM channel_messages").fetchall() == [(text,)]
