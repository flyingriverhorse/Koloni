"""Migration 0274 (0.2.5): the Tester tries as many cases as the work needs, the Security reviewer
reports what can be used and the Reviewer the few that matter - only where KOLONİ's own words stand."""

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


# The Security reviewer's words last went on in 0260.
_SPEC_0260 = importlib.util.spec_from_file_location(
    "how_a_role_works", MIGRATION.with_name("0260_how_a_role_works.py")
)
assert _SPEC_0260 and _SPEC_0260.loader
OF_0260 = importlib.util.module_from_spec(_SPEC_0260)
_SPEC_0260.loader.exec_module(OF_0260)


def test_the_roles_get_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    assert M.WORDS["Tester"][0] == BEFORE.WORDS["Tester"][1]  # (as the migration before left them)
    assert M.WORDS["Reviewer"][0] == BEFORE.WORDS["Reviewer"][1]
    assert M.WORDS["Security reviewer"][0] == OF_0260.WORDS["Security reviewer"][1]
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
        for name, (was, _new) in M.WORDS.items():
            _role(conn, name, was, 1)
        _role(conn, "Tester (built-in)", M.WORDS["Tester"][0], 1)
        _role(conn, "Tester (built-in 2)", MINE, 1)
        _role(conn, "Mine", M.WORDS["Security reviewer"][0], 0)
    before = _said(db)
    command.upgrade(cfg, M.revision)
    new = {name: now for name, (_was, now) in M.WORDS.items()}
    for name, words in new.items():
        assert words == BUILTIN_ROLES[name].instructions, name  # (as a new install)
    assert _said(db) == before | new | {"Tester (built-in)": new["Tester"]}
    command.downgrade(cfg, M.down_revision)
    assert _said(db) == before
