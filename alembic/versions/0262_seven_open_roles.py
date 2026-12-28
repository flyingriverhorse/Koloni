"""The Coder, Tester, Researcher and ML engineer take over what the narrower roles knew (0.2.4)

Each gets a sentence or two after its instructions, and all but the Tester a new description; the
Coder gets the Show files tile. DevOps and the MLOps engineer are no longer told of the Dependency
keeper. Only where KOLONİ's own words, or the Coder's own tools, still stand: the user's stay. A role
is found by its own name, also as "Coder (built-in)" (0174). Going back puts the old ones back where
the new ones still stand - also on a Coder whose user had ticked just that tile, which cannot be told
apart from one given it here.

Revision ID: 0262
Revises: 0261
"""

import hashlib
import json
import re

import sqlalchemy as sa
from alembic import op

revision = "0262"
down_revision = "0261"
branch_labels = None
depends_on = None

# What each role has come with, as `_mark` shortens it: some hold an older wording that no migration
# renewed (the Hive keeper's before 23 Nov 2026), and that is KOLONİ's own too.
SHIPPED = {
    "Coder": "4d9172208d 8828a7b37e",
    "Tester": "dce3318ca8",
    "Researcher": "2c06ccef9e",
    "DevOps": "906531d132 8935e7f451 a3bdabc471",
    "ML engineer": "f4b4b9cd8a",
    "MLOps engineer": "e6568f3818 fec4b99634 fbc359eb5b",
}
# As they were and are when this was written: a migration does not follow later code.
# role: its description as it was, and as it is
SAYS = {
    "Coder": (
        "Writes and changes code.",
        "Does any piece of work you hand it, start to end: code first, also documents, "
        "translations, decks, designs, data, CI and dependencies.",
    ),
    "Researcher": (
        "Finds things out in the codebase and on the web, with a browser of its own.",
        "Finds things out in the project and on the web, and works out a plan or a design with its "
        "options.",
    ),
    "ML engineer": (
        "Writes training and evaluation code, feature extraction and model packaging.",
        "Works on machine learning: data, features, training, experiments, evaluation, packaging.",
    ),
}
# role: what comes after its instructions
MORE = {
    "Coder": (
        " Asked only to tidy code or make it faster, run its tests, or the measurement, before you "
        "change anything and again after, and report both. Say plainly which step deletes or "
        "converts data, and how to undo it. In a translation or another text, names, placeholders "
        "and the project's own terms stay the same."
    ),
    "Tester": (
        " Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
        "afterwards and name the criterion each finding fails. Asked about a model, put its "
        "numbers beside the previous model's and look for test data leaking into training."
    ),
    "Researcher": (
        " Where there is a choice, lay out the options with what each costs and risks, and say "
        "which you would take."
    ),
    "ML engineer": (
        " Compare with a simple baseline, look for test data leaking into training, put the "
        "numbers beside the previous model's and say what the results cannot show."
    ),
}
KEEPER = "a Security reviewer or Dependency keeper look", "a Security reviewer look"


def _mark(column: str, value: str) -> str:
    """A value a role came with, shortened; its tools by name, whatever their order."""
    if column == "tools":
        value = " ".join(sorted(json.loads(value)))
    return hashlib.sha256(f"{column} {value}".encode()).hexdigest()[:10]


def _came(name: str, column: str, value: str) -> bool:
    return _mark(column, value) in SHIPPED.get(name, "").split()


def _roles() -> list[tuple[str, sa.RowMapping]]:
    """The built-in roles, each with the name KOLONİ gave it."""
    rows = op.get_bind().execute(sa.text("SELECT * FROM roles WHERE builtin")).mappings()
    return [(re.sub(r" \(built-in(?: \d+)?\)$", "", row["name"]), row) for row in rows.all()]


def _set(row: sa.RowMapping, column: str, value) -> None:
    op.get_bind().execute(
        sa.text(f"UPDATE roles SET {column} = :value WHERE id = :id"),
        {"value": value, "id": row["id"]},
    )


def upgrade() -> None:
    for name, row in _roles():
        was, now = SAYS.get(name, ("", ""))
        if was and row["description"] == was:
            _set(row, "description", now)
        words = row["instructions"]
        if _came(name, "instructions", words):
            _set(row, "instructions", words.replace(*KEEPER) + MORE.get(name, ""))
        if name == "Coder" and _came(name, "tools", row["tools"]):
            tools = json.loads(row["tools"])
            at = tools.index("edit_file") + 1
            _set(row, "tools", json.dumps([*tools[:at], "show", *tools[at:]]))


def downgrade() -> None:
    for name, row in _roles():
        was, now = SAYS.get(name, ("", ""))
        if was and row["description"] == now:
            _set(row, "description", was)
        words = row["instructions"].removesuffix(MORE.get(name, ""))
        if name in ("DevOps", "MLOps engineer"):
            words = words.replace(*reversed(KEEPER))
        if words != row["instructions"] and _came(name, "instructions", words):
            _set(row, "instructions", words)
        if name == "Coder":
            tools = json.dumps([one for one in json.loads(row["tools"]) if one != "show"])
            if _came(name, "tools", tools):
                _set(row, "tools", tools)
