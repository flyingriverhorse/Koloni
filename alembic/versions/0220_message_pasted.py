"""Which characters of a user's message they pasted (0.1.14)

`messages` gets `pasted`: the app's page marks what was pasted, dropped or put into the message box
by the page itself, and sends those ranges with the message; KOLONİ keeps them as code-point
offsets into `typed`, and the day's push question never quotes them. A message of before has none,
read as one the page did not mark: for a push, wholly pasted (fail closed) - nothing is filled in.

Going back drops the column.

Revision ID: 0220
Revises: 0219
"""

import sqlalchemy as sa
from alembic import op

revision = "0220"
# (Written on the k-yapistir branch: re-chain after main's newest at its merge.)
down_revision = "0219"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("pasted", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("pasted")
