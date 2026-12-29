"""No scan of the project's code: it goes from Memory's sources (0.2.5)

What an installation had scanned ("code:", this project's code) goes from `knowledge`, so that no
page shows it and no agent is told of it. What the scan left in a project's
`.koloni/knowledge/code/` stays there: a migration deletes nothing in the user's folders.

Going back brings none back: the version before scans again, for free.

Revision ID: 0270
Revises: 0266
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0270"
down_revision = "0266"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    for knowledge_id, sources in bind.execute(sa.text("SELECT id, sources FROM knowledge")).all():
        if json.loads(sources) == ["code:"]:
            bind.execute(sa.text("DELETE FROM knowledge WHERE id = :i"), {"i": knowledge_id})


def downgrade() -> None:
    pass
