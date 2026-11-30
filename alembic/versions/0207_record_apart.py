"""KOLONİ's record kept apart from a report's text (0.1.11)

`messages.record` and `channel_messages.record`: the line `ledger.did` counted of a sub-agent, where
KOLONİ appended it to the report it hands on - set by KOLONİ alone, so the page draws its record
from it and never from a report's words. Nullable: a message from before, and every message KOLONİ
appended no record to, has none.

Going back drops them.

Revision ID: 0207
Revises: 0205
"""

import sqlalchemy as sa
from alembic import op

revision = "0207"
# (Written on the k-kayit-isaret branch: re-chained after main's newest at its merge.)
down_revision = "0205"
branch_labels = None
depends_on = None

TABLES = ("messages", "channel_messages")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("record", sa.Text(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("record")
