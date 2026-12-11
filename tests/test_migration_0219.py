"""Migration 0219 (0.1.14, K-todo-arac): the Hive keeper's and the Scout's instructions say what they
add or change is on To-do at once - each found by its own name and only where it is still as KOLONİ
gave it; an edited one, a role of the user's and another built-in are left alone, and going back
gives the old words again."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES, HIVE_KEEPER, SCOUT
from tests.test_migration_0002 import _config
from tests.test_migration_0106 import _role


def _frozen():
    """The migration itself, as a module: its frozen texts."""
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0219_todo_roles_at_once.py"
    spec = importlib.util.spec_from_file_location("m0219", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = _frozen()
EDITED = "Keep the list tidy; ask me before adding."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(
            conn.execute(
                "SELECT name, instructions FROM roles "
                "WHERE name IN ('Hive keeper', 'Scout', 'Scout (built-in)', 'Judge', "
                "'Scout (built-in backup)')"
            )
        )


def test_koloni_s_words_are_rewritten_an_edited_one_and_the_users_are_not_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0217")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles WHERE name IN ('Hive keeper', 'Scout')")
        _role(conn, "Hive keeper", M.WAS_KEEPER, 1, "plan")
        _role(conn, "Scout (built-in)", M.WAS_SCOUT, 1, "plan")  # (0174: a user's took the name)
        _role(conn, "Scout", M.WAS_SCOUT, 0, "plan")  # (that role of the user's, its words copied)
        _role(conn, "Judge", M.WAS_SCOUT, 1, "plan")  # (another built-in given the same words)
        _role(conn, "Scout (built-in backup)", M.WAS_SCOUT, 1, "plan")  # (no name 0174 gives)
    before = _said(db)
    command.upgrade(cfg, "0219")
    assert _said(db) == {
        **before,
        "Hive keeper": M.NOW_KEEPER,
        "Scout (built-in)": M.NOW_SCOUT,
    }
    command.downgrade(cfg, "0217")
    assert _said(db) == before


def test_an_edited_one_is_left_alone(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0217")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM roles WHERE name = 'Hive keeper'")
        _role(conn, "Hive keeper", EDITED, 1, "plan")
    command.upgrade(cfg, "0219")
    assert _said(db)["Hive keeper"] == EDITED


def test_a_new_install_is_given_the_migrations_words():
    assert BUILTIN_ROLES[HIVE_KEEPER].instructions == M.NOW_KEEPER
    assert BUILTIN_ROLES[SCOUT].instructions == M.NOW_SCOUT
