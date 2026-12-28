"""The Tester says that it uses an app too, not only runs tests (0.2.4)

Its description and instructions get the new words, each only where the old ones still stand as
KOLONİ gave them and the role still has the browser: the user's own words, and a Tester whose
browser they took away, stay. It is found by its own name, also as "Tester (built-in)" (0174).
Going back gives the old words where the new ones still stand.

Revision ID: 0256
Revises: 0255
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0256"
# (Written on the k-sonuca-bak branch: re-chain after main's newest at its merge.)
down_revision = "0255"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
_CHECKS = "Run the checks you are asked to run and report the results exactly."
_END = (
    'Do not change files. Say "verified" or "works" only of what you ran yourself in this turn, '
    'and list each test or command under "ran:" in your report; say "not run" of anything else.'
)
# column: (as it was, as it is)
WORDS = {
    "description": (
        "Runs the tests and reports what passes and what fails.",
        "Runs the tests, or uses the app as a user would, and reports what passes and what fails.",
    ),
    "instructions": (
        f"{_CHECKS} {_END}",
        f"{_CHECKS} Asked to use the app, do it as a user would, without reading its code: try "
        "each thing that was asked for, in a wide and a narrow window, with empty and wrong input "
        f"too. {_END}",
    ),
}
_NAMED = re.compile(r"Tester(?: \(built-in(?: \d+)?\))?")


def _give(back: bool) -> None:
    db = op.get_bind()
    found = db.execute(
        sa.text("SELECT id, name, description, instructions, tools FROM roles WHERE builtin")
    ).all()
    for row in found:
        tools = json.loads(row.tools) if isinstance(row.tools, str) else row.tools
        if not _NAMED.fullmatch(row.name) or not (back or "browser_screenshot" in (tools or [])):
            continue
        for column, texts in WORDS.items():
            old, new = reversed(texts) if back else texts
            if getattr(row, column) == old:
                db.execute(
                    sa.text(f"UPDATE roles SET {column} = :new WHERE id = :id"),
                    {"new": new, "id": row.id},
                )


def upgrade() -> None:
    _give(back=False)


def downgrade() -> None:
    _give(back=True)
