"""What KOLONİ itself last wrote of a file that steers agents (`workspace.standing_names`), by its
resolved path: the bytes, and when (monotonic) - `math.inf` while the write is under way, so that
a look in another thread (`merge._put_back`) never finds those bytes on disk and not here. Such a
file is no command's doing then, however late its record or its seen write comes (live: a
command's look took another agent's approved AGENTS.md back and asked about it as the command's).
Imports nothing of `app.workspace`, which imports it."""

import contextlib
import math
import time
from collections.abc import Generator
from pathlib import Path

WROTE: dict[str, tuple[bytes, float]] = {}


@contextlib.contextmanager
def writing(key: str | None, data: bytes) -> Generator[None]:
    """Around `workspace.write_bytes` of a file that steers agents (`key`: its resolved path; None:
    another file): on record before the write and again after it; a failed write leaves what
    was there before."""
    if key is None:
        yield
        return
    was = WROTE.get(key)
    WROTE[key] = (data, math.inf)
    try:
        yield
    except BaseException:
        if was is None:
            WROTE.pop(key, None)
        else:
            WROTE[key] = was
        raise
    WROTE[key] = (data, time.monotonic())


def koloni_wrote(target: Path, held: bytes | None, since: float) -> bool:
    """Whether a file holds what KOLONİ itself wrote there at `since` or after."""
    wrote = WROTE.get(str(target.resolve()))
    return held is not None and wrote is not None and wrote[1] >= since and wrote[0] == held
