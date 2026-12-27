"""How much an agent reads is its model's, not its role's (0.2.3)

`providers` gets `windows`: how many tokens a model reads at most, as the user said it. A role's
number set by hand goes to its model where the role has exactly one, set by the user (no list to try
first); of two on one model the smaller. The number goes on counting there, before what the model
says itself, as it did on its role; the Agents page shows it and can clear it
(`app.llm.providers.window_said`). Then `roles.context_window` is emptied: the numbers of the other
roles - on the chat's model, a tier or whichever the Orchestrator picks - belong to no one model.

A role's `updated_at` not written as the app writes one is written so: since 0.2.3 a role is changed
only where its time is the one read (`Role.updated_at`), so another form would match no change.

Revision ID: 0254
Revises: 0253
"""

import json
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0254"
down_revision = "0253"
branch_labels = None
depends_on = None


def _as_kept(said: object) -> str:
    """A time as SQLAlchemy keeps it in SQLite, in UTC (one with no zone is); now for one that is
    none."""
    try:
        time = datetime.fromisoformat(str(said))
        time = time.astimezone(UTC) if time.tzinfo else time
    except (ValueError, OverflowError):
        time = datetime.now(UTC)
    return time.replace(tzinfo=None).isoformat(" ", "microseconds")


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
    for role_id, said in conn.execute(sa.text("SELECT id, updated_at FROM roles")).all():
        if said != (kept_as := _as_kept(said)):
            conn.execute(
                sa.text("UPDATE roles SET updated_at = :at WHERE id = :id"),
                {"at": kept_as, "id": role_id},
            )


def downgrade() -> None:
    op.drop_column("providers", "windows")
