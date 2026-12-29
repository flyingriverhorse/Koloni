"""Migration 0233 (0.2.1, k-takim-1): recipes, teams and team leads are gone. The roles the teams
named as their leads are deleted - by `teams.lead_role_id`, never by a kind a role of the user's own
may read too - and the built-in Judge, by its flag (a role of the user's own named "Judge" stays).
The five tables and the team-only columns go; every other row of the chat stays: its runs,
messages, agents, kept work and notes. Going back makes the tables and columns again, empty."""

import json
import sqlite3

from alembic import command
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.config import load_settings
from app.db import models
from app.main import create_app
from tests.keyed import TestClient
from tests.test_migration_0002 import _config

AT = "2026-12-19 10:00:00"
GONE = ("recipes", "teams", "team_stages", "role_teams", "conversation_teams")
COLUMNS = {
    "projects": {"teams", "teams_mode"},
    "conversations": {"teams_mode"},
    "runs": {"teams"},
    "board_posts": {"team_id", "team", "everyone"},
}


def _role(conn, rid, name, kind, builtin):
    conn.execute(
        "INSERT INTO roles (id, name, description, instructions, tools, builtin, created_by_agent, "
        "created_at, updated_at, kind, enabled) VALUES (?, ?, '', '', '[\"read_file\"]', ?, 0, "
        "?, ?, ?, 1)",
        (rid, name, builtin, AT, AT, kind),
    )


def _columns(conn, table) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _counts(conn) -> dict[str, int]:
    return {
        table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        for table in ("projects", "conversations", "runs", "messages", "agents", "merges")
        + ("board_posts",)
    }


def _chat(db, project_dir) -> str:
    """A project, a chat in it with a run, its messages, an agent, a kept card and a note - as the
    page leaves them; its id."""
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:
        project = models.Project(root_path=str(project_dir), name="proj")
        session.add(project)
        session.flush()
        # (the chat and the agent by their columns at 0232: the models have one added since each -
        # `conversations.named_in`, 0241, and `agents.paid`, 0239)
        cid = "c1"
        session.execute(
            text(
                "INSERT INTO conversations (id, project_id, title, created_at, updated_at) "
                "VALUES (:cid, :pid, 'a team''s chat', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {"cid": cid, "pid": project.id},
        )
        run = models.Run(id="r1", conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        session.add(models.Message(conversation_id=cid, run_id="r1", role="user", content="hi"))
        session.execute(
            text(
                "INSERT INTO agents (id, run_id, role_name, name, tools, depth, status, created_at)"
                " VALUES ('a1', 'r1', 'Coder', 'Coder', '[]', 1, 'completed', CURRENT_TIMESTAMP)"
            )
        )
        session.add(models.Merge(run_id="r1", agent_id="a1", files=[]))
        session.add(
            models.BoardPost(run_id="r1", conversation_id=cid, agent_id="a1", content="n", seq=1)
        )
        session.commit()
    engine.dispose()
    return cid


def _old_team_data(db, cid) -> list[str]:
    """A saved recipe, the chat's team row, the run's kept rows, a note on a team's notebook, a
    user's own role of the kind "lead", a user's own "Judge" and the built-in Judge: the ready
    teams' lead roles' ids."""
    with sqlite3.connect(db) as conn:
        leads = [
            rid
            for (rid,) in conn.execute(
                "SELECT lead_role_id FROM teams WHERE lead_role_id IS NOT NULL"
            )
        ]
        team = conn.execute("SELECT id FROM teams LIMIT 1").fetchone()[0]
        conn.execute(
            "INSERT INTO recipes (id, name, ready, graph, created_at, updated_at) "
            "VALUES ('rc', 'Mine', 0, '{}', ?, ?)",
            (AT, AT),
        )
        conn.execute("UPDATE conversations SET teams_mode = 'manual' WHERE id = ?", (cid,))
        conn.execute(
            "UPDATE projects SET teams_mode = 'manual', teams = ?",
            (json.dumps([{"team_id": team}]),),
        )
        conn.execute(
            "INSERT INTO conversation_teams (id, conversation_id, team_id, recipe_id, no_recipe, "
            "picked_by, position) VALUES ('ct', ?, ?, 'rc', 0, 'user', 0)",
            (cid, team),
        )
        conn.execute(
            "UPDATE runs SET teams = ? WHERE id = 'r1'", (json.dumps([{"team_id": team}]),)
        )
        conn.execute("UPDATE board_posts SET team_id = ?, team = 'Web app', everyone = 1", (team,))
        _role(conn, "mylead", "Release lead", "lead", 0)  # (its kind reads "lead": the user's)
        _role(conn, "myjudge", "Judge", "plan", 0)  # (a role of the user's own named "Judge")
        _role(conn, "judge", "Judge (built-in)", "plan", 1)  # (KOLONİ's, beside it)
    return leads


def test_team_leads_and_the_judge_go_and_the_chat_stays(tmp_path, project_dir, settings_env):
    runtime = tmp_path / "runtime"
    db = runtime / "data" / "koloni.db"
    db.parent.mkdir(parents=True)
    cfg = _config(db)
    command.upgrade(cfg, "0232")
    cid = _chat(db, project_dir)
    leads = _old_team_data(db, cid)
    assert leads  # (the migrations make the ready teams, each with its lead)
    with sqlite3.connect(db) as conn:
        before = _counts(conn)
        roles = conn.execute("SELECT count(*) FROM roles").fetchone()[0]

    command.upgrade(cfg, "head")

    with sqlite3.connect(db) as conn:
        names = {name for (name,) in conn.execute("SELECT name FROM roles")}
        ids = {rid for (rid,) in conn.execute("SELECT id FROM roles")}
        tables = {
            name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert not ids & set(leads) and "judge" not in ids, names
        assert {"mylead", "myjudge"} <= ids  # (the user's own: by their kind or name, kept)
        # (the Judge, and the two ready experts, which go with 0262)
        assert conn.execute("SELECT count(*) FROM roles").fetchone()[0] == roles - len(leads) - 3
        assert not tables & set(GONE), tables
        for table, gone in COLUMNS.items():
            assert not _columns(conn, table) & gone, table
        assert _counts(conn) == before

    # The app starts on it, and lists the roles and the chat.
    settings = load_settings(settings_env)  # (its runtime is `runtime`)
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8790") as client:
        got = client.get("/api/roles")
        assert got.status_code == 200, got.text
        listed = {role["name"] for role in got.json()}
        assert {"Release lead", "Judge", "Coder"} <= listed
        assert not {name for name in listed if name.endswith(" lead") and name != "Release lead"}
        chat = client.get(f"/api/conversations/{cid}")
        assert chat.status_code == 200, chat.text
        held = chat.json()["conversation"]
        assert held["title"] == "a team's chat"
        assert "teams" not in held and "teams_mode" not in held

    # Going back makes the tables and columns again, empty; and forward once more.
    command.downgrade(cfg, "0232")
    with sqlite3.connect(db) as conn:
        for table in GONE:
            assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        for table, gone in COLUMNS.items():
            assert gone <= _columns(conn, table), table
        assert _counts(conn) == before
    command.upgrade(cfg, "head")
    with sqlite3.connect(db) as conn:
        assert _counts(conn) == before


def test_a_fresh_install_has_no_team_lead_role(tmp_path):
    db = tmp_path / "fresh.db"
    command.upgrade(_config(db), "head")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:
        kinds = set(session.scalars(select(models.Role.kind)))
        names = set(session.scalars(select(models.Role.name)))
    engine.dispose()
    assert "lead" not in kinds and "Judge" not in names, (kinds, names)
