"""Migration 0250 (0.2.3): the offers for Project notes go - what the user never answered or turned
down is in the memory's History, once - and with them the memory's `wants_core`."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _names(db, kind: str) -> set[str]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type = ?", (kind,))
        return {name for (name,) in rows}


def _columns(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {row[1] for row in conn.execute("PRAGMA table_info(memories)")}


def item(line: str, text: str | None = None) -> dict:
    return {"line": line, "text": text or line, "source": "Coder's report"}


def test_lines_never_added_are_in_history_and_the_leftovers_are_gone(tmp_path):
    cfg = _config(db := tmp_path / "koloni.db")
    command.upgrade(cfg, "0249")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at, project_notes) "
            "VALUES ('p', 'p', '/p', '2026-11-01', '- the tax is added')"
        )
        for number, (status, items) in enumerate(
            (
                ("added", [item("the tax is added"), item("not picked")]),
                ("discarded", [item("a typo"), item("the port moved")]),
                ("waiting", [item("the port moved", "from 80 to 81"), item("the tax is added")]),
            )
        ):
            at = f"2026-11-0{number + 1} 10:00:00"
            conn.execute(
                "INSERT INTO notes_offers (id, project_id, conversation_id, run_id, items, status, "
                "created_at, decided_at) VALUES (?, 'p', 'c', 'r', ?, ?, ?, ?)",
                (str(number), json.dumps(items), status, at, None if status == "waiting" else at),
            )

    command.upgrade(cfg, "0250")
    with sqlite3.connect(db) as conn:
        held = conn.execute(
            "SELECT text, detail, tier, status, decided_by, decided_how, conversation_id, "
            "decided_at FROM memories ORDER BY text"
        ).fetchall()
    assert held == [
        ("a typo", None, "note", "rejected", "user", "rejected", "c", "2026-11-02 10:00:00"),
        (
            "the port moved",
            "from 80 to 81",
            *("note", "rejected", "auto", "waited", "c", "2026-11-03 10:00:00"),
        ),
    ]
    assert "notes_offers" not in _names(db, "table") and "wants_core" not in _columns(db)
    assert "uq_memories_active_subject" in _names(db, "index")

    command.downgrade(cfg, "0249")
    assert "notes_offers" in _names(db, "table") and "wants_core" in _columns(db)
    assert {"uq_notes_offers_waiting", "uq_memories_active_subject"} <= _names(db, "index")
    command.upgrade(cfg, "head")
