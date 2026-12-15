"""What KOLONİ itself last wrote of a file that steers agents (`workspace.standing_names`), by its
resolved path: the sha256 of its bytes (never the bytes: no file is held in memory), and when
(monotonic) - `math.inf` while the write is under way, so that a look in another thread
(`merge._put_back`) never finds those bytes on disk and not here. Such a file is no command's doing
then, however late its record or its seen write comes (live: a command's look took another
agent's approved AGENTS.md back and asked about it as the command's). Nothing under a project's
`.koloni/worktrees` or `.koloni/copies` is recorded: the look never walks them. Imports nothing of
`app.workspace`, which imports it."""

import contextlib
import hashlib
import math
import re
import time
from collections.abc import Generator
from pathlib import Path

WROTE: dict[str, tuple[bytes, float]] = {}
# Folders under `.koloni/` whose files the look never walks: an agent's branch, a working copy.
UNWALKED = ("worktrees", "copies")


def _unwalked(key: str) -> bool:
    # (by its parts - either separator, on every platform - never a substring)
    parts = re.split(r"[\\/]", key.casefold())
    return any(
        one == ".koloni" and after in UNWALKED for one, after in zip(parts, parts[1:], strict=False)
    )


@contextlib.contextmanager
def writing(key: str | None, data: bytes) -> Generator[None]:
    """Around `workspace.write_bytes` of a file that steers agents (`key`: its resolved path; None:
    another file): on record before the write and again after it; a failed write leaves what
    was there before."""
    if key is None or _unwalked(key):
        yield
        return
    digest = hashlib.sha256(data).digest()
    was = WROTE.get(key)
    WROTE[key] = (digest, math.inf)
    try:
        yield
    except BaseException:
        if was is None:
            WROTE.pop(key, None)
        else:
            WROTE[key] = was
        raise
    WROTE[key] = (digest, time.monotonic())


def koloni_wrote(target: Path, held: bytes | None, since: float) -> bool:
    """Whether a file holds what KOLONİ itself wrote there at `since` or after."""
    wrote = WROTE.get(str(target.resolve()))
    return (
        held is not None
        and wrote is not None
        and wrote[1] >= since
        and wrote[0] == hashlib.sha256(held).digest()
    )
