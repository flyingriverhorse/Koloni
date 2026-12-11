"""Migration 0218 (0.1.14, K-todo-arac): the Hive keeper's and the Scout's instructions say what they
add or change is on To-do at once - only where they are still as KOLONİ gave them; an edited one and
a role of the user's are left alone, and going back gives the old words again."""

import importlib.util
import sqlite3
from pathlib import Path

from alembic import command

from app.teams.roles import BUILTIN_ROLES, HIVE_KEEPER, SCOUT
from tests.test_migration_0002 import _config
from tests.test_migration_0106 import _role


def _frozen():
    """The migration itself, as a module: its frozen texts."""
    path = Path(__file__).parents[1] / "alembic" / "versions" / "0218_todo_roles_at_once.py"
    spec = importlib.util.spec_from_file_location("m0218", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = _frozen()
EDITED = "Keep the list tidy; ask me before adding."


def _said(db):
    with sqlite3.connect(db) as conn:
        return dict(conn.execute("SELECT name, instructions FROM roles WHERE name LIKE 't-%'"))


def test_koloni_s_words_are_rewritten_an_edited_one_and_the_users_are_not_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0217")
    with sqlite3.connect(db) as conn:
        _role(conn, "t-keeper", M.WAS_KEEPER, 1, "plan")
        _role(conn, "t-scout", M.WAS_SCOUT, 1, "plan")
        _role(conn, "t-edited", EDITED, 1, "plan")
        _role(conn, "t-mine", M.WAS_SCOUT, 0, "plan")  # (a role of the user's, its words copied)
    before = _said(db)
    command.upgrade(cfg, "0218")
    assert _said(db) == {
        **before,
        "t-keeper": M.NOW_KEEPER,
        "t-scout": M.NOW_SCOUT,
    }
    command.downgrade(cfg, "0217")
    assert _said(db) == before


def test_a_new_install_is_given_the_migrations_words():
    assert BUILTIN_ROLES[HIVE_KEEPER].instructions == M.NOW_KEEPER
    assert BUILTIN_ROLES[SCOUT].instructions == M.NOW_SCOUT
