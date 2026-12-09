"""Reads outside the project that Full auto's judge let through (0.1.12)

- `judged_reads`: a read of a file, or a list or search of a folder, outside the project that Full
  auto's judge let through with no card - the agent, its tool, the path where it really led, the
  judge's sentence and model - read as a source of the decision log (Decided for you).

Going back drops the table and the reads kept in it.

Revision ID: 0211
Revises: 0210
"""

import sqlalchemy as sa
from alembic import op

revision = "0211"
# (Written on the k-disari-oku branch: re-chained after main's newest at its merge.)
down_revision = "0210"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "judged_reads",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("run_id", sa.String(32), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("agent_id", sa.String(32), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("tool_call_id", sa.String(32), nullable=True),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("why", sa.String(300), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_judged_reads_run_id", "judged_reads", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_judged_reads_run_id", table_name="judged_reads")
    op.drop_table("judged_reads")
