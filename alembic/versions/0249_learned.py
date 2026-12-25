"""What was tried behind a learned sentence, and its kind; nothing waits for a yes any more (0.2.3)

A record of the memory gets `detail` (what was tried, when it holds) and `kind` ("tried", "works").
A note still waiting to be let into the core is put into History (`decided_how` "waited"), where the
user can take it back: agents are given sentences unasked now, and nobody said yes to these.

Revision ID: 0249
Revises: 0248
"""

import sqlalchemy as sa
from alembic import op

revision = "0249"
down_revision = "0248"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("memories", sa.Column("detail", sa.Text(), nullable=True))
    op.add_column("memories", sa.Column("kind", sa.String(8), nullable=True))
    op.execute(
        "UPDATE memories SET status = 'rejected', decided_by = 'auto', decided_how = 'waited', "
        "decided_at = CURRENT_TIMESTAMP WHERE tier = 'note' AND "
        "(status = 'proposed' OR (status = 'active' AND wants_core = 1))"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE memories SET status = 'proposed', decided_by = NULL, decided_how = NULL, "
        "decided_at = NULL WHERE decided_how = 'waited'"
    )
    op.drop_column("memories", "kind")
    op.drop_column("memories", "detail")
