"""What agents tried, kept in the project's own `.koloni/tries/<job>/<way>/` (`copies.TRIES`; told:
`told.everyone.LOOK_AT_IT`). An agent in a working copy writes there in its copy, which no take-in
brings in and which goes with the copy: `bring` moves it to the project as the agent's work ends.
Kept out of git (`koloni.ignored`), and never the way into the project: nothing here is part of it.

Plain functions: they read and write files."""

import contextlib
import os
import threading
from pathlib import Path, PurePosixPath

from app.agent.merge import _secret_in
from app.workspace import copies, secret_in_branch, write_bytes

# One at a time: two ways that end together never take the same free name.
_LOCK = threading.Lock()


def _put(copy: copies.Copy, path: str, to: str) -> bool:
    """Write a copy's file into the project at `to`. False, nothing written: it is or holds a secret
    (this way passes Take in by), a link is on either way, its name is not UTF-8, or the
    disk would not."""
    with contextlib.suppress(OSError, UnicodeError):
        source, target = copy.here(path), copy.there(to)
        straight = target and os.path.normcase(target) == os.path.normcase(copy.project / to)
        if not source or not target or not straight or not source.is_file():
            return False
        if secret_in_branch(path) or _secret_in(copy, path, every=True):
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        write_bytes(target, source.read_bytes())
        copies.keep_mode(source, target)
        return True
    return False


def _free(project: Path, unit: str, file: bool) -> str:
    """`unit` (`<job>/<way>`, or a file beside the ways) where the project has none of that name,
    else numbered (`svm-2`, `README-2.md`): none is ever written over."""
    at, n = PurePosixPath(unit), 1
    stem, end = (at.stem, at.suffix) if file else (at.name, "")
    while os.path.lexists(project / copies.TRIES / at):
        n += 1
        at = at.with_name(f"{stem}-{n}{end}")
    return at.as_posix()


def bring(copy: copies.Copy) -> None:
    """Move what an agent left in its copy's `.koloni/tries/` to the project's. What does not go (a
    secret, a link, over a copy's caps) stays in the copy, where its card says so, as of any file
    git ignores (`waiting.ignored_said`)."""
    top, straight = copy.here(copies.TRIES), Path(os.path.realpath(copy.root), copies.TRIES)
    if top is None or os.path.normcase(top) != os.path.normcase(straight) or not top.is_dir():
        return  # (a link to another folder of the copy: that is its work, not its tries)
    with _LOCK, contextlib.suppress(OSError, copies.TooBig):
        names: dict[str, str] = {}
        for path in copies._scan(top, stop=True)[0]:
            unit = "/".join(path.split("/")[:2])
            if unit not in names:
                names[unit] = _free(copy.project, unit, unit == path)
            to = names[unit] + path[len(unit) :]
            if _put(copy, f"{copies.TRIES}/{path}", f"{copies.TRIES}/{to}"):
                with contextlib.suppress(OSError):  # (one that stays is no reason to leave others)
                    (top / path).chmod(0o600)  # (Windows deletes no read-only file)
                    (top / path).unlink()
