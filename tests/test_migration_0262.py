"""Migration 0262 (0.2.4): seven ready roles. 25 others and the two ready experts go, each only where
it is still as KOLONİ gave it; those that stay know what they knew, and the Worker comes as KOLONİ
starts. No agent makes a role any more."""

import importlib.util
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from alembic import command

from app.db.session import make_engine, make_session_factory
from app.teams.roles import BUILTIN_ROLES, seed_builtin_roles
from tests.conftest import OF_023 as READY_023
from tests.test_migration_0002 import _config
from tests.test_migration_0273 import M as SMALLEST
from tests.test_migration_0274 import M as CASES
from tests.test_migration_upgrade_path import FIXTURE

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_ready_roles.py"))
_spec = importlib.util.spec_from_file_location("ready_roles", MIGRATION)
assert _spec and _spec.loader
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
# The 31 as 0.2.3 gave them, whose newest migration was 0254.
OF_023 = json.loads(READY_023.read_text("utf-8"))
STAY = BUILTIN_ROLES.keys() - {"Worker"}


def newer(words):
    """A role's words as they went on since (migrations 0273 and 0274)."""
    for went_on in (SMALLEST, CASES):
        words = dict(went_on.WORDS.values()).get(words, words)
    return words


MINE = "As I like it."
GONE_TOO = {*M.OF_A_CHAT, "created_by_agent"}


def _add(conn, name: str, builtin: int = 1, **more) -> None:
    row = {
        **{"id": name, "name": name, "builtin": builtin, "created_by_agent": 0},
        **{"created_at": "2026-10-28 00:00:00", "updated_at": "2026-10-28 00:00:00"},
        **more,
    }
    row = {key: json.dumps(one) if isinstance(one, list) else one for key, one in row.items()}
    conn.execute(
        f"INSERT INTO roles ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        [*row.values()],
    )


def _held(db, table: str = "roles", key: str = "name") -> dict[str, dict]:
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return {row[key]: dict(row) for row in conn.execute(f"SELECT * FROM {table}")}


def _now(row: dict, **more) -> dict:
    """A role's row as the migration leaves one it does not change."""
    return {key: one for key, one in row.items() if key not in GONE_TOO} | more


def _of_023(db):
    """An install as 0.2.3 made it, taken to the migration before."""
    cfg = _config(db)
    command.upgrade(cfg, "0254")
    with sqlite3.connect(db) as conn:
        for name, came in OF_023.items():
            _add(conn, name, **came)
    command.upgrade(cfg, M.down_revision)
    return cfg


def _tools(row) -> list[str]:
    """Its tools, but the two that go with 0266."""
    return [one for one in json.loads(row["tools"]) if one not in ("learn", "lookup")]


def _start(db) -> None:
    """As KOLONİ starts: what built-in role is missing is added."""
    with make_session_factory(make_engine(db))() as session:
        seed_builtin_roles(session)


def test_an_install_of_023_has_the_roles_a_new_one_has_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _of_023(db)
    before, known = _held(db), _held(db, "knowledge", "topic")
    assert before.keys() == OF_023.keys() | M.EXPERTS.keys() and known.keys() == {
        "MLflow",
        "Databricks",
    }
    with sqlite3.connect(db) as conn:  # (switched off is not changed)
        conn.execute("UPDATE roles SET enabled = 0 WHERE name IN ('Planner', 'MLflow expert')")
    command.upgrade(cfg, M.revision)
    _start(db)
    after = _held(db)
    assert after["Worker"]["enabled"]
    assert {
        name: (row["description"], newer(row["instructions"]), _tools(row), row["kind"])
        for name, row in after.items()
    } == {
        name: (spec.description, spec.instructions, list(spec.tools), spec.kind)
        for name, spec in BUILTIN_ROLES.items()
    }
    assert _held(db, "knowledge", "topic") == {}
    command.downgrade(cfg, M.down_revision)
    back = _held(db)
    # Those as they were, and the two experts; the older KOLONİ adds the 25 itself as it starts.
    assert back.keys() == STAY | M.EXPERTS.keys()
    assert {name: back[name] for name in STAY} == {name: before[name] for name in STAY}
    again = _held(db, "knowledge", "topic")
    for name, (topic, *_rest) in M.EXPERTS.items():
        made = {"id": 0, "created_at": 0, "updated_at": 0, "knows": 0}
        assert {**back[name], **made} == {**before[name], **made}
        assert {**again[topic], **made} == {**known[topic], **made}
        assert json.loads(back[name]["knows"]) == [
            {"knowledge_id": again[topic]["id"], "mode": "full"}
        ]
    command.upgrade(cfg, M.revision)
    assert _held(db).keys() == STAY


