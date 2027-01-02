"""What is drawn on a chat's Canvas (0.2.6)

The Orchestrator and the user put text, groups and arrows on the Canvas. Each change is a row with
all that stands after it, so that it can be undone. Going back, what was drawn goes.

Revision ID: 0275
Revises: 0274
"""

import sqlalchemy as sa
from alembic import op

revision = "0275"
down_revision = "0274"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "canvas_revisions",
        sa.Column(
            "conversation_id", sa.String(32), sa.ForeignKey("conversations.id"), primary_key=True
        ),
        sa.Column("seq", sa.Integer(), primary_key=True),
        sa.Column("by", sa.String(8), nullable=False),
        sa.Column("things", sa.JSON(), nullable=False),
        sa.Column("back_to", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("canvas_revisions")
