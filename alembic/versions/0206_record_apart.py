"""What KOLONİ wrote, kept apart from what an agent wrote (0.1.11)

`messages.record` and `channel_messages.record`: the line `ledger.did` counted of a sub-agent, where
KOLONİ appended it to the report it hands on - set by KOLONİ alone, so the page draws its record
from it and never from a report's words. `messages.by_koloni`: a message KOLONİ wrote in an agent's
name (a request or an answer it hands on as data), so the page draws KOLONİ's frame of it only
there. Nullable: a message from before, and every message KOLONİ did neither to, has none.

Going back drops them.

Revision ID: 0206
Revises: 0205
"""

import sqlalchemy as sa
from alembic import op

revision = "0206"
# (Written on the k-kayit-isaret branch; numbered at its landing, before the command limit's.)
down_revision = "0205"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("record", sa.Text(), nullable=True))
        batch.add_column(sa.Column("by_koloni", sa.Boolean(), nullable=True))
    with op.batch_alter_table("channel_messages") as batch:
        batch.add_column(sa.Column("record", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("channel_messages") as batch:
        batch.drop_column("record")
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("by_koloni")
        batch.drop_column("record")
