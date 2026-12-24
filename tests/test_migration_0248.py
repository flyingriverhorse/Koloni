"""Migration 0248 (0.2.2, k-bilgisayar): a role with the browser tools gets the computer tools, after
them; every other role stays as it is. Going back takes them off."""

import json
import sqlite3

from alembic import command

from app.teams.roles import COMPUTER
from tests.test_migration_0002 import _config
from tests.test_migration_0189 import role


def _held(db) -> dict[str, list[str]]:
    with sqlite3.connect(db) as conn:
        return {
            name: json.loads(tools) for name, tools in conn.execute("SELECT name, tools FROM roles")
        }


def test_roles_with_the_browser_gain_the_computer_and_lose_it_going_back(tmp_path):
    cfg = _config(db := tmp_path / "koloni.db")
    command.upgrade(cfg, "0247")
    with sqlite3.connect(db) as conn:
        role(conn, "a", "Mine", ["read_file", "browser_open", "browser_close", "ask_user"], False)
        role(conn, "b", "Reads", ["read_file", "ask_user"], False)
    before = _held(db)

    command.upgrade(cfg, "0248")
    after = _held(db)
    assert after["Mine"] == ["read_file", "browser_open", "browser_close", *COMPUTER, "ask_user"]
    assert after["Reads"] == before["Reads"]
    for name, tools in after.items():
        assert (set(COMPUTER) <= set(tools)) == ("browser_open" in tools), name

    command.downgrade(cfg, "0247")
    assert _held(db) == before
