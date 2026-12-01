"""Your word for tonight (0.1.11, night mode slice 2)

`away_runs.word`: what the user wrote in Go away's one box as they went - read by each job's
Orchestrator in its brief and by KOLONİ's judge for a job's push or pull request. Nullable: a night
from before, and one gone away with the box empty, has none.

Going back drops it.

Revision ID: 0205
Revises: 0204
"""

import sqlalchemy as sa
from alembic import op

revision = "0205"
# (Written on the k-gece-soz branch: re-chained after main's newest at its merge.)
down_revision = "0204"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("away_runs") as batch:
        batch.add_column(sa.Column("word", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("away_runs") as batch:
        batch.drop_column("word")
