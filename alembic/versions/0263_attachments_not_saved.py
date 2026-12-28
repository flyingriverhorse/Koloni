"""No box saves an attached file into the project (0.2.4)

"Save these to the project too" is gone: an agent puts an attached file into the project where the
user wants it (save_attachment). A queued message that had the box ticked is simply sent; what was
saved before stays, its change record too.

Revision ID: 0263
Revises: 0259
"""

import sqlalchemy as sa
from alembic import op

revision = "0263"
down_revision = "0259"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("attachments", "keep_in_project")


def downgrade() -> None:
    op.add_column(
        "attachments",
        sa.Column("keep_in_project", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
