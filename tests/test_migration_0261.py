"""Migration 0261 (0.2.4, k-rol-native): Coder and Debugger get the web tiles, as an empty one now
closes a Native CLI's own web too - only where their tools are as KOLONİ gave them."""

import importlib.util
import json
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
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


def test_coder_and_debugger_get_the_web_the_users_own_lists_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    fewer = [one for one in M.TOOLS["Coder"] if one != "spawn_agent"]
    with sqlite3.connect(db) as conn:
        for name, tools in M.TOOLS.items():
            _role(conn, name, name, tools, "as given")
        _role(conn, "b", "Coder (built-in)", M.TOOLS["Coder"], "as given")
        _role(conn, "c", "Debugger (built-in 2)", fewer, "as given")
        _role(conn, "m", "Mine", M.TOOLS["Coder"], "as given", builtin=0)
    before = _held(db)
    command.upgrade(cfg, M.revision)
    after = _held(db)
    # A new install has the same.
    for name in M.TOOLS:
        assert after[name] == list(BUILTIN_ROLES[name].tools), name
    assert after["Coder (built-in)"] == after["Coder"]
    for name in ("Debugger (built-in 2)", "Mine"):
        assert after[name] == before[name], name
    command.downgrade(cfg, M.down_revision)
    assert _held(db) == before
