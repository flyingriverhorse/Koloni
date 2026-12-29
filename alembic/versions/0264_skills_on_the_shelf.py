"""Skills are every agent's, not a role's (0.2.4)

Every skill that is switched on is told to every agent, so `roles.skills` goes. A skill that any
role had stays as it is, on or off; one that no role had is switched off: nothing starts by itself.
Where none of the roles that had it could run a command, its scripts no longer run unasked: they
could not run at all before, and now every agent with Run commands has them.

Going back gives every role each skill that is on, which is what the agents had until then. Lost is
which roles had which skill, and what this switched off: it stays off.

Revision ID: 0264
Revises: 0263
"""

import sqlalchemy as sa
from alembic import op

revision = "0264"
down_revision = "0263"
branch_labels = None
depends_on = None

ROLES = sa.table("roles", sa.column("tools", sa.JSON), sa.column("skills", sa.JSON))
SKILLS = sa.table(
    "skills",
    sa.column("name", sa.String),
    sa.column("enabled", sa.Boolean),
    sa.column("scripts_run_unasked", sa.Boolean),
    sa.column("created_at", sa.DateTime),
)


def upgrade() -> None:
    db = op.get_bind()
    had, ran = set(), set()
    for tools, held in db.execute(sa.select(ROLES.c.tools, ROLES.c.skills)):
        had.update(held or [])
        if "run_command" in (tools or []):
            ran.update(held or [])
    for name in db.scalars(sa.select(SKILLS.c.name)).all():
        if name not in ran:
            off = {"scripts_run_unasked": False} if name in had else {"enabled": False}
            db.execute(sa.update(SKILLS).where(SKILLS.c.name == name).values(off))
    with op.batch_alter_table("roles") as batch:
        batch.drop_column("skills")


def downgrade() -> None:
    on = sa.select(SKILLS.c.name).where(SKILLS.c.enabled).order_by(SKILLS.c.created_at)
    names = list(op.get_bind().scalars(on))
    with op.batch_alter_table("roles") as batch:
        batch.add_column(sa.Column("skills", sa.JSON(), nullable=False, server_default="[]"))
    op.get_bind().execute(sa.update(ROLES).values(skills=names))
