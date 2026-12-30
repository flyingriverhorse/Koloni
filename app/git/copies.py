"""A branch's worktree for an agent, and what git ignores or lists for a copy.
The worktree is on a branch of KOLONİ's naming (`koloni/<name>`, `branch_name`),
made from a snapshot of the user's folder as it is, opened again where an agent goes on, and
forgotten by git once its folder is gone; KOLONİ's own commit of the agents' work in it. Part of
`app.git`.
"""

import contextlib
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from functools import partial
from pathlib import Path, PurePosixPath

from app import git as core
from app.workspace import secret_in_branch

# How many ignored files a project's own list names at most (`bring_mixin`).
IGNORED_AT_ONCE = 200


def ignored(
    project: Path, paths: list[str], above: bool = False, seconds: float | None = None
) -> set[str]:
    """Those of `paths` (relative to the project, as given) that its git leaves out by .gitignore.
    That is git's own `check-ignore`, a look as `look` takes one: read only, no program of the
    repository's run. A tracked file is never one (git's rule). Empty where the project shows no
    git or git does not answer: nothing is left out then. `above`: in a subfolder of a repository
    too (`_above`), as for a copy made of what git tracks. `seconds`: its time, where not
    LOOK_SECONDS."""
    # (Not `--literal-pathspecs`, which check-ignore refuses: a name that starts with `:`,
    # pathspec magic to it, is asked from `./` on.)
    named = ((path.replace("\\", "/"), path) for path in paths)
    asked = {f"./{name}" if name.startswith(":") else name: path for name, path in named}
    if not asked:
        return set()
    try:
        git, until = core._looking(project, above, seconds)
        # (exit 1: none of them is ignored; 128: git could not say of one - those before it stand.)
        _code, out, _err = core.run(
            [
                git,
                "-c",
                "core.fsmonitor=false",
                "-c",
                "safe.bareRepository=explicit",
                *core.UNASKED,
                "check-ignore",
                "-z",
                "--stdin",
            ],
            project,
            core._left(until),
            core._nul(asked),
            **core.UNASKED_ENV,
        )
    except (core.Refused, UnicodeError):
        return set()
    said = out.decode("utf-8", "surrogateescape").split("\0")
    return {asked[name] for name in said if name in asked}


