"""Hide secret files from commands goes (0.2.1)

Only the sandbox KOLONİ gave Copilot run Native read it, and KOLONİ gives it none any more (the
owner, 22 Dec 2026): `app_settings` loses `hide_secrets`.

Going back adds it again as 0241 had it: on - what it held is not kept.

Revision ID: 0242
Revises: 0241
"""

import sqlalchemy as sa
from alembic import op

revision = "0242"
# (Written on the k-copilot-kafes branch: re-chain after main's newest at its merge.)
down_revision = "0241"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("hide_secrets")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("hide_secrets", sa.Boolean(), nullable=False, server_default=sa.true())
        )
