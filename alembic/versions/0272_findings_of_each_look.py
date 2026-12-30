"""What each report of an agent that looks found (0.2.5)

An agent's findings are its newest look's; the report or reply that said them keeps them too, so that
what an earlier look found stays on record. Rows from before stay without.

Revision ID: 0272
Revises: 0270
"""

import sqlalchemy as sa
from alembic import op

revision = "0272"
down_revision = "0270"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("channel_messages", sa.Column("findings", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("channel_messages", "findings")
