"""Full auto's judge's tables. `app.db` imports this module, so `Base.metadata` - Alembic, the
deletes that walk it - has it."""

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, new_id, now

PICK = "pick"  # (`JudgedRead.action` of a pick with no card, on the Judge's word: before 0.2.1)


class JudgeAllowed(Base):
    """A line the user said on a card of Full auto's judge not to ask about again in a project:
    the command as it ran, its folder, and the digest of the agent's program it ran ("": none).
    One row per project, command, folder and digest."""

    __tablename__ = "judge_allowed"
    __table_args__ = (UniqueConstraint("project_id", "command", "cwd", "program_sha"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(String(32), index=True)  # (gone with its project)
    command: Mapped[str] = mapped_column(Text)
    cwd: Mapped[str] = mapped_column(Text)
    program_sha: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class JudgedRead(Base):
    """A read outside the project that Full auto's judge let through with no card (0.1.12): the
    agent's tool and the path where it really led, the judge's sentence (masked, cut) and the
    model that answered - a row of Decided for you (`app.nights.decisions`). Never a leave: the
    next read is judged again. Its `action` `PICK` is no read: a candidate a recipe's Judge picked
    with no card (rows before 0.2.1, still shown) - the candidate, KOLONİ's own sentence of the
    pick in `path` (the Checked row's), the Judge's sentence on its work, the model."""

    __tablename__ = "judged_reads"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    tool_call_id: Mapped[str | None] = mapped_column(String(32), default=None)
    action: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(String(300))
    model: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=now)
    # (0.1.13) A read at Full auto in a chat watched that was NOT read: why (`NOT_READ_WHY`'s key),
    # listed under "Not done this turn" before 0.2.1 - and when they said Leave or Allow on it.
    # None, None: a read the judge let through.
    unread: Mapped[str | None] = mapped_column(String(16), default=None)
    seen_at: Mapped[datetime | None] = mapped_column(default=None)
    said: Mapped[str | None] = mapped_column(String(8), default=None)  # allowed / left / done
    target: Mapped[str | None] = mapped_column(String(64), default=None)  # (`identity`)
