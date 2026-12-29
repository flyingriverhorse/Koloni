"""Migration 0269 (0.2.5): the limits on sub-agents are the user's to set. A number that is exactly
the old default (6 a request, 2 at the same time) becomes none; another stays. Going back gives the
old defaults where there is none."""

import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

LIMITS = "SELECT spawn_max_agents, spawn_max_parallel FROM app_settings"


@pytest.mark.parametrize(
    ("stored", "now_is", "back"),
    [
        ((6, 2), (None, None), (6, 2)),
        ((9, 4), (9, 4), (9, 4)),
        ((6, 4), (None, 4), (6, 4)),
    ],
)
def test_an_old_default_is_no_limit_and_a_number_of_the_users_stays(tmp_path, stored, now_is, back):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0267")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE app_settings SET spawn_max_agents = ?, spawn_max_parallel = ?, "
            "spawn_max_depth = 3",
            stored,
        )
        columns = conn.execute("PRAGMA table_info(app_settings)").fetchall()
    command.upgrade(cfg, "0269")
    with sqlite3.connect(db) as conn:
        assert conn.execute(LIMITS).fetchall() == [now_is]
        assert conn.execute("SELECT spawn_max_depth FROM app_settings").fetchall() == [(3,)]
    command.downgrade(cfg, "0267")
    with sqlite3.connect(db) as conn:
        assert conn.execute(LIMITS).fetchall() == [back]
        assert conn.execute("PRAGMA table_info(app_settings)").fetchall() == columns


def test_a_row_made_after_it_has_no_limit(tmp_path):
    db = tmp_path / "new.db"
    command.upgrade(_config(db), "0269")
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM app_settings")
        conn.execute("INSERT INTO app_settings (id) VALUES (1)")
        assert conn.execute(LIMITS).fetchall() == [(None, None)]
