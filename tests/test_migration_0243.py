"""Migration 0243 (0.2.1, k-token): what an agent's CLI says of its context and its cost gets columns
of its own, empty on every row there was; going back drops them, the rest as it was."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

SAID = {"list_cost": "FLOAT", "cli_context_used": "INTEGER", "cli_context_window": "INTEGER"}


def _columns(db) -> dict[str, tuple]:
    """Each column of agents: its type, NOT NULL and default."""
    with sqlite3.connect(db) as conn:
        return {row[1]: row[2:5] for row in conn.execute("PRAGMA table_info(agents)")}


def test_what_a_cli_says_has_columns_null_on_an_old_row_and_going_back_drops_them(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0242")
    before = _columns(db)
    needed = {n: 0 for n, (_kind, notnull, default) in before.items() if notnull and not default}
    needed |= {"id": "a1", "tools": "[]", "created_at": "2026-12-22 10:00:00"}
    with sqlite3.connect(db) as conn:
        conn.execute(
            f"INSERT INTO agents ({', '.join(needed)}) VALUES ({', '.join('?' * len(needed))})",
            list(needed.values()),
        )
    command.upgrade(cfg, "0243")
    assert _columns(db) == before | {name: (kind, 0, None) for name, kind in SAID.items()}
    with sqlite3.connect(db) as conn:
        told = conn.execute(f"SELECT id, {', '.join(SAID)} FROM agents").fetchall()
    assert told == [("a1", None, None, None)]
    command.downgrade(cfg, "0242")
    assert _columns(db) == before
