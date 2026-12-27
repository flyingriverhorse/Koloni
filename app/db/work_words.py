"""The user's words sent into an approved plan's work (Send now): told from the work's own message
in one place, for every reader of whose words a turn holds."""

from sqlalchemy import ColumnElement, and_, literal_column, select
from sqlalchemy.orm import aliased

from app.db.models import Message, Run


def sent_into_work() -> ColumnElement[bool]:
    """Which messages are such words, as a condition on `Message` joined to its `Run`: those the
    page sent (`Message.typed`) into a turn the user's click started, after its first one - the
    work's own, which holds the plan, a model's words, and never counts here. Read what this finds
    by its `typed`, never by its `content`. (That turn is never `Run.by_user`; Change and redo's,
    a click's too, takes no word: `takes_word`.)"""
    first = aliased(Message, name="first_message")
    opens = (
        select(first.id)
        .where(first.run_id == Run.id, first.role == "user")
        .order_by(first.created_at, literal_column("first_message.rowid"))
        .limit(1)
        .correlate(Run)
        .scalar_subquery()
    )
    return and_(
        Run.users_click.is_(True),
        Message.role == "user",
        Message.agent_id.is_(None),
        Message.typed.is_not(None),
        Message.id != opens,
    )
