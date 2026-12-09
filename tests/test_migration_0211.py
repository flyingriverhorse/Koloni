"""Migration 0211: `messages.typed`, what the user typed of a message KOLONİ wrote around it - a
message from before has none (it is read as what it is); going back drops the column and keeps the
messages."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def test_the_column_is_added_empty_and_going_back_drops_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0210")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO messages (id, conversation_id, run_id, role, content, status, "
            "created_at) VALUES ('m1', 'c', 'r', 'user', 'raise it', 'complete', "
            "'2026-12-09 10:00:00')"
        )
    command.upgrade(cfg, "0211")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, typed FROM messages").fetchall() == [("m1", None)]
    command.downgrade(cfg, "0210")
    with sqlite3.connect(db) as conn:
        names = [row[1] for row in conn.execute("PRAGMA table_info(messages)")]
        assert "typed" not in names and "content" in names
        assert conn.execute("SELECT id FROM messages").fetchall() == [("m1",)]
