"""What git is given for whatever is started in a working copy's tree (`git_env`).
It covers where git looks for a repository and the hooks it runs (none). This module is split from
`app.workspace.copies`, which gives each name on as its own."""

import contextlib
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from app.workspace import has_other_names

# Beside a copy's tree: an empty folder that git is told holds the hooks (`git_env`).
NO_HOOKS = "no-hooks"


def ceiling(tree: Path) -> str:
    """GIT_CEILING_DIRECTORIES for whatever is started in a copy's tree.
    Git looks for a repository no higher than the copies folder - never in one that folder is in.
    A value the environment already has stays after it."""
    return os.pathsep.join(
        [str(tree.parent.parent), *filter(None, [os.environ.get("GIT_CEILING_DIRECTORIES")])]
    )


def git_env(tree: Path, env: Mapping[str, str]) -> dict[str, str]:
    """What git is given for whatever is started in a copy's tree; `env` is its environment.
    It looks no higher than the copies folder (`ceiling`). It runs no hook of the repository it
    finds: its hooks folder is an empty one beside the tree (`NO_HOOKS`). It runs no fsmonitor
    and asks for no signature (a key's prompt). These come after the config `env` gives git
    already. It also keeps a branch's reflog, which a pull request's push reads its own commits
    by (`app.git.remote._made_on`). A branch's worktree is the user's own repository: its hooks
    and settings, and a `core.hooksPath` in the tree (husky's), which the agent can write. It
    uses GIT_CONFIG_PARAMETERS, not GIT_CONFIG_COUNT/KEY/VALUE: whatever holds back a variable
    with KEY in its name for a secret (KOLONİ did) leaves the count, and git stops at a count with
    no key. It does not set `safe.bareRepository=explicit`, as KOLONİ's own git has it: a
    project's tests that use a bare repository by its folder (`git -C remote.git log`) would fail
    in a copy (measured), and what such a repository's config could run (hooks, fsmonitor) is off
    here. Where git knows no user (`_nobody`), a commit is KOLONİ's: refused one,
    an agent committed with the account's name and e-mail (`git -c user.email=...`, live). Said
    first, so any name given to git goes before it. It runs git: blocking."""
    from app import git  # (here: git's executors import commands, which imports copies)

    # shortcut: a repository that a test of the project's makes in the tree commits as KOLONİ too,
    # over a `user.name` of its own (git takes what it is given before a repository's settings);
    # give it as a system config that includes the machine's own if a test is seen to fail so.
    name, email = git.KOLONI_ID["GIT_AUTHOR_NAME"], git.KOLONI_ID["GIT_AUTHOR_EMAIL"]
    koloni = f"'user.name={name}' 'user.email={email}'" if _nobody(tree, env) else None
    # shortcut: an empty core.hooksPath stops the hooks git finds in a folder, not hooks set in its
    # config (`hook.<name>.command` / `.event`: git 2.53 ran none, probed 21 Nov); turn those off
    # here too once a git that runs them is seen.
    empty = tree.parent / NO_HOOKS
    empty.mkdir(exist_ok=True)
    ours = "'" + f"core.hooksPath={empty}".replace("'", "'\\''") + "'"  # (git's own quoting)
    return {
        "GIT_CEILING_DIRECTORIES": ceiling(tree),
        "GIT_CONFIG_PARAMETERS": " ".join(
            filter(
                None,
                [
                    koloni,
                    env.get("GIT_CONFIG_PARAMETERS"),
                    ours,
                    "'core.fsmonitor=false'",
                    "'commit.gpgsign=false'",
                    "'core.logAllRefUpdates=true'",
                ],
            )
        ),
    }


def _nobody(tree: Path, env: Mapping[str, str]) -> bool:
    """Whether git knows nobody to commit as in a branch's worktree `tree`: asked of its project as
    it is now - the user may have named themselves since the worktree was made. Not where `env`
    names an author or a committer, nor for a copy that is no worktree."""
    from app import git  # (here: git's executors import commands, which imports copies)

    project = git._project_of(tree)
    if project is None or env.keys() & git.KOLONI_ID.keys():
        return False
    try:
        return git.identity(project) is None
    except git.Refused:  # (git does not say)
        return False