def listed(project: Path, *which: str) -> list[str] | None:
    """What a working copy of a project too big to copy whole holds (`copies.make`), in git.
    That is the files git tracks and those it does not ignore (`ls-files`, started in the project:
    relative to it, and only below it) in a repository (`_above`); a submodule, or a repository
    inside, by its folder. `which`: `ls-files`' own words, where others than these are asked for.
    None where it shows no git or git does not answer: no copy is made then.
    A look as `look` takes one: read only, no hook, filter or fetch of the repository's."""
    try:
        git = core._above(project, core.SHORT_SECONDS)
        code, out, _said = core._in(
            project,
            git,
            *core.UNASKED,
            "ls-files",
            "-z",
            *(which or ("--cached", "--others")),
            "--exclude-standard",
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        return [path for path in out.decode("utf-8").split("\0") if path] if code == 0 else None
    except (core.Refused, UnicodeDecodeError):
        return None


def matching(project: Path, patterns: Path) -> list[str]:
    """The files git does not track that the gitignore patterns in the file `patterns` name, ignored
    by git or not; none where git does not answer in time. A look: read only."""
    asks = ("ls-files", "-z", "--others", "--ignored", f"--exclude-from={patterns}")
    try:
        git, seconds = core._above(project, core.SHORT_SECONDS), core.SHORT_SECONDS
        code, out, _said = core._in(
            project, git, *core.UNASKED, *asks, seconds=seconds, **core.UNASKED_ENV
        )
        return [path for path in out.decode("utf-8").split("\0") if path] if code == 0 else []
    except (core.Refused, UnicodeDecodeError):
        return []


def committed_already(project: Path, values: Iterable[str]) -> set[str]:
    """Those of `values` that a text file of the project's last commit holds; none where git does
    not say. They reach git on its stdin, never on a command line. A look: read only."""
    asked = [one for one in values if one and not re.search(r"[\r\n\0]", one)]
    if not asked:
        return set()
    asks = ("grep", "-I", "-h", "-o", "-F", "--no-color", "-f", "-", "HEAD")
    try:
        git, told = core._above(project, core.SHORT_SECONDS), "\n".join(asked).encode("utf-8")
        code, out, _said = core._fed(
            project, git, told, *core.UNASKED, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV
        )
    except core.Refused:
        return set()
    held = set(out.decode("utf-8", "replace").splitlines()) if code == 0 else set()
    return {one for one in asked if any(one in line for line in held)}


def within(names: Iterable[str], paths: Iterable[str]) -> list[str]:
    """Those of `names` that are one of `paths`, or in one that is a folder - in any case."""
    tops = [path.casefold().rstrip("/") for path in paths]
    return [
        name for name in names if any(f"{name.casefold()}/".startswith(f"{top}/") for top in tops)
    ]


@core._chained
def tracked(tree: Path, paths: list[str]) -> list[str]:
    """The files git has (its index) that are one of `paths`, or in one. Refused where git does not
    say (no repository too): what it may have is never taken for new. A look: read only."""
    if not paths:
        return []
    asks = (*core.UNASKED, "ls-files", "-z", "--cached")
    if (git := core.find()) is None:
        raise core.Refused(core.NOT_FOUND)
    code, out, said = core._in(tree, git, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV)
    if code != 0:
        raise core.Refused(f"git ls-files failed: {core._text(out, said)[-core.TAIL :]}")
    return core.within(core._listed(out), paths)


# --- an agent's own branch --------------------------------------------------------------------
# A worktree on `koloni/<name>`, in the copies folder (`copies.make_branch`); KOLONİ's commit of
# its agents' work there; the merge into the user's branch. No hook of the repository's runs: an
# empty hooks folder, as `switch` makes one - the code is an agent's, not yet the user's.
# shortcut (security): a worktree shares the user's .git - a command of an agent in it can
# `git update-ref` their branches or write .git/config, as a command in the project can; the
# project's watch is what sees .git/config and hooks. Look closer if agents
# are ever seen to.
BRANCH_PREFIX = "koloni/"
BRANCH_CHARS = 40
KOLONI_ID = {
    "GIT_AUTHOR_NAME": "KOLONİ",
    "GIT_AUTHOR_EMAIL": "koloni@localhost",
    "GIT_COMMITTER_NAME": "KOLONİ",
    "GIT_COMMITTER_EMAIL": "koloni@localhost",
}
# What locks KOLONİ's worktrees while their agents work (`_worktree_add`): `git worktree prune`,
# `remove` or `move` of the user's (or another agent's) leaves them alone - `git worktree list
# -v` says why. KOLONİ unlocks one before it removes it (`_unlocked`).
LOCK_REASON = "KOLONİ: an agent works here; KOLONİ removes it"
# Where `git worktree add` fails for the length of its path (git for Windows: "'$GIT_DIR' too big",
# "Filename too long"; measured at a ~160-character project path, 13 Dec 2026).
LONG_PATH = re.compile(r"too big|too long", re.IGNORECASE)
PATH_TOO_LONG = "the path is too long for a git worktree"


def _slugged(said: str) -> str:
    """Small letters, digits and dashes of `said`, as a branch's name has them."""
    return "-".join(re.findall(r"[a-z0-9]+", said.lower()))


def branch_name(said: str) -> str:
    """The short name an Orchestrator gave (`login form`) as a branch's (`login-form`): small
    letters, digits and dashes. ValueError for one with none of those."""
    name = core._slugged(said)[: core.BRANCH_CHARS].strip("-")
    if not name:
        raise ValueError("on_branch: give a short name of letters and digits, as login-form")
    return name


def _on_a_branch(project: Path) -> tuple[str, Path, str]:
    """git, its folder and the branch the project is on. Refused where HEAD is on none, or has
    no commit, or a merge or the like is under way."""
    git, folder = core.repository(project)
    code, out, _said = core._in(project, git, "symbolic-ref", "-q", "--short", "HEAD")
    if code != 0:
        raise core.Refused("HEAD is detached (on no branch): switch the project to a branch first")
    if core._in(project, git, "rev-parse", "-q", "--verify", "HEAD")[0] != 0:
        raise core.Refused("the project has no commit yet: a branch starts from one")
    under_way = next(
        (what for name, what in core._UNDER_WAY.items() if (folder / name).exists()), None
    )
    if under_way:
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    return git, folder, out.decode("utf-8", "replace").strip()


# A branch starts from the user's folder as it is - a commit of it, the branch's first, made
# from an index of KOLONİ's own (`_snapshot`): what they changed, staged and made new is in it, what
# git ignores is not. What its commit says, as `git log koloni/<name>` shows it. (Its body is for
# the agents: one took the user's draft in it for a leak and removed it, K74.)
SNAPSHOT_MESSAGE = (
    "KOLONİ: your folder as {branch} began\n\n"
    "The user's folder as it was, with the work they had not committed. Merging this\n"
    "branch in KOLONİ does not commit that work. But what a later commit here takes out\n"
    "of it is taken out of the user's folder too: leave it in.\n"
)
# Why a branch starts from the user's last commit instead - said on its card.
TOO_MANY = "your folder had more new or changed files than a copy takes ({count})"
OLD_GIT = "git {version} cannot start a branch from your folder as it is - 2.40 or later can"
NOT_TAKEN = "git could not take your folder as it is ({why})"
NOT_WHOLE = "git could not read all of your folder: {said}"
UNOPENED = re.compile(r"warning: could not open directory '(.+)': Permission denied")
TOO_LONG = "it took longer than {seconds:.0f} seconds"
# One deadline for the whole snapshot - the one way into the project is held meanwhile
# (`AgentRunner._way_in`): past it the branch starts from HEAD.
SNAPSHOT_SECONDS = 180.0
# Of what git says, as much as a card's line holds: its start and its end.
WHY_CHARS = 300
# How many links and junctions at the top of the new files a snapshot steps round, at most.
MOST_LINKS = 200
# A snapshot's own index is written whole: no shared index of the user's is split off or expired
# for it, and no untracked cache is kept in it.
_OWN_INDEX = ("-c", "core.splitIndex=false", "-c", "core.untrackedCache=false")


def merge_base_known(git: str) -> bool:
    """Whether this git merges from a base it is told (`merge-tree --merge-base`, 2.40 on): what a
    branch that starts from a snapshot is measured by on its way back (`agents_share`). Apple's
    git (2.39) is older."""
    return core._version(git)[1] >= (2, 40)


def _ours(path: str) -> bool:
    """Whether a path git lists is the user's own work a snapshot weighs: not a repository inside
    (git lists one by its folder: `sub/`), not what a copy leaves out or links (`copies._apart`:
    node_modules, .venv, build - a folder of that name too), not KOLONİ's own `.koloni/` - its
    settings file, written when a project's setting is saved, would make every branch one from a
    snapshot; its rules and notes are read in the project."""
    from app.workspace import copies  # (here: copies imports git where it uses it)

    return not (
        path.endswith("/")
        or copies._apart(f"{path}/-")
        or path.replace("\\", "/").casefold().startswith(".koloni/")
    )


def _through_link(project: Path, path: str, seen: dict[str, bool]) -> str | None:
    """The link or junction a path of the folder is, or is in - what git would follow out of the
    folder (Git for Windows walks a junction as a folder); None where none is. Each place looked
    at once (`seen`, by path); one that cannot be looked at counts as one."""
    parts = path.rstrip("/").split("/")
    for at in range(1, len(parts) + 1):
        key = "/".join(parts[:at])
        if key not in seen:
            place = project / key
            try:
                seen[key] = place.is_symlink() or place.is_junction()
            except OSError:
                seen[key] = True
        if seen[key]:
            return key
    return None


def _taker(project: Path) -> tuple[Callable[..., bool], set[str]]:
    """What a snapshot takes of the user's paths (`takes(path, link=False)`: their own work, not a
    secret by its name, not a link nor through one), and the set of their own it leaves out - a
    secret, a link - filled as it is asked: said on the branch's card."""
    seen: dict[str, bool] = {}
    left: set[str] = set()

    def takes(path: str, link: bool = False) -> bool:
        if not core._ours(path):
            return False
        through = path if link else core._through_link(project, path, seen)
        if through or secret_in_branch(path):
            left.add(through or path)
            return False
        return True

    return takes, left


def _pattern(path: str) -> str:
    """A path as a .gitignore pattern that names it alone, from the top folder."""
    return "/" + re.sub(r"([\\*?\[\]!# ])", r"\\\1", path.rstrip("/"))


def _unopened(call: Callable[..., bytes], said: bytes) -> list[str]:
    """The folders git (`call`) said it may not open (`said`, all it warned of), none holding a file
    it has: left out of a snapshot. Refused where it said anything else, or has a file in one."""
    lines = [line for line in core._text(said).splitlines() if line.strip()]
    found = [core.UNOPENED.fullmatch(line.strip()) for line in lines]
    folders = [one.group(1).rstrip("/") for one in found if one]
    has = core._listed(call("ls-files", None, "ls-files", "-z", "--cached"))
    if len(folders) < len(lines) or core.within(has, folders):
        raise core.Refused(core.NOT_WHOLE.format(said=core._text(said)[-core.TAIL :]))
    return folders


def _untracked(
    project: Path, call: Callable[..., bytes], takes: Callable[..., bool], left: set[str]
) -> list[str]:
    """The user's new files git does not ignore, as a snapshot takes them: none through a link or
    a junction - one among what git lists first (`--directory`) is never walked into (one back into
    the folder would loop), one deeper in a new folder is walked but not taken -, nor what else
    `takes` (`_taker`) does not. A new folder git may not open is left out, and said (`left`);
    refused where git could not read all of the folder otherwise (a path too long): what it skips
    would be missing unsaid.
    shortcut: a junction deep in a new folder is walked by git until the snapshot's deadline;
    step round each (a walk of new folders of our own) if a big one is ever met."""
    top = core._listed(
        call(
            "ls-files",
            None,
            "ls-files",
            "-z",
            "--others",
            "--exclude-standard",
            "--directory",
            unopened=left,
        )
    )
    links = [one for one in top if one.endswith("/") and not takes(one.rstrip("/"))]
    if len(links) > core.MOST_LINKS:
        raise core.Refused(f"it has more than {core.MOST_LINKS} links or junctions")
    found = top
    if any(one.endswith("/") and one not in links for one in top):
        found = core._listed(
            call(
                "ls-files",
                None,
                "ls-files",
                "-z",
                "--others",
                "--exclude-standard",
                *(f"--exclude={core._pattern(one)}" for one in links),
                unopened=left,
            )
        )
    return [one for one in found if takes(one)]


def _left_staged(call: Callable[..., bytes], head: str, takes: Callable[..., bool]) -> None:
    """What the user staged that a snapshot does not take (`takes`: a secret, a link or a path
    through one, what is no work of theirs) and a submodule are as HEAD has them in the
    snapshot's index (out of it, where HEAD has none)."""
    parts = call("diff-index", None, "diff-index", "--cached", "-z", "--no-renames", head).split(
        b"\0"
    )
    back = []
    # (each ":<old mode> <new mode> <old id> <new id> <letter>", then its path)
    for fields, raw in zip(parts[::2], parts[1::2], strict=False):
        words, path = fields.decode("ascii", "replace").lstrip(":").split(), core._listed(raw)
        if (
            len(words) == 5
            and path
            and (words[1] == "160000" or not takes(path[0], words[1] == "120000"))
        ):
            back.append(path[0])
    if back:
        call(
            "reset",
            core._nul(back),
            "reset",
            "-q",
            head,
            "--pathspec-from-file=-",
            "--pathspec-file-nul",
        )


def _snapshot_git(
    project: Path, git: str, until: float, own: Sequence[str], more: dict[str, str]
) -> Callable[..., bytes]:
    """git for a snapshot (`_snapshot`): with its own index and switches (`own`, `more`), within
    its one deadline (`until`, on the monotonic clock). What it wrote; Refused where it failed -
    and, with `unopened`, where it said anything besides but the folders put in it (`_unopened`)."""

    def call(
        what: str, stdin: bytes | None, *args: str, unopened: set[str] | None = None, **extra: str
    ) -> bytes:
        left = until - time.monotonic()
        if unopened is not None:
            extra["LC_ALL"] = "C"  # (its warnings are read)
        try:
            if left <= 0:
                raise core.Refused(core.TOO_LONG.format(seconds=core.SNAPSHOT_SECONDS))
            code, out, said = core._fed(
                project, git, stdin, *own, *args, seconds=left, **more, **extra
            )
        except core.Refused:
            if time.monotonic() >= until:
                raise core.Refused(core.TOO_LONG.format(seconds=core.SNAPSHOT_SECONDS)) from None
            raise
        if code != 0:
            raise core.Refused(f"git {what} failed: {core._text(out, said)[-core.TAIL :]}")
        if unopened is not None and said.strip():
            unopened.update(one for one in core._unopened(call, said) if core._ours(one))
        return out

    return call


def _snapshot(
    project: Path,
    git: str,
    folder: Path,
    head: str,
    no_hooks: Path,
    most: tuple[int, int],
    branch: str,
) -> tuple[str | None, str | None, list[str]]:
    """The user's folder as it is, as a commit on `head` (the project's commit now): what HEAD
    holds with what is staged, changed and new on top - but what git ignores and what `_taker`
    does not take: a secret by its name, what is, or is in, a link or a junction (staged too). Made
    from an index of its own in the git folder (`folder`), the user's copied in for what it knows
    of each file: every git call that writes an index is given it (GIT_INDEX_FILE), none of the
    user's index, files, HEAD or branches is touched, no ref is made, and no hook, filter,
    fsmonitor, split index or untracked cache of the repository's comes into it - all of it
    within one deadline (`SNAPSHOT_SECONDS`). Returns the commit and why there is none: (None,
    None) where the folder is as HEAD has it (a branch from HEAD, as before); (None, why) where
    it has more new and changed files than `most` - (files, bytes), counted before any is read -
    or this git cannot measure a branch from it (`merge_base_known`) - and, with the commit,
    what of the user's own it left out (a secret, a link, a new folder or file nobody may open:
    said on the card). Refused where git fails, could not read all of the folder otherwise, or the
    deadline passed.
    shortcut: a submodule's own changes are not in it (its pointer as HEAD has it); look into it
    if a project with submodules is put on a branch."""
    core._drop_stale_indexes(folder)
    index = folder / f"koloni-index-{os.urandom(8).hex()}"
    until = time.monotonic() + core.SNAPSHOT_SECONDS
    no_hooks.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
            call = core._snapshot_git(
                project,
                git,
                until,
                (*core.UNASKED, "-c", f"core.hooksPath={empty}", *core._OWN_INDEX),
                {
                    "GIT_INDEX_FILE": str(index),
                    **core.UNASKED_ENV,
                    **core._no_filters(project, git, core.SHORT_SECONDS),
                },
            )
            if (folder / "index").exists():  # (as `commit` copies it: its time with it)
                shutil.copy2(folder / "index", index)
            return core._snapshot_of(project, git, call, head, most, branch)
    finally:
        for stale in (index, index.with_name(index.name + ".lock")):
            with contextlib.suppress(OSError):
                stale.unlink()


def _snapshot_of(
    project: Path,
    git: str,
    call: Callable[..., bytes],
    head: str,
    most: tuple[int, int],
    branch: str,
) -> tuple[str | None, str | None, list[str]]:
    """`_snapshot`, its index and its git (`call`) ready."""
    takes, left = core._taker(project)
    new = core._untracked(project, call, takes, left)
    changed = [
        path
        for path in core._listed(
            call(
                "diff-files",
                None,
                "diff-files",
                "--name-only",
                "-z",
                "--no-renames",
                "--ignore-submodules=all",
            )
        )
        if takes(path)
    ]
    if too_many := core._over(project, [*new, *changed], most):
        return None, core.TOO_MANY.format(count=too_many), []
    from app.workspace import copies  # (here: copies imports git where it uses it)

    if closed := {path for path in new if copies.shut(project / path)}:
        left |= closed
        new = [path for path in new if path not in closed]
    if new or changed:
        call(
            "update-index",
            core._nul([*new, *changed]),
            "update-index",
            "--add",
            "--remove",
            "-z",
            "--stdin",
        )
    core._left_staged(call, head, takes)
    tree = call("write-tree", None, "write-tree").decode("ascii").strip()
    if tree == call("rev-parse", None, "rev-parse", f"{head}^{{tree}}").decode("ascii").strip():
        return None, None, sorted(left)  # (what was left out is all there was: said)
    if not core.merge_base_known(git):
        return None, core.OLD_GIT.format(version=core._version(git)[0]), []
    return (
        call(
            "commit-tree",
            None,
            "-c",
            "commit.gpgsign=false",
            "commit-tree",
            tree,
            "-p",
            head,
            "-m",
            core.SNAPSHOT_MESSAGE.format(branch=branch),
            **core.KOLONI_ID,
        )
        .decode("ascii")
        .strip(),
        None,
        sorted(left),
    )


def _over(project: Path, paths: list[str], most: tuple[int, int]) -> str | None:
    """How many files, and how much, these are - where over `most` (files, bytes), else None.
    By what the disk says of each, nothing read; one gone since weighs nothing."""
    size = 0
    for path in paths:
        with contextlib.suppress(OSError):
            size += os.lstat(project / path).st_size
    if len(paths) <= most[0] and size <= most[1]:
        return None
    return f"{len(paths)} files, {round(size / 2**20)} MB"


def _cut(said: str) -> str:
    """What git said, as much of it as a card's line holds: its start and its end."""
    half = core.WHY_CHARS // 2
    return said if len(said) <= core.WHY_CHARS else f"{said[:half]}…{said[-half:]}"


def add_worktree(
    project: Path, tree: Path, name: str, no_hooks: Path, most: tuple[int, int]
) -> tuple[str, str, str, str | None, str | None, list[str]]:
    """Open a worktree at `tree` (a folder that is not there yet) on a new branch
    `koloni/<name>` - `-2`, `-3` where that is taken - from the user's folder as it is
    (`_snapshot`, `most` its caps), or from where the project's branch is: no hook, no filter of
    the repository's runs. Returns the branch, the project's branch it was made from and that
    one's commit (what `branch_look` holds a merge to), the snapshot it starts from (None: from
    that commit) and why not from the folder (None where it is as that commit has it) - a
    snapshot git could not make, too (`NOT_TAKEN`) - and what of the user's own the snapshot left
    out (a secret by its name, a link). Refused, with why, as `_on_a_branch`, and where git will
    not."""
    git, folder, into = core._on_a_branch(project)
    code, out, _said = core._in(
        project,
        git,
        "for-each-ref",
        "--format=%(refname:lstrip=2)",
        f"refs/heads/{core.BRANCH_PREFIX}",
    )
    taken = set(out.decode("utf-8", "replace").split()) if code == 0 else set()
    # (nor one git's record of a worktree still names - a copy that failed, its folder left or git
    # cut short: git gives that name to no other, its branch gone or not, until the next start)
    code, out, _said = core._in(project, git, "worktree", "list", "--porcelain")
    if code == 0:
        taken |= {one["branch"] for one in core._worktrees(out.decode("utf-8", "replace"))}
    try:
        name = core.branch_name(name)
    except ValueError as exc:
        raise core.Refused(str(exc)) from None
    branch, count = f"{core.BRANCH_PREFIX}{name}", 1
    while branch in taken:
        count += 1
        branch = f"{core.BRANCH_PREFIX}{name}-{count}"
    code, out, _said = core._in(project, git, "rev-parse", "--verify", "HEAD")
    sha = out.decode("ascii", "replace").strip()
    try:
        snapshot, why, left = core._snapshot(project, git, folder, sha, no_hooks, most, branch)
    except (core.Refused, OSError) as exc:  # (no branch lost for it: from HEAD, and said)
        snapshot, why, left = None, core.NOT_TAKEN.format(why=core._cut(str(exc))), []
    core.vouch(tree, project)  # (every git in it held to this project's: `_pinned`)
    code = 1  # (raised: git took too long)
    try:
        code, out, said = core._worktree_add(
            project, git, no_hooks, "-b", branch, str(tree), snapshot or sha
        )
    finally:
        # (git made the branch before the worktree failed: KOLONİ's own, a moment old - it goes,
        # only while it is at the very commit it was made at: `update-ref -d <ref> <that>`)
        if code != 0:
            with contextlib.suppress(core.Refused, OSError):
                core.drop_branch(project, tree, branch, no_hooks, at=snapshot or sha)
    if code != 0:
        said = core._text(out, said)
        if core.LONG_PATH.search(said):  # (Windows: ~160 characters of project path, measured)
            raise core.Refused(core.PATH_TOO_LONG)
        raise core.Refused(f"git worktree add failed: {said[-core.TAIL :]}")
    return branch, into, sha, snapshot, why, left


def reopen_worktree(
    project: Path,
    tree: Path,
    branch: str,
    no_hooks: Path,
    start: Sequence[str] | None,
    tip: str | None = None,
    *,
    under: Iterable[Path],
) -> tuple[str, str, str]:
    """Open a worktree at `tree` on KOLONİ's branch `branch` as it is - an agent that stopped on it
    goes on there (`add_worktree` without -b): its commits stay, new work goes on top. Returns as
    `add_worktree` does, with the `start` on record - (branch, commit) it was first made from:
    what `branch_look` holds a merge to, so a project moved off it since makes the merge the
    user's word. Refused, with why: no start on record; no such branch any more (merged,
    deleted); `tip` - the commit it stopped on (else its start) - not in it: another branch of
    that name since; git will not - it is checked out in another worktree (a record of one whose
    folder is gone goes first only where it is KOLONİ's: under `under`, its copies folders)."""
    if not branch.startswith(core.BRANCH_PREFIX):
        raise core.Refused(f"{branch} is not a branch KOLONİ made")
    if not start:
        raise core.Refused(f"where its branch {branch} was made from is not on record")
    git, _folder, _into = core._on_a_branch(project)
    code, out, _said = core._in(project, git, "rev-parse", "--verify", "-q", f"refs/heads/{branch}")
    if code != 0:
        raise core.Refused(f"there is no branch {branch} any more: merged or deleted")
    ref = out.decode("ascii", "replace").strip()
    # shortcut: no tip on record where its agent was stopped (Stop) or its copy kept, so its start
    # stands in - a later branch of that name made from the same commit passes; record the tip at
    # each of KOLONİ's commits on it if that is ever met.
    if core._in(project, git, "merge-base", "--is-ancestor", tip or start[1], ref)[0] != 0:
        raise core.Refused(
            f"its branch {branch} is not the one it stopped on: another of that name since"
        )
    # A worktree whose folder was deleted by hand stays on git's record, and git refuses the
    # branch while it does: that record alone goes, by its own path, no hook run (`drop_branch`).
    listed = core._in(
        project,
        git,
        *core.UNASKED,
        "worktree",
        "list",
        "--porcelain",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )[1]
    for one in core._gone_under(listed, core.real_tops(under)):
        if one["branch"] == branch:
            no_hooks.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
                hooks = ("-c", f"core.hooksPath={empty}")
                core._unlocked(project, git, hooks, one["path"])
                core._in(project, git, *hooks, "worktree", "remove", "--", one["path"])
    core.vouch(tree, project)
    code, out, said = core._worktree_add(project, git, no_hooks, str(tree), branch)
    if code != 0:
        raise core.Refused(
            f"its branch {branch} could not be opened again: {core._text(out, said)[-core.TAIL :]}"
        )
    return branch, start[0], start[1]


def _unlocked(project: Path, git: str, hooks: Sequence[str], path: str | Path) -> None:
    """A worktree's lock comes off before git's record of it goes - git keeps a locked one. One
    not locked is left as it is (git says so; what it says is not read)."""
    core._in(project, git, *hooks, "worktree", "unlock", "--", str(path))


def real_tops(under: Iterable[Path]) -> tuple[str, ...]:
    """These folders as `_gone_under` compares a worktree's path with them.
    (git keeps a worktree's real path: /private/var on macOS, where the folder said /var.)"""
    return tuple(os.path.join(os.path.normcase(os.path.realpath(one)), "") for one in under)


def _gone_under(listed: bytes, tops: tuple[str, ...]) -> list[dict]:
    """The worktrees `worktree list --porcelain` names (`_worktrees`) whose folder is gone, under
    one of `tops` (`real_tops`) - KOLONİ's copies folders: its own."""
    return [
        one
        for one in core._worktrees(listed.decode("utf-8", "replace"))
        if not os.path.lexists(one["path"])
        and os.path.normcase(os.path.realpath(one["path"])).startswith(tops)
    ]


def forget_worktrees(project: Path, tops: tuple[str, ...], no_hooks: Path) -> list[str]:
    """At start: git's records of KOLONİ's own worktrees whose folder is gone - under one of
    `tops`, KOLONİ's copies folders (`copies.folders`, `real_tops`) - go, each by its own path,
    unlocked first, no hook run. Nothing else: no other record (never `git worktree prune`), no
    branch, no folder. Returns the paths forgotten; Refused where git does not answer."""
    git, _folder = core.repository(project)
    code, out, said = core._in(
        project,
        git,
        *core.UNASKED,
        "worktree",
        "list",
        "--porcelain",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git worktree list failed: {core._text(out, said)[-core.TAIL :]}")
    gone = [one["path"] for one in core._gone_under(out, tops)]
    if gone:
        no_hooks.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
            hooks = ("-c", f"core.hooksPath={empty}")
            for path in gone:
                core._unlocked(project, git, hooks, path)
                core._in(project, git, *hooks, "worktree", "remove", "--", path)
    return gone


def _worktree_add(project: Path, git: str, no_hooks: Path, *args: str):
    """`git worktree add`, locked (`LOCK_REASON`), with no hook or filter of the repository's."""
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        return core._in(
            project,
            git,
            *core.UNASKED,
            "-c",
            f"core.hooksPath={empty}",
            "worktree",
            "add",
            "--lock",
            "--reason",
            core.LOCK_REASON,
            *args,
            seconds=core.COMMIT_SECONDS,
            **core.UNASKED_ENV,
            **core._no_filters(project, git, core.SHORT_SECONDS),
        )


def _names_said(tree: Path, git: str, *args: str, **more: str) -> list[str]:
    """The paths a `git diff` of `args` names, as the index spells them; Refused where git does not
    answer."""
    code, out, said = core._in(
        tree,
        git,
        "diff",
        "--name-only",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        *args,
        seconds=core.SHORT_SECONDS,
        **more,
    )
    if code != 0:
        raise core.Refused(f"git diff failed: {core._text(out, said)[-core.TAIL :]}")
    return [one.decode("utf-8", "surrogateescape") for one in out.split(b"\0") if one]


def _merge_brings(tree: Path, git: str) -> set[str]:
    """What the merge under way brings: the files MERGE_HEAD changed from any of the merge bases
    (where the branches met more than once there are several, and git merges from all of them) - a
    file the same in MERGE_HEAD and every base the merge never stages. Refused where the merge
    names no commit, or git will not say."""
    merging = core._head(tree, git, "MERGE_HEAD")
    if merging is None:
        raise core.Refused("the merge under way in its worktree names no commit")
    code, out, said = core._in(tree, git, "merge-base", "--all", "HEAD", merging)
    if code != 0:
        raise core.Refused(f"git merge-base failed: {core._text(out, said)[-core.TAIL :]}")
    return {
        name
        for base in out.decode("ascii", "replace").split()
        for name in core._names_said(tree, git, base, merging)
    }


def _merge_without(
    tree: Path, git: str, staged: list[str], mine: set[str], how: Sequence[str], listed: Path
) -> list[str]:
    """While a merge is being concluded in a worktree: what is staged there besides `mine` and
    what the user's branch brought is taken out of the index, its file left in the folder as it
    is; returns what stays staged. `how`: git's settings for it. Refused where the merge names no
    commit, or git will not (`_merge_brings`)."""
    # shortcut: a file held out (a secret) that the user's branch changed too and an agent
    # staged is taken for the merge's own; tell the two apart if that is seen.
    theirs = core._merge_brings(tree, git)
    stray = [one for one in staged if one not in mine and one not in theirs]
    if stray:
        listed.write_bytes(core._nul(stray))
        code, out, said = core._in(
            tree,
            git,
            *how,
            "reset",
            "-q",
            f"--pathspec-from-file={listed}",
            "--pathspec-file-nul",
            seconds=core.COMMIT_SECONDS,
        )
        if code != 0:
            raise core.Refused(f"git reset failed: {core._text(out, said)[-core.TAIL :]}")
    return [one for one in staged if one not in stray]


def _addable(tree: Path, git: str, paths: list[str]) -> dict[str, list[str]]:
    """Of `paths`, those `git add` is given, by how: "-u" for one its index has (`-A` refuses it
    where a rule ignores its folder), "-A" for any other - in the worktree's folder, or in the index
    as the file system takes it (another case on Windows and macOS, NFD for NFC), which `add` then
    refuses, as it does not match: said, never passed over. One the index
    lacks in any spelling, and the folder too, is staged as gone already (an agent's own `git
    rm` or `git mv`: in HEAD alone) or is nowhere (an agent committed it gone itself) - `add`
    would refuse it. So it would one git ignores there, untracked (`ignored`: the branch's own new
    .gitignore, say), and all the others with it: never forced in. Refused where git does not list
    the index."""
    code, out, said = core._in(tree, git, "ls-files", "-z", seconds=core.SHORT_SECONDS)
    if code != 0:
        raise core.Refused(f"git ls-files failed: {core._text(out, said)[-core.TAIL :]}")
    if sys.platform in ("win32", "darwin"):
        fold = lambda name: unicodedata.normalize("NFC", name).casefold()  # noqa: E731
    else:
        fold = lambda name: name  # noqa: E731
    has = set(core._listed(out))
    indexed = {fold(one) for one in has}
    there = {one for one in paths if os.path.lexists(tree / one)}
    new = [one for one in there if fold(one) not in indexed]
    there -= core.ignored(tree, new, seconds=core.SHORT_SECONDS)
    given = [one for one in paths if one in there or fold(one) in indexed]
    return {
        "-u": [one for one in given if one in has],
        "-A": [one for one in given if one not in has],
    }


@core._chained
def commit_branch(tree: Path, branch: str, paths: list[str], message: str, no_hooks: Path) -> bool:
    """Commit these files of `branch`'s worktree as they are there - made, changed or gone
    (by an agent's own `git rm`, `git rm --cached` or `git mv` too) - and nothing else, as KOLONİ,
    unsigned, with no hook or filter of the repository's: what else is staged there (an
    agent's own `git add`, a `git mv`'s new name not among them) stays staged, uncommitted.
    One spelled otherwise
    than the index does (another case; on macOS, NFD for NFC) is not among them. While a merge
    is being concluded (an agent putting a clash together) the commit is the merge's, whole, of
    these files and what the user's branch brought: anything else staged is taken out of the
    index first and stays in the folder, uncommitted (`_merge_without`). False where nothing
    of them changes (none, or an agent committed them itself). Refused, with why, where git
    will not - a cherry-pick or revert under way too - and where the worktree is on another
    branch now (an agent's `git switch`): never onto one of the user's - nor where its `.git`
    is not as KOLONİ made it (`_own_tree`)."""
    git = core._on(tree, branch)
    # (Not a repository inside, in the index already: `git add` of it would look into it.)
    if (inside := core.gitlinks(tree)) is None:
        raise core.Refused("git ls-files failed: it did not say what is in the index")
    paths = [path for path in paths if path not in inside]
    if not paths:
        return False
    under_way = core._under_way(core.repository(tree)[1])
    # (A pick's or a revert's own files are staged: KOLONİ's commit never ends one of them.)
    if under_way not in (None, "a merge"):
        raise core.Refused(f"{under_way} is under way in its worktree")
    off = core._no_filters(tree, git, core.SHORT_SECONDS)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        listed = Path(empty) / "paths"  # (a list, not a command line: any number of them)
        hooks = ("-c", f"core.hooksPath={empty}", "-c", "commit.gpgsign=false", *core.KEEP_REFLOG)
        # (none: no `add` at all - an empty list would be `add -A` of the whole worktree)
        given = core._addable(tree, git, paths)
        for how, present in given.items():
            if not present:
                continue
            listed.write_bytes(b"\0".join(path.encode("utf-8") for path in present))
            code, out, said = core._in(
                tree,
                git,
                *hooks,
                "add",
                how,
                f"--pathspec-from-file={listed}",
                "--pathspec-file-nul",
                seconds=core.COMMIT_SECONDS,
                **off,
            )
            if code != 0:
                raise core.Refused(f"git add failed: {core._text(out, said)[-core.TAIL :]}")
        staged = core._names_said(tree, git, "--cached", **off)
        # (Only macOS's file system takes an NFD name for its NFC twin: elsewhere they are two.)
        fold = partial(unicodedata.normalize, "NFC") if sys.platform == "darwin" else lambda x: x
        asked = {fold(path) for path in paths}
        # (Taken out of git by its agent, ignored and in the folder still: `--only` would add it.)
        left = asked - {fold(path) for present in given.values() for path in present}
        left = {one for one in staged if fold(one) in left and os.path.lexists(tree / one)}
        mine = [one for one in staged if fold(one) in asked]
        going, only = mine, ()
        if under_way == "a merge":
            going = core._merge_without(tree, git, staged, set(mine), hooks, listed)
        elif not left or len(mine) < len(staged):
            # shortcut: beside something else staged, that git stops tracking `left` is not
            # committed; commit from an index of KOLONİ's own if that is ever seen.
            mine = going = [one for one in mine if one not in left]
            only = ("--only", f"--pathspec-from-file={listed}", "--pathspec-file-nul")
            # (As the index spells them; not a file a folder took the place of - `--only` reads
            # the folder as a submodule, and the files under it, committed, take its place.)
            folders = {str(up) for one in staged for up in PurePosixPath(one).parents}
            kept = [one for one in mine if one not in folders or not (tree / one).is_dir()]
            listed.write_bytes(core._nul(kept))
        if not going:
            return False
        code, out, said = core._in(
            tree,
            git,
            *hooks,
            "commit",
            "-q",
            "--no-verify",
            *only,
            "-m",
            message,
            seconds=core.COMMIT_SECONDS,
            **core.KOLONI_ID,
            **off,
        )
    if code != 0:
        raise core.Refused(f"git commit failed: {core._text(out, said)[-core.TAIL :]}")
    return True


@core._chained
def paths_since(project: Path, start: str, tip: str) -> list[str]:
    """Paths touched in any commit, including deletions and merges against each parent."""
    git, _folder = core.repository(project)
    args = ("log", "--format=", "--name-only", "-z", "--no-renames", "--root", "-m")
    return core._listed(core._said_or_refused(project, git, None, *args, f"{start}..{tip}", "--"))


@core._chained
def committed_since(tree: Path, start: str) -> list[str]:
    """The files commits made in a branch's worktree changed since `start` (an agent's own
    `git commit`), by path - read only. Empty where git does not say."""
    return core._named_since(tree, start, "HEAD")


@core._chained
def built_since(tree: Path, start: str) -> list[str]:
    """The files in a branch's worktree in a folder that no copy holds (`copies.BUILT`: `dist`,
    `build`) which its git has - tracked, committed or staged with `git add -f` - and which are not
    as at `start`, by path; not one in a folder never taken (`node_modules/x/dist/`). And, in such a
    folder git had files of at `start`, those new there that git does not ignore: a build tracked
    goes in whole. Read only, no filter run. Empty where git does not say: they stay in the
    worktree, as `unsaved` tells."""
    from app.workspace import copies  # (here: it is made of what this imports)

    try:
        off = core._no_filters(tree, core.repository(tree)[0], core.SHORT_SECONDS)
    except core.Refused:
        return []

    def built(path: str) -> str | None:
        """The build folder a path is in, by its path; None for one no branch takes."""
        parts = path.split("/")
        if copies.under(parts, copies.NEVER_TAKEN):
            return None
        if "/".join(parts[:2]).casefold() in copies._LEFT_OUT:  # (KOLONİ's own)
            return None
        depth = (n for n in range(1, len(parts)) if copies.under(parts[: n + 1], copies.BUILT))
        return "/".join(parts[: next(depth, 0)]) or None

    # (a repository inside is not looked into: git would run what its own config names)
    found = core._named_since(tree, "--ignore-submodules=dirty", start, **off)
    new = {path: at for path in core.listed(tree, "--others") or () if (at := built(path))}
    if new:
        # (None listed: git did not say, or had none there)
        had = {built(path) for path in core._in_tree(tree, start, sorted({*new.values()}))}
        # (a repository inside is listed by its folder: "/" at its end)
        found += [path for path, at in new.items() if at in had and path[-1:] != "/"]
    return [path for path in found if built(path)]


def _in_tree(tree: Path, start: str, folders: list[str]) -> list[str]:
    """The files the commit `start` has in `folders`; [] where git does not say."""
    if (git := core.find()) is None:
        return []
    asks = (*core.UNASKED, "ls-tree", "-r", "-z", "--name-only", start, "--", *folders)
    code, out, _said = core._in(tree, git, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV)
    return core._listed(out) if code == 0 else []


def gitlinks(tree: Path) -> list[str] | None:
    """The repositories inside that a worktree's index has as one entry each (a submodule, an
    agent's own), by path; None where git does not say. git's own look at what is changed in one
    runs the filters its config names: none of KOLONİ's goes in (`--ignore-submodules=dirty`)."""
    if (git := core.find()) is None:
        return None
    asks = (*core.UNASKED, "ls-files", "-z", "--stage")
    code, out, _said = core._in(tree, git, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV)
    # (any bytes in a name: one that is no UTF-8 hides no other)
    has = [one for one in out.split(b"\0") if one.startswith(b"160000 ")]
    names = [one.split(b"\t", 1)[1].decode("utf-8", "surrogateescape") for one in has]
    return names if code == 0 else None


def _named_since(tree: Path, *between: str, **more) -> list[str]:
    """`git diff --name-only` of a worktree: `committed_since`, `built_since`."""
    git = core.find()
    if git is None:
        return []
    code, out, _said = core._in(
        tree,
        git,
        *core.UNASKED,
        "diff",
        "--name-only",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        *between,
        "--",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
        **more,
    )
    listed = out.split(b"\0")
    return [one.decode("utf-8", "replace") for one in listed if one] if code == 0 else []
