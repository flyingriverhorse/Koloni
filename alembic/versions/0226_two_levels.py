"""Two permission levels: Ask before changes is gone (0.2.0)

A chat's level and Settings' level for a new chat are "auto_edit" or "full_auto". Every value that
is neither - "ask", and anything else a row may hold - becomes "auto_edit", the lowest level: a
value the app does not know would fail the chat (its level is read against the two). Both columns'
server defaults become "auto_edit". Nothing else is written: Opening a sub-agent's "auto" keeps
its other reasons to ask.

Going back puts both server defaults back to "ask" and leaves the rows as they are: which chats were
at Ask is not kept.

Revision ID: 0226
Revises: 0225
"""

import sqlalchemy as sa
from alembic import op

revision = "0226"
# (Written on the k-duzey-sil branch: re-chain after main's newest at its merge.)
down_revision = "0225"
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
            f"UPDATE {table} SET {column} = 'auto_edit' "
            f"WHERE {column} IS NULL OR {column} NOT IN ('auto_edit', 'full_auto')"
        )
    _default("auto_edit")


def downgrade() -> None:
    _default("ask")
