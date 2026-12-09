"""What the user typed of a message KOLONİ wrote around it (0.1.12)

`messages.typed`: for a user message KOLONİ or the page built around the user's words - Fix it on
held work, an approved plan's work, the page's Fix it - those words alone ("" for none), the
request the fix ladder reads; never the agent's question or plan the message also carries.
Nullable: a message from before, and every message the user wrote as it is, has none.

Going back drops it.

Revision ID: 0212
Revises: 0211
"""

import sqlalchemy as sa
from alembic import op

revision = "0212"
# (Written on the k-merdiven-istek branch; renumbered after k-disari-oku's 0211.)
down_revision = "0211"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("typed", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("typed")