def test_a_worker_of_the_users_own_stays_and_none_is_added_beside_it(tmp_path):
    db = tmp_path / "old.db"
    cfg = _of_023(db)
    with sqlite3.connect(db) as conn:
        _add(conn, "worker", builtin=0, description=MINE, instructions=MINE, tools=["search"])
    before = _held(db)["worker"]
    command.upgrade(cfg, M.revision)
    _start(db)
    assert _held(db).keys() == STAY | {"worker"} and _held(db)["worker"] == _now(before)
    command.downgrade(cfg, M.down_revision)
    assert _held(db)["worker"] == before


def test_a_worker_the_user_changed_is_their_own_after_going_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _of_023(db)
    command.upgrade(cfg, M.revision)
    _start(db)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE roles SET instructions = ? WHERE name = 'Worker'", (MINE,))
    command.downgrade(cfg, M.down_revision)
    worker = _held(db)["Worker"]
    assert (worker["builtin"], worker["instructions"]) == (0, MINE)


def test_a_live_installs_roles_from_october_go_too(tmp_path):
    """Seven of them hold a wording that no migration renewed since: KOLONİ's own all the same."""
    db = tmp_path / "live.db"
    shutil.copy(FIXTURE, db)
    with sqlite3.connect(db) as conn:  # (the fixture was emptied of its categories: 0253 asks)
        conn.executemany(
            "INSERT INTO categories (key, name, colour, position) VALUES (?, ?, 'rose', 9)",
            [("data", "Data"), ("build", "Build")],
        )
    command.upgrade(_config(db), M.revision)
    assert _held(db).keys() == STAY


def test_a_role_the_user_changed_stays_as_their_own(tmp_path):
    db = tmp_path / "old.db"
    cfg = _of_023(db)
    changed = {
        "description": MINE,
        "instructions": MINE,
        "tools": '["search"]',
        "kind": "build",
        "model_id": "opus",
        "models": '[{"provider_id": "p", "model_id": "opus"}]',
        "tier": "fast",
        "tier_max": "balanced",
        "pick_from": "[]",
        "max_tokens": 5,
        "effort": "low",
        "mcp": '["docs"]',
        "skills": '["tidy"]',
        "knows": '[{"knowledge_id": "k", "mode": "map"}]',
        "inside_cli": 1,
    }
    scout = _held(db)["Scout"]
    with sqlite3.connect(db) as conn:
        for number, (column, value) in enumerate(changed.items(), 2):
            name = f"Scout (built-in {number})"
            _add(conn, **{**scout, "id": name, "name": name, "enabled": number % 2, column: value})
        # (a model and a list of them, given and taken back; one a user's role has the name of)
        plain = {**scout, "id": "a", "name": "Scout (built-in)", "models": "null"}
        _add(conn, **{**plain, "pick_from": "null"})
        _add(conn, **{**scout, "id": "b", "name": "Mine", "builtin": 0})
        coder = _held(db)["Coder"]
        theirs = {"instructions": MINE, "tools": '["search"]'}
        _add(conn, **{**coder, "id": "d", "name": "Coder (built-in)", **theirs})
    before = _held(db)
    command.upgrade(cfg, M.revision)
    after = _held(db)
    kept = {name for name in before if name.startswith("Scout (built-in ")}
    assert len(kept) == len(changed)
    assert after.keys() - kept == {*STAY, "Coder (built-in)", "Mine"}
    assert {name: after[name] for name in kept} == {
        name: _now(before[name], builtin=0) for name in kept
    }
    assert after["Mine"] == _now(before["Mine"])
    says = after["Coder"]["description"]
    assert after["Coder (built-in)"] == _now(before["Coder (built-in)"], description=says)
    command.downgrade(cfg, M.down_revision)  # (they stay the user's own)
    back = _held(db)
    assert {name: back[name] for name in kept} == {
        name: {**before[name], "builtin": 0} for name in kept
    }


