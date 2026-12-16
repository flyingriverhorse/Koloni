"""What KOLONİ itself last wrote of a file that steers agents (`workspace.standing_names`), by its
path (`key_of`: its folder as it resolves, the file's own name never followed): the sha256 of the
bytes KOLONİ wrote there itself - never of what the disk holds, and never the bytes (no file is held
in memory) - and when (monotonic). A write is on record once it is done; while one is under way
(`write_bytes`, git's merge of an agent's branch, a `.koloni/` file written aside and moved into
place, a file put back) a look in another thread (`merge._put_back`) waits for it to end before it
reads (`settled`): it never meets a file half written, emptied, or written aside. So such a file is
no command's doing however late a look comes, and what a command wrote over it is (live: a
command's look took another agent's approved AGENTS.md back and asked about it as the command's -
on CI as `write_bytes` had it emptied; forced, as git merged it and as `.koloni/rules.md` was
written aside). Nothing under a project's `.koloni/worktrees` or `.koloni/copies` is recorded: the
look never walks them. Imports nothing of `app.workspace`, which imports it."""

import contextlib
import hashlib
import re
import sys
import threading
import time
from collections.abc import Callable, Generator
from pathlib import Path

# The sha256 of what KOLONİ wrote (None: it left no file there) and when, by `key_of`.
WROTE: dict[str, tuple[bytes | None, float]] = {}
# Folders under `.koloni/` whose files the look never walks: an agent's branch, a working copy.
UNWALKED = ("worktrees", "copies")
# How long a look waits for KOLONİ's writes under way to end before it reads all the same.
SETTLE_SECONDS = 30.0
# KOLONİ's writes under way now, and how many have begun (a look's read is taken again where one
# began meanwhile): under the one lock, for the looks' threads and the writers'.
_FLIGHT = threading.Condition()
_UNDER_WAY = [0, 0]


def key_of(path: Path) -> str:
    """A file's key: its folder as it resolves (a link or `/var` on the way is the same folder),
    its own name as written - a link there is never followed. Any case where the file system takes
    any (Windows, macOS)."""
    key = str(path.parent.resolve() / path.name)
    return key.casefold() if sys.platform in ("win32", "darwin") else key


def _unwalked(key: str) -> bool:
    # (by its parts - either separator, on every platform - never a substring)
    parts = re.split(r"[\\/]", key.casefold())
    return any(
        one == ".koloni" and after in UNWALKED for one, after in zip(parts, parts[1:], strict=False)
    )


@contextlib.contextmanager
def _under_way() -> Generator[None]:
    with _FLIGHT:
        _UNDER_WAY[0] += 1
        _UNDER_WAY[1] += 1
    try:
        yield
    finally:
        with _FLIGHT:
            _UNDER_WAY[0] -= 1
            _FLIGHT.notify_all()


@contextlib.contextmanager
def writing(key: str | None, data: bytes) -> Generator[None]:
    """Around `workspace.write_bytes` of a file that steers agents (`key`: `key_of` it; None:
    another file): under way while it writes, then on record with `data` - a failed write leaves
    the record as it was."""
    if key is None or _unwalked(key):
        yield
        return
    with _under_way():
        yield
        WROTE[key] = (_hashed(data), time.monotonic())


@contextlib.contextmanager
def writing_all(keys: list[str]) -> Generator[dict[str, bytes | None]]:
    """Around a write of KOLONİ's that is not `write_bytes`' - git's merge of an agent's branch
    (`git.merge_branch`), a `.koloni/` file written aside and moved into place (`koloni.write`),
    a file put back (`merge._restore`): under way while it writes. What the writer fills in, by
    key (of `keys`), is what it vouches each holds once done (None: no file) - put on record; a
    key it leaves out keeps its record as it was."""
    keys = [key for key in keys if not _unwalked(key)]
    vouched: dict[str, bytes | None] = {}
    with _under_way():
        try:
            yield vouched
        finally:
            for key in keys:
                if key in vouched:
                    WROTE[key] = (_hashed(vouched[key]), time.monotonic())


def settled[T](read: Callable[[], T], seconds: float = SETTLE_SECONDS) -> T:
    """`read()` taken while no write of KOLONİ's is under way, and none began meanwhile: what it
    meets is what a write left, never one half done. Past `seconds`, as it was read."""
    until = time.monotonic() + seconds
    while True:
        with _FLIGHT:
            while _UNDER_WAY[0] and (left := until - time.monotonic()) > 0:
                _FLIGHT.wait(left)
            began = _UNDER_WAY[1]
        found = read()
        with _FLIGHT:
            if not _UNDER_WAY[0] and _UNDER_WAY[1] == began or time.monotonic() >= until:
                return found


def koloni_wrote(target: Path, held: bytes | None, since: float) -> bool:
    """Whether a file holds what KOLONİ itself wrote there at `since` or after, by the bytes it
    wrote (None: it left none there) - `held` as a settled look read it."""
    wrote = WROTE.get(key_of(target))
    return wrote is not None and wrote[1] >= since and wrote[0] == _hashed(held)


def _hashed(data: bytes | None) -> bytes | None:
    return None if data is None else hashlib.sha256(data).digest()
