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
KINDS = {name: (old, new) for name, _does, old, new in M.MOVED}
TOOLS = {
    "Researcher": ["read_file", "web_search", "browser_open"],
    "Planner": ["read_file", "spawn_agent"],
    M.KEEPER: ["read_file", "web_search", "run_command"],
}
SAYS = "What it does."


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
            "description": WAS.get((of, "description"), SAYS),
            "instructions": DOES[of],
            "tools": TOOLS.get(of, ["read_file"]),
            "kind": KINDS.get(of, ("check",))[0],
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


def test_a_role_as_koloni_gave_it_gets_the_new_words_tools_and_category_and_back(before):
    db, cfg, add = before
    for name in TOUCHED:
        add("Planner (built-in)" if name == "Planner" else name, name)  # (0174's name)
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    now = _roles(db)
    for name in TOUCHED:
        held = now["Planner (built-in)" if name == "Planner" else name]
        tools = TOOLS.get(name, ["read_file"])
        if name == M.KEEPER:
            tools = ["read_file", "web_search", "read_page", "run_command"]
        says, does = NOW.get((name, "description"), SAYS), NOW.get((name, "instructions"))
        assert held == (says, does or DOES[name], tools, KINDS.get(name, ("check",))[-1]), name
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
    add("Planner", tools=reads)  # (it opens no agent)
    add("Accessibility reviewer", tools=[*reads, "run_command"])  # (it runs commands: lists them)
    add("Dependency keeper", tools=reads)
    add("Data analyst", kind="plan")
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    assert _roles(db) == was


def test_a_researcher_with_no_browser_is_not_said_to_have_one(before):
    db, cfg, add = before
    add("Researcher", tools=["read_file", "web_search"])
    command.upgrade(cfg, M.revision)
    says, does, *_rest = _roles(db)["Researcher"]
    assert says == WAS["Researcher", "description"]
    assert does == NOW["Researcher", "instructions"]


def test_a_category_that_is_gone_is_not_given(before):
    db, cfg, add = before
    add("Data analyst")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM categories WHERE key = 'data'")
    was = _roles(db)
    command.upgrade(cfg, M.revision)
    assert _roles(db) == was
