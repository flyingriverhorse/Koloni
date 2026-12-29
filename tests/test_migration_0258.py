"""Existing roles stay on the Agents page when chat roles arrive."""

import sqlite3

from alembic import command
from sqlalchemy import create_engine, insert

from tests.test_migration_0002 import ROLES_THEN, _config


def test_old_agent_roles_stay_lasting(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0257")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with engine.begin() as conn:
        conn.execute(
            insert(ROLES_THEN).values(name="Earlier", created_by_agent=True, tools=["search"])
        )
    engine.dispose()
    command.upgrade(cfg, "0258")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT chat_id FROM roles WHERE name='Earlier'").fetchall() == [
            (None,)
        ]
        assert not conn.execute("SELECT id FROM roles WHERE chat_id IS NOT NULL").fetchall()
    command.downgrade(cfg, "0257")
    with sqlite3.connect(db) as conn:
        row = conn.execute("SELECT created_by_agent FROM roles WHERE name='Earlier'").fetchone()
        assert row == (1,)
