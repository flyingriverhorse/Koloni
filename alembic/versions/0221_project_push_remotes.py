"""The remotes other than origin the user let a push go to, per project (0.1.14)

`projects` gets `push_remotes`: each [name, address] pair - the remote by its name, its push address
as git resolved it, with no user or token in it - whose push card showed that address and was run
by the user. A push to another remote goes on the user's word only to a pair here (trust on first
use); any other is a card that shows its address. Nothing is filled in: no card of before showed it.

Going back drops the column.

Revision ID: 0221
Revises: 0220
"""

import sqlalchemy as sa
from alembic import op

revision = "0221"
# (Written on the k-yapistir-2 branch: re-chain after main's newest at its merge.)
down_revision = "0220"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(sa.Column("push_remotes", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("push_remotes")
