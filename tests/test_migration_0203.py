"""Migration 0203 (Settings in one place, slice 4): the app's one row holds what a new chat starts
with - its level, Plan first, its model and "Orchestrator model: automatic" - at today's behaviour,
nothing merged; going back drops only those five, and a chat keeps its own throughout."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-11-30 10:00:00"
NEW = (
    "new_chat_mode",
    "new_chat_plan_first",
    "new_chat_provider_id",
    "new_chat_model_id",
    "new_chat_lead_auto",
)


def _columns(db, table: str) -> list[str]:
    with sqlite3.connect(db) as conn:
        return [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]


def _row(db, names) -> tuple:
    with sqlite3.connect(db) as conn:
        return conn.execute(f"SELECT {', '.join(names)} FROM app_settings").fetchone()


def _chat(db) -> tuple:
    with sqlite3.connect(db) as conn:
        return conn.execute(
            "SELECT permission_mode, plan_first, lead_auto FROM conversations WHERE id = 'c1'"
        ).fetchone()


def test_a_new_chats_start_is_todays_and_going_back_drops_only_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0202")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET lead_work = 'itself', merged = ?", ('{"x": {}}',))
        conn.execute(
            "INSERT INTO conversations (id, title, permission_mode, plan_first, lead_auto, "
            "created_at, updated_at) VALUES ('c1', 'c', 'full_auto', 1, 1, ?, ?)",
            (AT, AT),
        )
    command.upgrade(cfg, "0203")
    assert _row(db, NEW) == ("ask", 0, None, None, 0)
    # (nothing merged, nothing lost; a chat keeps its own)
    assert _row(db, ("lead_work", "merged")) == ("itself", '{"x": {}}')
    assert _chat(db) == ("full_auto", 1, 1)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET new_chat_mode = 'full_auto'")
    command.downgrade(cfg, "0202")
    assert set(NEW).isdisjoint(_columns(db, "app_settings"))
    assert _row(db, ("lead_work", "merged")) == ("itself", '{"x": {}}')
    assert _chat(db) == ("full_auto", 1, 1)
