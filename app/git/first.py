"""A folder made a git repository, with its first commit, by KOLONİ (0.1.14): every agent works on
a branch of its own, and a branch starts from a commit. Done where a project is added that is in no
repository, or is one with no commit yet - and from the Project page's button for one added before.
Never in a place KOLONİ does not open, nor in a folder inside a bigger repository.

The commit is KOLONİ's, as its other commits are: its own name, no hook, filter or signing of the
user's. It holds what a branch's snapshot would take of the folder and no more: no secret by its
name or holding one KOLONİ knows, no link nor what is through one, no repository inside, nothing of
KOLONİ's own `.koloni/`, no file over `FIRST_MOST`; where the folder has no .gitignore, no folder of
dependencies or build output either (a copy's: `copies.NOT_COPIED`, `copies.LINKED`). What is left
out is said, and - but for a file left out for what it holds, one that could not be read, and
`.koloni/` - kept out by the repository's own `info/exclude`, never a file of the user's. Part of
`app.git`."""

import os
import tempfile
import time
from pathlib import Path

from app import git as core
from app.workspace import not_a_project, secret_in_branch

FIRST_MESSAGE = "KOLONİ: this folder's first commit"
# A bigger file is left untracked: GitHub warns over 50 MB, and refuses one over 100.
FIRST_MOST = 50 * 2**20
# How many names of each kind of what was left out are said.
FIRST_FEW = 3
NOT_OWN_GIT = "its .git is not a folder of its own (a link, or a file naming one elsewhere)"
# Why a path is left untracked, by kind: each said with its names (`_first_said`), but LEFT_HOLDS.
LEFT_REPOSITORY = "a git repository of its own; kept out in .git/info/exclude"
LEFT_LINK = "a link, or in one; kept out in .git/info/exclude"
LEFT_SECRET = "a secret by its name; kept out in .git/info/exclude"
LEFT_BIG = "over 50 MB; kept out in .git/info/exclude"
LEFT_DEPENDENCIES = "dependencies or build output; kept out in .git/info/exclude"
LEFT_OWN = (
    "KOLONİ's own folder: commit .koloni/rules.md or settings.json yourself to keep them in git"
)
LEFT_UNREAD = "could not be read"
LEFT_HOLDS = "holding a secret KOLONİ knows, not named"
# The kinds kept out in `info/exclude` by their path; the others stay in sight in `git status`.
LEFT_EXCLUDED = (LEFT_REPOSITORY, LEFT_LINK, LEFT_SECRET, LEFT_BIG)


def first_wanted(project: Path) -> bool:
    """Whether KOLONİ makes this folder's first commit: no `.git` in it or any folder above it, or
    a `.git` folder of its own whose HEAD has no commit. False for a repository with a commit, or
    a folder inside a bigger one. Refused, with why, where one is wanted but not made: a place
    KOLONİ does not open (a home folder, a drive's root), git not found, a `.git` that is no folder
    of its own."""
    if why := not_a_project(project):
        raise core.Refused(f"KOLONİ does not work there: {why}")
    dot = project / ".git"
    if not os.path.lexists(dot):
        if any(os.path.lexists(above / ".git") for above in project.parents):
            return False
        if core.find() is None:
            raise core.Refused(core.NOT_FOUND)
        return True
    git, _folder = core.repository(project)
    if core._in(project, git, *core.UNASKED, "rev-parse", "-q", "--verify", "HEAD")[0] == 0:
        return False
    if dot.is_symlink() or dot.is_junction() or not dot.is_dir():
        raise core.Refused(core.NOT_OWN_GIT)
    return True


