"""Recipes, teams and team leads are gone (0.2.1)

The roles a team named as its lead (`teams.lead_role_id`) are deleted first, while `teams` still
says which they are - never by their kind, which a role of the user's own may also read ("lead").
The built-in Judge role goes too (only a recipe's step asked it): it is told by its built-in flag
and its name ("Judge", or "Judge (built-in…)" beside a role of the user's own of that name); no
role of the user's own carries the flag. Then the tables `conversation_teams`, `role_teams`,
`team_stages`, `teams` and `recipes` go, and the columns that held only teams: `projects.teams`,
`projects.teams_mode`, `conversations.teams_mode`, `runs.teams`, and the notebook's
`board_posts.team_id`, `team`, `everyone`. `away_runs.jobs` keeps its old jobs' `team` and `recipe`
keys: the column holds the rest of a job too. A project folder's `.koloni/recipes/` files are the
user's: left as they are.

Going back makes the tables and columns again, empty: the recipes, teams, team leads, the Judge
role and the chats' team rows do not come back.

Revision ID: 0233
Revises: 0232
"""

import sqlalchemy as sa
from alembic import op

revision = "0233"
# (Written on the k-takim-1 branch: re-chain after main's newest at its merge.)
down_revision = "0232"
branch_labels = None
depends_on = None

# Children first: a table another's key names goes after it.
TABLES = ("conversation_teams", "role_teams", "team_stages", "teams", "recipes")
COLUMNS = {
    "projects": ("teams_mode", "teams"),
    "conversations": ("teams_mode",),
    "runs": ("teams",),
    "board_posts": ("team_id", "team", "everyone"),
}


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "DELETE FROM roles WHERE id IN "
            "(SELECT lead_role_id FROM teams WHERE lead_role_id IS NOT NULL)"
        )
    )
    bind.execute(
        sa.text(
            "DELETE FROM roles WHERE builtin = 1 "
            "AND (name = 'Judge' OR name LIKE 'Judge (built-in%)')"
        )
    )
    for table in TABLES:
        op.drop_table(table)
    for table, columns in COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.drop_column(column)


def downgrade() -> None:
    for table, columns in COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.add_column(_column(table, column))
    op.create_table(
        "recipes",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=60), nullable=False, unique=True),
        sa.Column("ready", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("graph", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "teams",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=60), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("lead_role_id", sa.String(length=32), nullable=True),
        sa.Column("lead_on", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("lead_may_pick", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("default_recipe_id", sa.String(length=32), nullable=True),
        # (Named as 0074 made it: its own downgrade drops it by this name.)
        sa.ForeignKeyConstraint(
            ["default_recipe_id"],
            ["recipes.id"],
            name="fk_teams_default_recipe_id",
            ondelete="SET NULL",
        ),
    )
    op.create_table(
        "team_stages",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column(
            "team_id",
            sa.String(length=32),
            sa.ForeignKey("teams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("together", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "role_teams",
        sa.Column(
            "role_id",
            sa.String(length=32),
            sa.ForeignKey("roles.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "team_id",
            sa.String(length=32),
            sa.ForeignKey("teams.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("stage_id", sa.String(length=32), nullable=True),
        # (Named as 0073 made it: its own downgrade drops it by this name.)
        sa.ForeignKeyConstraint(
            ["stage_id"], ["team_stages.id"], name="fk_role_teams_stage_id", ondelete="SET NULL"
        ),
    )
    op.create_table(
        "conversation_teams",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(length=32),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "team_id",
            sa.String(length=32),
            sa.ForeignKey("teams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipe_id",
            sa.String(length=32),
            sa.ForeignKey("recipes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("no_recipe", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("picked_by", sa.String(length=8), nullable=False),
        sa.Column("why", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=True),
    )


def _column(table: str, name: str) -> sa.Column:
    """A dropped column as it was, empty: its default where it had one."""
    if name == "teams_mode":
        return sa.Column(name, sa.String(length=8), server_default="none", nullable=False)
    if name == "teams":
        return (
            sa.Column(name, sa.JSON(), server_default="[]", nullable=False)
            if table == "projects"
            else sa.Column(name, sa.JSON(), nullable=True)
        )
    if name == "everyone":
        return sa.Column(name, sa.Boolean(), server_default=sa.false(), nullable=False)
    return sa.Column(name, sa.String(length=32 if name == "team_id" else 60), nullable=True)
