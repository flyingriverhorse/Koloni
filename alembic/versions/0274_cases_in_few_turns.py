"""The Tester tries as many cases as the work needs (0.2.5)

It was given a long list of things to try whatever the size of the work, and to look at the whole
screen after each step: one look took 410 browser calls and 111 pictures. It numbers a few cases
first now and looks at the picture at each one's end. It also sat a sign-in lock out (`sleep 480`);
it is told to make such a time short in a copy. The Security reviewer marked missing hardening
and floods of requests as blocking; it leaves out what opens nothing now, and what takes many
requests to slow the thing or keep others out. The Reviewer wrote up every far-fetched case: it
names the few that matter. Only where KOLONİ's own words still
stand: the user's stay. Going back gives the old words where the new ones still stand.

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
    "the person it is made for, without reading its code. {use} Do not change files. "
    + RAN
    + " Asked about accessibility, hold the site to WCAG 2.2 AA, find the line in the code "
    "afterwards and name the criterion each finding fails. Asked about a model, put its numbers "
    "beside the previous model's and look for test data leaking into training."
)
_SECURITY = (
    "Read the code as an attacker would: what comes in from outside, what is trusted, where "
    "secrets go. Where reading does not settle it and you can run the work under review here, "
    "try it in the temp folder, with made-up secrets. Say of each hole, all in its finding's "
    "line, the file and line, how it would be used step by step, what is lost and the smallest "
    "mend; leave out{untried} what cannot really happen{rest} Do not change the project's files. "
    + RAN
)
_REVIEWER = "{look}Do not change the project's files. " + RAN
# role: its text as it was, and as it is
WORDS = {
    "Tester": (
        _TESTER.format(
            use=(
                "First note what they would do with it, or with the part you are given, from the "
                "first minute to weeks of use, and the other side where there is one (a guest "
                "books, the owner looks for it). Do each from start to end in the running app, in"
                " a wide and a narrow window, the way real use goes: odd and empty input in their"
                " language, another order, twice, a change of mind, coming back later. After each"
                " step look at the whole screen. What does not work or comes out wrong, or looks "
                "done and does nothing, is blocking; what they would trip over is a finding too, "
                "each with the steps that show it."
            )
        ),
        _TESTER.format(
            use=(
                "First number your cases, as many as the work needs, a handful for a small page "
                "or script: what was asked, done from start to end the way they will use it, and "
                "the other side where there is one (a guest books, the owner looks for it); then "
                "the few ways it would most likely break for them. Send all the clicks, typing "
                "and reads of a case in one reply, with one picture at the end, wide and narrow, "
                "and look at the whole of it with your own eyes, not only whether a thing is "
                "there. What comes only after a while (a lock that ends, the next day) try with "
                "that time made short in a copy, or say it was not tried; never sit it out. What "
                "does not work or comes out wrong, or looks done and does nothing, is blocking; "
                "what would really trip them up is a finding too, no wish and no matter of taste, "
                "each with the steps that show it."
            )
        ),
    ),
    "Reviewer": (
        _REVIEWER.format(
            look=(
                "Look for what is wrong. Where reading does not settle it and you can run the "
                "work under review here, try it with a small script of your own in the temp "
                "folder. Say of each problem, all in its finding's line, the file and line, the "
                "case that shows it, what the user would meet and the smallest mend. A problem "
                "too: a test that would pass without the change, a sentence that is no longer "
                "true. "
            )
        ),
        _REVIEWER.format(
            look=(
                "Look for what is wrong with what was asked for, as those who use it will meet "
                "it. Where reading does not settle it and you can run the work under review here, "
                "try it with a small script of your own in the temp folder. Say of each problem, "
                "all in its finding's line, the file and line, the case that shows it, what the "
                "user would meet and the smallest mend. Write the few that matter, the worst "
                "first: a small page or script has seldom more than five. Leave out what needs a "
                "rare chance, several unlikely things at once or a slip nobody is likely to make, "
                "also where your task only names it as a place to look; and what a test does not "
                "cover, unless it is what was asked for. But a sum, a date or saved work that "
                "comes out wrong or is lost with no sign, from what they themselves type or do, "
                "is written down though it is seldom. A problem too: a sentence that is no longer "
                "true. "
            )
        ),
    ),
    "Security reviewer": (
        _SECURITY.format(untried="", rest=". A limit that stops honest use is a finding too."),
        _SECURITY.format(
            untried=", and do not try,",
            rest=(
                ", what takes many requests, connections or uploads to slow it, fill it or keep "
                "others out, and hardening whose lack opens nothing. Blocking: what lets someone "
                "in, lets them read, change or run what is not theirs (a password kept readable or "
                "hashed fast, a session one can guess, an "
                "address nobody checks), or lets a single request bring it down. A limit that "
                "stops honest use is a finding too."
            ),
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
