"""The short name an agent's opener gave its job (0.2.3)

An agent from before has none: its task's first line stands there, as it did.

Revision ID: 0252
Revises: 0251
"""

import sqlalchemy as sa
from alembic import op

revision = "0252"
down_revision = "0251"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agents", sa.Column("job", sa.String(60), nullable=True))


def downgrade() -> None:
    op.drop_column("agents", "job")
