"""The app's settings (Settings in one place): How agents work - what a new chat starts with too -,
When you're asked, When the work is done, Limits and money, Memory and web and Notifications -
the same in every project and chat (`app.db.settings_models.AppSettings`)."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shapes.schemas import (
    MAX_AWAY_MINUTES,
    AfterChange,
    CheckKind,
    FullAutoCheck,
    JudgeRisky,
    LeadWork,
    Out,
    PermissionMode,
    SpawnApproval,
    Tier,
    WhenAway,
)

# The most a Longest command may be set to, in minutes: a day.
LONGEST_MINUTES = 1440
# What may be none - no limit, until it passes, no summary, no search address, a new chat's model
# (the Models page's first; the provider's default) - GET says null: a null in a PATCH takes it
# away.
NULL_CLEARS = frozenset(
    {
        "monthly_budget",
        "turn_token_limit",
        "max_agents",
        "discussion_budget",
        "day_note_at",
        "fix_rounds",
        "search_url",
        "new_chat_provider_id",
        "new_chat_model_id",
    }
)


class AppSettingsOut(Out):
    """The app's settings as GET gives them, the same in every project and chat. A setting that
    may be none (`NULL_CLEARS`) is null where it is none; `new_chat_*` are what a new chat
    starts with."""

    # How agents work: who changes the files; the Scout's follow-up tasks after a turn, its tier.
    lead_work: LeadWork
    suggest_tasks: bool
    suggest_tier: Tier
    # When you're asked: Full auto's judge, its box for your words, its "risky"; the old
    # choice "judge" lets the box work unmeasured (`judge.words_on`) - read only.
    full_auto_check: FullAutoCheck
    full_auto_judge: bool
    judge_words: bool
    judge_risky: JudgeRisky
    # Who answers while the user is away, after how many minutes; when opening a sub-agent asks.
    when_away: WhenAway
    away_minutes: int
    spawn_approval: SpawnApproval
    # Whether a delete KOLONİ checked is disposable goes without a card.
    disposable_deletes: bool
    # The longest a command (KOLONİ's own test runs too) may take, in minutes; 0: no limit.
    longest_command: int
    # Whether commands see secret files as denied or empty; whether a test key is planted.
    hide_secrets: bool
    canary: bool
    # When the work is done (`app.checked.proof`): what KOLONİ checks after a turn that changed
    # code; how often the end check sends work back a turn (null: until it passes); then a
    # stronger model; whether what is taken from a sub-agent is offered for a commit; Check by
    # kind of work - {kind: on}, left out: on, but `proof.OFF_UNLESS_TICKED`.
    after_change: AfterChange
    fix_rounds: int | None
    stronger_model: bool
    git_commit: bool
    check_kinds: dict[str, bool] = {}
    # A change this big is read by the Reviewer (lines added and removed, files: of code,
    # config and screens) - `proof.BIG_LINES` / `BIG_FILES` (proof imports what imports this
    # module: the same numbers, held equal by a test), said where After a change is chosen.
    review_lines: int = 80
    review_files: int = 3
    # 0162: Nothing because the user had turned "Finish only when the tests pass" off: said.
    after_change_from_off: bool
    # Limits and money: what this calendar month's messages may cost in every project and in chats
    # with no folder, in the prices' currency; the most tokens a turn's agents may report before
    # it is stopped; the most agents at work at once in all of KOLONİ; a turn's sub-agents - at
    # once, levels, per request; a discussion's tokens. None: no limit.
    monthly_budget: float | None
    turn_token_limit: int | None
    max_agents: int | None
    spawn_max_parallel: int
    spawn_max_depth: int
    spawn_max_agents: int
    discussion_budget: int | None
    # The most candidates the Orchestrator may open when a chat asks for Candidates; a new
    # Evolve's rounds in all. Nothing reads them yet: the chat's Candidates and + Evolve will.
    candidates_most: int
    evolve_rounds: int
    # Memory and web: a fast model asked after each turn that completed what it found; the user's
    # own SearXNG (None: none), what is tried after it; whether a search may be handed to agy.
    auto_notes: bool
    search_url: str | None
    search_order: Literal["builtin", "cli"]
    search_agy: bool
    # Notifications: an agent's shown on the user's desktop; the local time ("HH:MM") each
    # project's day summary is sent at (None: never).
    notify_desktop: bool
    day_note_at: str | None
    # A new chat starts with: its level, Plan first, its model (null: the Models page's
    # first; a provider gone since stays, as the Judge model's) and "Orchestrator model: automatic".
    new_chat_mode: PermissionMode
    new_chat_plan_first: bool
    new_chat_provider_id: str | None
    new_chat_model_id: str | None
    new_chat_lead_auto: bool


class AppSettingsPatch(BaseModel):
    """Each left out: kept as it is. Null takes away what may be none (`NULL_CLEARS`: a limit, the
    budget, the summary's time, the search address; fix rounds: until it passes) and is refused
    (422) for the rest, which have no none - never a 200 that kept the old value. A name it does
    not have is refused (422)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def null_only_where_none_is_a_value(cls, data):
        """Refuse a null for any setting that has no none (422 naming them)."""
        if isinstance(data, dict) and (
            sent := sorted(
                name
                for name, value in data.items()
                if value is None and name in cls.model_fields and name not in NULL_CLEARS
            )
        ):
            raise ValueError(
                f"{', '.join(sent)}: null is no value of this - leave it out to keep it"
            )
        return data

    lead_work: LeadWork | None = None
    suggest_tasks: bool | None = None
    suggest_tier: Tier | None = None
    full_auto_judge: bool | None = None
    judge_words: bool | None = None
    judge_risky: JudgeRisky | None = None
    when_away: WhenAway | None = None
    # Minutes, 0 (at once) to a day: a whole number as such - not `true`, not "5".
    away_minutes: int | None = Field(default=None, ge=0, le=MAX_AWAY_MINUTES, strict=True)
    spawn_approval: SpawnApproval | None = None
    disposable_deletes: bool | None = None
    # Minutes, 1 to a day; 0: no limit (whoever needs a limit sets one).
    longest_command: int | None = Field(default=None, ge=0, le=LONGEST_MINUTES, strict=True)
    hide_secrets: bool | None = None
    canary: bool | None = None
    after_change: AfterChange | None = None
    # 1 to 10, or "until" (null too) - until it passes.
    fix_rounds: Annotated[int, Field(ge=1, le=10, strict=True)] | Literal["until"] | None = None
    stronger_model: bool | None = None
    git_commit: bool | None = None
    # The kinds switched, merged into what is saved (a kind left out keeps its switch).
    check_kinds: dict[CheckKind, bool] | None = None
    # A number as such: not `true`, not "5".
    monthly_budget: float | None = Field(
        default=None, gt=0, le=2**53, allow_inf_nan=False, strict=True
    )
    # A whole number as such: not `true`, not "50".
    turn_token_limit: int | None = Field(default=None, gt=0, le=2**53, strict=True)
    max_agents: int | None = Field(default=None, gt=0, le=1000, strict=True)
    spawn_max_parallel: int | None = Field(default=None, ge=1, le=32, strict=True)
    spawn_max_depth: int | None = Field(default=None, ge=1, le=4, strict=True)
    spawn_max_agents: int | None = Field(default=None, ge=1, le=20, strict=True)
    discussion_budget: int | None = Field(default=None, gt=0, le=2**53, strict=True)
    candidates_most: int | None = Field(default=None, ge=2, le=5, strict=True)
    # Rounds in all, the first one too.
    evolve_rounds: int | None = Field(default=None, ge=2, le=6, strict=True)
    auto_notes: bool | None = None
    # Empty: none. An http or https address, without a user name or password (`web.settable`).
    search_url: str | None = Field(default=None, max_length=500)
    search_order: Literal["builtin", "cli"] | None = None
    search_agy: bool | None = None
    # On only where this machine shows desktop notifications (`web.has_desktop`).
    notify_desktop: bool | None = None
    # "HH:MM" by the local clock; only with notify_desktop on (it is sent as one).
    day_note_at: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    new_chat_mode: PermissionMode | None = None
    new_chat_plan_first: bool | None = None
    # A provider that is there (or the one saved); null: the Models page's first (its model too).
    new_chat_provider_id: str | None = Field(default=None, max_length=32)
    # A model name as a chat's (`providers._model`), only with a provider; null: its default.
    new_chat_model_id: str | None = Field(default=None, max_length=200)
    new_chat_lead_auto: bool | None = None


# What a project's PATCH and a chat's refuse (`schemas._refused`): the app's settings and their
# read-only carrier - but a chat keeps its own Test and review changes (`after_change`, "on" /
# "off"), and is refused the old `lead_hands_code` switch besides.
_APPS = frozenset({*AppSettingsPatch.model_fields, "full_auto_check"})
NOT_OWN = {
    "project": _APPS,
    "chat": (_APPS - {"after_change"}) | {"lead_hands_code"},
    "said": "not set here - the same in every project and chat: Settings",
}
