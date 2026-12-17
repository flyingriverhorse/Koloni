"""Commands run on this machine alone: a project's Docker settings are gone (0.2.1)

A project's `exec_location`, `docker_image` and `docker_network` are dropped: every command runs on
this machine now, a project's that ran in Docker too. A command's own record (`commands.location`,
`commands.image`) is not rewritten: an old row still says it ran in Docker.

Going back adds the three columns again, as a new project has them: on this machine, no image, no
network. Which projects ran in Docker is not kept.

Revision ID: 0227
Revises: 0226
"""

import sqlalchemy as sa
from alembic import op

revision = "0227"
# (Written on the k-docker-sil branch: re-chain after main's newest at its merge.)
down_revision = "0226"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.drop_column("docker_network")
        batch.drop_column("docker_image")
        batch.drop_column("exec_location")


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch:
        batch.add_column(
            sa.Column("exec_location", sa.String(length=8), nullable=False, server_default="host")
        )
        batch.add_column(sa.Column("docker_image", sa.String(length=200), nullable=True))
        batch.add_column(
            sa.Column("docker_network", sa.Boolean(), nullable=False, server_default=sa.false())
        )
