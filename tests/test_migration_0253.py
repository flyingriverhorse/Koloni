"""Migration 0253 (0.2.3, k-rol-metin): seven built-in roles say and hold what their work needs -
only where the user left them as KOLONİ gave them; a changed one and the user's own are left alone,
and going back gives the old ones again."""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from app.db.models import Role
from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_role_words.py"))
_spec = importlib.util.spec_from_file_location("role_words", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

EDITED = "As I like it."
WAS = {(name, column): old for name, column, old, _new in M.WORDS}
NOW = {(name, column): new for name, column, _old, new in M.WORDS}
DOES = {
    **{name: does for name, does, *_kinds in M.MOVED},
    M.KEEPER: M.KEEPS,
    **{name: old for (name, column), old in WAS.items() if column == "instructions"},
}
TOUCHED = sorted(DOES)
OLD_KIND = {name: old for name, _does, old, _new in M.MOVED}


def _tools_before(name) -> list[str]:
    tools = BUILTIN_ROLES[name].tools
    return [one for one in tools if name != M.KEEPER or one != "read_page"]


@pytest.fixture
def before(tmp_path):
    """A database as the migration meets it, with no role; (its path, its config, `add`)."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    engine = create_engine(f"sqlite:///{db.as_posix()}")

    def add(name, of=None, builtin=True, **more) -> None:
        """The role `of` as it was before, named `name`; Core, not the model: a column of a later
        migration, unset, is left out."""
        of = of or name
        row = {
            "description": WAS.get((of, "description"), BUILTIN_ROLES[of].description),
            "instructions": DOES[of],
            "tools": _tools_before(of),
            "kind": OLD_KIND.get(of, BUILTIN_ROLES[of].kind),
            **more,
        }
        with Session(engine) as session:
            session.execute(insert(Role).values(name=name, builtin=builtin, **row))
            session.commit()

    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
    yield db, cfg, add
    engine.dispose()


def _roles(db) -> dict[str, tuple]:
    with sqlite3.connect(db) as conn:
        return {
            name: (says, does, json.loads(tools), kind)
            for name, says, does, tools, kind in conn.execute(
                "SELECT name, description, instructions, tools, kind FROM roles"
            )
        }


def test_a_role_as_koloni_gave_it_becomes_todays_and_back(before):
    db, cfg, add = before
    for name in TOUCHED:
        add("Planner (built-in)" if name == "Planner" else name, name)  # (0174's name)
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    now = _roles(db)
    for name in TOUCHED:
        spec = BUILTIN_ROLES[name]
        held = now["Planner (built-in)" if name == "Planner" else name]
        assert held == (spec.description, spec.instructions, list(spec.tools), spec.kind), name
    command.downgrade(cfg, M.down_revision)
    assert _roles(db) == was


def test_a_role_the_user_changed_and_one_of_theirs_stay(before):
    db, cfg, add = before
    for name in TOUCHED:
        add(name, description=EDITED, instructions=EDITED)
    add("My planner", "Planner", builtin=False)
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    assert _roles(db) == was


def test_what_the_user_ticked_or_picked_stays(before):
    db, cfg, add = before
    reads = ["read_file", "search"]
    add("Researcher", tools=reads)  # (the web taken off it)
    add("Accessibility reviewer", tools=[*reads, "run_command"])  # (it runs commands: lists them)
    add("Dependency keeper", tools=reads)
    add("Data analyst", kind="plan")
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    assert _roles(db) == was


def test_a_category_that_is_gone_is_not_given(before):
    db, cfg, add = before
    add("Data analyst")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM categories WHERE key = 'data'")
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    assert _roles(db) == was
