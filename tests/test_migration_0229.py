"""Migration 0229 (0.2.1, k-dokum-21): a built-in Reviewer and Security reviewer with no tool that
writes a file get the run_command tile - the command KOLONİ used to add to them in code - beside
whatever else the user changed on them; one the user gave a writing tool, and a role of the user's
own of that name, are left alone; one the user had ticked it on keeps it once. Going back takes the
tile off every such role - also one the user had ticked: it cannot tell the two apart."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

READ = ["list_dir", "read_file", "search", "view_image"]
TALK = ["ask_user", "message_agent", "post_note", "read_notes"]
BEFORE = {
    # (as KOLONİ gave it; the user took its notes off; a name taken by a role of the user's own)
    ("r1", "Reviewer", 1): [*READ, *TALK],
    ("r2", "Security reviewer", 1): [*READ, "ask_user"],
    ("r3", "Reviewer (built-in)", 1): ["read_file"],
    # (a writing tool given: it had no command, nor gets one; the user's own; ticked already)
    ("w", "Security reviewer (built-in 2)", 1): [*READ, "write_file"],
    ("u", "Reviewer (mine)", 0): [*READ],
    ("t", "Tester", 1): [*READ, "run_command"],
    ("k", "Security reviewer (built-in)", 1): [*READ, "run_command", "ask_user"],
}


def _tools(db):
    with sqlite3.connect(db) as conn:
        return {
            id_: json.loads(tools) for id_, tools in conn.execute("SELECT id, tools FROM roles")
        }


def test_the_built_in_reviewers_get_run_command_and_keep_the_rest(tmp_path):
    db = tmp_path / "r.db"
    cfg = _config(db)
    command.upgrade(cfg, "0228")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles")
        for (id_, name, builtin), tools in BEFORE.items():
            conn.execute(
                "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
                "created_by_agent, kind, enabled, mcp, skills, created_at, updated_at) "
                "VALUES (?, ?, '', '', ?, ?, 0, 'check', 1, '[]', '[]', '2026-12-18', "
                "'2026-12-18')",
                (id_, name, json.dumps(tools), builtin),
            )
    was = _tools(db)
    command.upgrade(cfg, "0229")
    now = _tools(db)
    assert now["r1"] == [*READ, "run_command", *TALK]
    assert now["r2"] == [*READ, "run_command", "ask_user"]
    assert now["r3"] == ["read_file", "run_command"]
    assert {one: now[one] for one in ("w", "u", "t", "k")} == {
        one: was[one] for one in ("w", "u", "t", "k")
    }
    command.downgrade(cfg, "0228")
    back = _tools(db)
    assert back["k"] == [*READ, "ask_user"]  # (the user's own tick goes too)
    assert {**back, "k": was["k"]} == was
