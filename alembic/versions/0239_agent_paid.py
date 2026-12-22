"""An agent's paid fact (0.2.1)

Where an agent runs on a provider paid per token that its role's first model is not on, KOLONİ's
fact ("Fast is paid per token, Local is not") has a column of its own, `agents.paid`: shown apart
from the opener's own words (`chosen_why`). An older agent's row has none.

Going back drops it: what it held is not kept.

Revision ID: 0239
Revises: 0238
"""

import sqlalchemy as sa
from alembic import op

revision = "0239"
# (Written on the k-ajan-kart branch: re-chain after main's newest at its merge.)
down_revision = "0238"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.add_column(sa.Column("paid", sa.String(200), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("agents") as batch:
        batch.drop_column("paid")
