"""Migration 0257 (0.2.4, k-sonuca-bak): the Tester says that it uses an app too - only where the
user left it as KOLONİ gave it, with its browser; and going back gives the old words again."""

import importlib.util
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from app.db.models import Role
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_tester_words.py"))
_spec = importlib.util.spec_from_file_location("tester_words", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

# (written out: 0.2.3 gave them so)
OLD = {
    "description": "Runs the tests and reports what passes and what fails.",
    "instructions": "Run the checks you are asked to run and report the results exactly. Do not "
    'change files. Say "verified" or "works" only of what you ran yourself in this turn, and list '
    'each test or command under "ran:" in your report; say "not run" of anything else.',
}
NEW = {column: new for column, (_old, new) in M.WORDS.items()}
MINE = "As I like it."
HAS = ["read_file", "run_command", "browser_open", "browser_screenshot"]


@pytest.mark.parametrize(
    ("role", "becomes"),
    [
        ({}, NEW),
        ({"name": "Tester (built-in)"}, NEW),
        ({"instructions": MINE}, {**NEW, "instructions": MINE}),
        ({"description": MINE}, {**NEW, "description": MINE}),
        ({"tools": ["read_file", "run_command"]}, OLD),  # (its browser taken away)
        ({"tools": HAS[:-1]}, OLD),  # (it could look at no narrow window)
        ({"builtin": False}, OLD),
        ({"name": "Reviewer"}, OLD),
    ],
)
def test_it_gets_the_new_words_where_the_old_ones_stand_and_back(tmp_path, role, becomes):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)

    def words() -> dict:
        with sqlite3.connect(db) as conn:
            (row,) = conn.execute("SELECT description, instructions FROM roles").fetchall()
        return dict(zip(("description", "instructions"), row, strict=True))

    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    row = {"name": "Tester", "builtin": True, "kind": "check", "tools": HAS, **OLD, **role}
    with Session(engine) as session:
        # (Core, not the model: a column of a later migration, unset, is left out)
        session.execute(insert(Role).values(**row))
        session.commit()
    engine.dispose()
    was = words()
    command.upgrade(cfg, M.revision)
    assert words() == becomes
    command.downgrade(cfg, M.down_revision)
    assert words() == was
