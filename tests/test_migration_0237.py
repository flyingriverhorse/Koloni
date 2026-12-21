"""Migration 0237 (0.2.1, k-yol-kartsiz): an agent's ask_folder leaves every role's tools, the
user's own roles too; going back, the built-in Lead and Planner get it again after ask_user, a role
of the user's own does not."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _held(db) -> dict[str, list[str]]:
    with sqlite3.connect(db) as conn:
        return {
            name: json.loads(tools) for name, tools in conn.execute("SELECT name, tools FROM roles")
        }


def test_ask_folder_leaves_every_role_and_comes_back_to_the_built_in_ones_alone(tmp_path):
    db = tmp_path / "koloni.db"
    cfg = _config(db)
    command.upgrade(cfg, "0236")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
        for at, (name, builtin) in enumerate((("Lead", 1), ("Planner", 1), ("Mine", 0))):
            conn.execute(
                "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
                "created_by_agent, created_at, updated_at) VALUES (?, ?, '', '', ?, ?, 0, "
                "'2026-12-21 10:00:00', '2026-12-21 10:00:00')",
                (
                    str(at),
                    name,
                    json.dumps(["read_file", "ask_user", "ask_folder", "discuss"]),
                    builtin,
                ),
            )
    command.upgrade(cfg, "0237")
    assert set(map(tuple, _held(db).values())) == {("read_file", "ask_user", "discuss")}
    command.downgrade(cfg, "0236")
    back = _held(db)
    assert back["Lead"] == back["Planner"] == ["read_file", "ask_user", "ask_folder", "discuss"]
    assert back["Mine"] == ["read_file", "ask_user", "discuss"]
