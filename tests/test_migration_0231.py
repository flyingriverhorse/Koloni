"""Migration 0231 (0.2.1, k-rol-2): "Who changes the files" (`app_settings.lead_work`) is gone - the
Orchestrator's Tools tiles say whether it writes. An install on the old default ("delegates") ends
with its Lead's write tiles on, as they always were in its row; a Lead whose write tiles the user
unticked keeps those ticks, and instructions the user wrote are not touched. Going back adds the
column as a new install had it."""

import json
import sqlite3

import pytest
from alembic import command

from app.teams.roles import ALL_TOOLS, BUILTIN_ROLES, LEAD
from tests.test_migration_0002 import _config

MINE = "Mine: hand every change on, and ask me before a big one."
UNTICKED = [tool for tool in ALL_TOOLS if tool not in ("write_file", "edit_file", "diagram_image")]


def _settings_columns(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(app_settings)")}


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
        conn.execute(
            "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
            "created_by_agent, created_at, updated_at, kind, enabled) VALUES ('l', ?, '', ?, ?, 1, "
            "0, '2026-12-17 10:00:00', '2026-12-17 10:00:00', 'plan', 1)",
            (LEAD, words, json.dumps(tools)),
        )
    command.upgrade(cfg, "0231")
    assert "lead_work" not in _settings_columns(db)
    assert _lead(db) == (tools, words)
    if work == "delegates":  # (the old default: its write tiles were on all along)
        assert {"write_file", "edit_file", "diagram_image"} <= set(_lead(db)[0])
    command.downgrade(cfg, "0230")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT lead_work FROM app_settings").fetchone() == ("delegates",)
    assert _lead(db) == (tools, words)
