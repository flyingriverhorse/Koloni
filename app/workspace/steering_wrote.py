"""What KOLONİ itself last wrote of a file that steers agents (`workspace.standing_names`), by its
path (`key_of`: its folder as it resolves, the file's own name never followed): the sha256 of the
bytes KOLONİ wrote there itself - never of what the disk holds, and never the bytes (no file is held
in memory) -, when (monotonic), and from when it counts: a file a look put back (`put_back`) counts
only for looks that began at or after that look did. A write is on record once it is done; while
one is under way (`write_bytes`, git's merge of an agent's branch, a `.koloni/` file written aside
and moved into place, a file put back) a look in another thread (`merge._put_back`) at that project
waits for it to end before it reads (`settled`) - as long as the write may run, its own time limit:
it never meets a file half written, emptied, or written aside. So such a file is no command's doing
however late a look comes, and what a command wrote over it is (live: a command's look took
another agent's approved AGENTS.md back and asked about it as the command's - on CI as
`write_bytes` had it emptied; forced, as git merged it and as `.koloni/rules.md` was written
aside). Nothing under a project's `.koloni/worktrees` or `.koloni/copies` is recorded: the look
never walks them. Imports nothing of `app.workspace`, which imports it."""

import contextlib
import hashlib
import re
import sys
import threading
import time
from collections.abc import Callable, Generator
from pathlib import Path

# By `key_of`: the sha256 of what KOLONİ wrote (None: it left no file there), when, and the start
# of the look that put it back - a look that began before that one is not told it is KOLONİ's
# (0.0: KOLONİ's own write, or the user's Keep: every look's).
WROTE: dict[str, tuple[bytes | None, float, float]] = {}
# Folders under `.koloni/` whose files the look never walks: an agent's branch, a working copy.
UNWALKED = ("worktrees", "copies")
# How long a plain write of KOLONİ's may be under way (`write_bytes`, `koloni.write`, a file put
# back): a look waits for it that long at most. A merge says its own (git's time limits).
WRITE_SECONDS = 60.0
# By key: the time limit of each of KOLONİ's writes under way there, and how many have begun there
# (a look's read is taken again where one began meanwhile) - under the one lock, for the looks'
# threads and the writers'.
_FLIGHT = threading.Condition()
_UNDER_WAY: dict[str, list[float]] = {}
_BEGUN: dict[str, int] = {}


def key_of(path: Path) -> str:
    """A file's key: its folder as it resolves (a link or `/var` on the way is the same folder),
    its own name as written - a link there is never followed. Any case where the file system takes
    any (Windows, macOS)."""
    return _cased(str(path.parent.resolve() / path.name))


def _cased(key: str) -> str:
    return key.casefold() if sys.platform in ("win32", "darwin") else key


def _unwalked(key: str) -> bool:
    # (by its parts - either separator, on every platform - never a substring)
    parts = re.split(r"[\\/]", key.casefold())
    return any(
        one == ".koloni" and after in UNWALKED for one, after in zip(parts, parts[1:], strict=False)
    )


@contextlib.contextmanager
def _under_way(keys: list[str], seconds: float) -> Generator[None]:
    until = time.monotonic() + seconds
    with _FLIGHT:
        for key in keys:
            _UNDER_WAY.setdefault(key, []).append(until)
            _BEGUN[key] = _BEGUN.get(key, 0) + 1
    try:
        yield
    finally:
        with _FLIGHT:
            for key in keys:
                _UNDER_WAY[key].remove(until)
                if not _UNDER_WAY[key]:
                    del _UNDER_WAY[key]
            _FLIGHT.notify_all()


@contextlib.contextmanager
def writing(key: str | None, data: bytes) -> Generator[None]:
    """Around `workspace.write_bytes` of a file that steers agents (`key`: `key_of` it; None:
    another file): under way while it writes, then on record with `data` - a failed write leaves
    the record as it was."""
    if key is None or _unwalked(key):
        yield
        return
    with _under_way([key], WRITE_SECONDS):
        yield
        WROTE[key] = (_hashed(data), time.monotonic(), 0.0)


@contextlib.contextmanager
def writing_all(
    keys: list[str], seconds: float = WRITE_SECONDS, since: float = 0.0
) -> Generator[dict[str, bytes | None]]:
    """Around a write of KOLONİ's that is not `write_bytes`' - git's merge of an agent's branch
    (`git.merge_branch`), a `.koloni/` file written aside and moved into place (`koloni.write`),
    a file put back (`put_back`): under way while it writes, for `seconds` at most. What the writer
    fills in, by key (of `keys`), is what it vouches each holds once done (None: no file) - put on
    record, counting for the looks that began at `since` or after; a key it leaves out keeps its
    record as it was."""
    keys = [key for key in keys if not _unwalked(key)]
    vouched: dict[str, bytes | None] = {}
    with _under_way(keys, seconds):
        try:
            yield vouched
        finally:
            for key in keys:
                if key in vouched:
                    WROTE[key] = (_hashed(vouched[key]), time.monotonic(), since)


def put_back(
    restore: Callable[[Path, str, bytes | None], str | None],
    root: Path,
    rel: str,
    held: bytes | None,
    since: float = 0.0,
) -> str | None:
    """`restore` (`merge._restore`: a file put back to `held`) as KOLONİ's write on record - for the
    looks that began at `since` (the look that puts it back) or after: what it puts back was read by
    that look from the disk, and may be a command's; a look that began before is not told it is
    KOLONİ's. The user's Keep: `since` 0.0. Why it could not be, or None."""
    with writing_all([key := key_of(root / rel)], since=since) as vouched:
        if (failed := restore(root, rel, held)) is None:
            vouched[key] = held
    return failed


def settled[T](root: Path, read: Callable[[], T]) -> T:
    """`read()` of the project at `root`, taken while no write of KOLONİ's there is under way, and
    none began there meanwhile: what it meets is what a write left, never one half done. It waits
    as long as such a write may run (its own time limit); past that, as it was read."""
    here = _cased(str(root.resolve()))
    under = (here, here.rstrip("\\/") + ("\\" if sys.platform == "win32" else "/"))

    def ours(key: str) -> bool:
        return key.startswith(under[1]) or key == under[0]

    while True:
        with _FLIGHT:
            while (until := _until(ours)) is not None and (left := until - time.monotonic()) > 0:
                _FLIGHT.wait(left)
            began = sum(n for key, n in _BEGUN.items() if ours(key))
        found = read()
        with _FLIGHT:
            until = _until(ours)
            if until is None and sum(n for key, n in _BEGUN.items() if ours(key)) == began:
                return found
            if until is not None and until <= time.monotonic():
                return found  # (a write past its own limit: read as it is)


def _until(ours: Callable[[str], bool]) -> float | None:
    """The latest time limit of KOLONİ's writes under way at `ours`' keys; None: none is."""
    limits = [one for key, held in _UNDER_WAY.items() if ours(key) for one in held]
    return max(limits) if limits else None


def koloni_wrote(target: Path, held: bytes | None, since: float) -> bool:
    """Whether a file holds what KOLONİ itself wrote there at `since` or after, by the bytes it
    wrote (None: it left none there) - `held` as a settled look read it -, counting for a look that
    began at `since`."""
    wrote = WROTE.get(key_of(target))
    return (
        wrote is not None and wrote[1] >= since and wrote[2] <= since and wrote[0] == _hashed(held)
    )


def _hashed(data: bytes | None) -> bytes | None:
    return None if data is None else hashlib.sha256(data).digest()
