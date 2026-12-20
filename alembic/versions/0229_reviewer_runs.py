"""The built-in Reviewer and Security reviewer get the run_command tile (0.2.1)

KOLONİ gave them a command tool in code, held to a list of reads; now what a role can do is its
tiles alone. Each built-in Reviewer and Security reviewer (by its name, or the name it bears as
"… (built-in)") whose tools have no tool that writes a file gets run_command after its file tools,
whatever else the user changed on it - that is the command it had. One the user gave a writing tool
had none, and gets none; one the user had ticked it on keeps it, once. Going back takes run_command
off every such role - also one the user had ticked before this: going back cannot tell a tile the
user ticked from the one this gave.

Revision ID: 0229
Revises: 0228
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0229"
# (Written on the k-dokum-21 branch: re-chain after main's newest at its merge.)
down_revision = "0228"
branch_labels = None
depends_on = None

# As they were when this was written (app.roles): a migration does not follow later code.
NAMES = ("Reviewer", "Security reviewer")
BUILT_IN = re.compile(r" \(built-in(?: \d+)?\)$")
WRITES = ("write_file", "edit_file", "diagram_image")
BEFORE = ("list_dir", "read_file", "search", "view_image", "show")


def _with(tools: list) -> list:
    """run_command after the last of the file tools it holds: where app.roles puts it."""
    at = max((tools.index(name) + 1 for name in BEFORE if name in tools), default=0)
    return [*tools[:at], "run_command", *tools[at:]]


def _swap(back: bool) -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, name, tools FROM roles WHERE builtin = 1")).all()
    for id_, name, held in rows:
        tools = json.loads(held) if isinstance(held, str) else held
        if BUILT_IN.sub("", name) not in NAMES or not isinstance(tools, list):
            continue
        if any(tool in tools for tool in WRITES) or ("run_command" in tools) != back:
            continue
        new = [tool for tool in tools if tool != "run_command"] if back else _with(tools)
        bind.execute(
            sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
            {"tools": json.dumps(new), "id": id_},
        )


def upgrade() -> None:
    _swap(back=False)


def downgrade() -> None:
    _swap(back=True)
