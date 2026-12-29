"""Migration 0263 (0.2.4): a knowledge has no money limit of its own. Its other settings stay; going
back gives it the old default."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

AT = "2026-12-28 10:00:00"


def test_the_money_limit_goes_and_comes_back_as_the_old_default(tmp_path):
    db = tmp_path / "x.db"
    command.upgrade(_config(db), "0262")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO knowledge (id, topic, sources, max_pages, max_usd, removed, weekly, "
            "created_at) VALUES ('k', 'Pay', '[\"a.md\"]', 30, 2.5, '[]', 1, ?)",
            (AT,),
        )
    command.upgrade(_config(db), "0263")
    with sqlite3.connect(db) as conn:
        assert "max_usd" not in {one[1] for one in conn.execute("PRAGMA table_info(knowledge)")}
        kept = "SELECT topic, sources, max_pages, weekly FROM knowledge WHERE id = 'k'"
        assert conn.execute(kept).fetchall() == [("Pay", '["a.md"]', 30, 1)]
    command.downgrade(_config(db), "0262")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT max_usd FROM knowledge WHERE id = 'k'").fetchall() == [(0.5,)]
