"""The old "Always run" rules go (0.2.1)

No card has made a rule since 0.2.1, yet the rows kept let a command by without Full auto's judge:
`allowed_commands` (a chat's "Always run" prefixes) and `judge_allowed` (a line the user said on a
judge's card not to ask about again). Both are dropped with what they held: a command one covered
is read like any other.

Going back makes both tables again as 0237 had them, empty.

Revision ID: 0240
Revises: 0237
"""

import sqlalchemy as sa
from alembic import op

revision = "0240"
# (Written on the k-eski-kural branch: re-chain after main's newest at its merge.)
down_revision = "0237"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("judge_allowed")  # (their indexes go with them)
    op.drop_table("allowed_commands")


def downgrade() -> None:
    op.create_table(
        "allowed_commands",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("conversation_id", sa.String(length=32), nullable=False),
        sa.Column("prefix", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("project_id", sa.String(32), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id", "project_id", "prefix", name="uq_allowed_commands_prefix"
        ),
    )
    with op.batch_alter_table("allowed_commands") as batch:
        batch.create_index(
            batch.f("ix_allowed_commands_conversation_id"), ["conversation_id"], unique=False
        )
    op.create_table(
        "judge_allowed",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), nullable=False),
        sa.Column("command", sa.Text(), nullable=False),
        sa.Column("cwd", sa.Text(), nullable=False),
        sa.Column("program_sha", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("project_id", "command", "cwd", "program_sha"),
    )
    op.create_index("ix_judge_allowed_project_id", "judge_allowed", ["project_id"])
