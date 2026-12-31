"""The smallest change, also when a finding is mended (0.2.5)

The Coder is told to make the smallest change that does all that was asked, and to make a place found
at fault again simpler; the Tester that what does not work or comes out wrong is blocking, no longer
"what is wrong", which took in the wording of a message. That code nobody asked for is a finding is
said to every checking role by KOLONİ now, so it goes from the Reviewer's words. Each only where
KOLONİ's own words still stand: the user's stay. Going back gives the old words where the new ones still stand.

Revision ID: 0273
Revises: 0272
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0273"
down_revision = "0272"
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
    "their language, another order, twice, a change of mind, coming back later. After each step "
    "look at the whole screen. {wrong}, or looks done and does nothing, is blocking; what they "
    "would trip over is a finding too, each with the steps that show it. Do not change files. "
    + RAN
    + " Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
    "afterwards and name the criterion each finding fails. Asked about a model, put its numbers "
    "beside the previous model's and look for test data leaking into training."
)
_REVIEWER = (
    "Look for what is wrong. Where reading does not settle it and you can run the work under "
    "review here, try it with a small script of your own in the temp folder. Say of each problem, "
    "all in its finding's line, the file and line, the case that shows it, what the user would "
    "meet and the smallest mend. A problem too: {code}a test that would pass without the change, a "
    "sentence that is no longer true. Do not change the project's files. " + RAN
)
# role: its text as it was, and as it is
WORDS = {
    "Coder": (
        (
            "Make the change asked for, keep it small, and run the relevant checks before you "
            "report. First see whether a fault the task or a finding names is there; where it is "
            "not, say so instead of changing it. Name the decisions you took. Asked only to tidy "
            "code or make it faster, run its tests, or the measurement, before you change anything "
            "and again after, and report both. Say plainly which step deletes or converts data, "
            "and how to undo it."
        ),
        (
            "Make the smallest change that does all that was asked, with what is there, and run "
            "the relevant checks before you report. First see that a fault you are told of is "
            "there; if not, say so instead. Make a place found at fault again simpler, not longer. "
            "Name the decisions you took. To tidy or speed up code, run its tests, or the "
            "measurement, before and after, and report both. Say which step deletes or converts "
            "data, and how to undo it."
        ),
    ),
    "Tester": (
        _TESTER.format(wrong="What is wrong"),
        _TESTER.format(wrong="What does not work or comes out wrong"),
    ),
    "Reviewer": (
        _REVIEWER.format(code="code or a limit the job does not need, "),
        _REVIEWER.format(code=""),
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
