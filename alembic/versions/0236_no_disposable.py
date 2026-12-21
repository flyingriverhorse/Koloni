"""The disposable deletes go (0.2.1)

"Agents may delete what is disposable without asking" is gone with the table behind it: every
delete is Full auto's judge's. `app_settings` loses `disposable_deletes`, `commands` its
`disposable` - what of a command KOLONİ found disposable and whether it ran unasked for that.

Going back adds them again as 0235 had them: the switch off, no command's note - what they held is
not kept.

Revision ID: 0236
Revises: 0235
"""

import sqlalchemy as sa
from alembic import op

revision = "0236"
# (Written on the k-tmp-sil branch: re-chain after main's newest at its merge.)
down_revision = "0235"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("commands") as batch:
        batch.drop_column("disposable")
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("disposable_deletes")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("disposable_deletes", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    with op.batch_alter_table("commands") as batch:
        batch.add_column(sa.Column("disposable", sa.JSON(), nullable=True))
