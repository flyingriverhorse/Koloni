"""Migration 0259 (0.2.4, k-sonuna-kadar): the checking roles look again until what they found
holds, and the Tester is the person the app is made for - only where KOLONİ's own words stand."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config
from tests.test_migration_0106 import _role

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_until_it_holds.py"))
_spec = importlib.util.spec_from_file_location("until_it_holds", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
MINE = "As I like it."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(conn.execute("SELECT name, instructions FROM roles"))


def test_the_checking_roles_get_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    short, _ = M.WORDS["Tester"][1]  # (a Tester without a browser: 0257 left it)
    with sqlite3.connect(db) as conn:
        for name, ((was, _new), *_rest) in M.WORDS.items():
            _role(conn, name, was, 1, "check")
        _role(conn, "Tester (built-in)", short, 1, "check")
        _role(conn, "Reviewer (built-in)", MINE, 1, "check")
        _role(conn, "Mine", short, 0, "check")
    before = _said(db)
    command.upgrade(cfg, M.revision)
    after = _said(db)
    assert {name: after[name] for name in M.WORDS} == {
        name: words[0][1] for name, words in M.WORDS.items()
    }
    # A new install says the same (the two reviewers' went on: migration 0260; the Tester's: 0262).
    for name in (M.WORDS.keys() & BUILTIN_ROLES.keys()) - {"Reviewer", "Security reviewer"}:
        assert BUILTIN_ROLES[name].instructions.startswith(after[name])
    assert after["Tester (built-in)"] == f"{short} {M.AGAIN}"
    assert (after["Reviewer (built-in)"], after["Mine"]) == (MINE, short)
    command.downgrade(cfg, M.down_revision)
    assert _said(db) == before
