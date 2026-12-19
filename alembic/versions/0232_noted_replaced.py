"""A decision noted for the user says which earlier one it replaces (0.2.1)

`noted_decisions.replaced_by`: the id of a later decision the Orchestrator noted in place of this
one, where the user's later word decided it otherwise (note_decision's `replaces`). Decided for you
shows such a row as replaced, with no Change. Every row there is now stands (NULL).

Going back drops the column: which rows were replaced is not kept.

Revision ID: 0232
Revises: 0231
"""

import sqlalchemy as sa
from alembic import op

revision = "0232"
# (Written on the k-kucuk-8 branch: re-chain after main's newest at its merge.)
down_revision = "0231"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("noted_decisions") as batch:
        batch.add_column(sa.Column("replaced_by", sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("noted_decisions") as batch:
        batch.drop_column("replaced_by")
