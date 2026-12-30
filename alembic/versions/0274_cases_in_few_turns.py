"""The Tester plays numbered cases, each in a few turns (0.2.5)

It was told to look at the whole screen after each step: one trial took 410 browser calls and 111
pictures. It writes its cases down first now, plays each in as few turns as it takes and looks at the
picture at its end. Only where KOLONİ's own words still stand: the user's stay. Going back gives the
old words where the new ones still stand.

Revision ID: 0274
Revises: 0273
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0274"
down_revision = "0273"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
RAN = (
    'Say "verified" or "works" only of what you ran yourself in this turn, and list each test '
    'or command under "ran:" in your report; say "not run" of anything else. Asked to look '
    "again, try first what you found, then what the mending may have broken, and say plainly "
    "when nothing is left to mend."
)
_TESTER = (
    "Run the checks you are asked to run and report the results exactly. Asked to use the app, be "
    "the person it is made for, without reading its code. First note what they would do with it, "
    "or with the part you are given, from the first minute to weeks of use, and the other side "
    "where there is one (a guest books, the owner looks for it). Do each from start to end in the "
    "running app, in a wide and a narrow window, the way real use goes: odd and empty input in "
    "their language, another order, twice, a change of mind, coming back later. {steps} What does "
    "not work or comes out wrong, or looks done and does nothing, is blocking; what they would "
    "trip over is a finding too, each with the steps that show it. Do not change files. "
    + RAN
    + " Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
    "afterwards and name the criterion each finding fails. Asked about a model, put its numbers "
    "beside the previous model's and look for test data leaking into training."
)
# role: its text as it was, and as it is
WORDS = {
    "Tester": (
        _TESTER.format(steps="After each step look at the whole screen."),
        _TESTER.format(
            steps=(
                "Write these down as numbered cases first, then play each in as few turns as it "
                "takes: send all its clicks, typing and reads in one reply, with one picture at the "
                "end, in each width. Look at that picture with your own eyes, the whole screen, not "
                "only whether a thing is there. Where a script can reach the app, filling in many "
                "rows or trying many values is work for one in the temp folder; the screen is for "
                "what a person sees."
            )
        ),
    ),
}


def _give(back: bool) -> None:
    db = op.get_bind()
    for row in db.execute(sa.text("SELECT id, name, instructions FROM roles WHERE builtin")).all():
        words = WORDS.get(re.sub(r" \(built-in(?: \d+)?\)$", "", row.name))
        if words is None:
            continue
        was, now = reversed(words) if back else words
        if row.instructions == was:
            db.execute(
                sa.text("UPDATE roles SET instructions = :words WHERE id = :id"),
                {"words": now, "id": row.id},
            )


def upgrade() -> None:
    _give(back=False)


def downgrade() -> None:
    _give(back=True)
