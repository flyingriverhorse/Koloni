"""No Gemini voice, and which answer was said aloud (0.2.2)

Answers are read aloud on this computer: the Gemini key given for reading, and its model, voice
and manner, are deleted from `flags` - the key's bytes zeroed, not left in a free page.
`questions.by_voice`: a speech model wrote the answer down (the push question says so).

Going back brings nothing of Gemini's again: the key is given once more.

Revision ID: 0246
Revises: 0244
"""

import sqlalchemy as sa
from alembic import op

revision = "0246"
# (Written on the k-yerel-ses branch: re-chain after main's newest at its merge.)
down_revision = "0244"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("PRAGMA secure_delete=ON")
    op.execute(
        "DELETE FROM flags WHERE name IN "
        "('gemini_key', 'gemini_model', 'gemini_voice', 'gemini_style')"
    )
    op.add_column(
        "questions", sa.Column("by_voice", sa.Boolean(), server_default=sa.false(), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("questions", "by_voice")
