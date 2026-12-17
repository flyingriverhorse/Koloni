"""Migration 0227 (0.2.1, k-docker-sil): commands run on this machine alone. A project's
`exec_location`, `docker_image` and `docker_network` are dropped; going back adds them as a new
project has them."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _project_columns(db) -> dict:
    with sqlite3.connect(db) as conn:
        names = [row[1] for row in conn.execute("PRAGMA table_info(projects)")]
        row = conn.execute("SELECT * FROM projects").fetchone()
    return dict(zip(names, row, strict=True))


def test_0227_drops_where_a_project_ran_its_commands_and_going_back_says_this_machine(tmp_path):
    """0.2.1: commands run on this machine alone - a project's Docker settings are dropped; going
    back gives them as a new project has them (which ran in Docker is not kept)."""
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0226")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, exec_location, docker_image, "
            "docker_network) VALUES ('p', 'p', 'C:/p', '2026-12-17 10:00:00', 'docker', "
            "'python:3.12', 1)"
        )
    command.upgrade(cfg, "0227")
    kept = _project_columns(db)
    assert kept["name"] == "p"
    assert not {"exec_location", "docker_image", "docker_network"} & set(kept)
    command.downgrade(cfg, "0226")
    back = _project_columns(db)
    assert (back["exec_location"], back["docker_image"], back["docker_network"]) == (
        "host",
        None,
        0,
    )
