"""Migration 0201 (0.1.11, slice 3b): no test command is guessed any more. The Fast model's look
(`tests_look`) goes; a kept test command becomes what it now is - the root's that the user said
Always to on its own card, their own on the map where they set none for the whole project; every
other entry stays as it was but for its `always` - where it came from kept ("guess", "agent",
"look", "orchestrator", none) -, never the user's own (Review Focus 2). Going back gives the column
back empty and leaves the entries as they are."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config
from tests.test_migration_0177 import AT, columns

NAMED = "orchestrator"


def _project(conn, pid: str, found: dict, mine: dict | None = None, look: dict | None = None):
    conn.execute(
        "INSERT INTO projects (id, name, root_path, created_at, tests_found, test_commands, "
        "tests_look) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            pid,
            pid,
            f"C:/{pid}",
            AT,
            json.dumps(found),
            json.dumps(mine or {}),
            None if look is None else json.dumps(look),
        ),
    )


def _read(conn) -> dict[str, tuple[dict, dict]]:
    rows = conn.execute("SELECT id, tests_found, test_commands FROM projects").fetchall()
    return {pid: (json.loads(found), json.loads(mine)) for pid, found, mine in rows}


def test_only_the_users_own_always_at_the_root_becomes_theirs_and_every_other_entry_is_named(
    tmp_path,
):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0200")
    always = {"command": "python -m pytest -q", "from": "guess", "at": "t1", "always": True}
    with sqlite3.connect(db) as conn:
        _project(conn, "root", {".": always}, look={"at": "t", "map": "[]", "said": []})
        _project(conn, "part", {"web": {**always, "command": "npm test", "from": "look"}})
        _project(conn, "set", {".": always}, {"./": "make check"})
        _project(conn, "no_test", {".": always}, {"./": ""})
        _project(conn, "saved", {".": {"command": "pytest", "from": "agent", "at": "t2"}})
        _project(conn, "bare", {"lib": {"command": "cargo test", "always": True}})
        _project(conn, "named", {"api": {"command": "go test ./...", "from": NAMED, "at": "t3"}})
        _project(conn, "none", {".": {"command": "", "from": NAMED, "at": "t4"}})
        # (an entry with no command in it: left out)
        _project(conn, "odd", {".": {"from": "guess", "always": True}, "x": "y"})

    command.upgrade(cfg, "0201")
    with sqlite3.connect(db) as conn:
        assert "tests_look" not in columns(conn, "projects")
        seen = _read(conn)

    def kept(line: str, at: object, whence: str = "guess") -> dict:
        return {"command": line, "from": whence, "at": at}

    assert seen == {
        "root": ({}, {"./": "python -m pytest -q"}),
        "part": ({"web": kept("npm test", "t1", "look")}, {}),
        "set": ({".": kept("python -m pytest -q", "t1")}, {"./": "make check"}),
        "no_test": ({".": kept("python -m pytest -q", "t1")}, {"./": ""}),
        "saved": ({".": kept("pytest", "t2", "agent")}, {}),
        "bare": ({"lib": {"command": "cargo test"}}, {}),  # (no `from` added)
        "named": ({"api": kept("go test ./...", "t3", NAMED)}, {}),
        "none": ({".": kept("", "t4", NAMED)}, {}),
        "odd": ({}, {}),
    }, seen

    command.downgrade(cfg, "0200")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT DISTINCT tests_look FROM projects").fetchall() == [(None,)]
        assert _read(conn) == seen
