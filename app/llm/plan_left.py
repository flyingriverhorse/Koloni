"""What a subscription last said of its plan, as KOLONİ kept it (`LimitReading`): for a step down
to a lower tier (`plan_used`), for a pick to pass over a plan that is used up (`used_up`), and for
the Orchestrator, who gives a job to a model with what is left in view (`plans_left`). Read from the
database alone: no CLI is asked."""

import json
import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.db.models import LimitReading, Provider
from app.llm.limits import (
    CHAT,
    CLAUDE_MINUTES,
    CREDITS,
    PREMIUM,
    _as_of,
    _loaded,
    account,
    at_limit,
    on_server,
    plan_holds,
)
from app.teams.roles import shown_name

# The words of a window's length in "Claude Code's weekly plan 84% used", and in what is left.
PLAN_WORDS = {10080: "weekly", 300: "5-hour"}
SPANS = {10080: "week", 300: "5 hours"}
# ...of one past the share the user set on its Limits tab: a model named is not stepped down.
STEP_DOWN = " ({whose}the user wants lower tiers from {at}% used)"
PLANS_LEFT = "What is left of the plans your sub-agents' models run on: {plans}."


def _reading(session: Session, provider: Provider, now: datetime) -> dict:
    """What the account of `provider` last said of its plan, as it stands `now`; {} for nothing."""
    return _as_of(_loaded(session.get(LimitReading, json.dumps(account(provider)))), now)


def _known(reading: dict, now: datetime) -> list[dict]:
    """The windows of a plan's `reading` whose use is known now, each with when it was read."""
    read_at = reading.get("read_at")
    if read_at is not None and read_at.tzinfo is None:
        read_at = read_at.replace(tzinfo=UTC)  # (as the database gives it back: UTC)
    return [
        {**w, "read_at": w.get("read_at") or read_at}
        for w in reading.get("windows") or []
        if w["used_percent"] is not None
        # One read longer ago than the window lasts (a day where that is not known) says
        # nothing of now, reset time or none: a step down does not go on for ever on it.
        and read_at is not None
        and now - read_at < timedelta(minutes=w["minutes"] or 1440)
    ]


def _whole(window: dict) -> bool:
    """Whether a window is the whole account's: a model's own week (Claude Code's
    `seven_day_opus`, ...) holds back that model, not every pick on the plan. Copilot's premium
    requests or AI credits are the whole account's too (else its step-down share was never
    reached)."""
    return window["name"] is None or window["name"] in (*CLAUDE_MINUTES, PREMIUM, CREDITS)


def plan_used(session: Session, provider: Provider) -> str | None:
    """Where a subscription's picks go a tier lower: what its narrowest window - the one with the
    least left - says, at or past the provider's `step_down_at`, as "Claude Code's weekly plan
    84% used". None below it, with none set, or with nothing known now."""
    if provider.step_down_at is None:
        return None
    now = datetime.now(UTC)
    known = [w for w in _known(_reading(session, provider, now), now) if _whole(w)]
    if not known:
        return None
    narrowest = max(known, key=lambda w: w["used_percent"])
    if narrowest["used_percent"] < provider.step_down_at:
        return None
    return f"{_plan_of(provider.name, narrowest)} {narrowest['used_percent']:g}% used"


def _plan_of(name: str, window: dict) -> str:
    """A plan by its window's length: "Codex's 5-hour plan"; "Codex's plan" with no word for it."""
    return " ".join(filter(None, (f"{name}'s", PLAN_WORDS.get(window["minutes"]), "plan")))


def plan_known(session: Session, provider: Provider) -> dict:
    """What a subscription last said of its whole account's plan, for `used_up`: a reading of the
    windows whose use is known now alone; {} for none.
    shortcut: a plan key's quota used up (`Limits.why`) has no window and no reset: nothing here,
    its refusal says it each time; hold it back too once an API says when such a quota is back."""
    now = datetime.now(UTC)
    reading = _reading(session, provider, now)
    windows = [w for w in _known(reading, now) if _whole(w) or w["name"] == CHAT]
    # (Said to be reached, of a window not known now: that says nothing of those left.)
    reached = reading.get("reached") and len(windows) == len(reading["windows"])
    return {**reading, "windows": windows, "reached": reached} if windows else {}


def used_up(name: str, reading: dict, model: str | None) -> str | None:
    """Why the provider `name` is passed over for `model` ("Codex's 5-hour plan is used up"), by its
    `plan_known`; None where it has room, or credits to go on with (`plan_holds`)."""
    if not plan_holds(reading, model):
        return None
    fullest = max(reading["windows"], key=lambda w: (w["used_percent"], w["minutes"] or 0))
    return f"{_plan_of(name, fullest)} is used up"


def _ago(past: timedelta) -> str:
    minutes = max(int(past.total_seconds() // 60), 0)
    if minutes < 120:
        return f"{minutes} min ago" if minutes else "just now"
    return f"{minutes // 60} h ago" if minutes < 2880 else f"{minutes // 1440} days ago"


def _left(window: dict) -> str:
    """'93% of its week', '80% of its Gemini week' (a group's own), '81% of its AI credits'."""
    name, span = window["name"], SPANS.get(window["minutes"])
    if name in CLAUDE_MINUTES:
        name = None
    elif own := re.fullmatch(r"(five_hour|seven_day)_(\w+)", name or ""):  # (a model's own)
        name, span = own[2].replace("_", " ").title(), SPANS[CLAUDE_MINUTES[own[1]]]
    of = [shown_name(name)[:40] if name else None, span]
    share = max(100 - window["used_percent"], 0)
    return f"{share:.0f}% of its {' '.join(filter(None, of)) or 'plan'}"


def _credits(reading: dict) -> str:
    """What is said of the credits an account's work goes on with past its plan; "" for none.
    At its limit it runs on them now (`plan_holds`)."""
    try:
        balance = float((reading.get("credits") or {}).get("balance") or 0)
    except ValueError:  # (an API's, with its currency: no plan's credits)
        balance = 0.0
    left = f"{balance:,.2f}".rstrip("0").rstrip(".")
    if at_limit(reading) and not plan_holds(reading):
        return "; it goes on with credits" + (f", {left} left" if balance > 0 else "")
    return f"; then credits, {left} left" if balance > 0 else ""


def plans_left(session: Session, providers: Iterable[Provider]) -> str:
    """`PLANS_LEFT` of those of `providers` that are on a plan, each account once: "Codex: 93% of
    its week left, read 5 min ago" and its credits (`_credits`), or "not known". "" where none is
    on one."""
    now, accounts = datetime.now(UTC), {}
    for one in providers:
        if one.plan or (one.kind.endswith("_cli") and not on_server(one)):
            accounts.setdefault(account(one), []).append(one)
    told = []
    for ones in accounts.values():
        known = _known(reading := _reading(session, ones[0], now), now)
        said = "not known"
        if known:
            read = _ago(now - min(w["read_at"] for w in known))
            said = f"{', '.join(map(_left, known))} left, read {read}{_credits(reading)}"
        shares: dict[int, list[str]] = {}
        for one in ones:
            if plan_used(session, one):
                shares.setdefault(one.step_down_at, []).append(shown_name(one.name))
        for at, names in sorted(shares.items()):  # (each provider's own share)
            whose = "" if len(names) == len(ones) else f"on {' and '.join(names)} "
            said += STEP_DOWN.format(whose=whose, at=at)
        told.append(f"{' and '.join(shown_name(one.name) for one in ones)}: {said}")
    return PLANS_LEFT.format(plans="; ".join(told)) if told else ""
