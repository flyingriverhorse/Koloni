"""Migration 0251 (0.2.3): a role that was off already gets no time of its switch-off."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def test_a_role_off_before_has_no_time_and_the_way_back_drops_the_column(tmp_path):
    cfg = _config(db := tmp_path / "koloni.db")
    command.upgrade(cfg, "0250")
    with sqlite3.connect(db) as conn:
        roles = conn.execute("UPDATE roles SET enabled = 0 RETURNING name").fetchall()
    command.upgrade(cfg, "0251")
    with sqlite3.connect(db) as conn:
        off = conn.execute("SELECT enabled, off_at FROM roles").fetchall()
    assert off == [(0, None)] * len(roles)
    command.downgrade(cfg, "0250")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(roles)")}
    assert "enabled" in columns and "off_at" not in columns
