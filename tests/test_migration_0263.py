"""Migration 0263 (0.2.4): skills are every agent's. One no role had is switched off, so that nothing
starts by itself; the scripts of one that no role could run are looked at first."""

import importlib.util
import json
import sqlite3
from pathlib import Path

from alembic import command

from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_skills_on_the_shelf.py"))
_spec = importlib.util.spec_from_file_location("skills_on_the_shelf", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
AT = "2026-12-29 00:00:0"


def _on(conn) -> dict[str, int]:
    return dict(conn.execute("SELECT name, enabled FROM skills"))


def _unasked(conn) -> set[str]:
    return {name for (name,) in conn.execute("SELECT name FROM skills WHERE scripts_run_unasked")}


def _skills(conn) -> dict[str, list]:
    return {name: json.loads(held) for name, held in conn.execute("SELECT name, skills FROM roles")}


def test_a_skill_a_role_had_is_every_agents_and_one_no_role_had_is_off_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    with sqlite3.connect(db) as conn:
        # (a role switched off had it too; "gone": a skill deleted since)
        roles = {
            "Coder": (1, ["run_command"], ["tidy", "gone"]),
            "Mine": (0, ["read_file"], ["tidy", "mine", "off"]),
            "Plain": (1, ["run_command"], []),
        }
        for name, (on, tools, held) in roles.items():
            conn.execute(
                "INSERT INTO roles (id, name, description, instructions, tools, builtin, enabled, "
                "skills, created_at, updated_at) VALUES (?, ?, '', '', ?, 0, ?, ?, ?, ?)",
                (name, name, json.dumps(tools), on, json.dumps(held), f"{AT}0", f"{AT}0"),
            )
        for at, (name, on) in enumerate((("tidy", 1), ("mine", 1), ("off", 0), ("Tidy2", 1))):
            conn.execute(
                "INSERT INTO skills (id, name, description, source, text, folder, files, size, "
                "scripts, hashes, scripts_run_unasked, enabled, created_at) "
                "VALUES (?, ?, '', '', '', '', '[]', 0, '[]', '{}', 1, ?, ?)",
                (name, name, on, f"{AT}{at}"),
            )
    command.upgrade(cfg, M.revision)
    with sqlite3.connect(db) as conn:
        assert _on(conn) == {"tidy": 1, "mine": 1, "off": 0, "Tidy2": 0}
        # ("mine", "off": no role that had one could run its scripts)
        assert _unasked(conn) == {"tidy", "Tidy2"}
        assert "skills" not in {row[1] for row in conn.execute("PRAGMA table_info(roles)")}
        assert {name for (name,) in conn.execute("SELECT name FROM roles")} == {*roles}
    command.downgrade(cfg, M.down_revision)
    with sqlite3.connect(db) as conn:
        assert _on(conn) == {"tidy": 1, "mine": 1, "off": 0, "Tidy2": 0}
        assert _skills(conn) == dict.fromkeys(roles, ["tidy", "mine"])
