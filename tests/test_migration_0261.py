"""Migration 0261 (0.2.4, k-rol-native): the built-in roles that write and run commands get the web
tiles and Open sub-agents, as an empty one now closes a Native CLI's own too - only where their
tools are as KOLONİ gave them."""

import importlib.util
import json
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES, LEAD, WEB, WRITE
from tests.test_migration_0002 import _config
from tests.test_migration_0109 import _role

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_coders_web.py"))
_spec = importlib.util.spec_from_file_location("coders_web", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)


def _held(db):
    with sqlite3.connect(db) as conn:
        found = conn.execute("SELECT name, tools FROM roles")
        return {name: json.loads(tools) for name, tools in found}


def test_every_role_that_writes_and_runs_commands_gets_it():
    both = {*WRITE, "run_command"}
    works = {name for name, spec in BUILTIN_ROLES.items() if both <= {*spec.tools}} - {LEAD}
    assert works == {"Coder", "Worker"}  # (0262: the others went, the Worker came)
    assert "Coder" in M.TOOLS
    assert all({*WEB, "spawn_agent"} <= {*BUILTIN_ROLES[name].tools} for name in works)


def test_they_get_the_tiles_the_users_own_lists_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    fewer = [one for one in M.TOOLS["Coder"] if one != "spawn_agent"]
    with sqlite3.connect(db) as conn:
        for name, tools in M.TOOLS.items():
            _role(conn, name, name, tools, "as given")
        _role(conn, "b", "Coder (built-in)", M.TOOLS["Coder"], "as given")
        _role(conn, "c", "Debugger (built-in 2)", fewer, "as given")
        # (one web tile of the three taken off, or put on: the user's own list too)
        _role(conn, "d", "DevOps (built-in)", M.TOOLS["Refactorer"], "as given")
        _role(conn, "r", "Refactorer (built-in)", M.TOOLS["DevOps"], "as given")
        _role(conn, "m", "Mine", M.TOOLS["Coder"], "as given", builtin=0)
    before = _held(db)
    command.upgrade(cfg, M.revision)
    after = _held(db)
    # A new install has the same (and one more: migration 0262).
    assert after["Coder"] == [one for one in BUILTIN_ROLES["Coder"].tools if one != "show"]
    assert all({*WEB, "spawn_agent"} <= {*after[name]} for name in M.TOOLS)
    assert after["Coder (built-in)"] == after["Coder"]
    for name in ("Debugger (built-in 2)", "DevOps (built-in)", "Refactorer (built-in)", "Mine"):
        assert after[name] == before[name], name
    command.downgrade(cfg, M.down_revision)
    assert _held(db) == before
