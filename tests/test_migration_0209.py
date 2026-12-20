"""Migration 0209: five ready recipes by default, so the list stays short. Each of the other nine goes where it
is untouched - still ready, its graph as KOLONİ drew it - and nothing names it; one a team, a
chat, a turn's record, a project's new chats or an away night's job names stays, and so does one
the user changed. The five stay. Going back changes nothing."""

import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from alembic import command

from tests.conftest import scaled
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_short_ready_list.py"))
_spec = importlib.util.spec_from_file_location("short_ready_list", MIGRATION)
assert _spec and _spec.loader
_migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_migration)

# The ready recipes a fresh install kept (0209): the ready teams' three, Bugfix and Evolve.
KEPT = {"Feature", "Bugfix", "Quality check", "Docs", "Evolve"}
NINE = set(_migration.AS_DRAWN)
READY = KEPT | NINE
AT = "2026-12-01 10:00:00"


def _ready(db) -> dict[str, dict]:
    with sqlite3.connect(db) as conn:
        rows = conn.execute("SELECT name, graph FROM recipes WHERE ready = 1").fetchall()
    return {name: json.loads(graph) for name, graph in rows}


def _before(tmp_path) -> tuple[Path, object]:
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, _migration.down_revision)
    return db, cfg


def _with(db, make) -> None:
    """Rows written by SQL on the database before 0209 (the recipe and team models are gone);
    `make(conn, ids)` gets the ready recipes' ids by name."""
    with sqlite3.connect(db) as conn:
        ids = dict(conn.execute("SELECT name, id FROM recipes WHERE ready = 1"))
        make(conn, ids)


def _chat(conn, teams: list | None = None) -> tuple[str, str]:
    """A project and a chat of it; their ids."""
    conn.execute(
        "INSERT INTO projects (id, name, root_path, created_at, teams) VALUES ('p', 'p', '/p', ?, ?)",
        (AT, json.dumps(teams or [])),
    )
    conn.execute(
        "INSERT INTO conversations (id, project_id, title, created_at, updated_at) "
        "VALUES ('c', 'p', 'c', ?, ?)",
        (AT, AT),
    )
    return "p", "c"


def _turn(conn, chat: str, teams: list) -> None:
    """A turn's record."""
    conn.execute(
        "INSERT INTO runs (id, conversation_id, status, created_at, teams) "
        "VALUES (?, ?, 'completed', ?, ?)",
        (f"r-{chat}", chat, AT, json.dumps(teams)),
    )


def _team(conn, default_recipe_id: str | None = None) -> str:
    conn.execute(
        "INSERT INTO teams (id, name, created_at, default_recipe_id) VALUES ('t-mine', 'Mine', ?, ?)",
        (AT, default_recipe_id),
    )
    return "t-mine"


def _chat_team(conn, chat: str, team: str, picked_by: str, **more) -> None:
    conn.execute(
        "INSERT INTO conversation_teams (id, conversation_id, team_id, recipe_id, picked_by, "
        "position, state) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (f"ct-{chat}", chat, team, more.get("recipe_id"), picked_by, json.dumps(more.get("state"))),
    )


def _away(conn, project: str, chat: str, jobs: list) -> None:
    conn.execute(
        "INSERT INTO away_runs (id, project_id, conversation_id, run_id, status, jobs, kept_out, "
        "tried, created_at) VALUES ('a', ?, ?, 'r', 'done', ?, '[]', '[]', ?)",
        (project, chat, json.dumps(jobs), AT),
    )


def test_at_0208_the_nine_are_known_as_drawn(tmp_path):
    # The nine as the migrations drew them are the drawings 0209 knows as untouched.
    db, _cfg = _before(tmp_path)
    drawn = _ready(db)
    assert set(drawn) == READY and len(NINE) == 9
    assert {name: _migration.digest(drawn[name]) for name in NINE} == _migration.AS_DRAWN


def test_untouched_and_unnamed_go_the_five_stay_and_going_back_changes_nothing(tmp_path):
    db, cfg = _before(tmp_path)
    command.upgrade(cfg, "0209")
    assert set(_ready(db)) == KEPT
    command.downgrade(cfg, _migration.down_revision)
    assert set(_ready(db)) == KEPT


def _every_kind(conn, _ids):
    # (A row of each kind that names no recipe: with each readable, the nine go.)
    project_id, chat = _chat(conn)
    _chat_team(conn, chat, _team(conn), "lead")
    _turn(conn, chat, [])
    _away(conn, project_id, chat, [])


# Values the app never writes, each in a cell 0209 reads to decide.
UNREADABLE = {
    "malformed text": ("conversation_teams", "state", "{not json"),
    "an empty string": ("away_runs", "jobs", ""),
    "a list where a dict is expected": ("conversation_teams", "state", '["x"]'),
    "a recipe_id that is a list": ("projects", "teams", '[{"team_id": "t", "recipe_id": ["a"]}]'),
    "a JSON number": ("runs", "teams", "5"),
    "a nine's graph that is not JSON": ("recipes", "graph", "{not json"),
}


