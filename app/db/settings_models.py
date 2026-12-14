"""The settings every project and chat share (Settings in one place): one row, id 1. Where the
projects' own values differed when the row was made from them, `merged` says what was kept and
each project's value before. `app.db` imports this module, as it does `JudgeAllowed`, so
`Base.metadata` has the table."""

from sqlalchemy import JSON, Boolean, Float, Integer, String, Text, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class AppSettings(Base):
    """The app's settings: one row, id 1 (`app_settings` reads it), the same in every project and
    chat. The comments beside the columns say what each setting is; `merged` records where
    projects' own values differed when the row was made."""

    __tablename__ = "app_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # How agents work: who changes the files - "delegates", "decides", "itself".
    lead_work: Mapped[str] = mapped_column(
        String(9), default="delegates", server_default="delegates"
    )
    # The Scout's follow-up tasks after a turn, and from which tier: no longer read or written
    # since 0.1.14 (the Orchestrator proposes what is left with add_task; no migration).
    suggest_tasks: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    suggest_tier: Mapped[str] = mapped_column(String(10), default="fast", server_default="fast")
    # Check what I said first (its old choice "ask" / "judge", and its box under the judge), gone in
    # 0.2.0: kept for old databases, never read - no migration; the fields left the API.
    full_auto_check: Mapped[str] = mapped_column(String(5), default="ask", server_default="ask")
    judge_words: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # When you're asked: Full auto's judge, and its "risky".
    full_auto_judge: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    judge_risky: Mapped[str] = mapped_column(String(6), default="refuse", server_default="refuse")
    # Who answers while the user is away ("lead", "waits"), after how many minutes;
    # and when opening a sub-agent asks ("auto", "always", "never").
    when_away: Mapped[str] = mapped_column(String(5), default="lead", server_default="lead")
    away_minutes: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    spawn_approval: Mapped[str] = mapped_column(String(8), default="auto", server_default="auto")
    # A delete KOLONİ checked is disposable goes without a card (Auto-edit,
    # Full auto, a watched turn). Off until the user allows it.
    disposable_deletes: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # The longest a command (KOLONİ's own test runs too) may take, 1 to 1440 minutes; 0 (the
    # default): no limit.
    longest_command: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Commands see secret files as denied or empty; a planted test key.
    hide_secrets: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    canary: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # When the work is done: after a turn that changed code, "check" (Test and
    # review: the tests, and a look at a big or security-touching change), "tests" (Tests only) or
    # "nothing" (`proof`); a chat may say its own (`Conversation.after_change`).
    after_change: Mapped[str] = mapped_column(String(7), default="check", server_default="check")
    # How often the end check sends work back - failing tests and a Reviewer's blocking
    # findings, one count a turn - 1 to 10; None (the default): until it passes, while each round
    # makes progress (`proof.UNTIL_CEILING`).
    fix_rounds: Mapped[int | None] = mapped_column(Integer, default=None, nullable=True)
    # Then a stronger model (the fix ladder, gone in 0.1.14): kept for old databases, never read -
    # no migration; the field left the API.
    stronger_model: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Whether what was taken from a sub-agent is offered to the user for a commit of those files,
    # where the project folder is the top of a git repository.
    git_commit: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Which kinds of work KOLONİ checks after a turn wrote them - {kind: on}; a kind left out
    # is on, but `proof.OFF_UNLESS_TICKED` ("ui"), off.
    check_kinds: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # "Finish only when the tests pass" as it was last set (0162's carrier; None: never
    # said), read only for `after_change_from_off`.
    finish_tests: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # Limits and money: what this calendar month's turns may cost at the user's prices, in their
    # currency - in every project and in chats with no folder (`app.api.usage.month_spend`); None:
    # no budget. And the month ("2026-10") the desktop was told 80% of it is used: once a month.
    monthly_budget: Mapped[float | None] = mapped_column(Float, default=None)
    budget_told: Mapped[str | None] = mapped_column(String(7), default=None)
    # The most tokens a turn's agents may report together (a question KOLONİ asked a model for the
    # turn counts too) before no further model step of it is started. None: no limit.
    turn_token_limit: Mapped[int | None] = mapped_column(Integer, default=None)
    # The most agents at work at the same time in all of KOLONİ's chats together; one more is
    # `queued` until there is room. None: no limit.
    max_agents: Mapped[int | None] = mapped_column(Integer, default=None)
    # A turn's sub-agents: how many at work at once, how far the tree may grow, how many a request
    # opens; and a discussion's tokens (None: no limit).
    spawn_max_parallel: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    spawn_max_depth: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    spawn_max_agents: Mapped[int] = mapped_column(Integer, default=6, server_default="6")
    discussion_budget: Mapped[int | None] = mapped_column(Integer, default=None)
    # The most candidates the Orchestrator may open when a chat asks for Candidates (2 to 5), and
    # a new Evolve's rounds in all (2 to 6; a recipe's part keeps its own): a message's wish for
    # candidates is held to the first, and its Evolve runs the second (`candidates_chat`).
    candidates_most: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    evolve_rounds: Mapped[int] = mapped_column(Integer, default=4, server_default="4")
    # Memory and web: until 0.1.14, whether a fast model was asked after each turn what it found
    # (automatic notes) - no longer read nor shown since 0.1.14; the user's own SearXNG,
    # asked first by `web_search`, and what is tried after it ("cli" or "builtin": a CLI first since
    # 0.2.0, migration 0225); whether a search may be handed to agy too
    # (`app.llm.model_agy.AgySearch`: not held to its search tool).
    auto_notes: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    search_url: Mapped[str | None] = mapped_column(Text, default=None)
    search_order: Mapped[str] = mapped_column(String(8), default="cli", server_default="cli")
    search_agy: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Notifications: whether `notify` shows on the user's desktop.
    notify_desktop: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # The local time ("HH:MM") each project's day summary was sent at: no longer read or written
    # since 0.1.14 (the summary is gone; the column stays, no migration).
    day_note_at: Mapped[str | None] = mapped_column(String(5), default=None)
    # A new chat starts with (`app.db.models.new_chat`): its permission level ("auto_edit",
    # "full_auto" - only where the user opened it from the app's own page), Plan first (a plain
    # chat plans once moved into a folder), its model (None: the Models page's first; one that
    # cannot be used now is none). A chat then keeps its own.
    new_chat_mode: Mapped[str] = mapped_column(
        String(12), default="auto_edit", server_default="auto_edit"
    )
    new_chat_plan_first: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    new_chat_provider_id: Mapped[str | None] = mapped_column(String(32), default=None)
    new_chat_model_id: Mapped[str | None] = mapped_column(String(200), default=None)
    # (A new chat's "Orchestrator model: automatic": no longer read or written since 0.1.14.)
    new_chat_lead_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Where the projects had different values: {setting: {"kept", "why", "projects": {id: value
    # before}}} - read only by going back (0200's to 0199, 0202's to 0201), which gives each
    # project its own.
    merged: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")

    @property
    def after_change_from_off(self) -> bool:
        """Whether `after_change` is "nothing" only because the user had turned "Finish only when
        the tests pass" off - said in Settings, never silently."""
        return self.finish_tests is False and self.after_change == "nothing"


def app_settings(session) -> AppSettings:
    """The one row: migration 0200 makes it, so one missing is a broken database (it fails)."""
    return session.get_one(AppSettings, 1)
