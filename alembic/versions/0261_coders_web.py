"""Coder and Debugger may use the web (0.2.4)

From now a role with no web tile has no web on a CLI run Native either. Theirs were empty, and a
Coder there looked things up all the same: so that it still does, both get the three web tiles -
only where their tools are still as KOLONİ gave them; a list the user changed stays. Each is found
by its own name, also as "Coder (built-in)" (0174). Going back takes them off where nothing else
was changed since.

Revision ID: 0261
Revises: 0259
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0261"
# (Written on the k-rol-native branch: re-chain after main's newest at its merge.)
down_revision = "0259"
branch_labels = None
depends_on = None

# As they were when this was written: a migration does not follow later code.
WEB = ["web_search", "http_request", "read_page"]
_FILES = ["list_dir", "read_file", "search", "view_image", "write_file", "edit_file"]
_AFTER = [
    *("browser_open", "browser_screenshot", "browser_click", "browser_type", "browser_key"),
    *("browser_scroll", "browser_read", "browser_console"),
    *("computer_windows", "computer_look", "computer_read", "computer_press", "computer_type"),
    *("computer_keys", "computer_scroll", "computer_window", "computer_open"),
    *("spawn_agent", "ask_user", "message_agent"),
    *("post_note", "read_notes", "remember", "recall"),
]
TOOLS = {
    "Coder": [*_FILES, "diagram_image", "run_command", *_AFTER],
    "Debugger": [*_FILES, "run_command", *_AFTER],
}
_NAMED = re.compile(r"(Coder|Debugger)(?: \(built-in(?: \d+)?\))?")


def _roles(had: list[str], change) -> None:
    db = op.get_bind()
    rows = db.execute(sa.text("SELECT id, name, tools FROM roles WHERE builtin")).all()
    for id_, name, held in rows:
        tools = json.loads(held) if isinstance(held, str) else held
        named = _NAMED.fullmatch(name)
        if named and tools and {*tools} == {*TOOLS[named[1]], *had}:
            db.execute(
                sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
                {"tools": json.dumps(change(tools)), "id": id_},
            )


def upgrade() -> None:
    def given(tools: list) -> list:
        at = tools.index("run_command") + 1
        return [*tools[:at], *WEB, *tools[at:]]

    _roles([], given)


def downgrade() -> None:
    _roles(WEB, lambda tools: [one for one in tools if one not in WEB])