@pytest.mark.parametrize("kind", list(UNREADABLE))
def test_a_value_that_cannot_be_read_deletes_nothing_and_the_upgrade_goes_on(tmp_path, kind):
    db, cfg = _before(tmp_path)
    _with(db, _every_kind)
    table, column, value = UNREADABLE[kind]
    with sqlite3.connect(db) as conn:
        where = " WHERE name = 'Spec'" if table == "recipes" else ""
        conn.execute(f"UPDATE {table} SET {column} = ?{where}", (value,))  # noqa: S608
    command.upgrade(cfg, "0209")
    with sqlite3.connect(db) as conn:
        ready = {name for (name,) in conn.execute("SELECT name FROM recipes WHERE ready = 1")}
    assert ready == set(READY), kind


def test_the_same_rows_readable_let_the_nine_go(tmp_path):
    # (The control of the case above: only the unreadable value keeps them.)
    db, cfg = _before(tmp_path)
    _with(db, _every_kind)
    command.upgrade(cfg, "0209")
    assert set(_ready(db)) == KEPT


# Run in a child process with a time limit (the rule for a bomb-like probe): 0208's database is
# copied to it, and it upgrades that copy with 3000-deep nesting (6 KB) in a project's teams.
DEEP = """
import sqlite3, sys
from pathlib import Path
from alembic import command
from tests.test_migration_0002 import _config
db = Path(sys.argv[1])
with sqlite3.connect(db) as conn:
    conn.execute("UPDATE projects SET teams = ?", ("[" * 3000 + "]" * 3000,))
command.upgrade(_config(db), "0209")
with sqlite3.connect(db) as conn:
    print(conn.execute("SELECT COUNT(*) FROM recipes WHERE ready = 1").fetchone()[0])
"""


def test_nesting_thousands_deep_deletes_nothing_and_the_upgrade_goes_on(tmp_path):
    db, _cfg = _before(tmp_path)
    _with(db, _every_kind)
    done = subprocess.run(
        [sys.executable, "-c", DEEP, str(db)],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        text=True,
        timeout=scaled(120),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.split() == [str(len(READY))], done.stdout


def _default(conn, ids):
    _team(conn, ids["Review only"])


def _chat_row(conn, ids):
    _project, chat = _chat(conn)
    _chat_team(conn, chat, _team(conn), "user", recipe_id=ids["Review only"])


def _chat_row_ran_by_name(conn, _ids):
    # (Its recipe since set back to the team's default: the run's state still names it.)
    _project, chat = _chat(conn)
    _chat_team(conn, chat, _team(conn), "lead", state={"recipe": "Review only", "steps": []})


def _turns_record(conn, ids):
    _project, chat = _chat(conn)
    row = {"team_id": "t", "recipe_id": ids["Review only"], "picked_by": "user", "why": None}
    _turn(conn, chat, [row])


def _turns_record_by_name(conn, _ids):
    _project, chat = _chat(conn)
    row = {"team_id": "t", "recipe_id": None, "state": {"recipe": "Review only"}}
    _turn(conn, chat, [row])


def _new_chats(conn, ids):
    _chat(conn, teams=[{"team_id": "t", "recipe_id": ids["Review only"], "no_recipe": False}])


def _away_job(conn, _ids):
    project_id, chat = _chat(conn)
    # (By name, as a job names it; in another case than the recipe's.)
    job = {"title": "Look", "line": "look it over", "team": "Web app", "recipe": "review ONLY"}
    _away(conn, project_id, chat, [job])


def _changed(conn, ids):
    (graph,) = conn.execute(
        "SELECT graph FROM recipes WHERE id = ?", (ids["Review only"],)
    ).fetchone()
    changed = {**json.loads(graph), "loops": [{"from": "end", "to": "code", "rounds": 1}]}
    conn.execute(
        "UPDATE recipes SET graph = ? WHERE id = ?", (json.dumps(changed), ids["Review only"])
    )


@pytest.mark.parametrize(
    "make",
    [
        _default,
        _chat_row,
        _chat_row_ran_by_name,
        _turns_record,
        _turns_record_by_name,
        _new_chats,
        _away_job,
        _changed,
    ],
)
def test_one_named_or_changed_stays_and_the_other_eight_go(tmp_path, make):
    db, cfg = _before(tmp_path)
    _with(db, make)
    was = _ready(db)["Review only"]
    command.upgrade(cfg, "0209")
    after = _ready(db)
    assert set(after) == {*KEPT, "Review only"}, make.__name__
    assert after["Review only"] == was


def test_a_user_recipe_of_a_ready_name_is_never_touched(tmp_path):
    # (Only a ready row goes: the user's own of the same drawing and a ready name stays.)
    db, cfg = _before(tmp_path)

    def mine(conn, _ids):
        conn.execute(
            "INSERT INTO recipes (id, name, ready, graph, created_at, updated_at) "
            "SELECT 'copy', 'Spec copy', 0, graph, ?, ? FROM recipes WHERE name = 'Spec'",
            (AT, AT),
        )
        # (As if it were the user's: one made before 0103.)
        conn.execute("UPDATE recipes SET ready = 0 WHERE name = 'Spec'")

    _with(db, mine)
    command.upgrade(cfg, "0209")
    with sqlite3.connect(db) as conn:
        kept = {name for (name,) in conn.execute("SELECT name FROM recipes WHERE ready = 0")}
    assert kept == {"Spec copy", "Spec"}
