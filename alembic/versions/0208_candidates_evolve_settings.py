"""Candidates at most and Evolve rounds in Settings › Limits (0.1.12)

`app_settings.candidates_most` (2 to 5, 3 unless changed): the most candidates the Orchestrator may
open when a chat asks for Candidates; `app_settings.evolve_rounds` (2 to 6, 4 unless changed): a new
Evolve's rounds in all. The row from before gets 3 and 4.

Going back drops both.

Revision ID: 0208
Revises: 0207
"""

import sqlalchemy as sa
from alembic import op

revision = "0208"
# (Written on the k-aday-ayar branch: re-chained after main's newest at its merge.)
down_revision = "0207"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.add_column(
            sa.Column("candidates_most", sa.Integer(), nullable=False, server_default="3")
        )
        batch.add_column(
            sa.Column("evolve_rounds", sa.Integer(), nullable=False, server_default="4")
        )


def downgrade() -> None:
    with op.batch_alter_table("app_settings") as batch:
        batch.drop_column("evolve_rounds")
        batch.drop_column("candidates_most")
