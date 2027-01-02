"""The app's settings (Settings in one place): How agents work - what a new chat starts with too -,
When you're asked, Limits and money, Memory and web and Notifications - the same in every project
and chat (`app.db.settings_models.AppSettings`). And Your data: what KOLONİ keeps on disk, and its
old backups' deletion (`app.api.health`)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app import levels
from app.shapes.schemas import (
    MAX_AWAY_MINUTES,
    Out,
    PermissionMode,
    PlanFirst,
    WhenAway,
)

# The most a Longest command may be set to, in minutes: a day.
LONGEST_MINUTES = 1440
# What may be none - no limit, no search address, a new chat's model (the Models page's first;
# the provider's default) - GET says null: a null in a PATCH takes it away.
NULL_CLEARS = frozenset(
    {
        "monthly_budget",
        "turn_token_limit",
        "max_agents",
        "spawn_max_parallel",
        "spawn_max_agents",
        "discussion_budget",
        "search_url",
        "new_chat_provider_id",
        "new_chat_model_id",
    }
)


class AppSettingsOut(Out):
    """The app's settings as GET gives them, the same in every project and chat. A setting that
    may be none (`NULL_CLEARS`) is null where it is none; `new_chat_*` are what a new chat
    starts with."""

    # When you're asked: Full auto's judge (0.2.1: its "risky" is refused, never a card).
    full_auto_judge: bool
    # Who answers while the user is away, after how many minutes.
    when_away: WhenAway
    away_minutes: int
    # The longest a command may take, in minutes; 0: no limit.
    longest_command: int
    # Whether a test key is planted.
    canary: bool
    # (Fix rounds, After a change and Save each sub-agent's work as a git commit, gone in 0.2.0,
    # and Check by kind of work, gone in 0.2.1, stay in the database, read by nothing.)
    # Limits and money: what this calendar month's messages may cost in every project and in chats
    # with no folder, in the prices' currency; the most tokens a turn's agents may report before
    # it is stopped; the most agents at work at once in all of KOLONİ; a turn's sub-agents - at
    # once, levels, per request; a discussion's tokens. None: no limit.
    monthly_budget: float | None
    turn_token_limit: int | None
    max_agents: int | None
    spawn_max_parallel: int | None
    spawn_max_depth: int
    spawn_max_agents: int | None
    discussion_budget: int | None
    # Of a chat's Best way: the most ways the Orchestrator may open (and a number the user types may
    # ask); its rounds in all, at most.
    candidates_most: int
    evolve_rounds: int
    # Memory and web: the user's own SearXNG (None: none), what is tried after it; whether a
    # search may be handed to agy.
    search_url: str | None
    search_order: Literal["builtin", "cli"]
    search_agy: bool
    # Notifications: an agent's shown on the user's desktop.
    notify_desktop: bool
    # A new chat starts with: its level, Plan first and its model (null: the Models page's
    # first; a provider gone since stays, as the Judge model's).
    new_chat_mode: PermissionMode
    new_chat_plan_first: PlanFirst
    new_chat_provider_id: str | None
    new_chat_model_id: str | None

    @computed_field
    @property
    def elevated(self) -> bool:
        """KOLONİ runs as administrator (root): Full access is not offered (`levels.elevated`)."""
        return levels.elevated()


class AppSettingsPatch(BaseModel):
    """Each left out: kept as it is. Null takes away what may be none (`NULL_CLEARS`: a limit, the
    budget, the search address) and is refused
    (422) for the rest, which have no none - never a 200 that kept the old value. A name it does
    not have is refused (422)."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def null_only_where_none_is_a_value(cls, data):
        """Refuse a setting gone (`GONES`) and a null for any setting that has no none (422 naming
        them)."""
        for names, said in GONES:
            if isinstance(data, dict) and (gone := sorted(names & data.keys())):
                raise ValueError(f"{', '.join(gone)}: {said}")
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

    full_auto_judge: bool | None = None
    when_away: WhenAway | None = None
    # Minutes, 0 (at once) to a day: a whole number as such - not `true`, not "5".
    away_minutes: int | None = Field(default=None, ge=0, le=MAX_AWAY_MINUTES, strict=True)
    # Minutes, 1 to a day; 0: no limit (whoever needs a limit sets one).
    longest_command: int | None = Field(default=None, ge=0, le=LONGEST_MINUTES, strict=True)
    canary: bool | None = None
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
    evolve_rounds: int | None = Field(default=None, ge=1, le=6, strict=True)
    # Empty: none. An http or https address, without a user name or password (`web.settable`).
    search_url: str | None = Field(default=None, max_length=500)
    search_order: Literal["builtin", "cli"] | None = None
    search_agy: bool | None = None
    # On only where this machine shows desktop notifications (`web.has_desktop`).
    notify_desktop: bool | None = None
    new_chat_mode: PermissionMode | None = None
    new_chat_plan_first: PlanFirst | None = None
    # A provider that is there (or the one saved); null: the Models page's first (its model too).
    new_chat_provider_id: str | None = Field(default=None, max_length=32)
    # A model name as a chat's (`providers._model`), only with a provider; null: its default.
    new_chat_model_id: str | None = Field(default=None, max_length=200)


