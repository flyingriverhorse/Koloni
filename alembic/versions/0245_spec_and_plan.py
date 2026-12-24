"""Plan first becomes one of three (0.2.2): off, plan, spec

`conversations.plan_first` and `app_settings.new_chat_plan_first` were on or off; they are "off",
"plan" (Plan first, as it was) or "spec" (Spec and plan). On becomes "plan", off "off".

Going back makes them on or off again: "plan" is on; "spec", which had no name then, is off.

Revision ID: 0245
Revises: 0244
"""

import sqlalchemy as sa
from alembic import op

revision = "0245"
# (Written on the k-spec-plan branch: re-chain after main's newest at its merge.)
down_revision = "0244"
branch_labels = None
depends_on = None

COLUMNS = (("conversations", "plan_first"), ("app_settings", "new_chat_plan_first"))


def upgrade() -> None:
    for table, column in COLUMNS:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(
                column, existing_type=sa.Boolean(), type_=sa.String(4), server_default="off"
            )
        # (the copy made the old 1 and 0 text)
        op.execute(
            f"UPDATE {table} SET {column} = CASE {column} WHEN '1' THEN 'plan' ELSE 'off' END"
        )


def downgrade() -> None:
    for table, column in COLUMNS:
        op.execute(f"UPDATE {table} SET {column} = CASE {column} WHEN 'plan' THEN '1' ELSE '0' END")
        with op.batch_alter_table(table) as batch:
            batch.alter_column(
                column, existing_type=sa.String(4), type_=sa.Boolean(), server_default=sa.false()
            )
