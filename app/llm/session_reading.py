"""What KOLONİ takes from the user's own Claude Code status line (`of_session`): its `rate_limits`,
as `limits.of_claude` shows a run's own word - checked, as it comes from outside (anyone with the
status line's key may send one). Kept in `app.llm.limits`' name (`limits.of_session`)."""

from datetime import datetime


def of_session(told: object, read_at: datetime) -> dict:
    """Claude Code's status line's `rate_limits` as `of_claude` shows them: {"five_hour" |
    "seven_day": {"used_percentage": 0-100, "resets_at": epoch s}}, each marked `BY_SESSION` (a
    run's window replaces it). ValueError else - a reset further off than its window is long too."""
    from app.llm.limits import (  # (here: `limits` takes this module's name at its import)
        BY_SESSION,
        CLAUDE_MINUTES,
        FROM_SESSION,
        LATEST_RESET,
        _number,
        of_claude,
    )

    if not isinstance(told, dict) or not told or set(told) - set(CLAUDE_MINUTES):
        raise ValueError("not the status line's rate_limits")
    named = {}
    for name, part in told.items():
        if not isinstance(part, dict) or set(part) != {"used_percentage", "resets_at"}:
            raise ValueError("not the status line's rate_limits")
        used, resets = _number(part["used_percentage"]), _number(part["resets_at"])
        latest = min(LATEST_RESET, read_at.timestamp() + CLAUDE_MINUTES[name] * 60 + 60)
        if not (
            used is not None and 0 <= used <= 100 and resets is not None and 0 <= resets <= latest
        ):
            raise ValueError("a number of the status line's rate_limits is out of range")
        named[name] = {"utilization": used / 100, "resetsAt": resets}
    reading = of_claude({"unifiedWindows": named}, read_at)
    windows = [{**w, BY_SESSION: True} for w in reading["windows"]]
    return {**reading, "windows": windows, "source": FROM_SESSION}