# What a project's PATCH and a chat's refuse (`schemas._refused`): the app's settings - and a chat
# the old `lead_hands_code` switch besides.
_APPS = frozenset(AppSettingsPatch.model_fields)
NOT_OWN = {
    "project": _APPS,
    "chat": _APPS | {"lead_hands_code"},
    "said": "not set here - the same in every project and chat: Settings",
}
# Check what I said first's settings, gone in 0.2.0: refused by name - in Settings, a project's and
# a chat's PATCH - never a 200 that wrote nothing.
GONE = frozenset({"full_auto_check", "judge_words"})
GONE_SAID = "gone in 0.2.0 with Check what I said first - nothing sets it"
# After a change (Settings) and a chat's own Test and review changes, gone in 0.2.0 - both
# `after_change`: whether to run the checks and have a change reviewed is the Orchestrator's.
CHECKS_GONE = frozenset({"after_change"})
CHECKS_GONE_SAID = (
    "gone in 0.2.0 - the Orchestrator judges when to run the project's tests and have a change "
    "reviewed; to skip them, say so in the chat (reload a page left open from before)"
)
# Settings' "Save each sub-agent's work as a git commit" (When the work is done, the section gone
# with it), gone in 0.2.0: an agent works on a branch, and taking its work in is a commit.
COMMIT_GONE = frozenset({"git_commit"})
COMMIT_GONE_SAID = (
    "gone in 0.2.0 - an agent works on a branch and taking its work in is a commit; no commit is "
    "offered after it (reload a page left open from before)"
)
# The Project page's "How a team's finished branch reaches yours", gone in 0.2.0: the Orchestrator
# merges, a card's Open pull request opens one; a stored "pull_request" is told as a sentence.
WAY_GONE = frozenset({"finish_way"})
WAY_GONE_SAID = (
    "gone in 0.2.0 - the Orchestrator merges a finished branch; a card's Open pull request opens "
    "one, and a message of yours can ask for either (reload a page left open from before)"
)
# The Project page's "Run commands on" (Docker, its image and network), gone in 0.2.1: a page left
# open from before must not be told it set a container that nothing runs in.
DOCKER_GONE = frozenset({"exec_location", "docker_image", "docker_network"})
DOCKER_GONE_SAID = (
    "gone in 0.2.1 - an agent's commands run on this machine, as you; nothing runs them in Docker "
    "(reload a page left open from before)"
)
# How agents work's "Who changes the files", gone in 0.2.1: the Orchestrator's Tools tiles say
# whether it writes, as any role's.
LEAD_WORK_GONE = frozenset({"lead_work"})
LEAD_WORK_GONE_SAID = (
    "gone in 0.2.1 - the Orchestrator's Tools tiles say whether it changes files, as any role's: "
    "untick its write tiles on the Agents page to have it hand every change on (reload a page "
    "left open from before)"
)
# A chat's or a project's teams, gone in 0.2.1 with recipes and team leads.
TEAMS_GONE = frozenset({"teams", "teams_mode"})
TEAMS_GONE_SAID = (
    "gone in 0.2.1 - recipes and teams are gone: the Orchestrator opens the roles that are on "
    "(reload a page left open from before)"
)
# Full auto's judge's "risky" setting (Ask me or refuse), gone in 0.2.1 with command cards.
JUDGE_RISKY_GONE = frozenset({"judge_risky"})
JUDGE_RISKY_GONE_SAID = (
    "gone in 0.2.1 - no command card: a command Full auto's judge calls risky is refused, and you "
    "can ask for it again in your own words (reload a page left open from before)"
)
# Opening a sub-agent (Auto / Always ask / Never ask), gone in 0.2.1: no card asks before an agent
# opens (the owner, 22 Dec 2026).
SPAWN_ASK_GONE = frozenset({"spawn_approval"})
SPAWN_ASK_GONE_SAID = (
    "gone in 0.2.1 - nothing asks you before a sub-agent opens: its window shows its model and who "
    "picked it, and one on a provider paid per token is marked so; to hold one answer, set Limits "
    "and money's sub-agents per request or token limit (reload a page left open from before)"
)
# Secret files hidden from commands, gone in 0.2.1 with the sandbox KOLONİ gave Copilot.
HIDE_SECRETS_GONE = frozenset({"hide_secrets"})
HIDE_SECRETS_GONE_SAID = (
    "gone in 0.2.1 - only the sandbox KOLONİ gave Copilot run Native read it, and it gives none "
    "any more: Copilot's own check looks at its steps (reload a page left open from before)"
)
MEASURE_GONE = frozenset({"measure_command"})
MEASURE_GONE_SAID = (
    "gone in 0.2.5 - the Orchestrator says with each /best what is measured, and by which command"
)

