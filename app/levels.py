"""A chat's permission level (0.2.1): Full auto, the default - Full auto's judge looks at what
leaves the ordinary - and Full access, picked per chat from the app's own page: no judge, no
card, no push question, KOLONİ's file tools open everywhere. What stays at both is code's, never
the level's: `.koloni`, KOLONİ's own data and code, a stop of KOLONİ, the user's own switches,
the web tools' own-address limits, secret masking. Never while KOLONİ runs elevated
(`elevated`): the operating system is what keeps the system's folders from a process that is
not."""

import os
import sys

from fastapi import HTTPException

FULL_ACCESS = "full_access"
# What a step's row, its record and Decided for you say of a step no judge looked at in a Full
# access chat (as "not judged: Full auto's judge is off" where its switch is off).
NOT_JUDGED = "not judged: Full access"
# Why Full access is refused while KOLONİ runs as Windows' administrator or POSIX root - as a
# Claude Code session refuses to skip its permissions as root.
ELEVATED = (
    "Full access is not offered while KOLONİ runs as administrator (root): with no judge, its "
    "agents could change anything on this machine. Start KOLONİ as your own user."
)


def elevated() -> bool:
    """Whether KOLONİ runs elevated: Windows' administrator (`IsUserAnAdmin`), POSIX root."""
    if sys.platform == "win32":
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    else:  # (an `else`: pyrefly reads `os.geteuid` as POSIX's only so)
        return os.geteuid() == 0


def refuse_elevated(level: str | None) -> None:
    """409 (`ELEVATED`) for Full access asked for while KOLONİ runs elevated."""
    if level == FULL_ACCESS and elevated():
        raise HTTPException(409, ELEVATED)
