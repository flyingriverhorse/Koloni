"""Tables of the turn while its agents work, of what it left KOLONİ to watch, and `Flag`.
`app.db.models` imports this module back at its end."""

from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, new_id, now


class Flag(Base):
    """A switch of the whole app that outlives a restart, or one of its settings (Gemini's
    voice: its key, which no answer carries, model and voice; app.api.voice)."""

    __tablename__ = "flags"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class NotedDecision(Base):
    """A decision the Orchestrator noted for the user with note_decision - a row of Decided for
    you (`app.nights.decisions`), never a card: who and when are KOLONİ's, `what` and `why` the
    Orchestrator's words, masked, on one line and cut. Only added by the tool, never changed by
    an agent; `seen_at`, the user's OK (or Change) on it from the app's own page; `replaced_by`, a
    later decision of the Orchestrator's that says it replaces this one (the user's later word)."""

    __tablename__ = "noted_decisions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    tool_call_id: Mapped[str | None] = mapped_column(String(32), default=None)
    what: Mapped[str] = mapped_column(String(200))
    why: Mapped[str] = mapped_column(String(200))
    seen_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
    replaced_by: Mapped[str | None] = mapped_column(String(32), default=None)


class CiWatch(Base):
    """GitHub's checks KOLONİ watches for a chat (watch_ci, `app.agent.ci_watch_mixin`): those of
    the pull request `pull_request` of `repo`, or - None - the Actions runs of `branch`'s `commit`.
    `run_id` and `agent_id`: the answer that asked and its Orchestrator, whom the result is left
    for. `status`: "watching" - it goes on after a restart -, else how it ended: "green", "red",
    "still running", "none", "not read", "stopped" (the user) or "replaced" (a later call for the
    same). `done` of `total` checks had ended at the last read (None: none yet)."""

    __tablename__ = "ci_watches"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    repo: Mapped[str] = mapped_column(String(200))
    pull_request: Mapped[int | None] = mapped_column(Integer, default=None)
    branch: Mapped[str] = mapped_column(Text)
    commit: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="watching")
    done: Mapped[int | None] = mapped_column(Integer, default=None)
    total: Mapped[int | None] = mapped_column(Integer, default=None)
    created_at: Mapped[datetime] = mapped_column(default=now)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)

    @property
    def what(self) -> str:
        """What is watched, as the page says it: "#12", or the branch's name."""
        return f"#{self.pull_request}" if self.pull_request is not None else self.branch
