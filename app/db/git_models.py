"""Source Control's table beside `app.db.models` (that file is at its size limit; `app.db` imports
this one, so `Base.metadata` - Alembic, the deletes that walk it - has it)."""

from datetime import datetime

from sqlalchemy import LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, new_id, now


class GitDiscard(Base):
    """A change the user threw away from Source Control (0.1.11), kept to bring it back: the
    file's bytes as they were (None: it was a deletion - bringing it back deletes the file
    again), its mode, and the sha256 of what the discard left there (None: no file; "pending"
    until the discard has looked) - it is brought back only over that. Written before the file
    is touched; gone once brought back, and the oldest of a project go as new ones come
    (`git.DISCARDS_KEPT`)."""

    __tablename__ = "git_discards"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(32), index=True)  # (gone with its project)
    path: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(10))  # changed | deleted | untracked
    content: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    mode: Mapped[int] = mapped_column(default=0)
    left: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
