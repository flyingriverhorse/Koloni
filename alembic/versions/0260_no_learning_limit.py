"""A learning has no money limit of its own (0.2.4)

"At most this much a learning (USD)" is gone: what one learning may write is held by its sections
(`knowledge.CLICKED`), what a month may cost by the monthly budget. Going back gives every
knowledge the old default.

Revision ID: 0260
Revises: 0259
"""

import sqlalchemy as sa
from alembic import op

revision = "0260"
down_revision = "0259"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("knowledge", "max_usd")


def downgrade() -> None:
    op.add_column(
        "knowledge", sa.Column("max_usd", sa.Float(), nullable=False, server_default="0.5")
    )
