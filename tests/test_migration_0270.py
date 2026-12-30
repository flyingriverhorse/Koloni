"""Migration 0270 (0.2.5): the scan of the project's code goes from Memory's sources, and nothing of
an old one is shown or told, though its files are still in the project."""

import json
import sqlite3
from pathlib import Path

from alembic import command

from app.memory import knows
from tests.kept_helpers import OWN
from tests.test_knowledge_told import lay
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_no_code_scan.py"))
REVISION = MIGRATION.name.partition("_")[0]


def _topics(db) -> list[str]:
    with sqlite3.connect(db) as conn:
        return [topic for (topic,) in conn.execute("SELECT topic FROM knowledge ORDER BY topic")]


def test_what_was_scanned_goes_and_every_other_source_stays(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, f"{REVISION}-1")
    kept = {"Docs": ["docs", "code"], "Lib": ["repo: https://github.com/o/code"], "Our": ["notes:"]}
    with sqlite3.connect(db) as conn:
        for topic, sources in {**kept, "This project's code": ["code:"]}.items():
            conn.execute(
                "INSERT INTO knowledge (id, topic, sources, max_pages, removed, created_at) "
                "VALUES (?, ?, ?, 500, '[]', '2026-12-28 00:00:00')",
                (topic, topic, json.dumps(sources)),
            )
    command.upgrade(cfg, REVISION)
    assert _topics(db) == [*kept]
    command.downgrade(cfg, f"{REVISION}-1")
    assert _topics(db) == [*kept]


def test_the_files_an_old_scan_left_are_no_other_sources(client, project_dir):
    """A source named "code" would have been given the old scan's guide, there still."""
    left = lay(project_dir, "code", guide="# This project's code")
    (project_dir / "code").mkdir()
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    path = f"/api/projects/{pid}/knowledge"
    named = client.post(path, json={"topic": "Code", "sources": ["code"]}, headers=OWN)
    assert named.status_code == 422 and "another topic" in named.text
    typed = client.post(path, json={"sources": ["code"]}, headers=OWN).json()
    assert (typed["knowledge"]["topic"], typed["state"]["guide"]) == ("code 2", None)
    with client.app.state.session_factory() as session:
        assert knows.map_of(session, pid, str(project_dir), recall=True) == ""
    assert (left / "guide.md").exists()
