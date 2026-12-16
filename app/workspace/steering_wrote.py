"""What KOLONİ itself last wrote of a file that steers agents (`workspace.standing_names`), by its
resolved path: the sha256 of its bytes (never the bytes: no file is held in memory), and when
(monotonic) - `math.inf` while the write is under way, so that a look in another thread
(`merge._put_back`) never takes what is on disk then - the old bytes, none, or the new - for
another's doing; git's merge of an agent's branch into the project is on record so too (`merging`).
Such a file is no command's doing then, however late its record or its seen write comes (live: a
command's look took another agent's approved AGENTS.md back and asked about it as the command's,
on CI as `write_bytes` had it emptied, and as git merged it). Nothing under a project's
`.koloni/worktrees` or `.koloni/copies` is recorded: the look never walks them. Imports nothing of
`app.workspace`, which imports it."""

import contextlib
import hashlib
import math
import re
import time
from collections.abc import Generator
from pathlib import Path

WROTE: dict[str, tuple[bytes | None, float]] = {}  # (None: deleted, by a merge)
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


@contextlib.contextmanager
def merging(keys: list[str]) -> Generator[None]:
    """Around a merge KOLONİ has git make into a project (`git.merge_branch`): git, not
    `write_bytes`, writes the files that steer agents among it (`keys`: their resolved paths) - on
    record as being written while it does, then as what each holds (None: deleted), as `writing`
    has them."""
    keys = [key for key in keys if not _unwalked(key)]
    for key in keys:
        WROTE[key] = (None, math.inf)
    try:
        yield
    finally:  # (a merge stopped half way leaves what git wrote for the user: KOLONİ's all the same)
        for key in keys:
            try:
                WROTE[key] = (_hashed(_held(Path(key))), time.monotonic())
            except OSError:  # (not to be read: nothing of it is on record as KOLONİ's)
                WROTE.pop(key, None)


def koloni_wrote(target: Path, held: bytes | None, since: float) -> bool:
    """Whether a file holds what KOLONİ itself wrote there at `since` or after - or KOLONİ is
    writing it right now: emptied and not yet written (`write_bytes`), what it holds meanwhile is
    neither what was there nor what is written, and is no command's. `held`, read a moment ago,
    may be of a write since ended: what the file holds now is looked at too."""
    wrote = WROTE.get(str(target.resolve()))
    if wrote is None or wrote[1] < since:
        return False
    if wrote[1] == math.inf or _hashed(held) == wrote[0]:
        return True
    try:  # (never through a link: only the file itself is KOLONİ's)
        return not target.is_symlink() and _hashed(_held(target)) == wrote[0]
    except OSError:
        return False


def _held(target: Path) -> bytes | None:
    """What a file holds; None: it is not there."""
    try:
        return target.read_bytes()
    except FileNotFoundError:
        return None


def _hashed(data: bytes | None) -> bytes | None:
    return None if data is None else hashlib.sha256(data).digest()
