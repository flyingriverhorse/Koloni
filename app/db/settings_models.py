"""The settings every project and chat shares (Settings in one place, slice 2): one row, id 1,
beside `app.db.models` (that file is at its size limit; `app.db` imports this one, as
`JudgeAllowed`). Migration 0200 made the row from the projects' own values: where they differed,
`merged` says what was kept and each project's value before."""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Integer, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class AppSettings(Base):
    __tablename__ = "app_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # How agents work: who changes the files (slice 48, K-devret) - "delegates", "decides",
    # "itself" - and the Scout's follow-up tasks after a turn, from which tier.
    lead_work: Mapped[str] = mapped_column(
        String(9), default="delegates", server_default="delegates"
    )
    suggest_tasks: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    suggest_tier: Mapped[str] = mapped_column(String(10), default="fast", server_default="fast")
    # When you're asked: Full auto's judge, its box for your words (§8) and its "risky"; the old
    # choice "ask" / "judge", a carrier only (`judge.words_on`): nothing writes it.
    full_auto_check: Mapped[str] = mapped_column(String(5), default="ask", server_default="ask")
    full_auto_judge: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    judge_words: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    judge_risky: Mapped[str] = mapped_column(String(6), default="refuse", server_default="refuse")
    # K-cli-vekil: who answers while the user is away ("lead", "waits"), after how many minutes;
    # and when opening a sub-agent asks ("auto", "always", "never").
    when_away: Mapped[str] = mapped_column(String(5), default="lead", server_default="lead")
    away_minutes: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    spawn_approval: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto")
    # Coordination §4: a delete KOLONİ checked is disposable goes without a card (Auto-edit,
    # Full auto, a watched turn). Off until the user allows it.
    disposable_deletes: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # 0.1.8: the longest a command (KOLONİ's own test runs too) may take, 10 to 60 minutes.
    longest_command: Mapped[int] = mapped_column(Integer, default=10, server_default="10")
    # Commands see secret files as denied or empty (slices 104, 105); a planted test key (101).
    hide_secrets: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    canary: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Where the projects had different values: {setting: {"kept", "why", "projects": {id: value
    # before}}} - read by going back to 0199 only, which gives each project its own.
    merged: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # Nothing reads it any more (Settings no longer says what `merged` kept); left for a drop.
    merged_seen_at: Mapped[datetime | None] = mapped_column(default=None)


def app_settings(session) -> AppSettings:
    """The one row: migration 0200 makes it, so one missing is a broken database (it fails)."""
    return session.get_one(AppSettings, 1)
