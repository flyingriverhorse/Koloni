"""Migration 0209 (R2, 0.1.12): five ready recipes by default. Each of the other nine goes where it
is untouched - still ready, its graph as KOLONİ drew it - and nothing names it; one a team, a
chat, a turn's record, a project's new chats or an away night's job names stays, and so does one
the user changed. The five stay. Going back changes nothing."""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models import (
    AwayRun,
    Conversation,
    ConversationTeam,
    Project,
    Recipe,
    Run,
    Team,
)
from app.teams.recipes import KEPT, READY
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


def _chat(session) -> tuple[Project, Conversation]:
    project = Project(name="p", root_path="/p")
    session.add(project)
    session.flush()
    chat = Conversation(project_id=project.id, title="c")
    session.add(chat)
    session.flush()
    return project, chat


def _team(session) -> Team:
    team = Team(name="Mine")
    session.add(team)
    session.flush()
    return team


def test_at_0208_the_ready_recipes_are_the_catalogues_and_the_nine_are_known(tmp_path):
    # The catalogue's nine are no longer on a fresh install: here they are still tied to what the
    # migrations drew, and to the drawings 0209 knows as untouched.
    db, _cfg = _before(tmp_path)
    drawn = _ready(db)
    assert drawn == READY
    assert set(_migration.AS_DRAWN) == NINE and len(NINE) == 9
    assert {name: _migration.digest(drawn[name]) for name in NINE} == _migration.AS_DRAWN


def test_untouched_and_unnamed_go_the_five_stay_and_going_back_changes_nothing(tmp_path):
    db, cfg = _before(tmp_path)
    command.upgrade(cfg, "0209")
    after = _ready(db)
    assert set(after) == set(KEPT)
    assert after == {name: READY[name] for name in KEPT}
    command.downgrade(cfg, _migration.down_revision)
    assert set(_ready(db)) == set(KEPT)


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
    session.add(Run(conversation_id=chat.id, teams=[row]))


def _turns_record_by_name(session, _ids):
    _project, chat = _chat(session)
    row = {"team_id": "t", "recipe_id": None, "state": {"recipe": "Review only"}}
    session.add(Run(conversation_id=chat.id, teams=[row]))


def _new_chats(session, ids):
    project, _chat_ = _chat(session)
    project.teams = [{"team_id": "t", "recipe_id": ids["Review only"], "no_recipe": False}]


def _away_job(session, _ids):
    project, chat = _chat(session)
    # (By name, as a job names it; in another case than the recipe's.)
    job = {"title": "Look", "line": "look it over", "team": "Web app", "recipe": "review ONLY"}
    session.add(AwayRun(project_id=project.id, conversation_id=chat.id, run_id="r", jobs=[job]))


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
