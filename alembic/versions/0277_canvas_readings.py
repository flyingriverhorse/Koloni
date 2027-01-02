"""What a chart on a chat's Canvas read last (0.2.6)

A chart is of a file KOLONİ reads as it grows; the last reading is kept, so that the chart stands
after the file is gone. Going back, the readings go; the file is read again.

Revision ID: 0277
Revises: 0276
"""

import sqlalchemy as sa
from alembic import op

revision = "0277"
down_revision = "0276"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "canvas_readings",
        sa.Column(
            "conversation_id", sa.String(32), sa.ForeignKey("conversations.id"), primary_key=True
        ),
        sa.Column("thing", sa.String(40), primary_key=True),
        sa.Column("of", sa.JSON(), nullable=False),
        sa.Column("owner", sa.String(32), nullable=True),
        sa.Column("stamp", sa.JSON(), nullable=False),
        sa.Column("held", sa.JSON(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("canvas_readings")
