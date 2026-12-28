"""Skills are every agent's, not a role's (0.2.4)

Every skill that is switched on is told to every agent, so `roles.skills` goes. A skill that any
role had stays as it is, on or off; one that no role had is switched off: nothing starts by itself.

Going back gives every role each skill that is on, which is what the agents had until then. Lost is
which roles had which skill, and which skills this switched off: those stay off.

Revision ID: 0263
Revises: 0262
"""

import sqlalchemy as sa
from alembic import op

revision = "0263"
down_revision = "0262"
branch_labels = None
depends_on = None

ROLES = sa.table("roles", sa.column("skills", sa.JSON))
SKILLS = sa.table(
    "skills",
    sa.column("name", sa.String),
    sa.column("enabled", sa.Boolean),
    sa.column("created_at", sa.DateTime),
)


def upgrade() -> None:
    db = op.get_bind()
    had = {name for held in db.scalars(sa.select(ROLES.c.skills)) for name in held or []}
    for name in db.scalars(sa.select(SKILLS.c.name)).all():
        if name not in had:
            db.execute(sa.update(SKILLS).where(SKILLS.c.name == name).values(enabled=False))
    with op.batch_alter_table("roles") as batch:
        batch.drop_column("skills")


def downgrade() -> None:
    on = sa.select(SKILLS.c.name).where(SKILLS.c.enabled).order_by(SKILLS.c.created_at)
    names = list(op.get_bind().scalars(on))
    with op.batch_alter_table("roles") as batch:
        batch.add_column(sa.Column("skills", sa.JSON(), nullable=False, server_default="[]"))
    op.get_bind().execute(sa.update(ROLES).values(skills=names))