def test_no_role_makes_another_and_a_chats_own_go(tmp_path):
    db = tmp_path / "old.db"
    cfg = _of_023(db)
    with sqlite3.connect(db) as conn:
        role = {"description": "", "instructions": "", "builtin": 0}
        makes = ["read_file", "create_role", "recall"]
        _add(conn, "Made by an agent", **role, tools=makes)
        conn.execute("UPDATE roles SET created_by_agent = 1 WHERE name = 'Made by an agent'")
        _add(conn, "Of a chat", **role, tools=["search"], chat_id="c", maker_id="Lead")
        conn.execute(
            "INSERT INTO flags (name, value) VALUES ('tool_off:create_role', '1'), "
            "('tool_off:recall', '1')"
        )
    command.upgrade(cfg, M.revision)
    after = _held(db)
    assert after.keys() == STAY | {"Made by an agent"}
    assert json.loads(after["Made by an agent"]["tools"]) == ["read_file", "recall"]
    off = {name for name in _held(db, "flags") if name.startswith("tool_off:")}
    assert off == {"tool_off:recall"}
    with sqlite3.connect(db) as conn, pytest.raises(sqlite3.IntegrityError):  # (still unique)
        conn.execute("UPDATE roles SET name = 'Coder' WHERE name = 'Tester'")
    command.downgrade(cfg, M.down_revision)
    back = _held(db)
    assert back["Made by an agent"].items() >= dict.fromkeys(M.OF_A_CHAT, None).items()
    assert back["Made by an agent"]["created_by_agent"] == 0


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE roles SET instructions = 'Mine.' WHERE name = 'MLflow expert'",
        "UPDATE roles SET tools = '[\"search\"]' WHERE name = 'MLflow expert'",
        "UPDATE roles SET tier = 'fast' WHERE name = 'MLflow expert'",
        "UPDATE roles SET knows = '[]' WHERE name = 'MLflow expert'",
        "UPDATE knowledge SET sources = '[\"https://mlflow.org/\"]' WHERE topic = 'MLflow'",
        "UPDATE knowledge SET weekly = 1 WHERE topic = 'MLflow'",
    ],
)
def test_an_expert_the_user_changed_stays_with_what_it_knows(tmp_path, change):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    with sqlite3.connect(db) as conn:
        conn.execute(change)
    before, known = _held(db), _held(db, "knowledge", "topic")
    command.upgrade(cfg, M.revision)
    assert _held(db) == {"MLflow expert": _now(before["MLflow expert"])}
    assert _held(db, "knowledge", "topic") == {"MLflow": known["MLflow"]}


def test_a_knowledge_another_role_uses_stays(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, M.down_revision)
    known = _held(db, "knowledge", "topic")
    with sqlite3.connect(db) as conn:
        uses = [{"knowledge_id": known["MLflow"]["id"], "mode": "map"}]
        _add(conn, "Mine", builtin=0, description="", instructions="", tools=[], knows=uses)
    command.upgrade(cfg, M.revision)
    assert _held(db).keys() == {"Mine"}
    assert _held(db, "knowledge", "topic") == {"MLflow": known["MLflow"]}
