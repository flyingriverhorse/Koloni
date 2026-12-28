"""Which round of candidates an agent was opened in (0.2.4)

Which agents are ways of one and the same job was held in memory alone: a step of the Canvas's map
could not tell its candidates from its ordinary agents. An agent from before has none.

Revision ID: 0256
Revises: 0255
"""

import sqlalchemy as sa
from alembic import op

revision = "0256"
down_revision = "0255"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("try_round", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("agents", "try_round")
