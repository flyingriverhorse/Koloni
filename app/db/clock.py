"""The time a row is written at."""

from datetime import UTC, datetime, timedelta


def now() -> datetime:
    """The current time, in UTC."""
    return datetime.now(UTC)


def later(before: datetime | None) -> datetime:
    """The time of a row's next change: later than its last, also within one tick of the clock."""
    return now() if before is None else max(now(), before + timedelta(microseconds=1))
