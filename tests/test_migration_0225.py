"""Migration 0225 (0.2.0, k-web-cli): a web search goes to a CLI first - the column's default and a row
that still says "builtin" (chosen or left as the old default: no telling them apart); a "cli" row
stays. Every role holding http_request gets read_page right after it. Going back puts the default
back, leaves the row, and takes read_page off every role."""

import json
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config


def _order(db) -> tuple[str, str]:
    with sqlite3.connect(db) as conn:
        (default,) = [
            r[4] for r in conn.execute("PRAGMA table_info(app_settings)") if r[1] == "search_order"
        ]
        return conn.execute("SELECT search_order FROM app_settings").fetchone()[0], default


def _tools(db, names) -> dict[str, list[str]]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT name, tools FROM roles").fetchall()
    return {name: json.loads(tools) for name, tools in rows if name in names}


def test_a_new_install_searches_with_a_cli_first(tmp_path):
    db = tmp_path / "new.db"
    command.upgrade(_config(db), "head")
    assert _order(db) == ("cli", "'cli'")


@pytest.mark.parametrize("before, after", [("builtin", "cli"), ("cli", "cli")])
def test_an_old_row_takes_the_new_default_and_going_back_leaves_it(tmp_path, before, after):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0224")
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET search_order = ?", (before,))
    assert _order(db)[1] == "'builtin'"
    command.upgrade(cfg, "0225")
    assert _order(db) == (after, "'cli'")
    command.downgrade(cfg, "0224")
    assert _order(db) == (after, "'builtin'")


def test_every_role_with_web_requests_gets_read_page_after_them_and_back(tmp_path):
    db = tmp_path / "roles.db"
    cfg = _config(db)
    command.upgrade(cfg, "0224")
    held = {
        "Researcher": ["read_file", "web_search", "http_request", "ask_user"],
        "Mine": ["http_request"],  # a role of the user's own: it was given web requests
        "DevOps": ["read_file", "web_search"],  # a search alone: no page read
        "Tester": ["run_command"],
    }
    with sqlite3.connect(db) as conn:
        for name, tools in held.items():
            conn.execute(
                "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
                "created_by_agent, kind, enabled, mcp, skills, created_at, updated_at) VALUES "
                "(?, ?, '', '', ?, ?, 0, 'build', 1, '[]', '[]', '2026-12-13', '2026-12-13')",
                (name, name, json.dumps(tools), name != "Mine"),
            )
    command.upgrade(cfg, "0225")
    assert _tools(db, held) == {
        **held,
        "Researcher": ["read_file", "web_search", "http_request", "read_page", "ask_user"],
        "Mine": ["http_request", "read_page"],
    }
    command.downgrade(cfg, "0224")
    assert _tools(db, held) == held
