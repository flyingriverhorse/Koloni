"""A chat's folders a message only named (0.2.1)

A folder the user names in a message is read in with no card, on the chat's `read_in` list - where
the folders they listed to read in only are too. `conversations.named_in` says which of them a
message only named: an agent is told those are open to read, never that they are read only.

Empty for the chats there were: nothing on record says which of their folders were only named, so
each stays as one listed. Going back drops it: the folders stay on `read_in`.

Revision ID: 0241
Revises: 0240
"""

import sqlalchemy as sa
from alembic import op

revision = "0241"
# (Written on the k-f708 branch: re-chain after main's newest at its merge.)
down_revision = "0240"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("named_in", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("named_in")
