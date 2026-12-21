"""Twelve settings nothing reads are dropped (0.2.1)

`app_settings` loses the columns of settings gone from the page and the API in 0.2.0 and 0.2.1,
which no code read or wrote since: the Scout's tasks and their tier (`suggest_tasks`,
`suggest_tier`), Check what I said first (`full_auto_check`, `judge_words`), the judge's "risky"
(`judge_risky`), the end check and its ladder (`after_change`, `fix_rounds`, `stronger_model`),
Check by kind of work (`check_kinds`), automatic notes (`auto_notes`), the day summary's time
(`day_note_at`) and a new chat's automatic Orchestrator model (`new_chat_lead_auto`).

Going back adds them again with the defaults they had: what they held is not kept.

Revision ID: 0235
Revises: 0234
"""

import sqlalchemy as sa
from alembic import op

revision = "0235"
# (Written on the k-temkin-sil branch: re-chain after main's newest at its merge.)
down_revision = "0234"
branch_labels = None
depends_on = None

# Each column as 0234 has it: its type, whether it may be empty, and its default.
COLUMNS = (
    ("suggest_tasks", sa.Boolean(), False, sa.true()),
    ("suggest_tier", sa.String(length=10), False, "fast"),
    ("full_auto_check", sa.String(length=5), False, "ask"),
    ("judge_words", sa.Boolean(), False, sa.false()),
    ("judge_risky", sa.String(length=6), False, "refuse"),
    ("after_change", sa.String(length=7), False, "check"),
    ("fix_rounds", sa.Integer(), True, None),
    ("stronger_model", sa.Boolean(), False, sa.true()),
    ("check_kinds", sa.JSON(), False, "{}"),
    ("auto_notes", sa.Boolean(), False, sa.false()),
    ("day_note_at", sa.String(length=5), True, None),
    ("new_chat_lead_auto", sa.Boolean(), False, sa.false()),
)


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        for name, *_ in COLUMNS:
            batch.drop_column(name)


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        for name, kind, empty, default in COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=empty, server_default=default))
