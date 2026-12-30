"""Migration 0267 (0.2.5): comparisons, rooms, nights and Change and redo are gone. A database that
holds rows of all four starts, and its chat opens and goes on; the two sides of a comparison nobody
decided are two ordinary cards, one taken in here and one discarded; the project is deleted. Going
back gives the tables and the columns as they were, empty."""

import hashlib
import os
import sqlite3
from pathlib import Path

from alembic import command

from app.agent.words import KOLONIS
from app.db.models import (
    Agent,
    BacklogTask,
    Command,
    FileChange,
    Merge,
    Message,
    Question,
    Run,
    now,
)
from app.workspace import copies
from tests.keyed import OWN
from tests.test_chat_flow import text
from tests.test_migration_0002 import _config

AT = "2026-11-01 10:00:00"
GONE = ("compares", "rooms", "room_members", "room_items", "room_posts", "away_runs", "parked")
COLUMNS = {
    "runs": {"compare_id"},
    "messages": {"room_post_id"},
    "merges": {"room_id"},
    "backlog_tasks": {"away_run_id", "away_state", "away_why"},
}


def _add(conn, table: str, **row) -> None:
    conn.execute(
        f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        [*row.values()],
    )


def _turn(session, cid: str, said: str, answer: str) -> tuple[Run, Agent]:
    """A finished turn: the user's message, its Orchestrator and the answer."""
    run = Run(conversation_id=cid, status="completed", started_at=now(), ended_at=now())
    session.add(run)
    session.flush()
    lead = Agent(run_id=run.id, role_name="Lead", name="Lead", tools=[], status="completed")
    session.add(lead)
    session.flush()
    session.add(Message(conversation_id=cid, run_id=run.id, role="user", content=said))
    session.add(
        Message(
            conversation_id=cid, run_id=run.id, agent_id=lead.id, role="assistant", content=answer
        )
    )
    return run, lead


def _side(session, client, project_dir, cid: str, data: bytes) -> tuple[str, str]:
    """A side of a comparison as it ended: its work in a kept copy. Its turn, the copy's folder."""
    run, lead = _turn(session, cid, "make greeting.txt", f"Made it: {data.decode()}")
    runtime = client.app.state.runner.settings.runtime_root
    copy = copies.make(project_dir, runtime, copies.free(runtime, lead.id))
    (copy.root / "greeting.txt").write_bytes(data)
    copies.unlink(runtime, copy.name)
    copy.save()
    lead.copy = {"state": "own", "tree": str(copy.root)}
    one = {"path": "greeting.txt", "kind": "new", "state": "ready"}
    session.add(
        Merge(
            run_id=run.id,
            agent_id=lead.id,
            status="interrupted",
            files=[{**one, "shown": list(copy.sides("greeting.txt"))}],
            kept_in=str(copy.root),
        )
    )
    session.add(
        FileChange(
            run_id=run.id,
            agent_id=lead.id,
            path="greeting.txt",
            kind="create",
            after_content=data.decode(),
            after_sha=hashlib.sha256(data).hexdigest(),
            status="in_copy",
        )
    )
    return run.id, str(copy.root)


