"""Which turn's agent woke an answer (0.1.14)

`runs` gets `woken_by`: the turn whose agent's report woke an answer (`runs.woken`). The answer is
part of that turn's message - its token limit, the roles it names, the clause take_in reads
(`app.agent.chain.chain_of`) - by who woke it, never by where it stands in the chat. A turn of
before was woken by none: null. And `outlived`: an agent of the turn worked on past its answer
(`LivingMixin._outlives`) - the fact on record that alone lets its report wake an answer; a turn
of before: false.

Going back drops the columns.

Revision ID: 0223
Revises: 0222
"""

import sqlalchemy as sa
from alembic import op

revision = "0223"
# (Written on the k-tursuz-uyan branch: re-chain after main's newest at its merge.)
down_revision = "0222"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("woken_by", sa.String(32), nullable=True))
        batch.add_column(
            sa.Column("outlived", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("outlived")
        batch.drop_column("woken_by")
