"""A command Full auto's judge finds risky asks you: the default (0.1.11, slice 4 of the command
gate)

`app_settings.judge_risky` defaults to "ask": a risky command waits for the user on its card
(parked in a job while they are away) instead of being refused. The row's "refuse" becomes "ask"
too: a row cannot tell a choice from the old default, and an install that kept "refuse" would
never see the change. Who wants the old way chooses Refuse and go on again in Settings › When
you're asked › More.

Going back puts the column's default back to "refuse" and leaves the row as it is: an "ask" there
may be the user's own choice by then.

Revision ID: 0204
Revises: 0203
"""

import sqlalchemy as sa
from alembic import op

revision = "0204"
# (Written on the k-riskli-kart branch: re-chained after main's newest at its merge.)
down_revision = "0203"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("judge_risky", existing_type=sa.String(6), server_default="ask")
    op.execute("UPDATE app_settings SET judge_risky = 'ask' WHERE judge_risky = 'refuse'")


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.alter_column("judge_risky", existing_type=sa.String(6), server_default="refuse")