def _seeded(client, project_dir) -> dict:
    """A chat with two sides' turns, a room's, a night's and an answer given for the user - as the
    page has them now; `_as_it_was` makes them the old ones."""
    client.headers.update(OWN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        sides = [_side(session, client, project_dir, cid, data) for data in (b"alpha\n", b"beta\n")]
        room, member = _turn(session, cid, "talk it over", "They agreed.")
        night, lead = _turn(session, cid, "do these, I'm going", "Done what I could.")
        held = {"run_id": night.id, "agent_id": lead.id}
        ran = Command(
            **held,
            command="rm -rf b",
            location="host",
            status="rejected",
            cwd=".",
            timeout_seconds=0,
        )
        asked = Question(**held, question="which?", options=["a", "b"], status="cancelled")
        given = Question(
            **held,
            question="which database?",
            options=["SQLite", "Postgres"],
            status="answered",
            answer="SQLite",
            lead_why="simpler",
        )
        task = BacklogTask(
            project_id=pid, title="one", status="doing", position=0, created_by="user"
        )
        task.conversation_id = cid
        line = Message(conversation_id=cid, run_id=night.id, role="koloni", content="1 of 1 done")
        redone = Run(conversation_id=cid, status="completed", users_click=True, started_at=now())
        session.add_all([ran, asked, given, task, line, redone])
        session.flush()
        session.add(
            Message(
                conversation_id=cid,
                run_id=redone.id,
                role="user",
                content=f"{KOLONIS}: the user changed your answer. Go on with the task.",
            )
        )
        session.commit()
        return {
            "pid": pid,
            "cid": cid,
            "sides": sides,
            "room": room.id,
            "member": member.id,
            "night": night.id,
            "command": ran.id,
            "question": asked.id,
            "given": given.id,
            "task": task.id,
            "line": line.id,
        }


def _as_it_was(db: Path, ids: dict) -> None:
    """The rows and the statuses the four features wrote, put in at 0266."""
    cid, night = ids["cid"], ids["night"]
    with sqlite3.connect(db) as conn:
        _add(
            conn, "compares", id="k", conversation_id=cid, status="open", sides="[]", created_at=AT
        )
        conn.executemany(
            "UPDATE runs SET compare_id = 'k' WHERE id = ?", [(run,) for run, _ in ids["sides"]]
        )
        _add(
            conn,
            "rooms",
            **{"id": "o", "run_id": ids["room"], "goal": "agree", "status": "working"},
            **{"seconds": 1.0, "told": "They agreed.", "created_at": AT},
        )
        _add(
            conn,
            "room_members",
            **{"id": "om", "room_id": "o", "position": 0, "role": "Coder", "status": "in"},
            **{"agent_id": ids["member"], "seen": 1},
        )
        _add(
            conn,
            "room_items",
            **{"id": "oi", "room_id": "o", "number": 1, "title": "do it", "paths": "[]"},
            **{"status": "open", "created_at": AT},
        )
        _add(
            conn,
            "room_posts",
            **{"id": "op", "room_id": "o", "number": 1, "type": "result", "text": "Done."},
            **{"open": 0, "created_at": AT},
        )
        _add(
            conn,
            "messages",
            **{"id": "mr", "conversation_id": cid, "run_id": ids["room"], "role": "agent"},
            **{"agent_id": ids["member"], "content": "Done.", "room_post_id": "op"},
            **{"status": "complete", "created_at": AT, "delivered_at": AT},
        )
        conn.execute("UPDATE merges SET room_id = 'o'")
        _add(
            conn,
            "away_runs",
            **{"id": "n", "project_id": ids["pid"], "conversation_id": cid, "run_id": night},
            **{
                "status": "running",
                "jobs": "[]",
                "kept_out": "[]",
                "tried": "[]",
                "created_at": AT,
            },
        )
        _add(
            conn,
            "parked",
            **{"id": "p", "away_run_id": "n", "task_id": ids["task"], "seq": 1, "data": "{}"},
            **{"kind": "command", "ref_id": ids["command"], "what": "rm -rf b", "created_at": AT},
        )
        conn.execute("UPDATE backlog_tasks SET away_run_id = 'n', away_state = 'waits'")
        conn.execute("UPDATE commands SET status = 'parked' WHERE id = ?", (ids["command"],))
        conn.execute("UPDATE questions SET status = 'parked' WHERE id = ?", (ids["question"],))
        conn.execute("UPDATE messages SET role = 'away' WHERE id = ?", (ids["line"],))


def test_an_old_chat_opens_and_goes_on_its_kept_work_is_decided_and_its_project_deleted(
    make_client, wait_run, project_dir, settings
):
    first, _model = make_client([])
    ids = _seeded(first, project_dir)
    first.__exit__(None, None, None)
    command.downgrade(_config(settings.db_path), "0266")
    _as_it_was(settings.db_path, ids)

    client, model = make_client([text("Later.")])  # (the start upgrades it)
    client.headers.update(OWN)
    pid, cid, ((alpha, taken), (beta, thrown)) = ids["pid"], ids["cid"], ids["sides"]
    opened = client.get(f"/api/conversations/{cid}")
    assert opened.status_code == 200, opened.text
    snap = opened.json()
    assert len(snap["runs"]) == 5 and snap["older"] == 0
    assert {m["id"]: m["role"] for m in snap["messages"]}[ids["line"]] == "koloni"
    assert [one["status"] for one in snap["commands"]] == ["rejected"]
    asked = {one["id"]: one["status"] for one in snap["questions"]}
    assert asked == {ids["question"]: "cancelled", ids["given"]: "answered"}
    for path in ("backlog", "board", "decisions"):
        assert client.get(f"/api/projects/{pid}/{path}").status_code == 200, path

    # The answer given for the user is on record still: their OK on it, and nothing to redo.
    def given():
        rows = client.get(f"/api/projects/{pid}/decisions").json()["rows"]
        (row,) = [row for row in rows if row["id"] == f"answer:{ids['given']}"]
        return row

    assert (given()["undo"], given()["undo_reason"], given()["seen"]) == ("none", None, False)
    redo = f"/api/projects/{pid}/decisions/{ids['given']}/redo"
    assert client.post(redo, json={"answer": "Postgres"}).status_code in (404, 405)
    assert client.post(f"/api/questions/{ids['given']}/ok").status_code == 200
    assert given()["seen"] is True

    # Each side is a card of its own: one taken in, the other discarded.
    cards = {one["run_id"]: one for one in snap["merges"]}
    assert (cards[alpha]["status"], cards[beta]["status"]) == ("kept", "kept")
    assert os.path.exists(taken) and os.path.exists(thrown)
    got = client.post(f"/api/merges/{cards[alpha]['id']}/approve", json={})
    assert got.status_code == 200, got.text
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"
    got = client.post(f"/api/merges/{cards[beta]['id']}/reject")
    assert got.status_code == 200, got.text
    assert (project_dir / "greeting.txt").read_bytes() == b"alpha\n"
    after = client.get(f"/api/conversations/{cid}").json()["merges"]
    assert {one["run_id"]: one["status"] for one in after} == {alpha: "applied", beta: "rejected"}
    assert not os.path.exists(taken) and not os.path.exists(thrown)

    # The chat goes on, and everything of it goes with the project.
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"})
    assert wait_run(client, cid, sent.json()["run"]["id"])["runs"][-1]["status"] == "completed"
    assert model.calls
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/conversations/{cid}").status_code == 404


def _shape(conn) -> dict:
    """Every table's columns, indexes and keys, whatever order the columns stand in."""
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {
        table: (
            {row[1:] for row in conn.execute(f"PRAGMA table_info({table})")},
            {
                (unique, *(col for (_, _, col) in conn.execute(f"PRAGMA index_info({name})")))
                for _, name, unique, *_ in conn.execute(f"PRAGMA index_list({table})")
            },
            {row[2:5] for row in conn.execute(f"PRAGMA foreign_key_list({table})")},
        )
        for (table,) in tables
    }


def test_the_tables_and_columns_go_and_come_back_as_they_were(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0266")
    with sqlite3.connect(db) as conn:
        was = _shape(conn)

    command.upgrade(cfg, "0267")
    with sqlite3.connect(db) as conn:
        now_is = _shape(conn)
    assert set(was) - set(now_is) == set(GONE)
    for table, columns in COLUMNS.items():
        assert {one[0] for one in was[table][0] - now_is[table][0]} == columns
        assert {one[0] for one in now_is[table][0]}.isdisjoint(columns)

    command.downgrade(cfg, "0266")
    with sqlite3.connect(db) as conn:
        assert _shape(conn) == was
