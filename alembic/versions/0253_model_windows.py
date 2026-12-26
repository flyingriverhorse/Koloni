"""How much an agent reads is its model's, not its role's (0.2.3)

`providers` gets `windows`: how many tokens a model reads at most, as the user said it. A role's
number set by hand goes to its model where the role has exactly one, set by the user (no list to try
first); of two on one model the smaller. Whether the model says its own is only known when it is
asked, so the number is kept either way and counts only while the model says none
(`app.llm.providers.window_said`). Then `roles.context_window` is emptied: the numbers of the other
roles - on the chat's model, a tier or whichever the Orchestrator picks - belong to no one model.

Revision ID: 0253
Revises: 0252
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0253"
down_revision = "0252"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("providers", sa.Column("windows", sa.JSON(), nullable=True))
    conn = op.get_bind()
    kept: dict[str, dict[str, int]] = {}
    for provider_id, model, listed, window in conn.execute(
        sa.text(
            "SELECT providers.id, coalesce(nullif(roles.model_id, ''), providers.default_model, ''),"
            " roles.models, roles.context_window FROM roles"
            " JOIN providers ON providers.id = roles.provider_id"
            " WHERE roles.context_window IS NOT NULL"
        )
    ).all():
        if listed and json.loads(listed):
            continue
        of_it = kept.setdefault(provider_id, {})
        of_it[model] = min(window, of_it.get(model, window))
    for provider_id, windows in kept.items():
        conn.execute(
            sa.text("UPDATE providers SET windows = :windows WHERE id = :id"),
            {"windows": json.dumps(windows), "id": provider_id},
        )
    conn.execute(sa.text("UPDATE roles SET context_window = NULL"))


def downgrade() -> None:
    op.drop_column("providers", "windows")
