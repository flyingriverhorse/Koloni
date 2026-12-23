"""Migration 0244 (0.2.2, k-ci-izle): `ci_watches` comes, as the model has it; every other table
stays. Going back drops it."""

import sqlite3

from alembic import command

from app.db.turn_models import CiWatch
from tests.test_migration_0002 import _config


def _tables(db) -> dict[str, list[tuple]]:
    with sqlite3.connect(db) as conn:
        names = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        return {name: conn.execute(f"PRAGMA table_info({name})").fetchall() for (name,) in names}


def test_the_table_comes_as_the_model_has_it_and_goes_back_out(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0243")
    before = _tables(db)
    assert "ci_watches" not in before

    command.upgrade(cfg, "0244")
    after = _tables(db)
    assert {name: bool(notnull) for _cid, name, _kind, notnull, _d, pk in after["ci_watches"]} == {
        one.name: not one.nullable for one in CiWatch.__table__.columns
    }
    assert {name: one for name, one in after.items() if name != "ci_watches"} == before

    command.downgrade(cfg, "0243")
    assert _tables(db) == before
