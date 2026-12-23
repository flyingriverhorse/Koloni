"""Which characters of an answer the user pasted (0.2.2)

`questions` gets `pasted`: words pasted into the message box and sent while the Orchestrator's
question waits answer it now, and these code-point offsets into the answer say which were pasted -
they ask for no push. An answer of before has none: a card's, or typed. Nothing is filled in.

Going back drops the column: an answer pasted since then reads as typed.

Revision ID: 0245
Revises: 0244
"""

import sqlalchemy as sa
from alembic import op

revision = "0245"
# (Written on the k-kucuk-022 branch: re-chain after the newest at its merge.)
down_revision = "0244"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("questions") as batch:
        batch.add_column(sa.Column("pasted", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("questions") as batch:
        batch.drop_column("pasted")
