"""Migration 0245 (0.2.2, k-spec-plan): Plan first on is "plan", off is "off", for a chat and for
what a new chat starts with; every other column stays. Back, "spec" is off."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-12-23 10:00:00"


def _read(db) -> tuple:
    with sqlite3.connect(db) as conn:
        chats = conn.execute("SELECT id, plan_first, title FROM conversations ORDER BY id")
        start = conn.execute("SELECT new_chat_plan_first, new_chat_mode FROM app_settings")
        return chats.fetchall(), start.fetchone()


def _columns(db) -> dict:
    with sqlite3.connect(db) as conn:
        return {
            table: [
                (row[1], *(row[2:] if "plan_first" not in row[1] else ()))
                for row in conn.execute(f"PRAGMA table_info({table})")
            ]
            for table in ("conversations", "app_settings")
        }


def test_on_becomes_plan_and_spec_goes_back_as_off(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0244")
    with sqlite3.connect(db) as conn:
        for name, on in (("a", 1), ("b", 0), ("c", 0)):
            conn.execute(
                "INSERT INTO conversations (id, title, permission_mode, plan_first, created_at, "
                "updated_at) VALUES (?, ?, 'full_auto', ?, ?, ?)",
                (name, f"chat {name}", on, AT, AT),
            )
        conn.execute("UPDATE app_settings SET new_chat_plan_first = 1")
    before = _columns(db)

    command.upgrade(cfg, "0245")
    assert _read(db) == (
        [("a", "plan", "chat a"), ("b", "off", "chat b"), ("c", "off", "chat c")],
        ("plan", "full_auto"),
    )
    assert _columns(db) == before
    with sqlite3.connect(db) as conn:  # (one made since starts at off)
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES ('d', 'd', ?, ?)",
            (AT, AT),
        )
        conn.execute("UPDATE conversations SET plan_first = 'spec' WHERE id = 'c'")
    assert _read(db)[0][3] == ("d", "off", "d")

    command.downgrade(cfg, "0244")
    chats, start = _read(db)
    assert [one[1] for one in chats] == [1, 0, 0, 0] and start == (1, "full_auto")
    assert _columns(db) == before
