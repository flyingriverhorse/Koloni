"""Source Control's discards (0.1.11)

- `git_discards`: a change the user threw away from the Source Control bar, kept so it can be
  brought back - the file's bytes as they were, its mode, and the sha256 of what the discard left
  in its place.

Going back drops the table and the discards kept in it: they can no longer be brought back.

Revision ID: 0199
Revises: 0198
"""

import sqlalchemy as sa
from alembic import op

revision = "0199"
# (Written on the k-git-uclar branch: re-chained after main's newest at its merge.)
down_revision = "0198"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "git_discards",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("mode", sa.Integer(), nullable=False),
        sa.Column("left", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_git_discards_project_id", "git_discards", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_git_discards_project_id", table_name="git_discards")
    op.drop_table("git_discards")
