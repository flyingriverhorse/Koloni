"""When the user switched a role off: what they said of it before opens it no more (0.2.3)

A role that was off already has no time: any word of theirs that named it counts, as before.

Revision ID: 0251
Revises: 0250
"""

import sqlalchemy as sa
from alembic import op

revision = "0251"
down_revision = "0250"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("roles", sa.Column("off_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("roles", "off_at")
