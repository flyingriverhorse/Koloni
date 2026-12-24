"""Migration 0231 (0.2.1, k-rol-2): "Who changes the files" (`app_settings.lead_work`) is gone - the
Orchestrator's Tools tiles say whether it writes. An install on the old default ("delegates") ends
with its Lead's write tiles on, as they always were in its row; a Lead whose write tiles the user
unticked keeps those ticks, and instructions the user wrote are not touched. What the Lead's row
lacked of commands and web was off for every agent (a sub-agent's tools were within the
Orchestrator's): it is taken off every other role, so nothing any agent can do changes at the upgrade
- write and browser tiles are never carried; a role left with none keeps a tool that does no work,
so it is refused at spawn as before. Its web search and web requests are switched off on the Tools
page too, so an expert's own web reads (no tiles) stay off as well. Going back adds the column as
a new install had it, and ticks and switches nothing on again."""

import json
import sqlite3

import pytest
from alembic import command
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.teams.roles import ALL_TOOLS, BUILTIN_ROLES, COMPUTER, LEAD, OFF, tools_off
from tests.test_migration_0002 import _config

MINE = "Mine: hand every change on, and ask me before a big one."
UNTICKED = [tool for tool in ALL_TOOLS if tool not in ("write_file", "edit_file", "diagram_image")]


def _settings_columns(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}


def _role(conn, rid, name, tools, words="", by_agent=0):
    conn.execute(
        "INSERT INTO roles (id, name, description, instructions, tools, builtin, created_by_agent, "
        "created_at, updated_at, kind, enabled) VALUES (?, ?, '', ?, ?, 1, ?, "
        "'2026-12-17 10:00:00', '2026-12-17 10:00:00', 'plan', 1)",
        (rid, name, words, json.dumps(tools), by_agent),
    )


def _tools(db) -> dict[str, list[str]]:
    with sqlite3.connect(db) as conn:
        return {name: json.loads(t) for name, t in conn.execute("SELECT name, tools FROM roles")}


def _lead(db) -> tuple[list[str], str]:
    with sqlite3.connect(db) as conn:
        tools, words = conn.execute(
            "SELECT tools, instructions FROM roles WHERE name = ?", (LEAD,)
        ).fetchone()
    return json.loads(tools), words


@pytest.mark.parametrize(
    "work, tools, words",
    [
        ("delegates", list(ALL_TOOLS), BUILTIN_ROLES[LEAD].instructions),  # (KOLONİ's own row)
        ("itself", UNTICKED, MINE),  # (the user's ticks and words)
    ],
)
def test_0231_drops_who_changes_the_files_and_leaves_the_leads_tiles_and_words(
    tmp_path, work, tools, words
):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET lead_work = ?", (work,))
        _role(conn, "l", LEAD, tools, words)
    command.upgrade(cfg, "0231")
    assert "lead_work" not in _settings_columns(db)
    assert _lead(db) == (tools, words)
    if work == "delegates":  # (the old default: its write tiles were on all along)
        assert {"write_file", "edit_file", "diagram_image"} <= set(_lead(db)[0])
    command.downgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT lead_work FROM app_settings").fetchone() == ("delegates",)
    assert _lead(db) == (tools, words)


TESTER = ["read_file", "search", "run_command", "web_search"]
CODER = ["read_file", "write_file", "edit_file", "run_command", "browser_open"]


@pytest.mark.parametrize(
    "lead, after",
    [
        # (every tile: nothing changes)
        (list(ALL_TOOLS), {"Tester": TESTER, "Coder": CODER, "Porter": ["run_command"]}),
        # (no Run commands nor web search on the Orchestrator: off for everyone, as before - a role
        # a model made too; one left with none keeps a tool that does no work)
        (
            [t for t in ALL_TOOLS if t not in ("run_command", "web_search")],
            {
                "Tester": ["read_file", "search"],
                "Coder": ["read_file", "write_file", "edit_file", "browser_open"],
                "Porter": ["read_notes"],
                "Made": ["read_file"],
            },
        ),
        # (its write and browser tiles unticked: never carried)
        (
            [t for t in ALL_TOOLS if t not in ("write_file", "edit_file", "browser_open")],
            {"Tester": TESTER, "Coder": CODER, "Porter": ["run_command"]},
        ),
    ],
)
def test_0231_takes_off_every_role_the_commands_and_web_the_orchestrator_lacked(
    tmp_path, lead, after
):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        _role(conn, "l", LEAD, lead)
        _role(conn, "t", "Tester", TESTER)
        _role(conn, "c", "Coder", CODER)
        _role(conn, "p", "Porter", ["run_command"])
        _role(conn, "m", "Made", ["read_file", "run_command"], by_agent=1)
    command.upgrade(cfg, "0231")
    now = _tools(db)
    assert now[LEAD] == lead
    for name, tools in after.items():
        assert now[name] == tools, name
    if "Made" not in after:
        assert now["Made"] == ["read_file", "run_command"]
    command.downgrade(cfg, "0230")
    assert _tools(db) == now  # (ticks nothing again)


def test_0231_reads_a_role_row_with_no_list_of_tools_and_leaves_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        _role(conn, "l", LEAD, [t for t in ALL_TOOLS if t != "run_command"])
        _role(conn, "p", "Porter", ["read_file", "run_command"])
        _role(conn, "n", "Nothing", [])
        conn.execute("UPDATE roles SET tools = 'null' WHERE id = 'n'")
    command.upgrade(cfg, "0231")
    with sqlite3.connect(db) as conn:
        found = dict(conn.execute("SELECT name, tools FROM roles"))
    assert json.loads(found["Porter"]) == ["read_file"]
    assert found["Nothing"] == "null"


def _off(db) -> frozenset[str]:
    """The tools the app reads as switched off on the Tools page (`tools_off`)."""
    engine = create_engine(f"sqlite:///{db}")
    try:
        with Session(engine) as session:
            return tools_off(session) - set(COMPUTER)  # (none here: the tests have no computer)
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "lacks, before, after",
    [
        # (no Search the web on the Orchestrator: an expert's search while answering and its
        # research stay off, as they were under it)
        (("web_search",), set(), {"web_search"}),
        # (no Web requests: its address reading too - and a page read, off with it)
        (("http_request",), set(), {"http_request", "read_page"}),
        (("web_search", "http_request"), set(), {"web_search", "http_request", "read_page"}),
        # (both tiles on: the user's switches are left as they were)
        ((), set(), set()),
        ((), {"http_request"}, {"http_request", "read_page"}),
        # (one the user had off already stays off once)
        (("web_search",), {"web_search"}, {"web_search"}),
    ],
)
def test_0231_switches_off_on_the_tools_page_the_web_the_orchestrator_lacked(
    tmp_path, lacks, before, after
):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        _role(conn, "l", LEAD, [t for t in ALL_TOOLS if t not in lacks])
        for tool in before:
            conn.execute("INSERT INTO flags (name, value) VALUES (?, '1')", (OFF + tool,))
    command.upgrade(cfg, "0231")
    assert _off(db) == after
    command.downgrade(cfg, "0230")
    assert _off(db) == after  # (turns nothing on again)


def test_0231_with_no_lead_row_switches_nothing(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        _role(conn, "t", "Tester", TESTER)
    command.upgrade(cfg, "0231")
    assert _off(db) == frozenset()
    assert _tools(db)["Tester"] == TESTER
