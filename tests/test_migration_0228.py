"""Migration 0228 (0.2.1, k-auto-edit-sil): one permission level. A chat's level and Settings' level
for a new chat that are not "full_auto" ("auto_edit", "", anything else) become "full_auto"; both
server defaults too. Going back puts the "auto_edit" defaults back and leaves the rows."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config
from tests.test_migration_0226 import AT, _levels

BEFORE = {"u": "auto_edit", "e": "", "g": "garbage", "f": "full_auto"}


def test_every_level_becomes_full_auto_and_going_back_leaves_the_rows(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0227")
    with sqlite3.connect(db) as conn:
        for cid, level in BEFORE.items():
            conn.execute(
                "INSERT INTO conversations (id, title, permission_mode, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (cid, cid, level, AT, AT),
            )
        conn.execute("UPDATE app_settings SET new_chat_mode = 'auto_edit'")
    command.upgrade(cfg, "0228")
    every = dict.fromkeys(BEFORE, "full_auto")
    assert _levels(db) == (every, "full_auto", "'full_auto'", "'full_auto'")
    with sqlite3.connect(db) as conn:  # (a new raw row takes the new default)
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES ('n', 'n', ?, ?)",
            (AT, AT),
        )
    assert _levels(db)[0]["n"] == "full_auto"
    command.downgrade(cfg, "0227")
    chats, setting, *defaults = _levels(db)
    assert (chats["u"], chats["n"], setting) == ("full_auto", "full_auto", "full_auto")
    assert defaults == ["'auto_edit'", "'auto_edit'"]


def test_a_new_install_starts_at_full_auto(tmp_path):
    db = tmp_path / "new.db"
    command.upgrade(_config(db), "head")
    assert _levels(db)[1:] == ("full_auto", "'full_auto'", "'full_auto'")
