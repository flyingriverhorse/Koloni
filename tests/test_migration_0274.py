"""Migration 0274 (0.2.5): the Tester plays numbered cases, each in a few turns - only where KOLONİ's
own words stand."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config
from tests.test_migration_0273 import MINE, _role, _said
from tests.test_migration_0273 import M as BEFORE

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_cases_in_few_turns.py"))
_spec = importlib.util.spec_from_file_location("cases_in_few_turns", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def test_the_tester_gets_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    was, new = M.WORDS["Tester"]
    assert was == BEFORE.WORDS["Tester"][1]  # (as the migration before left them)
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
        _role(conn, "Tester", was, 1)
        _role(conn, "Tester (built-in)", was, 1)
        _role(conn, "Tester (built-in 2)", MINE, 1)
        _role(conn, "Mine", was, 0)
    before = _said(db)
    command.upgrade(cfg, M.revision)
    assert new == BUILTIN_ROLES["Tester"].instructions  # (as a new install)
    assert _said(db) == before | {"Tester": new, "Tester (built-in)": new}
    command.downgrade(cfg, M.down_revision)
    assert _said(db) == before
