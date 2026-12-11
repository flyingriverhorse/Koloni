"""The lines of Your preferences added by themselves, marked with the preferences (0.1.13)

`user_preferences` gets `unconfirmed`: the lines (as `memory.text_key` compares them) that
suggest_preference added with no click of the user's. What decides whether a command may run, or
answers for the user, leaves them out until the user's Keep as mine. The mark lives with the line,
not with the record it came from, so deleting the project the wish was said in confirms nothing.

Lines of before: one whose suggestion record says it was added alone (`noted_by.did` "added", or
one of before `did` was kept, with the chat line its Undo stands on) and that the preferences still
hold is marked; every other line was typed or clicked, and is the user's.

Going back drops the column: every line is read as the user's again, as before.

Revision ID: 0216
Revises: 0215
"""

import json

import sqlalchemy as sa
from alembic import op

revision = "0216"
# (Written on the k-hafiza-kapsam branch: re-chain after main's newest at its merge.)
down_revision = "0215"
branch_labels = None
depends_on = None


def _key(text: str) -> str:
    """`memory.text_key` as it was written here: one line, case, spacing and end marks aside."""
    line = " ".join("".join(ch if ch.isprintable() else " " for ch in text).split()).casefold()
    return line.rstrip(" .!?;:,…") or line


def _alone(noted_by: str | None) -> bool:
    """Whether a kept suggestion was added with no click (`preference_words._alone` of before)."""
    try:
        by = json.loads(noted_by or "null") or {}
    except ValueError:
        return False
    return isinstance(by, dict) and (
        by.get("did") == "added" or (by.get("did") is None and bool(by.get("line_id")))
    )


def upgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.add_column(sa.Column("unconfirmed", sa.JSON(), nullable=True))
    conn = op.get_bind()
    row = conn.execute(sa.text("SELECT text FROM user_preferences WHERE id = 1")).first()
    if row is None or not row[0]:
        return
    held = {_key(one) for one in row[0].splitlines()}
    found = conn.execute(
        sa.text(
            "SELECT text, noted_by FROM memories WHERE tier = 'preference' "
            "AND status = 'superseded' AND decided_how = 'added'"
        )
    )
    marked = sorted({_key(text) for text, by in found if _alone(by) and _key(text) in held})
    if marked:
        conn.execute(
            sa.text("UPDATE user_preferences SET unconfirmed = :marked WHERE id = 1"),
            {"marked": json.dumps(marked)},
        )


def downgrade() -> None:
    with op.batch_alter_table("user_preferences") as batch:
        batch.drop_column("unconfirmed")
