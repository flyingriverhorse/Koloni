"""Migration 0272 (0.2.5): what each look found stays with its report; rows from before have none.
A project's Measure command goes, and the project stays as it was."""

import sqlite3
from pathlib import Path

from alembic import command

from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_findings_of_each_look.py"))
AT, BEFORE = (
    next(line.split('"')[1] for line in MIGRATION.read_text("utf-8").splitlines() if name in line)
    for name in ("revision = ", "down_revision = ")
)


def test_a_message_from_before_stays_and_has_no_findings_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, BEFORE)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO channel_messages (id, run_id, from_agent_id, to_agent_id, kind, content, "
            "created_at) VALUES ('m', 'r', 'a', 'b', 'report', 'Two.', '2026-12-29 00:00:00')"
        )
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, measure_command)"
            " VALUES ('p', 'p', 'C:/p', '2026-12-29 00:00:00', 'python measure.py')"
        )
    command.upgrade(cfg, AT)
    with sqlite3.connect(db) as conn:
        held = conn.execute("SELECT content, findings FROM channel_messages").fetchall()
        assert "measure_command" not in _columns(conn)
        assert conn.execute("SELECT root_path FROM projects").fetchall() == [("C:/p",)]
    assert held == [("Two.", None)]
    command.downgrade(cfg, BEFORE)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT content FROM channel_messages").fetchall() == [("Two.",)]
        back = conn.execute("SELECT root_path, measure_command FROM projects").fetchall()
    assert back == [("C:/p", None)]


def _columns(conn):
    return [row[1] for row in conn.execute("PRAGMA table_info(projects)")]
