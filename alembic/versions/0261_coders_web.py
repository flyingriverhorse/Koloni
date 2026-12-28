"""The built-in roles that write and run commands may use the web and open sub-agents (0.2.4)

From now a role with no web tile has no web on a CLI run Native either, and one with no Open
sub-agents tile none of the CLI's own agents. A Coder there had both all the same, with its tiles
empty: so that none loses it, each gets the three web tiles and that one - only where its tools are
still as KOLONİ gave them; a list the user changed stays. Each is found by its own name, also as
"Coder (built-in)" (0174). Going back takes off what was given, where nothing else was changed
since - also off a role on which the user had ticked exactly those before, which cannot be told
apart from one given them here.

Revision ID: 0261
Revises: 0260
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0261"
# (Written on the k-rol-native branch: re-chain after main's newest at its merge.)
down_revision = "0260"
branch_labels = None
depends_on = None

# As they were when this was written: a migration does not follow later code.
WEB = ["web_search", "http_request", "read_page"]
GIVEN = [*WEB, "spawn_agent"]
_FILES = ["list_dir", "read_file", "search", "view_image", "write_file", "edit_file"]
_AFTER = [
    *("browser_open", "browser_screenshot", "browser_click", "browser_type", "browser_key"),
    *("browser_scroll", "browser_read", "browser_console"),
    *("computer_windows", "computer_look", "computer_read", "computer_press", "computer_type"),
    *("computer_keys", "computer_scroll", "computer_window", "computer_open"),
    "spawn_agent",
]
_TALK = ["ask_user", "message_agent", "post_note", "read_notes", "remember", "recall"]
_PLAIN = [*_FILES, "run_command", *_TALK]
_OPENS = [*_FILES, "run_command", "spawn_agent", *_TALK]
_OPS = [*_FILES, "run_command", "web_search", "spawn_agent", *_TALK]
TOOLS = {
    "Coder": [*_FILES, "diagram_image", "run_command", *_AFTER, *_TALK],
    "Debugger": [*_FILES, "run_command", *_AFTER, *_TALK],
    "Refactorer": _PLAIN,
    "Data analyst": [*_FILES, "show", "run_command", *_TALK],
    "DevOps": _OPS,
    "Performance engineer": _PLAIN,
    "Database engineer": _PLAIN,
    "Dependency keeper": [*_FILES, "run_command", "web_search", "read_page", *_TALK],
    "Data engineer": _OPENS,
    "ML engineer": _OPENS,
    "MLOps engineer": _OPS,
}
_NAMED = re.compile(rf"({'|'.join(TOOLS)})(?: \(built-in(?: \d+)?\))?")


def _roles(had: list[str], change) -> None:
    db = op.get_bind()
    rows = db.execute(sa.text("SELECT id, name, tools FROM roles WHERE builtin")).all()
    for id_, name, held in rows:
        tools = json.loads(held) if isinstance(held, str) else held
        named = _NAMED.fullmatch(name)
        if named and tools and {*tools} == {*TOOLS[named[1]], *had}:
            db.execute(
                sa.text("UPDATE roles SET tools = :tools WHERE id = :id"),
                {"tools": json.dumps(change(tools, TOOLS[named[1]])), "id": id_},
            )


def upgrade() -> None:
    def given(tools: list, _came: list) -> list:
        others = [one for one in tools if one not in WEB]
        at = others.index("run_command") + 1
        came = GIVEN if "spawn_agent" not in tools else WEB
        return [*others[:at], *came, *others[at:]]

    _roles([], given)


def downgrade() -> None:
    _roles(GIVEN, lambda tools, came: [one for one in tools if one in came])
