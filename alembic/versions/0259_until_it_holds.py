"""What a checking role found is looked at again until it holds (0.2.4)

The five checking roles are told how to look again after their findings were mended, and the Tester
to try an app from start to end as the person it is made for. Each gets the new words only where
the old ones still stand as KOLONİ gave them: the user's own stay. A role is found by its own name,
also as "Tester (built-in)" (0174); a Tester whose browser was taken away keeps its shorter text and
gets the first sentence alone. Going back gives the old words where the new ones still stand.

Revision ID: 0259
Revises: 0258
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0259"
down_revision = "0258"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
AGAIN = (
    "Asked to look again, try first what you found, then what the mending may have broken, and "
    "say plainly when nothing is left to mend."
)
_CHECKS = "Run the checks you are asked to run and report the results exactly."
_USED = (
    "Asked to use the app, do it as a user would, without reading its code: try each thing "
    "that was asked for, in a wide and a narrow window, with empty and wrong input too."
)
_USES = (
    "Asked to use the app, be the person it is made for, without reading its code. First note "
    "what they would do with it, or with the part you are given, from the first minute to "
    "weeks of use, and the other side where there is one (a guest books, the owner looks for "
    "it). Do each from start to end in the running app, in a wide and a narrow window, the way "
    "real use goes: odd and empty input in their language, another order, twice, a change of "
    "mind, coming back later. After each step look at the whole screen. What is wrong, or "
    "looks done and does nothing, is blocking; what they would trip over is a finding too, "
    "each with the steps that show it."
)
_END = (
    'Do not change files. Say "verified" or "works" only of what you ran yourself in this '
    'turn, and list each test or command under "ran:" in your report; say "not run" of '
    "anything else."
)
# role: its texts, each as it was and as it is
WORDS = {
    "Tester": [
        (f"{_CHECKS} {_USED} {_END}", f"{_CHECKS} {_USES} {_END} {AGAIN}"),
        (f"{_CHECKS} {_END}", f"{_CHECKS} {_END} {AGAIN}"),
    ],
    **{
        name: [(was, f"{was} {AGAIN}")]
        for name, was in {
            "Reviewer": (
                "Read the code under review and report concrete problems with file and line. "
                'Say plainly when you find none. Do not change files. Say "verified" or '
                '"works" only of what you ran yourself in this turn, and list each test or '
                'command under "ran:" in your report; say "not run" of anything else.'
            ),
            "Security reviewer": (
                "Read the code as an attacker would: what comes in from outside, what is "
                "trusted, where secrets go. Report concrete problems with file and line, and "
                "how each could be used. Say plainly when you find none. Do not change files. "
                'Say "verified" or "works" only of what you ran yourself in this turn, and '
                'list each test or command under "ran:" in your report; say "not run" of '
                "anything else."
            ),
            "Model evaluator": (
                "Run the evaluation you are asked to run and compare each metric with the "
                "previous model's, both numbers side by side. Look for leakage between "
                "training and test data and for drift. Report the results exactly. Do not "
                'change files. Say "verified" or "works" only of what you ran yourself in this '
                'turn, and list each test or command under "ran:" in your report; say "not '
                'run" of anything else.'
            ),
            "Accessibility reviewer": (
                "Hold the site to WCAG 2.2 AA. Read the code and try the built page with the "
                "browser tools where you can: every control reached from the keyboard in a "
                "sensible order, with visible focus; contrast; names and labels (ARIA only "
                "where HTML has none); alt text; headings in order; reduced motion; form "
                "errors that say what is wrong and where. Report each problem with file and "
                'line, the criterion it fails (or "best practice" where none applies) and the '
                "smallest fix. Say plainly when you find none. Do not change files. Say "
                '"verified" or "works" only of what you ran yourself in this turn; say "not '
                'run" of anything else.'
            ),
        }.items()
    },
}


def _give(back: bool) -> None:
    db = op.get_bind()
    for row in db.execute(sa.text("SELECT id, name, instructions FROM roles WHERE builtin")).all():
        for old, new in WORDS.get(re.sub(r" \(built-in(?: \d+)?\)$", "", row.name), []):
            if row.instructions == (new if back else old):
                db.execute(
                    sa.text("UPDATE roles SET instructions = :words WHERE id = :id"),
                    {"words": old if back else new, "id": row.id},
                )


def upgrade() -> None:
    _give(back=False)


def downgrade() -> None:
    _give(back=True)
