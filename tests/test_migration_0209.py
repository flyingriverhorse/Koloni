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
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.db.models import (
    AwayRun,
    Conversation,
    ConversationTeam,
    Recipe,
    Team,
)
from app.shapes.schemas import RecipeGraph
from app.teams.recipes import KEPT, READY
from tests.conftest import scaled
from tests.test_migration_0002 import _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_short_ready_list.py"))
_spec = importlib.util.spec_from_file_location("short_ready_list", MIGRATION)
assert _spec and _spec.loader
_migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_migration)

NINE = set(READY) - set(KEPT)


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
    """Rows written as the app writes them (its models: 0209 changes no table), on the database
    before 0209; `make(session, ids)` gets the ready recipes' ids by name."""
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:
        ids = dict(session.execute(select(Recipe.name, Recipe.id).where(Recipe.ready)).all())
        make(session, ids)
        session.commit()
    engine.dispose()


def _chat(session, teams: list | None = None) -> tuple[str, Conversation]:
    """A project - by SQL, as `test_migration_0200` writes one: its model has columns added after
    0209 (0218's `git_start`) this database has not - and a chat of it; the project's id."""
    session.execute(
        text(
            "INSERT INTO projects (id, name, root_path, created_at, teams)"
            " VALUES ('p', 'p', '/p', CURRENT_TIMESTAMP, :teams)"
        ),
        {"teams": json.dumps(teams or [])},
    )
    project_id = "p"
    chat = Conversation(project_id=project_id, title="c")
    session.add(chat)
    session.flush()
    return project_id, chat


def _turn(session, chat: Conversation, teams: list) -> None:
    """A turn's record - by SQL, as `_chat` writes its project: its model has columns added after
    0209 (0222's `woken`) this database has not."""
    session.execute(
        text(
            "INSERT INTO runs (id, conversation_id, status, created_at, teams)"
            " VALUES (:id, :chat, 'completed', CURRENT_TIMESTAMP, :teams)"
        ),
        {"id": f"r-{chat.id}", "chat": chat.id, "teams": json.dumps(teams)},
    )


def _team(session) -> Team:
    team = Team(name="Mine")
    session.add(team)
    session.flush()
    return team


def test_at_0208_the_nine_are_the_catalogues_and_known_as_drawn(tmp_path):
    # The catalogue's nine are no longer on a fresh install: here they are still tied to what the
    # migrations drew, and to the drawings 0209 knows as untouched. (The five are tied to the
    # catalogue at head: `test_recipes_scenarios.test_the_ready_catalogue_is_what_the_migrations_draw`.)
    db, _cfg = _before(tmp_path)
    drawn = _ready(db)

    # (As read: the migrations' ends still say "then", the catalogue's no longer - k-tarif's one end
    # drops it as a recipe is read, `RecipeEnd`.)
    def read(graph):
        return RecipeGraph.model_validate(graph).model_dump(mode="json", by_alias=True)

    assert {name: read(drawn[name]) for name in NINE} == {name: read(READY[name]) for name in NINE}
    assert set(_migration.AS_DRAWN) == NINE and len(NINE) == 9
    assert {name: _migration.digest(drawn[name]) for name in NINE} == _migration.AS_DRAWN


def test_untouched_and_unnamed_go_the_five_stay_and_going_back_changes_nothing(tmp_path):
    db, cfg = _before(tmp_path)
    command.upgrade(cfg, "0209")
    assert set(_ready(db)) == set(KEPT)
    command.downgrade(cfg, _migration.down_revision)
    assert set(_ready(db)) == set(KEPT)


def _every_kind(session, _ids):
    # (A row of each kind that names no recipe: with each readable, the nine go.)
    project_id, chat = _chat(session)
    team = _team(session)
    session.add(
        ConversationTeam(conversation_id=chat.id, team_id=team.id, picked_by="lead", position=0)
    )
    _turn(session, chat, [])
    session.add(AwayRun(project_id=project_id, conversation_id=chat.id, run_id="r", jobs=[]))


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
    assert set(_ready(db)) == set(KEPT)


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


def _default(session, ids):
    team = _team(session)
    team.default_recipe_id = ids["Review only"]


def _chat_row(session, ids):
    _project, chat = _chat(session)
    session.add(
        ConversationTeam(
            conversation_id=chat.id,
            team_id=_team(session).id,
            recipe_id=ids["Review only"],
            picked_by="user",
            position=0,
        )
    )


def _chat_row_ran_by_name(session, _ids):
    # (Its recipe since set back to the team's default: the run's state still names it.)
    _project, chat = _chat(session)
    session.add(
        ConversationTeam(
            conversation_id=chat.id,
            team_id=_team(session).id,
            picked_by="lead",
            position=0,
            state={"recipe": "Review only", "steps": []},
        )
    )


def _turns_record(session, ids):
    _project, chat = _chat(session)
    row = {"team_id": "t", "recipe_id": ids["Review only"], "picked_by": "user", "why": None}
    _turn(session, chat, [row])


def _turns_record_by_name(session, _ids):
    _project, chat = _chat(session)
    row = {"team_id": "t", "recipe_id": None, "state": {"recipe": "Review only"}}
    _turn(session, chat, [row])


def _new_chats(session, ids):
    _chat(session, teams=[{"team_id": "t", "recipe_id": ids["Review only"], "no_recipe": False}])


def _away_job(session, _ids):
    project_id, chat = _chat(session)
    # (By name, as a job names it; in another case than the recipe's.)
    job = {"title": "Look", "line": "look it over", "team": "Web app", "recipe": "review ONLY"}
    session.add(AwayRun(project_id=project_id, conversation_id=chat.id, run_id="r", jobs=[job]))


def _changed(session, ids):
    recipe = session.get_one(Recipe, ids["Review only"])
    recipe.graph = {**recipe.graph, "loops": [{"from": "end", "to": "code", "rounds": 1}]}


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

    def mine(session, _ids):
        session.add(Recipe(name="Spec copy", ready=False, graph=READY["Spec"]))
        ready_spec = session.scalars(select(Recipe).where(Recipe.name == "Spec")).one()
        ready_spec.ready = False  # (as if it were the user's: one made before 0103)

    _with(db, mine)
    command.upgrade(cfg, "0209")
    with sqlite3.connect(db) as conn:
        kept = {name for (name,) in conn.execute("SELECT name FROM recipes WHERE ready = 0")}
    assert kept == {"Spec copy", "Spec"}
