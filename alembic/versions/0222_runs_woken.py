"""A turn no message of the user's started: their agents' reports woke it (0.1.14)

`runs` gets `woken`: an Orchestrator's answer started by its agents' reports, with no message of the
user's above it. Read as part of the user's message before it (`app.agent.chain.chain_of`): its
token limit counts them together, its take_in reads that message's clause - and it is never the
user's own word (`by_user`). A turn of before was none: false.

Going back drops the column.

Revision ID: 0222
Revises: 0221
"""

import sqlalchemy as sa
from alembic import op

revision = "0222"
# (Written on the k-tursuz-tasi branch: re-chain after main's newest at its merge.)
down_revision = "0221"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(
            sa.Column("woken", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("woken")
