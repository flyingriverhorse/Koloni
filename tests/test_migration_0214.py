"""Migration 0214 (0.1.13): `judged_reads` keeps why a read at Full auto was not read, and the
user's Leave or Allow on it; going back drops both."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _columns(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(judged_reads)")}


def test_not_read_columns_come_and_go(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0213")
    assert not {"unread", "seen_at", "said", "target"} & _columns(db)
    command.upgrade(cfg, "0214")
    assert {"unread", "seen_at", "said", "target"} <= _columns(db)
    command.downgrade(cfg, "0213")
    assert not {"unread", "seen_at", "said", "target"} & _columns(db)
