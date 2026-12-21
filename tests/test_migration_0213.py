"""Migration 0213 (0.1.13): a command Full auto's judge finds risky is refused by default - the
column's default, and the app's row of a database with no chat yet; an install with a chat keeps
what its row says. Going back puts the default back and leaves the row."""

import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config
from tests.test_migration_0204 import _default, _risky


def test_a_new_install_refuses(tmp_path):
    db = tmp_path / "new.db"
    command.upgrade(_config(db), "0234")  # (the column's last: 0235 drops it)
    assert (_risky(db), _default(db)) == ("refuse", "'refuse'")


@pytest.mark.parametrize("before", ["ask", "refuse"])
def test_an_install_with_a_chat_keeps_its_row_and_going_back_leaves_it(tmp_path, before):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0212")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET judge_risky = ?", (before,))
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) "
            "VALUES ('c', 'a chat', '2026-12-10', '2026-12-10')"
        )
    assert _default(db) == "'ask'"
    command.upgrade(cfg, "0213")
    assert (_risky(db), _default(db)) == (before, "'refuse'")
    command.downgrade(cfg, "0212")
    assert (_risky(db), _default(db)) == (before, "'ask'")
