"""The app's settings (Settings in one place, slice 2): How agents work and When you're asked, the
same in every project and chat (`app.db.settings_models.AppSettings`)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.shapes.schemas import (
    LONGEST_COMMAND,
    MAX_AWAY_MINUTES,
    FullAutoCheck,
    JudgeRisky,
    LeadWork,
    Out,
    SpawnApproval,
    Tier,
    WhenAway,
)

# (A real too: migration 0200 records a column's value before as it read it, 2.5 in a boolean too.)
Kept = bool | int | float | str | None


class MergedLine(BaseModel):
    """A setting the projects had different values of, as migration 0200 merged them."""

    kept: Kept
    # Why that one: the protective one ("safer"), minutes' "largest", a preference the user set in
    # one project ("set") or, set differently, the project used last ("last used").
    why: Literal["safer", "smallest", "largest", "added up", "set", "last used"]
    # Each project's value before, by its id (one deleted since is still here).
    projects: dict[str, Kept]


class AppSettingsOut(Out):
    # How agents work: who changes the files; the Scout's follow-up tasks after a turn, its tier.
    lead_work: LeadWork
    suggest_tasks: bool
    suggest_tier: Tier
    # When you're asked: Full auto's judge, its box for your words (§8), its "risky"; the old
    # choice "judge" lets the box work unmeasured (`judge.words_on`) - read only.
    full_auto_check: FullAutoCheck
    full_auto_judge: bool
    judge_words: bool
    judge_risky: JudgeRisky
    # Who answers while the user is away, after how many minutes; when opening a sub-agent asks.
    when_away: WhenAway
    away_minutes: int
    spawn_approval: SpawnApproval
    # Whether a delete KOLONİ checked is disposable goes without a card (coordination §4).
    disposable_deletes: bool
    # The longest a command (KOLONİ's own test runs too) may take, in minutes.
    longest_command: int
    # Whether commands see secret files as denied or empty; whether a test key is planted (101).
    hide_secrets: bool
    canary: bool
    # Where the projects had different values (migration 0200): said once, until `merged_seen_at`.
    merged: dict[str, MergedLine]
    merged_seen_at: datetime | None


class AppSettingsPatch(BaseModel):
    """Each left out or null: kept as it is. A name it does not have is refused (422)."""

    model_config = ConfigDict(extra="forbid")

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
    # Minutes, 10 to 60 (the user, 24 Nov: at most an hour).
    longest_command: int | None = Field(
        default=None, ge=LONGEST_COMMAND[0], le=LONGEST_COMMAND[1], strict=True
    )
    hide_secrets: bool | None = None
    canary: bool | None = None


# What a project's PATCH and a chat's refuse (`schemas._refused`): the app's settings and their
# read-only carrier; a chat, besides, its project's sub-agent limits and slice 48's old switch.
_APPS = frozenset({*AppSettingsPatch.model_fields, "full_auto_check"})
NOT_OWN = {
    "project": _APPS,
    "chat": _APPS
    | {"lead_hands_code", "spawn_max_depth", "spawn_max_agents", "spawn_max_parallel"}
    | {"discussion_budget"},
    "said": "not set here - the same in every project and chat: Settings › The app (How agents "
    "work, When you’re asked); a chat's sub-agent limits are its project's (Limits and money)",
}