def exclude(project: Path, lines: Sequence[str]) -> None:
    """Put each of `lines` once into the repository's own `info/exclude`.
    That makes git ignore KOLONİ's worktrees and copies in `.koloni/` (`copies.EXCLUDED`) with no
    line in the user's .gitignore. The file is where git reads it (`--git-path`: in a linked
    worktree, the main repository's), and its other lines are kept. It is never written through a
    link (nor where `info/`, or git's folder, is a link or a junction to elsewhere) or over
    another name of a file elsewhere. Refused, with why, where git does not say where it is or it
    cannot be written."""
    from app import git  # (here: git's executors import commands, which imports copies)

    exe, _folder = git.repository(project)
    said = git._said_or_refused(project, exe, None, "rev-parse", "--git-path", "info/exclude")
    path = Path(project, said.decode("utf-8", "surrogateescape").strip())
    try:
        # (nor where `info/`, or git's folder, is a link or a junction to elsewhere)
        for folder in (path.parent, path.parent.parent):
            real = os.path.join(os.path.realpath(folder.parent), folder.name)
            if os.path.normcase(os.path.realpath(folder)) != os.path.normcase(real):
                raise OSError(f"{folder} is a link, or a junction")
        there = os.path.lexists(path)
        if there and (path.is_symlink() or has_other_names(path)):
            raise OSError("it is a link, or another name of a file elsewhere")
        had = path.read_bytes() if there else b""  # (bytes: what else it holds stays as it is)
        missing = [line.encode() for line in lines if line.encode() not in had.splitlines()]
        if not missing:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        ends = b"" if not had or had.endswith(b"\n") else b"\n"
        temp = path.with_name(f"{path.name}.koloni-tmp")
        temp.unlink(missing_ok=True)  # (never written through one a command left there)
        temp.write_bytes(had + ends + b"".join(line + b"\n" for line in missing))
        os.replace(temp, path)
    except OSError as exc:
        raise git.Refused(f"{path} could not be written: {exc}") from None


def may_hold_work(folder: Path, tree: str) -> bool:
    """Whether a copy's folder left over at a start may hold work no card keeps (`copies.clear`):
    a worktree whose note is gone (`copies.unread_worktree`) - unless git says its `tree` holds
    nothing but commits, which its branch keeps: a decided card's note goes first
    (`copies.forget`), and its folder, left by a removal that failed, goes at the next start.
    Nor one whose HEAD is on no branch (detached): its own commits would lose their only name - on
    a branch, HEAD is that branch's tip. "git did not say" keeps it, and so does a `.git` that does
    not verify (`git._own_tree`), or one outside its project no record vouches for, unlooked at."""
    from app import git  # (here: copies imports this; git's executors import commands)
    from app.workspace import copies  # (here: copies imports this; git's executors import commands)

    if not copies.unread_worktree(folder):
        return False
    if git._project_of(folder / tree) is None:  # (no project vouches for its git: none is run)
        return True
    if git.unsaved(folder / tree) is not None:  # (first: one that does not verify runs no git)
        return True
    seen = git.where(folder / tree)  # (None: git did not say)
    return not (seen and seen["branch"])


def drop_project(project: Path, runtime_root: Path) -> None:
    """Take a project's worktrees and copies away once its record is gone.
    Its delete waited for no work of it to be left. This runtime root's worktrees and copies in
    the project's `.koloni/` go with it, each as `copies.remove` deletes one (its links as
    links), and so do git's records of those worktrees. A worktree whose note is gone
    (`copies.unread_worktree`) is not deleted: only its links are taken away. Their folders go
    too where nothing else is left in them, and the project is no longer looked in (`folders`).
    What cannot be deleted stays. The branches stay: they are the repository's."""
    from app import git  # (here: copies imports this; git's executors import commands)
    from app.workspace import copies  # (here: copies imports this; git's executors import commands)

    for area in (copies.WORKTREES, copies.FOLDER):
        held = copies.in_project(project, runtime_root, area)
        if held is None or not held.is_dir():
            continue
        for entry in copies._entries(held):
            with contextlib.suppress(OSError, ValueError):
                if not copies.unread_worktree(Path(entry.path)):
                    copies._remove(Path(entry.path))
                elif not copies._is_link(Path(entry.path)):  # (kept: its links go, as `clear`'s)
                    copies._unlink_links(Path(entry.path))
        for empty in (held, held.parent, held.parent.parent):
            with contextlib.suppress(OSError):
                ignore = (
                    empty / ".gitignore"
                )  # (the area's own, `copies.make`: when it is all left)
                if empty == held.parent and os.listdir(empty) == [ignore.name]:
                    ignore.unlink()
                empty.rmdir()
        if area == copies.WORKTREES:
            with contextlib.suppress(git.Refused, OSError):
                tops = git.real_tops([held])
                git.forget_worktrees(Path(project), tops, Path(runtime_root) / "no-hooks")
    copies._PROJECTS.get(copies._runtime_key(runtime_root), set()).discard(
        os.path.realpath(project)
    )
