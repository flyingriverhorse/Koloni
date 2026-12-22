"""What a CLI says of its context and its cost, on its agent's record (0.2.1)

`agents` gets `cli_context_used` and `cli_context_window` (how much its CLI said its context held as
it ended, and of what window - apart from `context_window`, which KOLONİ compacts against) and
`list_cost` (what Claude Code said its run cost in USD at list prices). An older agent's row has none.

Going back drops them: what they held is not kept.

Revision ID: 0243
Revises: 0242
"""

import sqlalchemy as sa
from alembic import op

revision = "0243"
# (Written on the k-token branch: re-chain after main's newest at its merge.)
down_revision = "0242"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.add_column(sa.Column("list_cost", sa.Float(), nullable=True))
        batch.add_column(sa.Column("cli_context_used", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("cli_context_window", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.drop_column("cli_context_window")
        batch.drop_column("cli_context_used")
        batch.drop_column("list_cost")
