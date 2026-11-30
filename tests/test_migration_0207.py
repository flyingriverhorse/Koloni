"""Migration 0207: `messages.record` and `channel_messages.record`, KOLONİ's record of what a
sub-agent did kept apart from a report's text - a message from before has none; going back drops
the columns and keeps the messages."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

TABLES = ("messages", "channel_messages")


def test_the_record_is_added_empty_and_going_back_drops_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0205")
    at = "2026-11-30 10:00:00"
    line = "What it did, from KOLONİ's record: read 9 files, 0 web."
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO messages (id, conversation_id, run_id, role, content, status, "
            "created_at) VALUES ('m1', 'c', 'r', 'agent', ?, 'complete', ?)",
            (f"Coder finished.\n\n{line}", at),
        )
        conn.execute(
            "INSERT INTO channel_messages (id, run_id, from_agent_id, to_agent_id, kind, content, "
            "created_at) VALUES ('h1', 'r', 'a2', 'a1', 'report', ?, ?)",
            (f"Done.\n\n{line}", at),
        )
    command.upgrade(cfg, "0207")
    with sqlite3.connect(db) as conn:  # (old rows: none, whatever their text says)
        assert conn.execute("SELECT id, record FROM messages").fetchall() == [("m1", None)]
        assert conn.execute("SELECT id, record FROM channel_messages").fetchall() == [("h1", None)]
    command.downgrade(cfg, "0205")
    with sqlite3.connect(db) as conn:
        for table in TABLES:
            names = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
            assert "record" not in names and "content" in names
        assert conn.execute("SELECT id FROM messages").fetchall() == [("m1",)]
        assert conn.execute("SELECT id FROM channel_messages").fetchall() == [("h1",)]
