"""The Orchestrator's Tools tiles say whether it writes: "Who changes the files" is gone (0.2.1)

`app_settings.lead_work` ("delegates" - the default -, "decides", "itself") is dropped. It never
changed the Lead role's row: under "delegates" the write tools were only kept from the Orchestrator
as it was offered them, its tiles stayed on. So nothing else is rewritten - a Lead whose tiles are
still KOLONİ's keeps every tool and now writes where a small job is its own (its instructions,
"Do small jobs yourself. Hand a part…", unchanged); one whose write tiles the user unticked keeps
those ticks, and hands every change on. Instructions the user wrote are not touched.

Going back adds the column as a new install had it: "delegates". What was chosen is not kept.

Revision ID: 0231
Revises: 0230
"""

import sqlalchemy as sa
from alembic import op

revision = "0231"
# (Written on the k-rol-2 branch: re-chain after main's newest at its merge.)
down_revision = "0230"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("lead_work")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("lead_work", sa.String(length=9), nullable=False, server_default="delegates")
        )
