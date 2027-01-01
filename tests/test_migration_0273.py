"""Migration 0273 (0.2.5): the smallest change in the Coder's, the Tester's and the Reviewer's words -
only where KOLONİ's own stand."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_smallest_mend.py"))
_spec = importlib.util.spec_from_file_location("smallest_mend", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
MINE = "As I like it."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(conn.execute("SELECT name, instructions FROM roles"))


def _role(conn, name, words, builtin):
    """A role's row, with something in each column that must hold something."""
    given = {"id": name, "name": name, "instructions": words, "builtin": builtin, "tools": "[]"}
    for _at, column, kind, needed, default, _key in conn.execute("PRAGMA table_info(roles)"):
        if needed and default is None and column not in given:
            stamp = "2026-12-30" if kind == "DATETIME" else ""
            given[column] = "[]" if kind == "JSON" else stamp
    conn.execute(
        f"INSERT INTO roles ({', '.join(given)}) VALUES ({', '.join('?' * len(given))})",
        tuple(given.values()),
    )


def test_the_roles_get_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
        for name, (was, _new) in M.WORDS.items():
            _role(conn, name, was, 1)
        _role(conn, "Reviewer (built-in)", M.WORDS["Reviewer"][0], 1)
        _role(conn, "Coder (built-in)", MINE, 1)
        _role(conn, "Mine", M.WORDS["Tester"][0], 0)
    before = _said(db)
    command.upgrade(cfg, M.revision)
    after = _said(db)
    for name, (_was, new) in M.WORDS.items():
        assert after[name] == new, name
        if name not in ("Tester", "Reviewer"):  # (as a new install; those two's went on: 0274)
            assert new == BUILTIN_ROLES[name].instructions, name
    assert after["Reviewer (built-in)"] == after["Reviewer"]
    assert (after["Coder (built-in)"], after["Mine"]) == (MINE, before["Mine"])
    command.downgrade(cfg, M.down_revision)
    assert _said(db) == before
