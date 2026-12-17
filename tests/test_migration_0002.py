import sqlite3

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

from app.config import REPO_ROOT
from app.db.models import Base, in_the_models
from app.db.session import make_engine


def _config(db) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
    return cfg


def test_slice_1_data_is_carried_into_permission_modes(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0001")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at) "
            "VALUES ('p', 'p', 'C:/p', '2026-10-05 10:00:00')"
        )
        for cid, mode in (("a", "ask"), ("b", "auto")):
            conn.execute(
                "INSERT INTO conversations (id, project_id, title, edit_mode, created_at, updated_at)"
                " VALUES (?, 'p', 't', ?, '2026-10-05 10:00:00', '2026-10-05 10:00:00')",
                (cid, mode),
            )

    command.upgrade(cfg, "head")

    with sqlite3.connect(db) as conn:
        modes = dict(conn.execute("SELECT id, permission_mode FROM conversations"))
        columns = [row[1] for row in conn.execute("PRAGMA table_info(conversations)")]
    assert modes == {"a": "auto_edit", "b": "auto_edit"}  # (Ask before changes: gone in 0226)
    assert "edit_mode" not in columns

    with make_engine(db).connect() as conn:
        assert (
            compare_metadata(
                MigrationContext.configure(conn, opts={"include_name": in_the_models}),
                Base.metadata,
            )
            == []
        )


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
