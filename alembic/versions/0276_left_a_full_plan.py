"""The plan an agent left at its limit (0.2.6)

An agent whose model was refused for its plan's limit before its first word goes on with another
model: which plan it left, and when that is back, for the chat's line on it. Going back, that goes.

Revision ID: 0276
Revises: 0275
"""

import sqlalchemy as sa
from alembic import op

revision = "0276"
down_revision = "0275"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("left_full", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("agents", "left_full")
