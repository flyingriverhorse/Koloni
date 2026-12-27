"""The step of the Orchestrator's list an agent works on (0.2.4)

An agent from before has none: which step it was at is on no record.

Revision ID: 0255
Revises: 0254
"""

import sqlalchemy as sa
from alembic import op

revision = "0255"
down_revision = "0254"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("step", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("agents", "step")
