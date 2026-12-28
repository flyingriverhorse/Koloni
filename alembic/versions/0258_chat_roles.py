"""Roles belonging to one chat."""

import sqlalchemy as sa
from alembic import op

revision = "0258"
down_revision = "0257"


def upgrade() -> None:
    with op.batch_alter_table("roles") as batch:
        for column in ("chat_id", "maker_id", "proposal_id"):
            batch.add_column(sa.Column(column, sa.String(32)))
        batch.create_foreign_key(
            "fk_roles_chat", "conversations", ["chat_id"], ["id"], ondelete="CASCADE"
        )


def downgrade() -> None:
    op.execute("DELETE FROM roles WHERE chat_id IS NOT NULL")
    with op.batch_alter_table("roles") as batch:
        batch.drop_constraint("fk_roles_chat", type_="foreignkey")
        for column in ("proposal_id", "maker_id", "chat_id"):
            batch.drop_column(column)
