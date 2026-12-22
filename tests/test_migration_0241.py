"""Migration 0241 (0.2.1, k-f708): which of a chat's folders to read in a message only named -
`conversations.named_in`, empty on every row there was; going back drops it, `read_in` kept."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-12-01 10:00:00"


def _chat(db) -> dict:
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return dict(conn.execute("SELECT * FROM conversations").fetchone())


def test_an_older_chats_folders_stay_listed_and_going_back_keeps_them(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0240")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at, read_in) "
            f"VALUES ('c', 't', '{AT}', '{AT}', '[\"C:/docs\"]')"
        )
    before = _chat(db)
    command.upgrade(cfg, "0241")
    assert _chat(db) == {**before, "named_in": "[]"}
    command.downgrade(cfg, "0240")
    assert _chat(db) == before
