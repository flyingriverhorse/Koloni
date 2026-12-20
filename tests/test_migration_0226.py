"""Migration 0226 (0.2.0, k-duzey-sil): two permission levels. A chat's level and Settings' level
for a new chat that are neither "auto_edit" nor "full_auto" ("ask", "", anything else) become
"auto_edit"; both server defaults too. Going back puts the defaults back and leaves the rows."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-12-13 10:00:00"
BEFORE = {"a": "ask", "e": "", "g": "garbage", "f": "full_auto", "u": "auto_edit"}


def _default(conn, table, column) -> str:
    (default,) = [r[4] for r in conn.execute(f"PRAGMA table_info({table})") if r[1] == column]
    return default


def _levels(db) -> tuple[dict, str, str, str]:
    with sqlite3.connect(db) as conn:
        chats = dict(conn.execute("SELECT id, permission_mode FROM conversations").fetchall())
        (setting,) = conn.execute("SELECT new_chat_mode FROM app_settings").fetchone()
        return (
            chats,
            setting,
            _default(conn, "conversations", "permission_mode"),
            _default(conn, "app_settings", "new_chat_mode"),
        )


def test_every_level_but_the_two_becomes_auto_edit_and_going_back_leaves_the_rows(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0225")
    with sqlite3.connect(db) as conn:
        for cid, level in BEFORE.items():
            conn.execute(
                "INSERT INTO conversations (id, title, permission_mode, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (cid, cid, level, AT, AT),
            )
        conn.execute("UPDATE app_settings SET new_chat_mode = 'ask'")
    command.upgrade(cfg, "0226")
    after = {"a": "auto_edit", "e": "auto_edit", "g": "auto_edit", "f": "full_auto"}
    assert _levels(db) == ({**after, "u": "auto_edit"}, "auto_edit", "'auto_edit'", "'auto_edit'")
    with sqlite3.connect(db) as conn:  # (a new raw row takes the new default)
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES ('n', 'n', ?, ?)",
            (AT, AT),
        )
    assert _levels(db)[0]["n"] == "auto_edit"
    command.downgrade(cfg, "0225")
    chats, setting, *defaults = _levels(db)
    assert (chats["a"], chats["f"], setting) == ("auto_edit", "full_auto", "auto_edit")
    assert defaults == ["'ask'", "'ask'"]


def test_a_new_install_starts_at_auto_edit(tmp_path):
    db = tmp_path / "new.db"
    command.upgrade(_config(db), "0226")  # (0228 makes it Full auto: `test_migration_0228`)
    assert _levels(db)[1:] == ("auto_edit", "'auto_edit'", "'auto_edit'")
