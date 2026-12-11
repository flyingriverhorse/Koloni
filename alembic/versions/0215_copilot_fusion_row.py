"""Copilot's `auto` row becomes `fusion` (0.1.13, M1)

Measured on 10 Dec 2026 (Copilot 1.0.124, `scripts/measure_copilot_fusion.py`): Fusion Standard is
Auto's `balance` tier - the same tier in the stream, the same model, one premium request each - and
the owner's Copilot shows no "auto" at all. A Copilot provider on GitHub's account (no `base_url`)
offers one routed row, `fusion`; its Fast is Auto's hidden `fast` tier, still sent as
`--model auto --auto-tier fast` (`app.llm.model_session.CopilotSessionClient.sent`).

So, for each such provider: its `auto` row is renamed `fusion` and keeps its place, tier, "Agents
may use", on / off and why, note, inputs, context and tier order; its routing is mapped
(`ROUTED`: balance, efficiency and intelligence to standard - Fusion has no other tier like them -
and fast to fast; none stays none). Where the provider has a `fusion` row already, that one wins and
the `auto` row is dropped with all it held (its tier, "Agents may use", on / off, note, routing,
context, inputs and order could differ). Its Default, and every chat, discussion member, role (its
own model and its Try-first list), the Judge model, the new chat's model, knowledge's model
(`learn_with`) and a recipe's candidates' models (`recipes.graph`) that name `auto` on it name
`fusion` instead. A provider with a `base_url` (a model server of the user's own) is left as it is,
as is everything of another provider's. Records stay as they were written: agents, runs, usage,
what was learned of sending it an attachment (`tried_inputs`). A recipe in a project's own folder
(`.koloni/recipes/`) is a file, not here: one that names `auto` is refused as it runs, as any model
not in the list is.

Going back leaves `fusion` rows (the older version knows them) but takes the `fast` routing off
them, which that version would refuse when the page saves the list: they run at Standard.

Revision ID: 0215
Revises: 0214
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0215"
# (Written on the k-model-liste branch: re-chained after main's newest at its merge.)
down_revision = "0214"
branch_labels = None
depends_on = None

AUTO, FUSION = "auto", "fusion"
ROUTED = {
    "balance": "standard",
    "efficiency": "standard",
    "intelligence": "standard",
    "fast": "fast",
}
# (table, its provider column, its model column): a choice that names a provider's model.
NAMED = (
    ("conversations", "provider_id", "model_id"),
    ("room_members", "provider_id", "model_id"),
    ("roles", "provider_id", "model_id"),
    ("user_preferences", "judge_provider_id", "judge_model_id"),
    ("app_settings", "new_chat_provider_id", "new_chat_model_id"),
)


def _loaded(value) -> list:
    """A JSON column's list as SQLite gives it back (text), or as it is."""
    value = json.loads(value) if isinstance(value, str) else value
    return value if isinstance(value, list) else []


def carried(models: list) -> list:
    """A provider's rows with `auto` carried over to `fusion` (`fusion` wins where both are)."""
    both = any(isinstance(row, dict) and row.get("name") == FUSION for row in models)
    out = []
    for row in models:
        if not (isinstance(row, dict) and row.get("name") == AUTO):
            out.append(row)
        elif not both:
            moved = {**row, "name": FUSION}
            if "routing" in row:
                moved["routing"] = ROUTED.get(row["routing"])
            out.append(moved)
    return out


# (table, its JSON column): choices kept as {"provider_id", "model_id"}, at any depth - a role's
# Try-first list, a knowledge's model, a recipe's candidates' models.
NESTED = (("roles", "models"), ("knowledge", "learn_with"), ("recipes", "graph"))


def renamed(value, ids: set):
    """`value` with each {"provider_id", "model_id"} that names `auto` on one of `ids` naming
    `fusion`, at any depth."""
    if isinstance(value, list):
        return [renamed(one, ids) for one in value]
    if not isinstance(value, dict):
        return value
    out = {key: renamed(one, ids) for key, one in value.items()}
    if out.get("provider_id") in ids and out.get("model_id") == AUTO:
        out["model_id"] = FUSION
    return out


def upgrade() -> None:
    bind = op.get_bind()
    ids = []
    for pid, models in bind.execute(
        sa.text(
            "SELECT id, models FROM providers WHERE kind = 'copilot_cli' "
            "AND (base_url IS NULL OR base_url = '')"
        )
    ).all():
        ids.append(pid)
        if models is not None:
            bind.execute(
                sa.text("UPDATE providers SET models = :models WHERE id = :id"),
                {"models": json.dumps(carried(_loaded(models))), "id": pid},
            )
        bind.execute(
            sa.text(
                "UPDATE providers SET default_model = :to WHERE id = :id AND default_model = :was"
            ),
            {"to": FUSION, "id": pid, "was": AUTO},
        )
        for table, provider, model in NAMED:
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET {model} = :to WHERE {provider} = :id AND {model} = :was"
                ),
                {"to": FUSION, "id": pid, "was": AUTO},
            )
    for table, column in NESTED:
        for rid, kept in bind.execute(sa.text(f"SELECT id, {column} FROM {table}")).all():
            value = json.loads(kept) if isinstance(kept, str) else kept
            changed = renamed(value, set(ids))
            if changed != value:
                bind.execute(
                    sa.text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
                    {"value": json.dumps(changed), "id": rid},
                )


def downgrade() -> None:
    bind = op.get_bind()
    for pid, models in bind.execute(
        sa.text("SELECT id, models FROM providers WHERE kind = 'copilot_cli'")
    ).all():
        listed = _loaded(models)
        kept = [
            {**row, "routing": None}
            if isinstance(row, dict) and row.get("name") == FUSION and row.get("routing") == "fast"
            else row
            for row in listed
        ]
        if kept != listed:
            bind.execute(
                sa.text("UPDATE providers SET models = :models WHERE id = :id"),
                {"models": json.dumps(kept), "id": pid},
            )
