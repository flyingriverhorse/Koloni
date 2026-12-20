"""One permission level: Auto-edit files is gone, Full auto is the floor (0.2.1)

A chat's level and Settings' level for a new chat that are not "full_auto" - "auto_edit", and
anything else a row may hold - become "full_auto": a value the app does not know would fail the
chat (its level is read against the one). Both columns' server defaults become "full_auto".
Nothing else is written.

Going back puts both server defaults back to "auto_edit" and leaves the rows as they are: which
chats were at Auto-edit is not kept.

Revision ID: 0228
Revises: 0227
"""

import sqlalchemy as sa
from alembic import op

revision = "0228"
# (Written on the k-auto-edit-sil branch: re-chain after main's newest at its merge.)
down_revision = "0227"
branch_labels = None
depends_on = None

# Each table and its level column.
LEVELS = (("conversations", "permission_mode"), ("app_settings", "new_chat_mode"))


def _default(value: str) -> None:
    for table, column in LEVELS:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(column, existing_type=sa.String(12), server_default=value)


def upgrade() -> None:
    for table, column in LEVELS:
        op.execute(
            f"UPDATE {table} SET {column} = 'full_auto' "
            f"WHERE {column} IS NULL OR {column} NOT IN ('full_auto')"
        )
    _default("full_auto")


def downgrade() -> None:
    _default("auto_edit")
