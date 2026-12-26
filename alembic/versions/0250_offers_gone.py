"""Leftovers of what waited for a yes go: the offers for Project notes and `wants_core` (0.2.3)

A line offered for the Project notes until 0.2.0 that the user never answered, or turned down, goes
into the memory's History, where it can be read and taken back; the lines the user added are in the
project's notes. (Of an offer added in part the other lines go: which they were is not on record.)

Revision ID: 0250
Revises: 0249
"""

import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0250"
down_revision = "0249"
branch_labels = None
depends_on = None

HOW = {"waiting": ("auto", "waited"), "discarded": ("user", "rejected")}
KEPT = sa.text(
    "INSERT INTO memories (id, project_id, tier, text, detail, origin, status, conversation_id, "
    "run_id, observed_at, created_at, decided_by, decided_at, decided_how) VALUES (:id, :project, "
    "'note', :text, :detail, 'agent', 'rejected', :chat, :run, :at, :at, :by, :decided, :how)"
)


def upgrade() -> None:
    conn = op.get_bind()
    offers = conn.execute(
        sa.text(
            "SELECT o.project_id, o.conversation_id, o.run_id, o.items, o.status, o.created_at, "
            "coalesce(o.decided_at, o.created_at), p.project_notes FROM notes_offers o "
            "JOIN projects p ON p.id = o.project_id WHERE o.status IN ('waiting', 'discarded') "
            "ORDER BY o.created_at DESC"
        )
    ).all()
    seen: set[tuple[str, str]] = set()
    for project, chat, run, items, status, at, decided, notes in offers:
        there = {one.removeprefix("- ").strip() for one in (notes or "").splitlines()}
        for item in json.loads(items):
            line = item["line"]
            if (project, line) in seen or line in there:
                continue
            seen.add((project, line))
            by, how = HOW[status]
            held = {"id": uuid.uuid4().hex, "project": project, "text": line, "chat": chat}
            held |= {"run": run, "at": at, "decided": decided, "by": by, "how": how}
            text = item.get("text")
            conn.execute(KEPT, {**held, "detail": text if text != line else None})
    op.drop_table("notes_offers")
    op.drop_column("memories", "wants_core")


def downgrade() -> None:
    op.add_column(
        "memories",
        sa.Column("wants_core", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "notes_offers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("conversation_id", sa.String(32), nullable=True),
        sa.Column("run_id", sa.String(32), nullable=True),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_notes_offers_project_id", "notes_offers", ["project_id"])
    op.create_index("ix_notes_offers_conversation_id", "notes_offers", ["conversation_id"])
    op.create_index(
        "uq_notes_offers_waiting",
        "notes_offers",
        ["project_id"],
        unique=True,
        sqlite_where=sa.text("status = 'waiting'"),
    )
