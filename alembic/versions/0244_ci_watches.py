"""GitHub's checks KOLONİ watches for a chat (0.2.2)

`ci_watches`: one row for each time the Orchestrator asked KOLONİ to watch the checks of a pull
request, or of a branch's commit - whose chat and answer it is, what is watched, how many checks
had ended at the last read, and how it ended. One still at "watching" goes on after a restart.

Going back drops the table: nothing is watched any more, and what was is not kept.

Revision ID: 0244
Revises: 0243
"""

import sqlalchemy as sa
from alembic import op

revision = "0244"
# (Written on the k-ci-izle branch: re-chain after main's newest at its merge.)
down_revision = "0243"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ci_watches",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "conversation_id", sa.String(32), sa.ForeignKey("conversations.id"), nullable=False
        ),
        sa.Column("run_id", sa.String(32), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("agent_id", sa.String(32), sa.ForeignKey("agents.id"), nullable=False),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("repo", sa.String(200), nullable=False),
        sa.Column("pull_request", sa.Integer(), nullable=True),
        sa.Column("branch", sa.Text(), nullable=False),
        sa.Column("commit", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("done", sa.Integer(), nullable=True),
        sa.Column("total", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ci_watches_conversation_id", "ci_watches", ["conversation_id"])


def downgrade() -> None:
    op.drop_index("ix_ci_watches_conversation_id", "ci_watches")
    op.drop_table("ci_watches")
