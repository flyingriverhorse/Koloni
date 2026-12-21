"""Migration 0235 (0.2.1, k-temkin-sil): twelve settings nothing reads leave `app_settings`; the
settings that stay keep their values. Going back adds the twelve again as 0234 had them, each with
its default."""

import shutil
import sqlite3

import pytest
from alembic import command

from tests.test_migration_0002 import _config

GONE = {
    "suggest_tasks",
    "suggest_tier",
    "full_auto_check",
    "judge_words",
    "judge_risky",
    "after_change",
    "fix_rounds",
    "stronger_model",
    "check_kinds",
    "auto_notes",
    "day_note_at",
    "new_chat_lead_auto",
}
_AT_0234: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _built(tmp_path_factory):
    """One database at 0234 a module (per xdist worker), copied for each test."""
    db = tmp_path_factory.mktemp("at_0234") / "old.db"
    command.upgrade(_config(db), "0234")
    _AT_0234["db"] = db


def _columns(db) -> dict[str, tuple]:
    """Each column of app_settings: its type, NOT NULL and default."""
    with sqlite3.connect(db) as conn:
        return {
            name: (kind, notnull, default)
            for _cid, name, kind, notnull, default, _pk in conn.execute(
                "PRAGMA table_info(app_settings)"
            )
        }


def _kept(db) -> tuple:
    with sqlite3.connect(db) as conn:
        return conn.execute(
            "SELECT away_minutes, spawn_approval, monthly_budget FROM app_settings"
        ).fetchone()


def test_the_twelve_go_the_rest_keep_their_values_and_going_back_adds_them_again(tmp_path):
    db = tmp_path / "koloni.db"
    shutil.copyfile(_AT_0234["db"], db)
    cfg = _config(db)
    before = _columns(db)
    assert set(before) >= GONE
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE app_settings SET away_minutes = 15, spawn_approval = 'always', "
            "monthly_budget = 12.5, suggest_tasks = 0, day_note_at = '18:00'"
        )

    command.upgrade(cfg, "0235")

    after = _columns(db)
    assert not GONE & set(after)
    assert after == {name: one for name, one in before.items() if name not in GONE}
    assert _kept(db) == (15, "always", 12.5)

    command.downgrade(cfg, "0234")
    assert _columns(db) == before  # (their types, NOT NULL and defaults; not their order)
    assert _kept(db) == (15, "always", 12.5)
    with sqlite3.connect(db) as conn:  # (what they held is not kept: their defaults)
        assert conn.execute("SELECT suggest_tasks, day_note_at FROM app_settings").fetchone() == (
            1,
            None,
        )

    command.upgrade(cfg, "0235")
    assert _columns(db) == after
