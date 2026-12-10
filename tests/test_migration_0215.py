"""Migration 0215: Copilot's `auto` row becomes `fusion` on GitHub's account - its routing mapped,
the rest of the row kept; `fusion` wins where both are; every choice that names `auto` on such a
provider names `fusion`; a provider on a model server of the user's own, and records, are left as
they are. Going back takes the `fast` routing off `fusion` rows (the older version refuses it)."""

import json
import sqlite3

from alembic import command

from tests.test_migration_0002 import _config


def _put(conn, table: str, **values) -> None:
    """A row with `values`, and something in each other required column that has no default."""
    for _cid, name, kind, notnull, default, pk in conn.execute(f"PRAGMA table_info({table})"):
        if name not in values and (notnull or pk) and default is None:
            values[name] = 0 if "INT" in kind.upper() or "BOOL" in kind.upper() else f"{name}-x"
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    conn.execute(f"INSERT INTO {table} ({names}) VALUES ({marks})", list(values.values()))


AUTO_ROW = {
    "name": "auto",
    "note": "cheap one",
    "tier": "fast",
    "agents": False,
    "routing": "balance",
    "context": "long_context",
    "order": 1,
    "enabled": False,
    "off_why": "switched off by you",
}


def test_auto_rows_and_what_names_them_become_fusion_and_going_back_keeps_them(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0214")
    with sqlite3.connect(db) as conn:
        rows = {
            # GitHub's account, routed at each of auto's tiers
            "gh": [{"name": "gpt-6"}, AUTO_ROW],
            "fast": [{**AUTO_ROW, "routing": "fast"}],
            "smart": [{**AUTO_ROW, "routing": "intelligence"}],
            "plain": [{"name": "auto", "tier": None, "agents": True}],
            # both: fusion wins, auto's settings go
            "both": [AUTO_ROW, {"name": "fusion", "tier": "balanced", "routing": "high"}],
        }
        for pid, models in rows.items():
            _put(
                conn,
                "providers",
                id=pid,
                name=pid,
                kind="copilot_cli",
                models=json.dumps(models),
                default_model="auto",
            )
        _put(
            conn,
            "providers",
            id="srv",
            name="srv",
            kind="copilot_cli",
            base_url="http://127.0.0.1:8080/v1",
            models=json.dumps([AUTO_ROW]),
            default_model="auto",
        )
        _put(conn, "providers", id="oai", name="oai", kind="openai_compat", default_model="auto")
        _put(conn, "conversations", id="c1", provider_id="gh", model_id="auto")
        _put(conn, "conversations", id="c2", provider_id="srv", model_id="auto")
        _put(conn, "conversations", id="c3", provider_id="oai", model_id="auto")
        tried = [
            {"provider_id": "gh", "model_id": "auto"},
            {"provider_id": "srv", "model_id": "auto"},
            {"provider_id": "gh", "model_id": "gpt-6"},
        ]
        _put(conn, "roles", id="r1", provider_id="gh", model_id="auto", models=json.dumps(tried))
        _put(conn, "room_members", id="m1", provider_id="gh", model_id="auto")
        _put(
            conn,
            "knowledge",
            id="k1",
            learn_with=json.dumps({"provider_id": "gh", "model_id": "auto"}),
        )
        graph = {
            "steps": [
                {"who": {"role": "Coder", "models": [{"provider_id": "gh", "model_id": "auto"}]}},
                {"who": {"role": "Coder", "models": "auto"}},  # (the Lead's way, not a model)
            ]
        }
        _put(conn, "recipes", id="rc1", name="mine", graph=json.dumps(graph))
        _put(conn, "user_preferences", id=1, judge_provider_id="gh", judge_model_id="auto")
        # (its one row is there already)
        conn.execute(
            "UPDATE app_settings SET new_chat_provider_id = 'gh', new_chat_model_id = 'auto'"
        )
        _put(conn, "agents", id="a1", provider_name="gh", model_id="auto", model_from="auto")
    command.upgrade(cfg, "0215")
    with sqlite3.connect(db) as conn:
        models = {
            pid: json.loads(models)
            for pid, models in conn.execute(
                "SELECT id, models FROM providers WHERE models IS NOT NULL"
            )
        }
        fusion = {**AUTO_ROW, "name": "fusion", "routing": "standard"}
        assert models["gh"] == [{"name": "gpt-6"}, fusion]  # its place and all it held kept
        assert models["fast"] == [{**fusion, "routing": "fast"}]
        assert models["smart"] == [fusion]
        assert models["plain"] == [{"name": "fusion", "tier": None, "agents": True}]
        assert models["both"] == [{"name": "fusion", "tier": "balanced", "routing": "high"}]
        assert models["srv"] == [AUTO_ROW]  # a model server of one's own: as it was
        defaults = dict(conn.execute("SELECT id, default_model FROM providers"))
        assert {pid for pid, model in defaults.items() if model == "auto"} == {"srv", "oai"}
        assert dict(conn.execute("SELECT id, model_id FROM conversations")) == {
            "c1": "fusion",
            "c2": "auto",
            "c3": "auto",
        }
        (model, tried_now), *_ = conn.execute(
            "SELECT model_id, models FROM roles WHERE id = 'r1'"
        ).fetchall()
        assert model == "fusion" and json.loads(tried_now) == [
            {"provider_id": "gh", "model_id": "fusion"},
            {"provider_id": "srv", "model_id": "auto"},
            {"provider_id": "gh", "model_id": "gpt-6"},
        ]
        assert conn.execute("SELECT model_id FROM room_members").fetchall() == [("fusion",)]
        (learn,) = conn.execute("SELECT learn_with FROM knowledge WHERE id = 'k1'").fetchone()
        assert json.loads(learn) == {"provider_id": "gh", "model_id": "fusion"}
        (steps,) = conn.execute("SELECT graph FROM recipes WHERE id = 'rc1'").fetchone()
        assert json.loads(steps)["steps"] == [
            {"who": {"role": "Coder", "models": [{"provider_id": "gh", "model_id": "fusion"}]}},
            {"who": {"role": "Coder", "models": "auto"}},
        ]
        assert conn.execute("SELECT judge_model_id FROM user_preferences").fetchall() == [
            ("fusion",)
        ]
        assert conn.execute("SELECT new_chat_model_id FROM app_settings").fetchall() == [
            ("fusion",)
        ]
        # a record stays as it was written
        assert conn.execute("SELECT model_id, model_from FROM agents").fetchall() == [
            ("auto", "auto")
        ]
    command.downgrade(cfg, "0214")
    with sqlite3.connect(db) as conn:
        models = dict(conn.execute("SELECT id, models FROM providers WHERE models IS NOT NULL"))
        assert json.loads(models["fast"]) == [{**fusion, "routing": None}]
        assert json.loads(models["gh"])[1] == fusion
