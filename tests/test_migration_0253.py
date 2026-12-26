"""Migration 0253 (0.2.3): a role's number for how much it reads goes to its model, where it has one."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def test_a_roles_number_goes_to_its_one_model_and_the_smaller_of_two_stays(tmp_path):
    cfg = _config(db := tmp_path / "koloni.db")
    command.upgrade(cfg, "0252")
    with sqlite3.connect(db) as conn:
        for id_, default in (("home", "qwen"), ("other", None)):
            conn.execute(
                "INSERT INTO providers (id, name, kind, default_model, position, created_at,"
                " updated_at) VALUES (?, ?, 'openai_compat', ?, 0, '2026-12-01', '2026-12-01')",
                (id_, id_, default),
            )
        columns = [row[1] for row in conn.execute("PRAGMA table_info(roles)")]
        rest = ", ".join(one for one in columns if one not in ("id", "name"))
        names = ["one", "two", "three", "four", "five"]
        for name in ("Lead", *names):
            conn.execute(
                f"INSERT INTO roles (id, name, {rest}) SELECT ?, ?, {rest} FROM roles LIMIT 1",
                (name, name),
            )
        first = json.dumps([{"provider_id": "other", "model_id": "x"}])
        for name, provider, model, tried, window in (
            ("Lead", None, None, None, 9000),  # the chat's model: no one model's number
            (names[0], "home", "qwen", None, 32000),
            (names[1], "home", None, "[]", 16000),  # its provider's default: qwen too
            (names[2], "home", "big", first, 5000),  # a model tried first: not one model
            (names[3], "other", None, "null", 7000),  # a server with no model named
            (names[4], "home", "big", None, None),
        ):
            conn.execute(
                "UPDATE roles SET provider_id = ?, model_id = ?, models = ?, context_window = ?"
                " WHERE name = ?",
                (provider, model, tried, window, name),
            )
    command.upgrade(cfg, "0253")
    with sqlite3.connect(db) as conn:
        kept = dict(conn.execute("SELECT id, windows FROM providers WHERE windows IS NOT NULL"))
        left = conn.execute("SELECT count(context_window) FROM roles").fetchone()
    assert {k: json.loads(v) for k, v in kept.items()} == {
        "home": {"qwen": 16000},
        "other": {"": 7000},
    }
    assert left == (0,)
    command.downgrade(cfg, "0252")
    with sqlite3.connect(db) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(providers)")}
    assert "windows" not in columns
