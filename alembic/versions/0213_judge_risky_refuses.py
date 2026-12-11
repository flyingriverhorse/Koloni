"""A command Full auto's judge finds risky is refused, its agent told, by default (0.1.13)

`app_settings.judge_risky` defaults to "refuse" (Refuse and go on) for a new install: the column's
default, and the app's row where the database has no chat yet - the row is made by 0200 and set to
"ask" by 0204 in every install, so its value alone cannot tell a new one. An install with a chat
keeps what its row says (the user's "ask" or "refuse"): the upgrade note says how to choose.

Going back puts the column's default back to "ask" and leaves the row as it is.

Revision ID: 0213
Revises: 0212
"""

import sqlalchemy as sa
from alembic import op

revision = "0213"
# (Written on the k-yargic-yok branch: re-chain after main's newest at its merge.)
down_revision = "0212"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("judge_risky", existing_type=sa.String(6), server_default="refuse")
    op.execute(
        "UPDATE app_settings SET judge_risky = 'refuse' "
        "WHERE NOT EXISTS (SELECT 1 FROM conversations)"
    )


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("judge_risky", existing_type=sa.String(6), server_default="ask")
