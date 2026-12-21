"""Opening a sub-agent goes (0.2.1)

No card asks before a sub-agent opens (the owner, 22 Dec 2026): Settings' "Opening a sub-agent"
(Auto / Always ask / Never ask) is gone, and `app_settings` loses `spawn_approval`.

Going back adds it again as 0236 had it: "auto" - what it held is not kept.

Revision ID: 0237
Revises: 0236
"""

import sqlalchemy as sa
from alembic import op

revision = "0237"
# (Written on the k-ajan-kart branch: re-chain after main's newest at its merge.)
down_revision = "0236"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("spawn_approval")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("spawn_approval", sa.String(8), nullable=False, server_default="auto")
        )
