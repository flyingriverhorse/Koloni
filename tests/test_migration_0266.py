"""Migration 0266 (0.2.4): no expert roles. Each stays as an ordinary role with a description that
is true, what the project learned stays the project's, and the two switches of it go."""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command

from app.db.models import ProjectKnowledge, Role
from app.db.session import make_engine, make_session_factory
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_no_expert_roles.py"))
_spec = importlib.util.spec_from_file_location("no_expert_roles", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
AT = "2026-12-28 00:00:00"


def _add(conn, table: str, **row) -> None:
    row = {
        key: json.dumps(one) if isinstance(one, list | dict) else one for key, one in row.items()
    }
    conn.execute(
        f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        [*row.values()],
    )


def _role(conn, name: str, tools: list, knows=(), description="Mine.", **more) -> None:
    uses = [{"knowledge_id": one, "mode": mode} for one, mode in knows]
    row = {"id": name, "name": name, "description": description, "instructions": "", "tools": tools}
    row |= {"builtin": 0, "created_at": AT, "updated_at": AT, "knows": uses}
    _add(conn, "roles", **row | more)


def _knowledge(conn, topic: str, sources: list, **more) -> None:
    row = {"id": topic, "topic": topic, "sources": sources, "max_pages": 500, "removed": []}
    row |= {"weekly": 1, "search_web": 1, "created_at": AT}
    _add(conn, "knowledge", **row | more)


def _held(db, table: str) -> dict[str, dict]:
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return {row["id"]: dict(row) for row in conn.execute(f"SELECT * FROM {table}")}


@pytest.fixture()
def old(tmp_path):
    """An install with experts, a scan of the code and both switches on, at the migration before."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    with sqlite3.connect(db) as conn:
        for table in ("roles", "knowledge"):
            conn.execute(f"DELETE FROM {table}")
        _knowledge(conn, "Pay: fees", ["docs/fees.md"])
        _knowledge(conn, "Code", ["code:"], learn_with="null")
        _knowledge(conn, "Tax", ["research: tax"], learn_with={"provider_id": "p", "model_id": "t"})
        says = "Knows {}: carries its {}guide and answers from its sources."
        both = ["read_file", "recall", "learn", "lookup"]
        new = says.format("Pay: fees", "")
        _role(conn, "New", both, [("Pay: fees", "full")], new, provider_id="p", model_id="new")
        _role(conn, "Old", both, [("Tax", "full")], says.format("Tax", "whole "), model_id="old")
        chosen = {"provider_id": "p", "model_id": "map"}
        _role(conn, "Map", ["lookup"], [("Pay: fees", "map"), ("Code", "map")], **chosen)
        _role(conn, "Lead", ["spawn_agent", *both[2:]], builtin=1)
        _role(conn, "Plain", ["search"])
        _role(conn, "Looks", ["read_file", "lookup"])
        _role(conn, "Bare", [])
        conn.execute("UPDATE knowledge SET project_id = NULL")
    return db, cfg


def test_an_expert_is_an_ordinary_role_and_what_was_learned_stays(old):
    db, cfg = old
    plain = _held(db, "roles")["Plain"]
    command.upgrade(cfg, M.revision)
    roles, known = _held(db, "roles"), _held(db, "knowledge")
    assert {
        name: (json.loads(one["tools"]), one["description"]) for name, one in roles.items()
    } == {
        "New": (
            ["read_file", "recall"],
            "Answers questions about Pay: fees from what the project has learned.",
        ),
        "Old": (
            ["read_file", "recall"],
            "Answers questions about Tax from what the project has learned.",
        ),
        "Map": (["recall"], "Mine."),
        "Lead": (["spawn_agent", "recall"], "Mine."),
        "Plain": (["search"], "Mine."),
        "Looks": (["read_file", "recall"], "Mine."),
        "Bare": ([], "Mine."),
    }
    assert roles["Plain"] == {key: one for key, one in plain.items() if key != "knows"}
    assert known.keys() == {"Pay: fees", "Code", "Tax"}
    # (Its expert's model, else that of a role that used it as a map; its own where it had one.)
    models = {name: json.loads(one["learn_with"])["model_id"] for name, one in known.items()}
    assert models == {"Pay: fees": "new", "Code": "map", "Tax": "t"}
    assert not {"weekly", "search_web"} & known["Tax"].keys()


def test_the_app_reads_and_writes_what_the_migration_left(old):
    db, cfg = old
    command.upgrade(cfg, M.revision)
    with make_session_factory(make_engine(db))() as session:
        assert session.get_one(ProjectKnowledge, "Tax").learn_with["model_id"] == "t"
        session.add(ProjectKnowledge(topic="More", sources=["docs"], max_pages=5))
        session.add(Role(name="More", description="", instructions="", tools=[]))
        session.commit()


def test_going_back_gives_the_columns_empty_and_the_orchestrator_its_two_tools(old):
    db, cfg = old
    command.upgrade(cfg, M.revision)
    command.downgrade(cfg, M.down_revision)
    roles, known = _held(db, "roles"), _held(db, "knowledge")
    assert {one["knows"] for one in roles.values()} == {"[]"}
    assert {(one["weekly"], one["search_web"]) for one in known.values()} == {(0, None)}
    assert json.loads(roles["Lead"]["tools"]) == ["spawn_agent", "recall", "lookup", "learn"]
    assert json.loads(roles["New"]["tools"]) == ["read_file", "recall"]
    command.upgrade(cfg, M.revision)
    assert json.loads(_held(db, "roles")["Lead"]["tools"]) == ["spawn_agent", "recall"]
