"""Migration 0242 (0.2.1, k-copilot-kafes): Hide secret files from commands goes -
`app_settings.hide_secrets` leaves; every other value stays. Going back adds it again: on."""

import shutil
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

_AT_0241: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0241 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0241") / "old.db"
    command.upgrade(_config(db), "0241")
    _AT_0241["db"] = db


def _columns(db) -> dict[str, tuple]:
    """Each column of app_settings: its type, NOT NULL and default."""
    with sqlite3.connect(db) as conn:
        return {
            name: (kind, notnull, default)
            for _cid, name, kind, notnull, default, _pk in conn.execute(
                "PRAGMA table_info(app_settings)"
            )
        }


def test_the_setting_goes_the_rest_stays_and_going_back_adds_it_as_on(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0241["db"], db)
    cfg = _config(db)
    before = _columns(db)
    assert "hide_secrets" in before
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE app_settings SET away_minutes = 15, hide_secrets = 0")

    command.upgrade(cfg, "0242")

    assert _columns(db) == {name: one for name, one in before.items() if name != "hide_secrets"}
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT away_minutes FROM app_settings").fetchone() == (15,)

    command.downgrade(cfg, "0241")
    assert _columns(db) == before  # (type, NOT NULL, default; not order)
    with sqlite3.connect(db) as conn:  # (what it held is not kept: its default)
        assert conn.execute("SELECT away_minutes, hide_secrets FROM app_settings").fetchone() == (
            15,
            1,
        )

    command.upgrade(cfg, "0242")
    assert "hide_secrets" not in _columns(db)
