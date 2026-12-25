"""Migration 0249 (0.2.3): what was tried behind a learned sentence and its kind; a note that waited
to be let into the core goes to History, where it can be taken back, and is given to nobody."""

import sqlite3

from alembic import command

from tests.test_migration_0002 import _config

ROW = (
    "INSERT INTO memories (id, project_id, tier, text, origin, status, wants_core, "
    "observed_at, created_at) VALUES (?, 'p', ?, ?, 'agent', ?, ?, '2026-12-01', '2026-12-01')"
)


def _held(db) -> dict[str, tuple]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT id, tier, text, status, decided_how FROM memories")
        return {one: rest for one, *rest in rows}


def test_what_waited_for_a_yes_goes_to_history_and_the_rest_stays(tmp_path):
    cfg = _config(db := tmp_path / "koloni.db")
    command.upgrade(cfg, "0248")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at) "
            "VALUES ('p', 'p', '/p', '2026-12-01')"
        )
        for row in (
            ("fact", "fact", "the user's", "active", 0),
            ("note", "note", "an agent's", "active", 0),
            ("forward", "note", "put forward", "active", 1),
            ("beside", "note", "beside a fact", "proposed", 0),
            ("wish", "preference", "a suggestion", "proposed", 0),
        ):
            conn.execute(ROW, row)
    before = _held(db)

    command.upgrade(cfg, "0249")
    after = _held(db)
    for stays in ("fact", "note", "wish"):
        assert after[stays] == before[stays]
    for waited in ("forward", "beside"):
        assert after[waited][-2:] == ["rejected", "waited"]
    with sqlite3.connect(db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM memories WHERE detail IS NULL AND kind IS NULL"
        ).fetchone() == (5,)

    command.downgrade(cfg, "0248")
    back = _held(db)
    assert {one: held[-2] for one, held in back.items()} == {
        "fact": "active",
        "note": "active",
        "forward": "proposed",
        "beside": "proposed",
        "wish": "proposed",
    }
