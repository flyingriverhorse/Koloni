"""Migration 0210: roles whose names read the same are told apart. In each group one keeps its name
(a built-in, a team's lead, the user's own, the oldest); each other takes "<name> (renamed)", and
the recipes' steps and saved commands that name it by its exact name follow. A database with no
twins is not written; one whose recipes cannot be read renames nothing. Going back changes
nothing."""

import importlib.util
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine, insert, text
from sqlalchemy.orm import Session

from app.db.models import OwnCommand
from app.teams.roles import name_key
from tests.conftest import scaled
from tests.test_migration_0002 import ROLES_THEN, _config

# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_role_name_twins.py"))
_spec = importlib.util.spec_from_file_location("role_name_twins", MIGRATION)
assert _spec and _spec.loader
_migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_migration)
HEAD = _migration.revision

T0 = datetime(2026, 1, 1)


def _before(tmp_path) -> tuple[Path, object]:
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, _migration.down_revision)
    return db, cfg


def _with(db, make) -> None:
    """Rows written as the app writes them (its models: 0210 changes no table; a recipe and a team,
    whose models are gone since 0.2.1, by SQL)."""
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    with Session(engine) as session:
        make(session)
        session.commit()
    engine.dispose()


def _role(session, name, minutes=0, **more) -> str:
    """Its id. Core, not the model: a column of a later migration, unset, is left out."""
    made = T0 + timedelta(minutes=minutes)
    row = insert(ROLES_THEN).values(name=name, tools=["read_file"], created_at=made, **more)
    return session.execute(row).inserted_primary_key[0]


def _recipe(session, name, graph) -> None:
    session.execute(
        text(
            "INSERT INTO recipes (id, name, ready, graph, created_at, updated_at) "
            "VALUES (:name, :name, 0, :graph, :at, :at)"
        ),
        {"name": name, "graph": json.dumps(graph), "at": str(T0)},
    )


def _step(id_, **who):
    return {"id": id_, "name": id_, "who": who}


def _graph(*steps):
    return {
        "steps": list(steps),
        "ends": [{"id": "end", "then": "in"}],
        "arrows": [{"from": "start", "to": steps[0]["id"]}, {"from": steps[-1]["id"], "to": "end"}],
    }


def _twins(session) -> None:
    """Twins of each kind, and what names them."""
    _role(session, "Docs writer", builtin=True)
    _role(session, "Docſ writer", -5, created_by_agent=True)  # (older, but an agent's)
    _role(session, "Çevirmen", 1)
    _role(session, "çevirmen", 2)
    _role(session, "ÇEVİRMEN", 3)
    _role(session, "Çevirmen (renamed)", 4)  # (the first new name is taken)
    _role(session, "Öps lead", 0)  # (the user's, older than the team whose lead reads as it)
    lead = _role(session, "ÖPS lead", 9)
    session.execute(
        text(
            "INSERT INTO teams (id, name, created_at, lead_role_id) VALUES ('t', 'ÖPS', :at, :lead)"
        ),
        {"at": str(T0), "lead": lead},
    )
    _role(session, "x" * 59 + "S", 5)
    _role(session, "x" * 59 + "ſ", 6, created_by_agent=True)
    _recipe(
        session,
        "Mine",
        _graph(
            _step("a", role="çevirmen"),
            _step("b", candidates="Docſ writer", most=2),
            _step("c", role="Çevirmen"),
            _step("d", role="Coder"),
        ),
    )
    session.add(OwnCommand(name="doc", template="{args}", role="Docſ writer"))
    session.add(OwnCommand(name="tr", template="{args}", role="Çevirmen"))


def _names(db) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {name for (name,) in conn.execute("SELECT name FROM roles")}


def _dump(db) -> list[str]:
    with sqlite3.connect(db) as conn:
        return [line for line in conn.iterdump() if "alembic_version" not in line]


def _apart(db) -> None:
    names = _names(db)
    assert len({name_key(n) for n in names}) == len({n.casefold() for n in names}) == len(names)


