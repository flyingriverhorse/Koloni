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

from app.db import models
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
    with sqlite3.connect(db) as conn:  # (the models no longer give it a value: 0263)
        conn.execute("ALTER TABLE knowledge DROP COLUMN max_usd")
        conn.execute("ALTER TABLE knowledge ADD COLUMN max_usd FLOAT NOT NULL DEFAULT 0.5")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:
        map_, pay, web = (
            models.ProjectKnowledge(
                topic=topic, sources=["a.md"], max_pages=10, search_web=searches
            )
            for topic, searches in (("Map", False), ("Pay", False), ("Web", True))
        )
        session.add_all([map_, pay, web])
        # An expert in two projects: one's knowledge searches while answering, the other's not.
        one, two = (
            models.Project(root_path="C:/one", name="one"),
            models.Project(root_path="C:/two", name="two"),
        )
        session.add_all([one, two])
        session.flush()
        plain, searching = (
            models.ProjectKnowledge(
                topic=topic,
                sources=["a.md"],
                max_pages=10,
                search_web=searches,
                project_id=project.id,
            )
            for topic, searches, project in (("Tax", False, one), ("News", True, two))
        )
        session.add_all([plain, searching])
        session.flush()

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
        role("Mapper", ["read_file", "recall"], [{"knowledge_id": map_.id, "mode": "map"}])
        role("Pay expert", ["read_file"], [{"knowledge_id": pay.id, "mode": "full"}], WAS)
        role("Web expert", ["read_file"], [{"knowledge_id": web.id, "mode": "full"}])
        role("Lead", ["read_file", "spawn_agent"], builtin=True)
        both = [
            {"knowledge_id": plain.id, "mode": "full"},
            {"knowledge_id": searching.id, "mode": "full"},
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
