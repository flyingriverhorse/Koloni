"""Migration 0237 (0.2.1, k-ajan-kart): Opening a sub-agent goes - `app_settings.spawn_approval`
leaves; every other value stays. Going back adds it again as 0236 had it: "auto"."""

import shutil
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

_AT_0236: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0236 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0236") / "old.db"
    command.upgrade(_config(db), "0236")
    _AT_0236["db"] = db


def _columns(db) -> dict[str, tuple]:
    """Each column of app_settings: its type, NOT NULL and default."""
    with sqlite3.connect(db) as conn:
        return {
            name: (kind, notnull, default)
            for _cid, name, kind, notnull, default, _pk in conn.execute(
                "PRAGMA table_info(app_settings)"
            )
        }


def test_the_setting_goes_the_rest_stays_and_going_back_adds_it_as_auto(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0236["db"], db)
    cfg = _config(db)
    before = _columns(db)
    assert "spawn_approval" in before
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET away_minutes = 15, spawn_approval = 'always'")

    command.upgrade(cfg, "0237")

    assert _columns(db) == {name: one for name, one in before.items() if name != "spawn_approval"}
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT away_minutes FROM app_settings").fetchone() == (15,)

    command.downgrade(cfg, "0236")
    assert _columns(db) == before  # (type, NOT NULL, default; not order)
    with sqlite3.connect(db) as conn:  # (what it held is not kept: its default)
        assert conn.execute("SELECT away_minutes, spawn_approval FROM app_settings").fetchone() == (
            15,
            "auto",
        )

    command.upgrade(cfg, "0237")
    assert "spawn_approval" not in _columns(db)
