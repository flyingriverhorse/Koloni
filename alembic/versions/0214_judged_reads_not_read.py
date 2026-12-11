"""A read outside the project that was not read at Full auto, kept for the turn's list (0.1.13)

`judged_reads` gets `unread` - why a read at Full auto in a chat the user watched was not read
(the judge did not let it through, a line that looks like a login, too large, not text, too wide,
past the turn's reads: `OutsideMixin.NOT_READ_WHY`'s key; None for a read let through) - and
`seen_at` and `said` ("allowed", "left", "done": its call made in the going-on turn), the user's
word on it in the turn's "Not done this turn" list, and `target`, which file it was (the disk's
number for it: an Allow reads that file alone). Rows from before have none: reads let through.

Going back drops the four columns: the not-read rows stay, read as reads let through - none of them
was done, so none is listed (a read is listed only where its call succeeded).

Revision ID: 0214
Revises: 0213
"""

import sqlalchemy as sa
from alembic import op

revision = "0214"
# (Written on the k-yargic-yok branch: re-chain after main's newest at its merge.)
down_revision = "0213"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("judged_reads") as batch:
        batch.add_column(sa.Column("unread", sa.String(16), nullable=True))
        batch.add_column(sa.Column("seen_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("said", sa.String(8), nullable=True))
        batch.add_column(sa.Column("target", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("judged_reads") as batch:
        batch.drop_column("target")
        batch.drop_column("said")
        batch.drop_column("seen_at")
        batch.drop_column("unread")
