"""What agents tried, kept in the project's own `.koloni/tries/<job>/<way>/` (`copies.TRIES`; told:
`told.everyone.LOOK_AT_IT`). An agent in a working copy writes there in its copy, which no take-in
brings in and which goes with the copy: `bring` moves it to the project as the agent's work ends.
And the ways of /best that were not taken (`keep_way`). Kept out of git, and never the way into the
project: nothing here is part of it.

Plain functions: they read and write files."""

import contextlib
import os
import threading
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from app import git
from app.agent.merge import _secret_in
from app.workspace import copies, koloni, secret_in_branch, write_bytes

# One at a time: two ways that end together never take the same free name.
_LOCK = threading.Lock()


def out_of_git(project: str | Path) -> bool:
    """Whether the repository's own exclude file has `copies.EXCLUDED` already. (A linked worktree's
    `.git` is a file: False, and `keep_out` looks where git says.)"""
    with contextlib.suppress(OSError):
        had = Path(project, ".git", "info", "exclude").read_bytes().splitlines()
        return all(line.encode() in had for line in copies.EXCLUDED)
    return False


def keep_out(project: str | Path) -> None:
    """Have git ignore the tries before an Orchestrator that works in the project itself writes one:
    its own `git add -A` would take them. (Where an agent gets a branch, that says it:
    `copies.make_branch`.) Where git will not, they show as any new file."""
    with contextlib.suppress(git.Refused, OSError):
        copies.exclude(Path(project), copies.EXCLUDED)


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
    top = copy.here(copies.TRIES)
    if top is None or not top.is_dir():
        return
    with _LOCK, contextlib.suppress(OSError, copies.TooBig):
        names: dict[str, str] = {}
        for path in copies._scan(top, stop=True)[0]:
            unit = "/".join(path.split("/")[:2])
            if unit not in names:
                names[unit] = _free(copy.project, unit, unit == path)
            to = names[unit] + path[len(unit) :]
            if _put(copy, f"{copies.TRIES}/{path}", f"{copies.TRIES}/{to}"):
                (top / path).unlink()
        koloni.ignored(str(copy.project))


def way_at(job: str | None, branch: str) -> str:
    """Where a way of /best that was not taken is kept: by its chat's title and its branch."""
    named = git._slugged(job or "")[: git.BRANCH_CHARS].strip("-") or "best-way"
    return f"{copies.TRIES}/{named}/{git._slugged(branch.removeprefix(git.BRANCH_PREFIX))}"


def keep_way(copy: copies.Copy, paths: Iterable[str], at: str) -> bool:
    """Copy the files a way of /best changed to `at`; whether any is there. One discarded, sent on
    and discarded again is there as it was last."""
    with _LOCK:
        kept = [_put(copy, path, f"{at}/{path}") for path in paths]
        koloni.ignored(str(copy.project))
    return any(kept)
