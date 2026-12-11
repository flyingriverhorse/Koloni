"""the Hive keeper and the Scout are told what they add or change is on To-do at once (0.1.14)

Since 0.1.14 add_task and change_task act at once, with no card, and a task is marked done only
with its evidence. The two built-in roles' instructions - each found by its own name, also as
"Scout (built-in)" where a role of the user's took the name (0174) - are rewritten only where they
are still word for word as KOLONİ gave them in 0.1.13; instructions the user changed, and any
other role, are left alone. Going back gives the old words, where the new ones are still there.

Revision ID: 0219
Revises: 0217
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0219"
# (Written on the k-todo-arac branch: re-chained after main's newest at its merge - 0218 is
# another branch's.)
down_revision = "0217"
branch_labels = None
depends_on = None

# As they were and are when this was written (app.teams.roles): a migration does not follow
# later code.
KEEPER, SCOUT = "Hive keeper", "Scout"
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
    "once, and the user can remove the task or reopen it on To-do; an assessment you "
    "write with assess_task is your opinion. Mark a task done only with its evidence. You"
    " may have a Researcher find things out with spawn_agent."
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
    "change is on the list at once, and the user can remove the task or reopen it on "
    "To-do; your assessment is an opinion - mark a task done only with its evidence."
)


def _set(name: str, new: str, old: str) -> None:
    """The built-in role `name` - by its name exactly, or as 0174 renamed it ("Scout (built-in)",
    "Scout (built-in 2)"), no other - from `old` to `new`, where its words are still `old`."""
    bind = op.get_bind()
    named = re.compile(rf"{re.escape(name)}(?: \(built-in(?: \d+)?\))?")
    found = bind.execute(
        sa.text("SELECT id, name FROM roles WHERE builtin AND instructions = :old"), {"old": old}
    )
    for role_id, role_name in found.all():
        if named.fullmatch(role_name):
            bind.execute(
                sa.text("UPDATE roles SET instructions = :new WHERE id = :id"),
                {"new": new, "id": role_id},
            )


def upgrade() -> None:
    _set(KEEPER, NOW_KEEPER, WAS_KEEPER)
    _set(SCOUT, NOW_SCOUT, WAS_SCOUT)


def downgrade() -> None:
    _set(KEEPER, WAS_KEEPER, NOW_KEEPER)
    _set(SCOUT, WAS_SCOUT, NOW_SCOUT)
