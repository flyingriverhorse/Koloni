"""Migration 0234 (0.2.1, k-uzman-kutucuk): learn and lookup are tiles. What a role was offered
with no tile is ticked on it - lookup for one that uses a knowledge, learn for an expert (one that
uses it in full) and ask_user where an expert was given it - and on the Orchestrator's row, which
holds every tool; an expert's description loses "advises and reads only". Going back takes the two
tiles off and gives the old words back."""

import json
import shutil
import sqlite3

import pytest
from alembic import command
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import Session

from tests.test_migration_0002 import ROLES_THEN, _config

WAS = "Knows Pay: answers from its sources, advises and reads only."
NOW = "Knows Pay: carries its whole guide and answers from its sources."
_AT_0233: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0233 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0233") / "old.db"
    command.upgrade(_config(db), "0233")
    _AT_0233["db"] = db


def _roles(db) -> None:
    """A plain role, one that uses a knowledge as a map, an expert, an expert whose knowledge
    searches while answering, and the Orchestrator's row."""
    # (Written by hand: the models have not all its columns any more, 0263 and 0266.)
    one = (
        "INSERT INTO knowledge (id, topic, sources, max_pages, max_usd, removed, weekly, "
        "search_web, project_id, created_at) VALUES "
        "(?, ?, '[\"a.md\"]', 10, 0.5, '[]', 0, ?, ?, '2026-11-20 10:00:00')"
    )
    with sqlite3.connect(db) as conn:
        # An expert in two projects: one's knowledge searches while answering, the other's not.
        for project in ("one", "two"):
            conn.execute(
                "INSERT INTO projects (id, name, root_path, created_at) "
                "VALUES (?, ?, ?, '2026-11-20 10:00:00')",
                (project, project, f"C:/{project}"),
            )
        for topic, searches, project in (
            ("Map", 0, None),
            ("Pay", 0, None),
            ("Web", 1, None),
            ("Tax", 0, "one"),
            ("News", 1, "two"),
        ):
            conn.execute(one, (topic, topic, searches, project))
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:

        def role(name, tools, knows=(), description="", builtin=False):
            # (Core, not the model: a column of a later migration, unset, is left out)
            session.execute(
                insert(ROLES_THEN).values(
                    name=name,
                    description=description,
                    instructions="",
                    tools=tools,
                    knows=list(knows),
                    builtin=builtin,
                    kind="plan",
                )
            )

        role("Plain", ["read_file"])
        role("Mapper", ["read_file", "recall"], [{"knowledge_id": "Map", "mode": "map"}])
        role("Pay expert", ["read_file"], [{"knowledge_id": "Pay", "mode": "full"}], WAS)
        role("Web expert", ["read_file"], [{"knowledge_id": "Web", "mode": "full"}])
        role("Lead", ["read_file", "spawn_agent"], builtin=True)
        both = [
            {"knowledge_id": "Tax", "mode": "full"},
            {"knowledge_id": "News", "mode": "full"},
        ]
        role("Two-project expert", ["read_file"], both)
        role("Mirror expert", ["read_file"], both[::-1])  # (the searching one first)
        session.commit()
    engine.dispose()


def _tools(db) -> dict[str, list]:
    with sqlite3.connect(db) as conn:
        return {
            name: json.loads(tools) for name, tools in conn.execute("SELECT name, tools FROM roles")
        }


def _described(db, name) -> str:
    with sqlite3.connect(db) as conn:
        return conn.execute("SELECT description FROM roles WHERE name = ?", (name,)).fetchone()[0]


def test_what_a_role_was_given_with_no_tile_is_ticked_and_going_back_takes_it_off(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0233["db"], db)
    cfg = _config(db)
    _roles(db)
    before = _tools(db)

    # (to 0234 itself: a later migration - 0237 takes ask_folder off every role - is its own test's)
    command.upgrade(cfg, "0234")

    after = _tools(db)
    assert after["Plain"] == ["read_file"]
    assert after["Mapper"] == ["read_file", "recall", "lookup"]
    assert after["Pay expert"] == ["read_file", "lookup", "learn", "ask_user"]
    # (its knowledge searches while answering: it was given web_search, never ask_user)
    assert after["Web expert"] == ["read_file", "lookup", "learn"]
    assert after["Lead"] == ["read_file", "spawn_agent", "lookup", "learn"]
    # It was asked (ask_user) in the project whose knowledge does not search: it keeps it.
    for name in ("Two-project expert", "Mirror expert"):
        assert after[name] == ["read_file", "lookup", "learn", "ask_user"], name
    # The ready experts of migration 0103, roles of the user's own that use a knowledge in full.
    assert {"lookup", "learn"} <= set(after["MLflow expert"]), after["MLflow expert"]
    assert _described(db, "Pay expert") == NOW
    # No other role changes.
    assert {name: after[name] for name in before if name not in _CHANGED} == {
        name: tools for name, tools in before.items() if name not in _CHANGED
    }

    command.downgrade(cfg, "0233")
    back = _tools(db)
    assert {name: [t for t in tools if t != "ask_user"] for name, tools in back.items()} == {
        name: [t for t in tools if t != "ask_user"] for name, tools in before.items()
    }
    assert back["Pay expert"] == ["read_file", "ask_user"]  # (which were the user's: not known)
    assert _described(db, "Pay expert") == WAS

    # Forward again: the same tiles, each once (ask_user kept in its place).
    command.upgrade(cfg, "0234")
    assert {name: sorted(tools) for name, tools in _tools(db).items()} == {
        name: sorted(tools) for name, tools in after.items()
    }


_CHANGED = {"Mapper", "Pay expert", "Web expert", "Lead", "MLflow expert", "Databricks expert"}
_CHANGED |= {"Two-project expert", "Mirror expert"}
