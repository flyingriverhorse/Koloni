"""What the checks of a disposable delete (`app.shell.disposable`) ask of the project's git, and
whether git tracks a secret before a read of git runs unasked (`tracked_secret`), beside the
`app.git` package and asking as it asks."""

import os
import time
from pathlib import Path

from app.git import (
    SHORT_SECONDS,
    UNASKED,
    UNASKED_ENV,
    Refused,
    _in,
    _left,
    _looking,
    _said,
    repository,
    run,
)
from app.workspace import secret_files, secret_held, secret_in_project

# What the checks of a disposable delete ask of the project's git
# (`app.shell.disposable`) - looks as `where` takes them: read only, no program of the repository's
# run, None where git does not answer.


def default_branch(project: Path) -> str | None:
    """The project's default branch: the remote's (origin/HEAD), else the one git starts a
    repository on (init.defaultBranch), else main or master where there is one; None where
    git says none of these."""
    try:
        git, until = _looking(project)
        remote = (
            _said(project, git, until, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
            or ""
        ).strip()
        if remote.startswith("origin/") and remote != "origin/":
            return remote.removeprefix("origin/")
        started = (
            _said(project, git, until, "config", "--get", "init.defaultBranch") or ""
        ).strip()
        return started or next(
            (
                name
                for name in ("main", "master")
                if _said(project, git, until, "rev-parse", "--verify", "-q", f"refs/heads/{name}")
                is not None
            ),
            None,
        )
    except Refused:
        return None


def ahead(project: Path, base: str, branch: str) -> int | None:
    """How many commits the local `branch` has that the local `base` has not; None where git
    does not say (either is no local branch)."""
    try:
        said = _said(
            project,
            *_looking(project),
            "rev-list",
            "--count",
            f"refs/heads/{base}..refs/heads/{branch}",
            "--",
        )
    except Refused:
        return None
    return int(said) if said and said.strip().isdigit() else None


def kept_under(project: Path, rel: str) -> bool | None:
    """Whether git keeps a file at `rel` (the project's, `/` between its parts) or below it, in
    any case of its letters (NTFS and APFS open `build` as `Build`): one it tracks, or a new one
    it does not ignore (`!build/keep.txt` under `build/*`); None where git does not say.
    (Not `_in`: its `--literal-pathspecs` turns off the pathspec's `icase`.)"""
    try:
        git, until = _looking(project)
        code, out, _said = run(
            [
                git,
                "-c",
                "core.fsmonitor=false",
                "-c",
                "safe.bareRepository=explicit",
                *UNASKED,
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                f":(literal,icase){rel}",
            ],
            project,
            _left(until),
            **UNASKED_ENV,
        )
    except Refused:
        return None
    return bool(out) if code == 0 else None


def not_committed(tree: Path) -> list[str] | None:
    """What a worktree's folder holds that none of its commits does, as git's own look before
    `worktree remove` may not see it: a changed file, a new one it does not ignore (whatever
    `status.showUntrackedFiles` says), a tracked one marked skip-worktree or assume-unchanged,
    whose changes git hides - and "HEAD" where its last commit is on no branch, tag or remote
    (a detached one's: its reflog goes with the worktree); None where git does not say."""
    try:
        git, until = _looking(tree)
        changed = _said(
            tree, git, until, "ls-files", "-z", "--modified", "--others", "--exclude-standard"
        )
        tagged = _said(tree, git, until, "ls-files", "-z", "-v")
        alone = _said(
            tree,
            git,
            until,
            "rev-list",
            "-n1",
            "HEAD",
            "--not",
            "--branches",
            "--tags",
            "--remotes",
        )
    except Refused:
        return None
    if changed is None or tagged is None or alone is None:
        return None
    return (
        [one for one in changed.split("\0") if one]
        + [one[2:] for one in tagged.split("\0") if one and not one.startswith("H ")]
        + (["HEAD"] if alone.strip() else [])
    )


def left_out(tree: Path) -> list[str] | None:
    """What git leaves out by its ignore rules in a worktree's folder - a file, or a folder as one
    (`build/`) -, which `worktree remove` deletes with it; None where git does not say."""
    try:
        said = _said(
            tree,
            *_looking(tree),
            "ls-files",
            "-z",
            "--others",
            "--ignored",
            "--exclude-standard",
            "--directory",
        )
    except Refused:
        return None
    return None if said is None else [one for one in said.split("\0") if one]


def same_repository(project: Path, folder: Path) -> bool:
    """Whether git run in `folder` is the project's own: the same top folder and git folder
    (`rev-parse --show-toplevel --git-common-dir`) - not a repository of its own in it, a
    worktree's, nor a bare one (it has no top folder, and `_in` uses no bare one it was not
    named: a mirror.git/ in the project). False where git does not say."""
    try:
        git, until = _looking(project)

        def found(where: Path) -> tuple[str, ...] | None:
            code, out, _said = _in(
                where,
                git,
                *UNASKED,
                "rev-parse",
                "--path-format=absolute",
                "--show-toplevel",
                "--git-common-dir",
                seconds=_left(until),
                **UNASKED_ENV,
            )
            lines = out.decode("utf-8", "replace").splitlines()
            return (
                tuple(os.path.normcase(os.path.realpath(line)) for line in lines)
                if (code == 0 and len(lines) == 2)
                else None
            )

        own = found(project)
        return own is not None and found(folder) == own
    except Refused:
        return False


# Why git may not read unasked (`git_secret`), named by the file - its lines never.
TRACKS = "this repository tracks a file named as a secret ({path})"
IN_HISTORY = "this repository's history holds a file named as a secret ({path})"
# ...where no ref holds it, only a commit reset away (G19: the user finds it with `git reflog`).
IN_REFLOG = "a commit git still keeps in its reflog holds a file named as a secret ({path})"
IN_FOLDER = "this folder holds a file named as a secret ({path})"
# Every commit git could print: of any ref, its reflog's (one reset away, a stash's), each merge's
# side too - not simplified away (a side branch that added then removed one).
_EVERY_COMMIT = ("log", "--all", "--reflog", "--full-history")
_REF_COMMITS = ("log", "--all", "--full-history")  # (...and of a ref alone: not its reflog's)
_NAMES = ("--format=", "--name-only", "-z", "--")  # (the files those commits change, by name)
# The most secret files' names one look of history is told (a longer list: not looked, refused).
MOST_LOOKED = 64


def tracked_secret(project: Path) -> str | None:
    """Why git's diff, log and show could print a secret's lines in the project's repository
    without naming it: a file named as a secret (`secret_in_project`) git tracks - in its index or
    at HEAD (`TRACKS`) -, or one the folder holds that a commit of any ref holds (`IN_HISTORY`:
    committed once, untracked since). None for none; "" where git does not say (fails closed). A
    file git ignores or never took is no such file. Read as the other looks here are (no program
    of the repository's, no fetch), within `SHORT_SECONDS`."""
    held = secret_files(project)
    try:
        git, until = repository(project)[0], time.monotonic() + SHORT_SECONDS
        index = _said(project, git, until, "ls-files", "-z", "--cached")
        head = _said(project, git, until, "ls-tree", "-r", "-z", "--name-only", "HEAD")
        # (no HEAD yet - a repository with no commit - lists nothing there)
        unborn = (
            head is None
            and _said(project, git, until, "rev-parse", "-q", "--verify", "HEAD") is None
        )
        logged = (
            _said(project, git, until, *_EVERY_COMMIT, "-1", "--format=%H", "--", *held)
            if held and len(held) <= MOST_LOOKED and not unborn
            else ""
        )
        # (where only the reflog holds it: said so - None, git not answering, says history)
        refs = (
            _said(project, git, until, *_REF_COMMITS, "-1", "--format=%H", "--", *held)
            if logged and logged.strip()
            else None
        )
        reflog = refs is not None and not refs.strip()
        # (G36: named by what those commits hold - not the folder's other secret files)
        names = (
            _said(project, git, until, *(_EVERY_COMMIT if reflog else _REF_COMMITS), *_NAMES, *held)
            if logged and logged.strip()
            else None
        )
    except Refused:
        return ""
    if index is None or head is None and not unborn or logged is None or len(held) > MOST_LOOKED:
        return ""
    paths = dict.fromkeys(one for one in f"{index}\0{head or ''}".split("\0") if one)
    found = next((one for one in paths if secret_in_project(one)), None)
    if found is not None:
        return TRACKS.format(path=found)
    if not logged.strip():
        return None
    there = [one.strip() for one in (names or "").split("\0")]
    there = list(dict.fromkeys(one for one in there if one and secret_in_project(one)))
    return (IN_REFLOG if reflog else IN_HISTORY).format(path=", ".join((there or held)[:3]))


def git_secret(root: Path) -> str | None:
    """Why git may not read unasked in `root` (`commands.reads_here`), in words (`TRACKS`,
    `IN_HISTORY`, `IN_FOLDER`; "" where git does not say) - None for none. A folder with no `.git`
    of its own, where git reads a repository above it if any: a secret file in the folder
    (`secret_held`), as git's tracking of it is not asked there. Blocking."""
    if not os.path.lexists(root / ".git"):
        held = secret_held(root)
        return None if held is None else IN_FOLDER.format(path=held)
    return tracked_secret(root)


def git_held_back(command: str, root: Path, at_root: bool, cwd: str = ".") -> str | None:
    """For a git line that would run unasked but for a secret (`commands.reads_here`): why, in
    words (`git_secret`; "" where git did not say) - None where that is not why. Blocking."""
    from app.shell import commands  # (here: it reads this module)

    words = commands._words(command.strip())
    if not (at_root and words and commands._program(words[0]) == "git"):
        return None
    if commands.looks_bare(root) or not commands.only_reads(command):
        return None
    return git_secret(root) if commands._named_here(command, root, cwd) else None
