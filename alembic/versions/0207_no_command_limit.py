"""A command has no time limit unless the user sets one: the default (0.1.11)

`app_settings.longest_command` defaults to 0 - no limit: a long test suite, a build, KOLONİ's own
test run go on to their end (the user: "whoever needs a limit sets one"). A set limit is 1 to
1440 minutes. The row's 10 becomes 0 too: a row cannot tell a choice from the old default, and
an install that kept 10 would never see the change. Any other value is the user's own and stays.
Who wants a limit sets one again in Settings › When you're asked › More.

Going back puts the column's default back to 10, and holds the row to what the old version takes
(10 to 60 minutes): it refuses every command at a limit of 0, and every one that asks for none under
its 2 minutes - so no limit becomes 10 minutes, under 10 becomes 10 and over 60 becomes 60.

Revision ID: 0207
Revises: 0206
"""

import sqlalchemy as sa
from alembic import op

revision = "0207"
# (Written on the k-sure-siniri branch: re-chained after main's newest at its merge.)
down_revision = "0206"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("longest_command", existing_type=sa.Integer(), server_default="0")
    op.execute("UPDATE app_settings SET longest_command = 0 WHERE longest_command = 10")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("longest_command", existing_type=sa.Integer(), server_default="10")
    op.execute("UPDATE app_settings SET longest_command = 10 WHERE longest_command < 10")
    op.execute("UPDATE app_settings SET longest_command = 60 WHERE longest_command > 60")
