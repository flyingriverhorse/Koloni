"""Migration 0239 (0.2.1, k-ajan-kart): an agent's paid fact gets a column of its own -
`agents.paid`, empty on every row there was; going back drops it."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _columns(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(agents)")}


def test_the_paid_fact_has_a_column_and_going_back_drops_it(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0238")
    assert "paid" not in _columns(db)
    command.upgrade(cfg, "0239")
    assert "paid" in _columns(db)
    command.downgrade(cfg, "0238")
    assert "paid" not in _columns(db)
