"""Migration 0272 (0.2.5): a project's Measure command goes, and the project stays as it was."""

import sqlite3
from pathlib import Path

from alembic import command

from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_no_measure_command.py"))
AT, BEFORE = (
    next(line.split('"')[1] for line in MIGRATION.read_text("utf-8").splitlines() if name in line)
    for name in ("revision = ", "down_revision = ")
)


def test_the_measure_command_goes_the_project_stays_and_back_it_is_empty(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, BEFORE)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, measure_command)"
            " VALUES ('p', 'p', 'C:/p', '2026-12-29 00:00:00', 'python measure.py')"
        )
    command.upgrade(cfg, AT)
    with sqlite3.connect(db) as conn:
        assert "measure_command" not in _columns(conn)
        assert conn.execute("SELECT root_path FROM projects").fetchall() == [("C:/p",)]
    command.downgrade(cfg, BEFORE)
    with sqlite3.connect(db) as conn:
        back = conn.execute("SELECT root_path, measure_command FROM projects").fetchall()
    assert back == [("C:/p", None)]


def _columns(conn):
    return [row[1] for row in conn.execute("PRAGMA table_info(projects)")]
