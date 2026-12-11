"""What KOLONİ said when it made a project's folder a git repository (0.1.14)

`projects` gets `git_start`: where a project is added that is in no git repository, KOLONİ runs
`git init` and makes its first commit, and keeps what it told the user - or why it did not. A
project of before has none: nothing is done in its folder at the upgrade (its page offers it).

Going back drops the column.

Revision ID: 0218
Revises: 0217
"""

import sqlalchemy as sa
from alembic import op

revision = "0218"
# (Written on the k-git-init branch: re-chain after main's newest at its merge.)
down_revision = "0217"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("git_start", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("git_start")
