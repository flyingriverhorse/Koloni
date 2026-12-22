"""Whether a commit, or any commit of a branch, holds a secret KOLONİ knows - asked before a branch
is kept or pushed. Fails closed. Part of `app.git`."""

import math
from collections.abc import Iterable, Sequence
from pathlib import Path

from app import git as core


class OutOfTime(core.Refused):
    """A look passed its `deadline` (`held_since`, `holding`): what it had not read yet is not
    known - never read as holding none."""


def _in_time(deadline: float) -> None:
    """OutOfTime once `deadline` (`time.monotonic`'s) has come."""
    if core.time.monotonic() >= deadline:
        raise core.OutOfTime("the look for a secret did not finish in time")


def holding(
    project: Path,
    tip: str,
    paths: Iterable[str],
    needles: Sequence[bytes],
    deadline: float = math.inf,
) -> list[str]:
    """Of these files at commit `tip` (`branch_look`'s), those that hold any of `needles` (bytes).
    A file holds one if its content there - what a merge of the commit brings in - or its path
    does: read from git's objects, as stored, no filter. Fails closed: a file that cannot be read
    counts as holding one - but a submodule, which has no content here, does not. `paths`: files
    the branch did not delete. [] where there are no `needles`. Refused as `repository`, and where
    git cannot be started or does not answer in time; OutOfTime past `deadline`."""
    git, _folder = core.repository(project)
    found = []
    for path in paths if needles else ():
        core._in_time(deadline)
        code, out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "cat-file",
            "blob",
            f"{tip}:{path}",
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0:
            kind = core._in(
                project,
                git,
                *core.UNASKED,
                "cat-file",
                "-t",
                f"{tip}:{path}",
                seconds=core.SHORT_SECONDS,
                **core.UNASKED_ENV,
            )[1].strip()
            if kind != b"commit":
                found.append(path)
        elif any(needle in out or needle in path.encode() for needle in needles):
            found.append(path)
    return found


def held_since(
    project: Path,
    start: str,
    tip: str,
    needles: Sequence[bytes],
    branch: str | None = None,
    deadline: float = math.inf,
) -> bool:
    """Whether a commit from `start` to `tip`, or a file it wrote, holds one of `needles` (bytes).
    `start` "": every commit `tip` holds, its root ones too (a first push, to an empty remote).
    The commits are the agents' steps a squashed branch keeps; with `branch`, a commit its reflog
    names (one amended away) counts too. A commit is read whole, as git keeps it (its message,
    author and committer). A file it wrote is one it added or changed (all of a root commit's, a
    merge's against each parent), checked as `holding` checks it. False where there are no
    `needles`. Fails closed: where git fails to list the commits, to read one or to list the files
    it wrote, it holds one. Refused as `repository`, and where git cannot be started or does not
    answer in time; OutOfTime past `deadline` (`time.monotonic`'s): each git call has its own
    seconds, but one runs for every commit and every file it wrote."""
    if not needles:
        return False
    git, _folder = core.repository(project)
    logged: list[str] = []
    if branch is not None:
        code, out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "rev-list",
            "-g",
            f"refs/heads/{branch}",
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0:
            return True
        logged = out.decode("ascii", "replace").split()
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "rev-list",
        *([f"^{start}"] if start else []),
        tip,
        *logged,
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        return True
    for commit in out.decode("ascii", "replace").split():
        core._in_time(deadline)
        code, raw, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "cat-file",
            "commit",
            commit,
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0 or any(needle in raw for needle in needles):
            return True
        code, files, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "diff-tree",
            "--no-commit-id",
            "--root",
            "-m",
            "-r",
            "-z",
            "--name-only",
            "--diff-filter=d",
            "--no-renames",
            commit,
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0 or core.holding(
            project,
            commit,
            {one.decode("utf-8", "replace") for one in files.split(b"\0") if one},
            needles,
            deadline,
        ):
            return True
    return False
