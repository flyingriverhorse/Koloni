"""A project's Measure command goes (0.2.5)

Read by nothing since `/best` says with each round what is measured. Back, the column is there
again, empty.

Revision ID: 0272
Revises: 0271
"""

import sqlalchemy as sa
from alembic import op

revision = "0272"
down_revision = "0271"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("projects", "measure_command")


def downgrade() -> None:
    op.add_column("projects", sa.Column("measure_command", sa.String(500), nullable=True))
