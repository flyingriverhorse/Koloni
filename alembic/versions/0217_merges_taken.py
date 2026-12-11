"""Who took an agent's work into the project, where it was not the user's click (0.1.14)

`merges` gets `taken`: under an Orchestrator whose family is measured for it, an agent's finished
work waits for the Orchestrator's take_in ({"waits": true}); once it takes the work in, who did and
on which words ({"by": "orchestrator", "said", "run"}). Nothing of before is filled in: every card
of before was the user's, or KOLONİ's by itself, and says so as it did.

Going back drops the column.

Revision ID: 0217
Revises: 0216
"""

import sqlalchemy as sa
from alembic import op

revision = "0217"
# (Written on the k-al-1 branch: re-chain after main's newest at its merge.)
down_revision = "0216"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("merges") as batch:
        batch.add_column(sa.Column("taken", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("merges") as batch:
        batch.drop_column("taken")
