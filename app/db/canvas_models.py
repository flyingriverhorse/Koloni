"""The table of what the Orchestrator and the user put on a chat's Canvas (`app.canvas`).
`app.db` imports this module, as it does `git_models`."""

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, now


class CanvasRevision(Base):
    """The drawn things of a chat's Canvas as one change left them: the newest row is what stands.
    `things`: each by its id, in the order they came. `back_to`: an Undo's or Redo's row, and the
    change whose things it put back (0: the empty Canvas); None: a change of its own.
    shortcut: each row keeps all of it; keep only what changed if the database grows by it."""

    __tablename__ = "canvas_revisions"
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    by: Mapped[str] = mapped_column(String(8))  # model | user | koloni (`canvas_tool.forget_steps`)
    things: Mapped[dict[str, dict]] = mapped_column(JSON)
    back_to: Mapped[int | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
