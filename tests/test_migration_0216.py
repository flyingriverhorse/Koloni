"""Migration 0216 (0.1.13): the lines of Your preferences added by themselves are marked with the
preferences (`user_preferences.unconfirmed`); every other line - typed, or added on a card - is the
user's; the text is kept; going back drops the mark."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

NOW = "2026-12-11 10:00:00"


def _memory(conn, id, text, noted_by):
    conn.execute(
        "INSERT INTO memories (id, project_id, tier, text, origin, observed_at, status, created_at,"
        " decided_how, noted_by) VALUES (?, 'p', 'preference', ?, 'agent', ?, 'superseded', ?,"
        " 'added', ?)",
        (id, text, NOW, NOW, json.dumps(noted_by)),
    )


def test_lines_added_alone_are_marked_the_rest_are_the_users(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0215")
    text = "Answer briefly.\nUse tabs\nWrite commits in Turkish."
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at) VALUES ('p', 'p', '/p', ?)",
            (NOW,),
        )
        conn.execute("INSERT INTO user_preferences (id, text) VALUES (1, ?)", (text,))
        _memory(conn, "m1", "Use tabs.", {"provider_name": "x", "model_id": None, "did": "added"})
        _memory(
            conn, "m2", "Answer briefly", {"provider_name": "x", "model_id": None, "did": "asked"}
        )
        # (of before `did`: the Undo line says it was added alone)
        _memory(conn, "m3", "Write commits in Turkish.", {"provider_name": "x", "line_id": "l"})
        _memory(conn, "m4", "Gone from the text.", {"provider_name": "x", "did": "added"})
    command.upgrade(cfg, "0216")
    with sqlite3.connect(db) as conn:
        kept, marked = conn.execute("SELECT text, unconfirmed FROM user_preferences").fetchone()
    assert kept == text
    assert json.loads(marked) == ["use tabs", "write commits in turkish"]
    command.downgrade(cfg, "0215")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(user_preferences)")}
        assert "unconfirmed" not in columns
        assert conn.execute("SELECT text FROM user_preferences").fetchone()[0] == text


def test_no_preferences_no_mark(tmp_path):
    db = tmp_path / "empty.db"
    cfg = _config(db)
    command.upgrade(cfg, "0216")
    with sqlite3.connect(db) as conn:
        assert "unconfirmed" in {
            row[1] for row in conn.execute("PRAGMA table_info(user_preferences)")
        }
