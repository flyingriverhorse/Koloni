"""What of a provider's limits KOLONİ takes from the user's own Claude Code status line
(`of_session`), and the one strict word that the whole account has no room now
(`out_of_room`) - what Full auto's judge is switched off by (`PoMixin._out_of_room`)."""

from datetime import datetime, timedelta

from app.llm.limits import (
    BY_SESSION,
    CHAT,
    CLAUDE_MINUTES,
    FROM_SESSION,
    LATEST_RESET,
    PREMIUM,
    _number,
    of_claude,
)

# How long a word of no room holds where it has no reset time of its own to go by - a plan
# key's quota used up (a 429's words), credits out, a full window with no reset, Codex's
# "reached": a quarter of an hour - longer than KOLONİ waits before reading a quiet CLI's plan
# again (`AUTO_EVERY`, 10 minutes), so a reading kept fresh is read again within it. Past it the
# room is not known - Full auto's judge's card, as before (`_risk_asked`), never "off".
# shortcut: not measured how soon a plan key's quota comes back; make it the provider's own
# shortest window once one says it.
FRESH = timedelta(minutes=15)
# A status line's reset may be a minute past its window's length (clocks apart): no more.
SLACK_SECONDS = 60


def of_session(told: object, read_at: datetime) -> dict:
    """The `rate_limits` of Claude Code's status line input, as `of_claude` shows its own
    word: {"five_hour" | "seven_day": {"used_percentage": 0-100, "resets_at": epoch
    seconds}}, one window or both, each marked as the status line's (`BY_SESSION`: anyone
    with its key may send it - never the word that switches the judge off, `out_of_room`).
    ValueError for anything else: it came from outside - a reset further off than the window
    is long too."""
    if not isinstance(told, dict) or not told or set(told) - set(CLAUDE_MINUTES):
        raise ValueError("not the status line's rate_limits")
    named = {}
    for name, part in told.items():
        if not isinstance(part, dict) or set(part) != {"used_percentage", "resets_at"}:
            raise ValueError("not the status line's rate_limits")
        used, resets = _number(part["used_percentage"]), _number(part["resets_at"])
        latest = min(LATEST_RESET, read_at.timestamp() + CLAUDE_MINUTES[name] * 60 + SLACK_SECONDS)
        if not (
            used is not None and 0 <= used <= 100 and resets is not None and 0 <= resets <= latest
        ):
            raise ValueError("a number of the status line's rate_limits is out of range")
        named[name] = {"utilization": used / 100, "resetsAt": resets}
    reading = of_claude({"unifiedWindows": named}, read_at)
    windows = [{**w, BY_SESSION: True} for w in reading["windows"]]
    return {**reading, "windows": windows, "source": FROM_SESSION}


def _fresh(at: object, now: datetime) -> bool:
    """Whether a time (a datetime, or epoch seconds) is within FRESH of `now`."""
    if isinstance(at, (int, float)) and not isinstance(at, bool):
        at = datetime.fromtimestamp(at, now.tzinfo)
    return isinstance(at, datetime) and now - at < FRESH


def out_of_room(reading: dict, now: datetime) -> bool:
    """Whether a reading of an account (`Limits.last`, as it stands now) says, as the provider
    itself reported it in a run or an answer, that the whole account has no room now: a window of
    the whole account full (Claude Code's five-hour or weekly, Codex's unnamed ones; Copilot's
    only where both its counters are) - never one the status line said (`BY_SESSION`), nor a
    model's own (`seven_day_opus`, agy's groups: whether it stops the judge's model is not
    told), nor one that has reset since (`_as_of`), and one with no reset time only read within
    FRESH; Codex's word that a limit is reached, a plan key's quota used up, or credits out where
    no window is known - each within FRESH. Anything else: not known to be out."""
    read_at = reading.get("read_at")
    full = [
        w
        for w in reading.get("windows") or []
        if (w["used_percent"] or 0) >= 100
        and not w.get(BY_SESSION)
        and (w["resets_at"] is not None or _fresh(w.get("read_at") or read_at, now))
    ]
    whole = [w for w in full if w["name"] is None or w["name"] in CLAUDE_MINUTES]
    counters = {w["name"] for w in full} >= {CHAT, PREMIUM}
    credits = (reading.get("credits") or {}).get("has_credits") is False
    return bool(
        whole
        or counters
        or (reading.get("reached") and _fresh(read_at, now))
        or (reading.get("used_up") and _fresh(reading.get("used_up_at"), now))
        or (credits and not reading.get("windows") and _fresh(read_at, now))
    )
