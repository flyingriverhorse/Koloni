"""A turn the user's own click started (0.1.14)

`runs` gets `users_click`: an approved plan's work (`approve_plan`, a plan picked of the candidates')
and Change and redo's going-on turn - started by the user's click on the app's own page, with no
words of theirs. Such a turn takes work in as a plain chat's does (`TakeInMixin._takes_in`, its
chain: `app.agent.chain.chain_of`); it is never the user's word (`runs.by_user` stays false: the
plan's text is the model's). A turn of before: false - it keeps 0.1.13's way in.

Going back drops the column.

Revision ID: 0224
Revises: 0223
"""

import sqlalchemy as sa
from alembic import op

revision = "0224"
# (Written on the k-plan-al branch: re-chain after main's newest at its merge.)
down_revision = "0223"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.add_column(
            sa.Column("users_click", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("users_click")