def test_twins_are_renamed_and_what_names_them_follows(tmp_path):
    db, cfg = _before(tmp_path)
    _with(db, _twins)
    before = _names(db)
    command.upgrade(cfg, HEAD)
    after = _names(db)
    renamed = {
        "Docſ writer": "Docſ writer (renamed)",
        "çevirmen": "çevirmen (renamed 2)",
        "ÇEVİRMEN": "ÇEVİRMEN (renamed 3)",
        "Öps lead": "Öps lead (renamed)",
        "x" * 59 + "ſ": "x" * 50 + " (renamed)",
    }
    assert before - after == set(renamed)
    assert after - before == set(renamed.values())
    assert all(len(name) <= 60 for name in after)
    _apart(db)
    with sqlite3.connect(db) as conn:
        (graph,) = conn.execute("SELECT graph FROM recipes WHERE name = 'Mine'").fetchone()
        commands = dict(conn.execute("SELECT name, role FROM own_commands"))
    who = [step["who"] for step in json.loads(graph)["steps"]]
    assert who == [
        {"role": "çevirmen (renamed 2)"},
        {"candidates": "Docſ writer (renamed)", "most": 2},
        {"role": "Çevirmen"},
        {"role": "Coder"},
    ]
    assert commands == {"doc": "Docſ writer (renamed)", "tr": "Çevirmen"}


def test_a_database_with_no_twins_is_not_written(tmp_path):
    db, cfg = _before(tmp_path)

    def plain(session):
        _role(session, "Docs writer", builtin=True)
        _role(session, "Özetçi")
        _recipe(session, "Mine", _graph(_step("a", role="Özetçi")))

    _with(db, plain)
    was = _dump(db)
    command.upgrade(cfg, HEAD)
    assert _dump(db) == was


def test_going_back_and_up_again_changes_nothing(tmp_path):
    db, cfg = _before(tmp_path)
    _with(db, _twins)
    command.upgrade(cfg, HEAD)
    was = _dump(db)
    command.downgrade(cfg, _migration.down_revision)
    assert _dump(db) == was
    command.upgrade(cfg, HEAD)
    assert _dump(db) == was


# Values the app never writes, each in a recipe's graph 0210 reads to decide.
UNREADABLE = {
    "malformed text": "{not json",
    "an empty string": "",
    "a list where a graph is expected": '["x"]',
    "steps that are not a list": '{"steps": {"a": 1}}',
    "a step that is a string": '{"steps": ["a"]}',
    "a who that is a list": '{"steps": [{"id": "a", "who": ["Coder"]}]}',
    "a role that is a number": '{"steps": [{"id": "a", "who": {"role": 5}}]}',
}


@pytest.mark.parametrize("kind", list(UNREADABLE))
def test_a_recipe_that_cannot_be_read_renames_nothing_and_the_upgrade_goes_on(tmp_path, kind):
    db, cfg = _before(tmp_path)
    _with(db, _twins)
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE recipes SET graph = ? WHERE name = 'Mine'", (UNREADABLE[kind],))
    was = _dump(db)
    command.upgrade(cfg, HEAD)
    assert _dump(db) == was, kind
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,)


# Run in a child process with a time limit (the rule for a bomb-like probe): it upgrades the
# database with 3000-deep nesting (6 KB) in a recipe's graph, and prints whether it was written.
DEEP = """
import sqlite3, sys
from pathlib import Path
from alembic import command
from tests.test_migration_0002 import _config
db, head = Path(sys.argv[1]), sys.argv[2]
with sqlite3.connect(db) as conn:
    conn.execute("UPDATE recipes SET graph = ? WHERE name = 'Mine'", ("[" * 3000 + "]" * 3000,))
def dump():
    with sqlite3.connect(db) as conn:
        return [line for line in conn.iterdump() if "alembic_version" not in line]
was = dump()
command.upgrade(_config(db), head)
print(dump() == was)
"""


def test_nesting_thousands_deep_renames_nothing_and_the_upgrade_goes_on(tmp_path):
    db, _cfg = _before(tmp_path)
    _with(db, _twins)
    done = subprocess.run(
        [sys.executable, "-c", DEEP, str(db), HEAD],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        text=True,
        timeout=scaled(120),
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.split() == ["True"], done.stdout


def test_a_fresh_install_holds_no_two_roles_that_read_alike(tmp_path):
    from app.db.session import make_engine, upgrade_db
    from app.teams.roles import seed_builtin_roles

    db = tmp_path / "new.db"
    upgrade_db(db)
    with Session(make_engine(db)) as session:
        seed_builtin_roles(session)
    _apart(db)
