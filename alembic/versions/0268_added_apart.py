"""What KOLONİ wrote around an agent's report, kept apart from the agent's words (0.2.5)

`channel_messages.koloni_added`: {"before", "after"}, the text KOLONİ put before and after the agent's own
in `content` - where its work waits, what the reader may do about it -, set by KOLONİ alone, so the
page draws it under a heading of its own. Nullable: a message from before has none, and nothing is
read out of its text.

Going back drops it.

Revision ID: 0268
Revises: 0267
"""

import sqlalchemy as sa
from alembic import op

revision = "0268"
# (0267 is another branch's: chained at the landing.)
down_revision = "0267"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("channel_messages", sa.Column("koloni_added", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("channel_messages", "koloni_added")