def first_commit(project: Path, no_hooks: Path) -> str | None:
    """Make the folder a git repository (`git init`) where it is none, and its first commit; what
    was done, said for the user. None where there is nothing to do (`first_wanted`). Refused, with
    why, where it is not done; a `.git` made before git failed is left for a retry to finish.
    In a repository with no commit, what was staged is weighed again as it is on disk."""
    if not core.first_wanted(project):
        return None
    made = not os.path.lexists(project / ".git")
    git = core.find() or "git"
    if made:
        code, out, said = core._in(
            project,
            git,
            *core.UNASKED,
            "init",
            "-q",
            seconds=core.SHORT_SECONDS,
            **core.UNASKED_ENV,
        )
        if code != 0:
            raise core.Refused(f"git init failed: {core._text(out, said)[-core.TAIL :]}")
    from app.workspace import copies  # (here: copies imports git where it uses it)

    # (Before git walks the folder: what is never committed is never walked.)
    plain = not os.path.lexists(project / ".gitignore")
    names = sorted(copies.NOT_COPIED - {".git"} | copies.LINKED) if plain else []
    copies.exclude(project, [*copies.EXCLUDED, *(f"{name}/" for name in names)])
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        call = core._snapshot_git(
            project,
            git,
            time.monotonic() + core.SNAPSHOT_SECONDS,
            (
                *core.UNASKED,
                *("-c", f"core.hooksPath={empty}", "-c", "commit.gpgsign=false"),
                *("-c", "gc.auto=0", "-c", "maintenance.auto=false"),
            ),
            {**core.UNASKED_ENV, **core._no_filters(project, git, core.SHORT_SECONDS)},
        )
        call("read-tree", None, "read-tree", "--empty")
        takes, left = core._first_taker(project)
        taken = core._untracked(project, call, takes)
        if too := core._over(project, taken, (copies.MAX_FILES, copies.MAX_BYTES)):
            raise core.Refused(f"it is too big for KOLONİ to commit ({too}): commit it yourself")
        kept_out = [one for kind in core.LEFT_EXCLUDED for one in left.get(kind, [])]
        copies.exclude(project, [core._pattern(one) for one in kept_out])
        if taken:
            call("update-index", core._nul(taken), "update-index", "--add", "-z", "--stdin")
        call(
            "commit",
            None,
            *("commit", "-q", "--no-verify", "--allow-empty", "-m", core.FIRST_MESSAGE),
            **core.KOLONI_ID,
        )
        sha = call("rev-parse", None, "rev-parse", "--short", "HEAD").decode("ascii").strip()
        if plain:  # (named once committed: the folders git was told to leave out, as it finds them)
            ignored = call(
                "ls-files",
                None,
                *("ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory"),
            )
            left[core.LEFT_DEPENDENCIES] = [
                one
                for one in core._listed(ignored)
                if one.endswith("/") and one.rstrip("/").rsplit("/", 1)[-1].casefold() in names
            ]
    return core._first_said(made, len(taken), sha, left)


def _first_taker(project: Path):
    """What a first commit takes of the paths git lists (`takes(path)`, as `_untracked` asks it),
    and what it leaves out, by why (`left`) - filled as it is asked. The secrets KOLONİ knows are
    looked for as take_in looks for them: UTF-8 and UTF-16-LE."""
    from app.shell import secret_set  # (here: it reads commands, which reads app.git)

    known = secret_set.checked()
    forms = [form for one in known for form in (one.encode(), one.encode("utf-16-le"))]
    seen: dict[str, bool] = {}
    left: dict[str, list[str]] = {}

    def takes(path: str, link: bool = False) -> bool:
        why, named = core._first_left(project, path, seen, forms)
        if why is not None and named not in left.setdefault(why, []):
            left[why].append(named)
        return why is None

    return takes, left


def _first_left(
    project: Path, path: str, seen: dict[str, bool], forms: list[bytes]
) -> tuple[str | None, str]:
    """Why a path git lists is left out of a first commit (None: taken), and the path named for
    it - the link it is through. A folder git lists whole is walked, but a repository inside (git
    lists one as `name/`). A file that cannot be read is left out: it may hold a secret."""
    if path.endswith("/"):
        return core.LEFT_REPOSITORY, path
    if path.replace("\\", "/").split("/")[0].casefold() == ".koloni":
        return core.LEFT_OWN, ".koloni/"
    if through := core._through_link(project, path, seen):
        return core.LEFT_LINK, through
    place = project / path
    if place.is_dir():
        return None, path
    if secret_in_branch(path):
        return core.LEFT_SECRET, path
    try:
        if os.lstat(place).st_size > core.FIRST_MOST:
            return core.LEFT_BIG, path
        data = place.read_bytes() if forms else b""
    except OSError:
        return core.LEFT_UNREAD, path
    if any(form in data or form in path.encode("utf-8", "surrogateescape") for form in forms):
        return core.LEFT_HOLDS, path
    return None, path


def _first_said(made: bool, count: int, sha: str, left: dict[str, list[str]]) -> str:
    """What the user is told of a first commit: what was done, and what was left untracked."""
    files = f"{count} file{'' if count == 1 else 's'}"
    said = (
        f"KOLONİ made this folder a git repository and committed {files} as its first commit"
        if made
        else f"KOLONİ committed {files} as this repository's first commit"
    ) + f" ({sha})"
    told = []
    for why, paths in left.items():
        if why == core.LEFT_HOLDS:  # (its name may be the secret: counted, never named)
            told.append(f"{len(paths)} file{'' if len(paths) == 1 else 's'} {why}")
        elif paths:
            few = ", ".join(paths[: core.FIRST_FEW])
            more = len(paths) - core.FIRST_FEW
            told.append(f"{few}{f' and {more} more' if more > 0 else ''} ({why})")
    return f"{said}; left untracked: {'; '.join(told)}." if told else f"{said}."
