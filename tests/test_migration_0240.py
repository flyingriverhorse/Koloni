"""Migration 0240 (0.2.1, k-eski-kural): the old "Always run" rules go - `allowed_commands` and
`judge_allowed` are dropped with their rows; every other table stays. Going back makes both again
as 0239 had them, empty."""

import shutil
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

_AT_0239: dict = {}
GONE = ("allowed_commands", "judge_allowed")


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0239 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0239") / "old.db"
    command.upgrade(_config(db), "0239")
    _AT_0239["db"] = db


def _shape(db) -> dict[str, tuple]:
    """Each table's columns (name, type, NOT NULL, default) and indexes (name, unique)."""
    with sqlite3.connect(db) as conn:
        tables = [
            name
            for (name,) in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name != 'alembic_version'"
            )
        ]
        return {
            table: (
                sorted(
                    (name, kind, notnull, default)
                    for _cid, name, kind, notnull, default, _pk in conn.execute(
                        f"PRAGMA table_info({table})"
                    )
                ),
                sorted(
                    (name, unique)
                    for _seq, name, unique, *_rest in conn.execute(f"PRAGMA index_list({table})")
                    if not name.startswith("sqlite_autoindex")
                ),
            )
            for table in tables
        }


def test_the_rules_go_with_their_rows_the_rest_stays_and_going_back_makes_them_empty(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0239["db"], db)
    cfg = _config(db)
    with sqlite3.connect(db) as conn:  # (the schema of 0239: raw rows, no model)
        conn.execute(
            "INSERT INTO allowed_commands (id, conversation_id, project_id, prefix, created_at) "
            "VALUES ('r1', 'c1', 'p1', 'npm test', '2026-12-01 10:00:00')"
        )
        conn.execute(
            "INSERT INTO judge_allowed (id, project_id, command, cwd, program_sha, created_at) "
            "VALUES ('j1', 'p1', 'python gen.py', '.', '', '2026-12-01 10:00:00')"
        )
    before = _shape(db)
    assert set(GONE) <= set(before)

    command.upgrade(cfg, "head")

    after = _shape(db)
    assert after == {table: one for table, one in before.items() if table not in GONE}

    command.downgrade(cfg, "0239")
    assert _shape(db) == before  # (types, NOT NULL, defaults, indexes; not order)
    with sqlite3.connect(db) as conn:  # (what they held is not kept)
        for table in GONE:
            assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (0,)

    command.upgrade(cfg, "head")
    assert not set(GONE) & set(_shape(db))
