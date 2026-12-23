"""Every role with the browser tools gets the computer tools too (0.2.2)

The computer_* tools go where browser_open is, after the last browser tool a role holds - a role
of the user's own too: it was given KOLONİ's way to look at what it built. They are offered only
where KOLONİ can use the computer (`app.computer.base.supported`), and switched off on the Tools
page. Going back takes them off every role.

Revision ID: 0246
Revises: 0244
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0246"
# (Written on the k-bilgisayar branch; 0245 is k-spec-plan's: re-chain at its merge.)
down_revision = "0244"
branch_labels = None
depends_on = None

COMPUTER = [
    "computer_windows",
    "computer_look",
    "computer_read",
    "computer_press",
    "computer_type",
    "computer_keys",
    "computer_scroll",
    "computer_window",
    "computer_open",
]


def _roles(change) -> None:
    """Each role's tools as `change` gives them, where that is another list."""
    bind = op.get_bind()
    for id_, held in bind.execute(sa.text("SELECT id, tools FROM roles")).all():
        tools = json.loads(held) if isinstance(held, str) else held
        new = change(tools) if isinstance(tools, list) else tools
        if new != tools:
            bind.execute(
                sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
                {"tools": json.dumps(new), "id": id_},
            )


def _with_computer(tools: list) -> list:
    if "browser_open" not in tools or "computer_windows" in tools:
        return tools
    at = max(n for n, one in enumerate(tools) if str(one).startswith("browser_")) + 1
    return [*tools[:at], *COMPUTER, *tools[at:]]


def upgrade() -> None:
    _roles(_with_computer)


def downgrade() -> None:
    _roles(lambda tools: [one for one in tools if one not in COMPUTER])
