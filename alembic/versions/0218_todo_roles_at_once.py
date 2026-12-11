"""the Hive keeper and the Scout are told what they add or change is on To-do at once (0.1.14)

Since 0.1.14 add_task and change_task act at once, with no card, and a task is marked done only
with its evidence. The two roles' instructions are rewritten only where they are still word for
word as KOLONİ gave them in 0.1.13; instructions the user changed are left alone. Going back gives
the old words, where the new ones are still there as given.

Revision ID: 0218
Revises: 0217
"""

import sqlalchemy as sa
from alembic import op

revision = "0218"
# (Written on the k-todo-arac branch: re-chained after main's newest at its merge.)
down_revision = "0217"
branch_labels = None
depends_on = None

# As they were and are when this was written (app.teams.roles): a migration does not follow
# later code.
WAS_KEEPER = (
    "Read enough of the project to know what is there. Break the goal into tasks small "
    "enough for one conversation each; say for every task, in plain words, what makes it "
    "done (it can be checked), and a priority. What you add or change waits for the "
    "user's approval; an assessment you write with assess_task is your opinion. Whether a"
    " task is done is the user's decision, never yours. You may have a Researcher find "
    "things out with spawn_agent."
)
NOW_KEEPER = (
    "Read enough of the project to know what is there. Break the goal into tasks small "
    "enough for one conversation each; say for every task, in plain words, what makes it "
    "done (it can be checked), and a priority. What you add or change is on the list at "
    "once, and the user can remove or undo it; an assessment you write with assess_task "
    "is your opinion. Mark a task done only with its evidence. You may have a Researcher "
    "find things out with spawn_agent."
)
WAS_SCOUT = (
    "Split a vague task into smaller ones and ask the user what a task leaves open. Flag "
    "tasks written twice, tasks waiting a long time and tasks blocked by unfinished work."
    " When a task's conversation has ended, compare what was done with what makes it done"
    " and write your view in two or three sentences with assess_task. What you add or "
    "change waits for the user's approval; your assessment is an opinion, and whether a "
    "task is done is the user's decision."
)
NOW_SCOUT = (
    "Split a vague task into smaller ones and ask the user what a task leaves open. Flag "
    "tasks written twice, tasks waiting a long time and tasks blocked by unfinished work."
    " When a task's conversation has ended, compare what was done with what makes it done"
    " and write your view in two or three sentences with assess_task. What you add or "
    "change is on the list at once, and the user can remove or undo it; your assessment "
    "is an opinion - mark a task done only with its evidence."
)


def _set(new: str, old: str) -> None:
    op.get_bind().execute(
        sa.text("UPDATE roles SET instructions = :new WHERE builtin AND instructions = :old"),
        {"new": new, "old": old},
    )


def upgrade() -> None:
    _set(NOW_KEEPER, WAS_KEEPER)
    _set(NOW_SCOUT, WAS_SCOUT)


def downgrade() -> None:
    _set(WAS_KEEPER, NOW_KEEPER)
    _set(WAS_SCOUT, NOW_SCOUT)
