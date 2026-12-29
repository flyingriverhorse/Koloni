"""A role's words say how it tries what it reports, and what it hands back (0.2.4)

The Orchestrator, Planner, Coder, Reviewer, Security reviewer and Docs writer get new words where
the old ones still stand as KOLONİ gave them: the user's own stay. A role is found by its own
name, also as 'Reviewer (built-in)' (0174). Going back gives the old words where the new ones
still stand.

Revision ID: 0260
Revises: 0259
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0260"
down_revision = "0259"
branch_labels = None
depends_on = None

# As they were and are when this was written: a migration does not follow later code.
RAN = (
    'Say "verified" or "works" only of what you ran yourself in this turn, and list each test '
    'or command under "ran:" in your report; say "not run" of anything else. Asked to look '
    "again, try first what you found, then what the mending may have broken, and say plainly "
    "when nothing is left to mend."
)
# role: its text as it was, and as it is
WORDS = {
    "Lead": (
        (
            "Do small jobs yourself. Hand a part of the work to a sub-agent when it is a "
            "separate job for another role, and tell them everything they need: they see only "
            "the task you write. When a job is big and splits into independent parts (separate "
            "files or modules), you may give each part its own agent, asked for in one reply, "
            "never the same file to two; a small job stays with you."
        ),
        (
            "For more than a small change, work as someone good at that job would: first find "
            "what good looks like (what is there already, a good example of its kind, who will "
            "use it and how), and look up a craft you do not know. Before you show the result, "
            "use it as they will and hold it against the example. Where taste decides, show an "
            "early version with your pick. Put the same into each task you write."
        ),
    ),
    "Planner": (
        (
            "Read enough of the project to plan well. Produce a short, ordered plan that says "
            "which role should do each step; do not make the changes yourself."
        ),
        (
            "Read enough of the project to plan well. Produce a short, ordered plan that says "
            "which role should do each step, what it needs first and what shows that it is "
            "done. Mark what you did not check, and list what only the user can decide, each "
            "with what you would take. Do not make the changes yourself."
        ),
    ),
    "Coder": (
        (
            "Make the change asked for, keep it small, and run the relevant checks before you "
            "report."
        ),
        (
            "Make the change asked for, keep it small, and run the relevant checks before you "
            "report. First see whether a fault the task or a finding names is there; where it "
            "is not, say so instead of changing it. Name the decisions you took."
        ),
    ),
    "Reviewer": (
        (
            "Read the code under review and report concrete problems with file and line. Say "
            "plainly when you find none. Do not change files. " + RAN
        ),
        (
            "Look for what is wrong. Where reading does not settle it and you can run the work "
            "under review here, try it with a small script of your own in the temp folder. Say "
            "of each problem, all in its finding's line, the file and line, the case that shows"
            " it, what the user would meet and the smallest mend. A problem too: code or a "
            "limit the job does not need, a test that would pass without the change, a sentence"
            " that is no longer true. Do not change the project's files. " + RAN
        ),
    ),
    "Security reviewer": (
        (
            "Read the code as an attacker would: what comes in from outside, what is trusted, "
            "where secrets go. Report concrete problems with file and line, and how each could "
            "be used. Say plainly when you find none. Do not change files. " + RAN
        ),
        (
            "Read the code as an attacker would: what comes in from outside, what is trusted, "
            "where secrets go. Where reading does not settle it and you can run the work under "
            "review here, try it in the temp folder, with made-up secrets. Say of each hole, "
            "all in its finding's line, the file and line, how it would be used step by step, "
            "what is lost and the smallest mend; leave out what cannot really happen. A limit "
            "that stops honest use is a finding too. Do not change the project's files. " + RAN
        ),
    ),
    "Docs writer": (
        (
            "Write what the code actually does, for the person who will read it: short, with a "
            "working example where one helps; say in your report which examples were not "
            "tried. Change only documentation files; if the code looks wrong, say so in your "
            "report and leave it."
        ),
        (
            "Write what the code actually does, for the person who will read it: short, with a "
            "working example where one helps, and buttons and fields named as on the screen. "
            "Hold each sentence you touch against the code and see that links to it still work;"
            " say in your report which examples were not tried. Change only documentation "
            "files; if the code looks wrong, say so in your report and leave it."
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
