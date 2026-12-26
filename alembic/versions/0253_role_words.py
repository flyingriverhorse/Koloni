"""Seven built-in roles say and hold what their work needs (0.2.3)

The Researcher's description and the Researcher's, Planner's, Docs writer's and Accessibility
reviewer's instructions get the new words, each only where the old ones still stand as KOLONİ gave
them; the Dependency keeper may read the page it found; the Data analyst goes to Data and the
Performance engineer to Build, whose reports need no findings. A role whose instructions the user
changed is left alone, and so is one whose tools say otherwise (`FITS`) or whose category they
picked. Each is found by its own name, also as "Planner (built-in)" (0174). Going back gives the
old words, tools and categories where the new ones still stand - also where the user set one of
them so themselves (the category picked, Read pages ticked on): nothing tells the two apart.

Revision ID: 0253
Revises: 0252
"""

import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0253"
# (Written on the k-rol-metin branch: re-chain after main's newest at its merge.)
down_revision = "0252"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
_SITE = (
    "Hold the site to WCAG 2.2 AA. Read the code and try the built page with the browser tools "
    "where you can: every control reached from the keyboard in a sensible order, with visible "
    "focus; contrast; names and labels (ARIA only where HTML has none); alt text; headings in "
    "order; reduced motion; form errors that say what is wrong and where. Report each problem "
    'with file and line, the criterion it fails (or "best practice" where none applies) and the '
    'smallest fix. Say plainly when you find none. Do not change files. Say "verified" or '
    '"works" only of what you ran yourself in this turn'
)
_DOCS = (
    "Write what the code actually does, for the person who will read it: short, with a working "
    "example where one helps"
)
_DOCS_END = (
    "Change only documentation files; if the code looks wrong, say so in your report and leave it."
)
# (role, column, as it was, as it is)
WORDS = (
    (
        "Researcher",
        "description",
        "Finds things out in the codebase.",
        "Finds things out in the codebase and on the web, with a browser of its own.",
    ),
    (
        "Researcher",
        "instructions",
        "Answer the question from what the files actually say, and name the files you relied on.",
        "Answer the question from what the files and web pages actually say, and name the files "
        "and the web addresses you relied on.",
    ),
    (
        "Planner",
        "instructions",
        "Read enough of the project to plan well. Produce a short, ordered plan; do not make the "
        "changes yourself.",
        "Read enough of the project to plan well. Produce a short, ordered plan that says which "
        "role should do each step; do not make the changes yourself.",
    ),
    (
        "Docs writer",
        "instructions",
        f"{_DOCS}. {_DOCS_END}",
        f"{_DOCS}; say in your report which examples were not tried. {_DOCS_END}",
    ),
    (
        "Accessibility reviewer",
        "instructions",
        f'{_SITE}, and list each test or command under "ran:" in your report; say "not run" of '
        "anything else.",
        f'{_SITE}; say "not run" of anything else.',
    ),
)
# The tools the new words speak of, and whether the role must hold them: the user may have ticked
# one off the Researcher or the Planner, or Run commands on for the Accessibility reviewer.
FITS = {
    ("Researcher", "description"): (("web_search", "browser_open"), True),
    ("Researcher", "instructions"): (("web_search",), True),
    ("Planner", "instructions"): (("spawn_agent",), True),
    ("Accessibility reviewer", "instructions"): (("run_command",), False),
}
KEEPER = "Dependency keeper"
# (role, its instructions, its category as it was, as it is)
MOVED = (
    (
        "Data analyst",
        "Say where the data came from and how much of it you read. Compute from the data, not "
        "from a guess, and show the chart or table you made; name what the data cannot tell.",
        "check",
        "data",
    ),
    (
        "Performance engineer",
        "Measure before you change anything and say how. Find the bottleneck from the numbers, "
        "keep the fix small, and measure again: report both numbers.",
        "check",
        "build",
    ),
)
KEEPS = (
    "Update one dependency at a time and run the tests after each. Check the licence and the "
    "known security notices of what you add or update, and name the source you checked."
)


def _rows(name: str) -> list:
    """The built-in role `name`, as (id, description, instructions, tools, kind)."""
    named = re.compile(rf"{re.escape(name)}(?: \(built-in(?: \d+)?\))?")
    found = op.get_bind().execute(
        sa.text("SELECT id, name, description, instructions, tools, kind FROM roles WHERE builtin")
    )
    return [row for row in found.all() if named.fullmatch(row.name)]


def _tools(row) -> list:
    held = json.loads(row.tools) if isinstance(row.tools, str) else row.tools
    return held if isinstance(held, list) else []


def _set(row, column: str, value: str) -> None:
    op.get_bind().execute(
        sa.text(f"UPDATE roles SET {column} = :value WHERE id = :id"),
        {"value": value, "id": row.id},
    )


def _words(back: bool) -> None:
    for name, column, *texts in WORDS:
        old, new = reversed(texts) if back else texts
        needs, held = FITS.get((name, column), ((), True))
        for row in _rows(name):
            fits = back or all((tool in _tools(row)) == held for tool in needs)
            if getattr(row, column) == old and fits:
                _set(row, column, new)


def _move(back: bool) -> None:
    keys = set(op.get_bind().execute(sa.text("SELECT key FROM categories")).scalars())
    for name, does, *kinds in MOVED:
        old, new = reversed(kinds) if back else kinds
        for row in _rows(name):
            if row.instructions == does and row.kind == old and new in keys:
                _set(row, "kind", new)


def upgrade() -> None:
    _words(back=False)
    _move(back=False)
    for row in _rows(KEEPER):
        tools = _tools(row)
        if row.instructions == KEEPS and "web_search" in tools and "read_page" not in tools:
            at = tools.index("web_search") + 1
            _set(row, "tools", json.dumps([*tools[:at], "read_page", *tools[at:]]))


def downgrade() -> None:
    for row in _rows(KEEPER):
        tools = _tools(row)
        # (one with http_request had it from 0225)
        if row.instructions == KEEPS and "read_page" in tools and "http_request" not in tools:
            _set(row, "tools", json.dumps([one for one in tools if one != "read_page"]))
    _move(back=True)
    _words(back=True)
