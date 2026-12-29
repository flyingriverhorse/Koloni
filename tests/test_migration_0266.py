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
        _knowledge(conn, "Rates", ["docs/rates.md"], search_web=0)
        _knowledge(conn, "Rules", ["docs/rules.md"], search_web=None)
        says = "Knows {}: carries its {}guide and answers from its sources."
        both = ["read_file", "recall", "learn", "lookup"]
        new = says.format("Pay: fees", "")
        _role(conn, "New", both, [("Pay: fees", "full")], new, provider_id="p", model_id="new")
        _role(conn, "Old", both, [("Tax", "full")], says.format("Tax", "whole "), model_id="old")
        chosen = {"provider_id": "p", "model_id": "map"}
        _role(conn, "Map", ["lookup"], [("Pay: fees", "map"), ("Code", "map")], **chosen)
        # (Each tried its list first: one beside a dearer model of its own, one with nothing else.)
        cheap = [{"provider_id": "p", "model_id": one} for one in ("cheap", "next")]
        # (a provider deleted since stays in the list, and was passed over)
        cheap = [{"provider_id": "gone", "model_id": "old"}, "odd", {}, *cheap]
        row = {"id": "p", "name": "P", "kind": "codex_cli", "position": 0}
        _add(conn, "providers", **row, created_at=AT, updated_at=AT)
        _role(conn, "List", ["search"], [("Rates", "full")], models=cheap, **chosen)
        _role(conn, "Only", ["web_search"], [("Rules", "full"), ("Tax", "full")], models=cheap)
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
        # (Searching the web was on where these two answered in full: it needed no tile.)
        "New": (
            ["read_file", "recall", "web_search"],
            "Answers questions about Pay: fees from what the project has learned.",
        ),
        "Old": (
            ["read_file", "recall", "web_search"],
            "Answers questions about Tax from what the project has learned.",
        ),
        "Map": (["recall"], "Mine."),
        "List": (["search"], "Mine."),
        "Only": (["web_search"], "Mine."),
        "Lead": (["spawn_agent", "recall"], "Mine."),
        "Plain": (["search"], "Mine."),
        "Looks": (["read_file", "recall"], "Mine."),
        "Bare": ([], "Mine."),
    }
    assert roles["Plain"] == {key: one for key, one in plain.items() if key != "knows"}
    assert known.keys() == {"Pay: fees", "Code", "Tax", "Rates", "Rules"}
    # (Its expert's model, else that of a role that used it as a map; its own where it had one.)
    models = {name: json.loads(one["learn_with"])["model_id"] for name, one in known.items()}
    first = {"Rates": "cheap", "Rules": "cheap"}
    assert models == {"Pay: fees": "new", "Code": "map", "Tax": "t", **first}
    assert not {"weekly", "search_web"} & known["Tax"].keys()


def test_a_role_s_model_that_could_not_run_is_not_what_its_source_learns_with(old):
    """Switched off, it was passed over; with none named, its provider's default ran."""
    db, cfg = old
    models = [{"name": "cheap", "enabled": False}, {"name": "new", "enabled": False}]
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE providers SET models = ?", [json.dumps(models)])
        off = {"kind": "codex_cli", "created_at": AT, "updated_at": AT, "enabled": 0}
        _add(conn, "providers", id="off", name="Off", position=1, **off)
        more = {"kind": "codex_cli", "created_at": AT, "updated_at": AT, "default_model": "own"}
        _add(conn, "providers", id="d", name="D", position=2, **more)
        _knowledge(conn, "Default", ["docs/d.md"], project_id=None)
        _knowledge(conn, "Off", ["docs/o.md"], project_id=None)
        _role(conn, "Standard", [], [("Default", "full")], provider_id="d")
        _role(conn, "Shut", [], [("Off", "full")], provider_id="off", model_id="x")
    command.upgrade(cfg, M.revision)
    known = {name: one["learn_with"] for name, one in _held(db, "knowledge").items()}
    models = {name: json.loads(one)["model_id"] for name, one in known.items() if one}
    assert models == {
        **{"Pay: fees": "map", "Code": "map", "Tax": "t", "Rates": "next", "Rules": "next"},
        "Default": "own",
    }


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
    assert json.loads(roles["New"]["tools"]) == ["read_file", "recall", "web_search"]
    command.upgrade(cfg, M.revision)
    assert json.loads(_held(db, "roles")["Lead"]["tools"]) == ["spawn_agent", "recall"]
