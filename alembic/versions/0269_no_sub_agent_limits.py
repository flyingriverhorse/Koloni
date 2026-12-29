"""No limit on sub-agents unless the user sets one (0.2.5)

`app_settings.spawn_max_agents` (6 a request) and `spawn_max_parallel` (2 at the same time) may be
NULL, no limit, which a new KOLONİ has. A number that is exactly the old default becomes NULL - one
the user chose that is the same cannot be told apart; any other stays.

Going back gives 6 and 2 where there is no limit.

Revision ID: 0269
Revises: 0267
"""

import sqlalchemy as sa
from alembic import op

revision = "0269"
# (Written on the k-sinirlar branch: re-chain after main's newest at its merge.)
down_revision = "0267"
branch_labels = None
depends_on = None

WERE = (("spawn_max_agents", 6), ("spawn_max_parallel", 2))


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        for column, _was in WERE:
            batch.alter_column(
                column, existing_type=sa.Integer(), nullable=True, server_default=None
            )
    for column, was in WERE:
        op.execute(f"UPDATE app_settings SET {column} = NULL WHERE {column} = {was}")


def downgrade() -> None:
    for column, was in WERE:
        op.execute(f"UPDATE app_settings SET {column} = {was} WHERE {column} IS NULL")
    with op.batch_alter_table("app_settings") as batch:
        for column, was in WERE:
            batch.alter_column(
                column, existing_type=sa.Integer(), nullable=False, server_default=str(was)
            )
