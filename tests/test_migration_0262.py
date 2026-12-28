"""Migration 0262 (0.2.4): the Coder, Tester, Researcher and ML engineer take over what the narrower
roles knew - only where KOLONİ's own words and tools still stand."""

import importlib.util
import json
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_seven_open_roles.py"))
_spec = importlib.util.spec_from_file_location("seven_open_roles", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
MINE = "As I like it."


def _as_it_came(name: str) -> dict:
    """A built-in role as 0261 left it: today's, without what 0262 gives."""
    spec = BUILTIN_ROLES[name]
    does = spec.instructions.removesuffix(M.MORE.get(name, ""))
    if name in ("DevOps", "MLOps engineer"):
        does = does.replace(*reversed(M.KEEPER))
    return {
        "description": M.SAYS[name][0] if name in M.SAYS else spec.description,
        "instructions": does,
        "tools": json.dumps([one for one in spec.tools if (name, one) != ("Coder", "show")]),
        "kind": spec.kind,
    }


def _add(conn, name: str, builtin: int = 1, **more) -> None:
    row = {
        **{"id": name, "name": name, "builtin": builtin, "created_by_agent": 0},
        **{"created_at": "2026-10-28 00:00:00", "updated_at": "2026-10-28 00:00:00"},
        **more,
    }
    conn.execute(
        f"INSERT INTO roles ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        [*row.values()],
    )


def _held(db) -> dict[str, dict]:
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return {row["name"]: dict(row) for row in conn.execute("SELECT * FROM roles")}


def test_the_open_roles_get_the_new_words_the_users_own_stay_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    changed = {*M.MORE, "DevOps", "MLOps engineer"}
    with sqlite3.connect(db) as conn:
        for name in changed:
            _add(conn, name, **_as_it_came(name))
        coder = _as_it_came("Coder")
        _add(conn, "Coder (built-in)", **coder)
        _add(conn, "Coder (built-in 2)", **{**coder, "instructions": MINE, "tools": '["search"]'})
        _add(conn, "Mine", builtin=0, **coder)
    before = _held(db)
    command.upgrade(cfg, M.revision)
    after = _held(db)
    # A new install has the same.
    for name in changed:
        spec, now = BUILTIN_ROLES[name], after[name]
        assert (now["description"], now["instructions"]) == (spec.description, spec.instructions)
        assert json.loads(now["tools"]) == list(spec.tools), name
    for part in ("description", "instructions", "tools"):
        assert after["Coder (built-in)"][part] == after["Coder"][part]
    theirs = after["Coder (built-in 2)"]
    assert (theirs["instructions"], theirs["tools"]) == (MINE, '["search"]')
    assert after["Mine"] == before["Mine"]
    command.downgrade(cfg, M.down_revision)
    assert _held(db) == before
