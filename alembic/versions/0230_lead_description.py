"""A team's lead says it is who the team's work goes to (0.2.1)

The built-in teams' leads got their description from 0103 (and 0073 before it): "Runs its team's
stages when the team works beside another team." - read in the Orchestrator's list of roles while
it was told to open the lead to run the team's recipe (seen live, k-tarif-2: a cheap model opened
the team's roles itself). A lead whose description is still those words gets app.teams.roles'
LEAD_DESCRIPTION; one the user wrote keeps theirs. Going back gives the old words back where the
new ones stand - also to a lead made through the API since, which had the new ones from the start.

Revision ID: 0230
Revises: 0229
"""

import sqlalchemy as sa
from alembic import op

revision = "0230"
# (Written on the k-tarif-2 branch: re-chain after main's newest at its merge.)
down_revision = "0229"
branch_labels = None
depends_on = None

# As they were when this was written: a migration does not follow later code.
OLD = "Runs its team's stages when the team works beside another team."
NEW = (
    "The one to give its team's work to in a chat that chose the team: it runs the team's "
    "recipe, or its stages where there is none."
)


def _swap(was: str, now: str) -> None:
    op.get_bind().execute(
        sa.text("UPDATE roles SET description = :now WHERE description = :was"),
        {"now": now, "was": was},
    )


def upgrade() -> None:
    _swap(OLD, NEW)


def downgrade() -> None:
    _swap(NEW, OLD)
