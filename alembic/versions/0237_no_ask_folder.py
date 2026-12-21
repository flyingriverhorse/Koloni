"""An agent's ask_folder goes (0.2.1's k-yol-kartsiz): each step of KOLONİ's file tools outside the
project is Full auto's judge's, and the user adds a folder with the folder button. The tool leaves
every role's tools, the user's own roles too: a role holding a tool that is gone is not saved
again. Going back, the built-in Lead and Planner get it again, after ask_user; a role of the user's
own that had it does not.

Revision ID: 0237
Revises: 0236
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0237"
# (Written on the k-yol-kartsiz branch: re-chain after main's newest at its merge.)
down_revision = "0236"
branch_labels = None
depends_on = None

TOOL = "ask_folder"
AFTER = "ask_user"  # (where app.roles had it, for the Lead and the Planner)


def _tools(held) -> list:
    return json.loads(held) if isinstance(held, str) else list(held)


def upgrade() -> None:
    bind = op.get_bind()
    for role_id, held in bind.execute(sa.text("SELECT id, tools FROM roles")).fetchall():
        tools = _tools(held)
        if TOOL in tools:
            bind.execute(
                sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
                {"tools": json.dumps([tool for tool in tools if tool != TOOL]), "id": role_id},
            )


def downgrade() -> None:
    bind = op.get_bind()
    for role_id, held in bind.execute(
        sa.text("SELECT id, tools FROM roles WHERE builtin AND name IN ('Lead', 'Planner')")
    ).fetchall():
        tools = _tools(held)
        if TOOL in tools:
            continue
        at = tools.index(AFTER) + 1 if AFTER in tools else len(tools)
        bind.execute(
            sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
            {"tools": json.dumps([*tools[:at], TOOL, *tools[at:]]), "id": role_id},
        )
