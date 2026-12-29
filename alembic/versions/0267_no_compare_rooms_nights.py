"""No comparisons, rooms or nights (0.2.5)

Three features went long ago (Compare in 0.1.12, rooms in 0.1.10, ☾ Away in 0.2.0) and nothing has
written their rows since. Their tables go with what they hold, and so do the columns that point at
them. A chat's messages, turns and answers stay, and so does every working copy kept for the user:
the two sides of a comparison nobody decided are two ordinary cards, each to take in or discard.

What a night left on a record of another kind is said as every other is: a parked command is
"rejected", a parked question "cancelled" (nothing ran or answered either), and the line a night
ended with is one of KOLONİ's own.

Going back gives the tables and the columns empty. The statuses and the line stay as they are here.

Revision ID: 0267
Revises: 0266
"""

import sqlalchemy as sa
from alembic import op

revision = "0267"
down_revision = "0266"
branch_labels = None
depends_on = None

# A table before the one it points at.
TABLES = ("parked", "away_runs", "room_posts", "room_items", "room_members", "rooms", "compares")


def upgrade() -> None:
    op.execute("UPDATE commands SET status = 'rejected' WHERE status = 'parked'")
    op.execute("UPDATE questions SET status = 'cancelled' WHERE status = 'parked'")
    op.execute("UPDATE messages SET role = 'koloni' WHERE role = 'away'")
    for table in TABLES:
        op.drop_table(table)
    op.drop_index("ix_runs_compare_id", table_name="runs")
    op.drop_column("runs", "compare_id")
    op.drop_column("messages", "room_post_id")
    op.drop_column("merges", "room_id")
    op.drop_index("ix_backlog_tasks_away_run_id", table_name="backlog_tasks")
    op.drop_column("backlog_tasks", "away_run_id")
    op.drop_column("backlog_tasks", "away_state")
    op.drop_column("backlog_tasks", "away_why")


def _id() -> sa.Column:
    return sa.Column("id", sa.String(32), primary_key=True)


def _of(name: str, table: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(32), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def downgrade() -> None:
    op.add_column("backlog_tasks", sa.Column("away_run_id", sa.String(32), nullable=True))
    op.add_column("backlog_tasks", sa.Column("away_state", sa.String(8), nullable=True))
    op.add_column("backlog_tasks", sa.Column("away_why", sa.Text(), nullable=True))
    op.create_index("ix_backlog_tasks_away_run_id", "backlog_tasks", ["away_run_id"])
    op.add_column("merges", sa.Column("room_id", sa.String(32), nullable=True))
    op.add_column("messages", sa.Column("room_post_id", sa.String(32), nullable=True))
    op.add_column("runs", sa.Column("compare_id", sa.String(32), nullable=True))
    op.create_index("ix_runs_compare_id", "runs", ["compare_id"])
    op.create_table(
        "compares",
        _id(),
        _of("conversation_id", "conversations"),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("chosen_run_id", sa.String(32), nullable=True),
        sa.Column("sides", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_compares_conversation_id", "compares", ["conversation_id"])
    op.create_table(
        "rooms",
        _id(),
        _of("run_id", "runs"),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=True),
        sa.Column("why", sa.String(12), nullable=True),
        sa.Column("max_posts", sa.Integer(), nullable=True),
        sa.Column("max_tokens", sa.Integer(), nullable=True),
        sa.Column("max_minutes", sa.Integer(), nullable=True),
        sa.Column("seconds", sa.Float(), nullable=False),
        sa.Column("clock_since", sa.DateTime(), nullable=True),
        sa.Column("told", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("agent_id", sa.String(32), nullable=True),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("opener_tokens", sa.Integer(), nullable=True),
        sa.Column("lead_follows", sa.String(8), nullable=False, server_default="off"),
    )
    op.create_index("ix_rooms_run_id", "rooms", ["run_id"])
    op.create_table(
        "room_members",
        _id(),
        _of("room_id", "rooms"),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(60), nullable=False),
        sa.Column("provider_id", sa.String(32), nullable=True),
        sa.Column("model_id", sa.String(200), nullable=True),
        _of("agent_id", "agents", nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("seen", sa.Integer(), nullable=False),
    )
    op.create_index("ix_room_members_room_id", "room_members", ["room_id"])
    op.create_table(
        "room_items",
        _id(),
        _of("room_id", "rooms"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("paths", sa.JSON(), nullable=False),
        sa.Column("holder_agent_id", sa.String(32), nullable=True),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("room_id", "number", name="uq_room_items_number"),
    )
    op.create_index("ix_room_items_room_id", "room_items", ["room_id"])
    op.create_table(
        "room_posts",
        _id(),
        _of("room_id", "rooms"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("agent_id", sa.String(32), nullable=True),
        sa.Column("type", sa.String(8), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("to_agent_id", sa.String(32), nullable=True),
        sa.Column("reply_to", sa.Integer(), nullable=True),
        sa.Column("open", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("room_id", "number", name="uq_room_posts_number"),
    )
    op.create_index("ix_room_posts_room_id", "room_posts", ["room_id"])
    op.create_table(
        "away_runs",
        _id(),
        _of("project_id", "projects"),
        _of("conversation_id", "conversations"),
        sa.Column("run_id", sa.String(32), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("jobs", sa.JSON(), nullable=False),
        sa.Column("kept_out", sa.JSON(), nullable=False),
        sa.Column("until", sa.DateTime(), nullable=True),
        sa.Column("money", sa.Float(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("why", sa.Text(), nullable=True),
        sa.Column("seen_at", sa.DateTime(), nullable=True),
        sa.Column("tried", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("spent_before", sa.Float(), nullable=True),
        sa.Column("word", sa.Text(), nullable=True),
    )
    op.create_index("ix_away_runs_project_id", "away_runs", ["project_id"])
    op.create_index("ix_away_runs_conversation_id", "away_runs", ["conversation_id"])
    op.create_table(
        "parked",
        _id(),
        _of("away_run_id", "away_runs"),
        sa.Column("task_id", sa.String(32), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ref_id", sa.String(32), nullable=True),
        sa.Column("what", sa.Text(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("decision", sa.String(8), nullable=True),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("went_on", sa.String(32), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_parked_away_run_id", "parked", ["away_run_id"])
    op.create_index("ix_parked_task_id", "parked", ["task_id"])
