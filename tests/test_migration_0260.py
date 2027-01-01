"""Migration 0260 (0.2.4, k-rol-tarif): six built-in roles get their new words - only where KOLONİ's
own still stand."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config
from tests.test_migration_0106 import _role

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_how_a_role_works.py"))
_spec = importlib.util.spec_from_file_location("how_a_role_works", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
MINE = "As I like it."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(conn.execute("SELECT name, instructions FROM roles"))


def test_the_roles_get_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    was = M.WORDS["Reviewer"][0]
    with sqlite3.connect(db) as conn:
        for name, (old, _new) in M.WORDS.items():
            _role(conn, name, old, 1, "check")
        _role(conn, "Coder (built-in)", MINE, 1, "build")
        _role(conn, "Reviewer (built-in)", was, 1, "check")
        _role(conn, "Mine", was, 0, "check")
    before = _said(db)
    command.upgrade(cfg, M.revision)
    after = _said(db)
    # A new install says the same (three went on: 0262, 0273, 0274; two went).
    for name, (_old, new) in M.WORDS.items():
        assert after[name] == new, name
        if name in BUILTIN_ROLES.keys() - {"Coder", "Reviewer", "Security reviewer"}:
            assert BUILTIN_ROLES[name].instructions.startswith(new), name
    assert after["Reviewer (built-in)"] == after["Reviewer"]
    assert (after["Coder (built-in)"], after["Mine"]) == (MINE, was)
    command.downgrade(cfg, M.down_revision)
    assert _said(db) == before