GONES = (
    (GONE, GONE_SAID),
    (CHECKS_GONE, CHECKS_GONE_SAID),
    (COMMIT_GONE, COMMIT_GONE_SAID),
    (WAY_GONE, WAY_GONE_SAID),
    (DOCKER_GONE, DOCKER_GONE_SAID),
    (LEAD_WORK_GONE, LEAD_WORK_GONE_SAID),
    (TEAMS_GONE, TEAMS_GONE_SAID),
    (JUDGE_RISKY_GONE, JUDGE_RISKY_GONE_SAID),
    (SPAWN_ASK_GONE, SPAWN_ASK_GONE_SAID),
    (HIDE_SECRETS_GONE, HIDE_SECRETS_GONE_SAID),
    (MEASURE_GONE, MEASURE_GONE_SAID),
)


class KeepAwake(BaseModel):
    """Whether this computer is kept awake while agents work (`app.awake`)."""

    model_config = ConfigDict(extra="forbid")

    keep_awake: bool


class KeepAwakeOut(KeepAwake):
    """And whether this system lets KOLONİ do it."""

    can: bool


class KeptCopyOut(BaseModel):
    """A working copy kept on disk for the user's word: its card (Discard there is
    `POST /api/merges/{merge_id}/reject`), its chat, the agent whose work it holds and when it
    was kept - two of one chat told apart."""

    merge_id: str
    conversation_id: str
    title: str
    agent: str
    kept_at: datetime


class OldBackupsOut(BaseModel):
    """What Delete old backups deletes: how many of KOLONİ's own copies of the database, their MB
    and the largest one's; when the newest was made, which stays, and its MB; and the mark of this
    list, which is sent back."""

    count: int
    mb: float
    largest_mb: float
    kept_at: datetime
    kept_mb: float
    mark: str


class DeleteBackupsIn(BaseModel):
    """The mark of the list the user was asked about: no file is ever named."""

    model_config = ConfigDict(extra="forbid")

    mark: str = Field(max_length=64)


class BackupsDeletedOut(BaseModel):
    """How it went: how many are gone, and how many could not be deleted (open in another program).
    `refused`, and nothing was deleted: the list is not the one asked about, or the one that would
    stay is no sound KOLONİ database."""

    deleted: int = 0
    left: int = 0
    refused: Literal["changed", "not_sound"] | None = None


class StorageOut(BaseModel):
    """What KOLONİ's own data takes on this machine, in MB: the database (its WAL too), its
    backups (each migration's and update's, and the daily ones: counted apart from
    `db_mb`), the working copies, the log. None: not counted in time. `kept`: the copies kept for
    the user's word - never deleted unasked, so they pile up only by their cards - oldest first,
    and `kept_mb` what they take (of `copies_mb`). `old_backups`: None where there is no backup but
    the newest."""

    db_mb: float | None
    backups_mb: float | None
    copies_mb: float | None
    logs_mb: float | None
    kept: list[KeptCopyOut] = []
    kept_mb: float | None = None
    old_backups: OldBackupsOut | None = None
