"""What a new chat starts with is the app's (Settings in one place, slice 4: Settings › How agents
work › A new chat starts with)

`app_settings` gains five columns - new_chat_mode, new_chat_plan_first, new_chat_provider_id,
new_chat_model_id and new_chat_lead_auto - at what every new chat started with before: Ask before
changes, no Plan first, the Models page's first model, not automatic. Nothing is merged (no project
or chat held a value of these), so `merged` is not written, and nothing changes until the user sets
them. A chat's own level, Plan first and model are not touched.

Going back drops the five columns: what was chosen there is lost; every chat keeps its own.

Revision ID: 0203
Revises: 0202
"""

import sqlalchemy as sa
from alembic import op

revision = "0203"
# (Written on the k-ayar4 branch: re-chained after main's newest at its merge.)
down_revision = "0202"
branch_labels = None
depends_on = None

# Each column: its type, whether it may be null, its server default (a chat's own, `conversations`).
COLUMNS = (
    ("new_chat_mode", sa.String(12), False, "ask"),
    ("new_chat_plan_first", sa.Boolean(), False, sa.false()),
    ("new_chat_provider_id", sa.String(32), True, None),
    ("new_chat_model_id", sa.String(200), True, None),
    ("new_chat_lead_auto", sa.Boolean(), False, sa.false()),
)


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        for name, kind, nullable, default in COLUMNS:
            batch.add_column(sa.Column(name, kind, nullable=nullable, server_default=default))


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        for name, *_rest in reversed(COLUMNS):
            batch.drop_column(name)
