"""A folder made a git repository, with its first commit, by KOLONİ (0.1.14): every agent works on
a branch of its own, and a branch starts from a commit. Done where a project is added that is in no
repository, or is one with no commit and nothing staged - and from the Project page's button for one
added before. Never in a place KOLONİ does not open, nor in a folder inside a bigger repository.

The commit is KOLONİ's, as its other commits are: its own name, no hook, template, filter or signing
of the user's. It holds what a branch's snapshot would take of the folder and no more: no secret by
its name, holding one KOLONİ knows or shaped like a key or a token, no link nor what is through
one, no repository inside, nothing of KOLONİ's own `.koloni/`, no file over `FIRST_MOST`; where the
folder has no .gitignore, no folder of dependencies or build output either (a copy's, at any depth:
`copies.NOT_COPIED`, `copies.LINKED`). What goes in is what was read: a file changed since is left
out. What is left out is said, and - but for a file left out for what it holds, one that could not
be read or changed meanwhile, and `.koloni/` - kept out by the repository's own `info/exclude`,
never a file of the user's. Everything is weighed before `git init`, in a git folder of KOLONİ's
own: a folder refused (too big, another user's) gets no `.git`. Part of `app.git`."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from app import git as core
from app.workspace import INSTALLED, far_or_device, not_a_project, secret_in_branch

FIRST_MESSAGE = "KOLONİ: this folder's first commit"
# A bigger file is left untracked: GitHub warns over 50 MB, and refuses one over 100.
FIRST_MOST = 50 * 2**20
# How many names of each kind of what was left out are said.
FIRST_FEW = 3
NOT_OWN_GIT = "its .git is not a folder of its own (a link, or a file naming one elsewhere)"
FIRST_STAGED = (
    "this repository has changes staged and no commit yet: make its first commit yourself"
)
FIRST_BUSY = "its first commit is being made already"
NOT_OWNED = (
    "the folder belongs to another user, and git works in it only where git's safe.directory "
    "names it: name it there, or make its first commit yourself"
)
# Why a path is left untracked, by kind: each said with its names (`_first_said`), but LEFT_HOLDS.
LEFT_REPOSITORY = "a git repository of its own; kept out in .git/info/exclude"
LEFT_LINK = "a link, or in one; kept out in .git/info/exclude"
LEFT_SECRET = "a secret by its name; kept out in .git/info/exclude"
LEFT_BIG = "over 50 MB; kept out in .git/info/exclude"
LEFT_DEPENDENCIES = "dependencies or build output; kept out in .git/info/exclude"
LEFT_OWN = (
    "KOLONİ's own folder: commit .koloni/rules.md or settings.json yourself to keep them in git"
)
LEFT_SHAPED = "looks like a key or a token"
LEFT_CHANGED = "changed while KOLONİ read it"
LEFT_UNREAD = "could not be read"
LEFT_HOLDS = "holding a secret KOLONİ knows, or named with one: not named"
# The kinds kept out in `info/exclude` by their path; the others stay in sight in `git status`.
LEFT_EXCLUDED = (LEFT_REPOSITORY, LEFT_LINK, LEFT_SECRET, LEFT_BIG)
# One first commit at a time in a folder (`first_commit`), by its real path.
_FIRST_LOCKS: dict[str, threading.Lock] = {}
_FIRST_GUARD = threading.Lock()


def first_wanted(project: Path) -> bool:
    """Whether KOLONİ makes this folder's first commit: no `.git` in it or any folder above it, or
    a `.git` folder of its own with no commit on HEAD nor on any ref, and nothing staged. False for
    a repository with a commit (an orphan branch's too) and a folder inside a bigger one; and where
    git is not there to ask a `.git` that is there. Refused, with why, where one is wanted but not
    made: a place KOLONİ does not open (a home folder, a drive's root) - as the folder really is
    now, a link or a junction followed, which must be where it was -, git not found, a `.git`
    git cannot read or that is no folder of its own, something staged."""
    real = Path(os.path.realpath(project))
    if far_or_device(str(real)) or os.path.normcase(real) != os.path.normcase(project):
        raise core.Refused("the folder now leads elsewhere (a link or a junction): open it again")
    if why := not_a_project(real):
        raise core.Refused(f"KOLONİ does not work there: {why}")
    dot = project / ".git"
    if not os.path.lexists(dot):
        if any(os.path.lexists(above / ".git") for above in project.parents):
            return False
        if core.find() is None:
            raise core.Refused(core.NOT_FOUND)
        return True
    try:
        git, _folder = core.repository(project)
    except core.Refused as exc:
        if str(exc) == core.NOT_FOUND:
            return False
        raise core.Refused(f"its .git is not a repository git can read here ({exc})") from None
    if core._in(project, git, *core.UNASKED, "rev-parse", "-q", "--verify", "HEAD")[0] == 0:
        return False
    code, out, _said = core._in(
        project, git, *core.UNASKED, "for-each-ref", "--count=1", seconds=core.SHORT_SECONDS
    )
    if code != 0 or out.strip():
        return False
    if dot.is_symlink() or dot.is_junction() or not dot.is_dir():
        raise core.Refused(core.NOT_OWN_GIT)
    # (KOLONİ never empties or rewrites an index it did not make: what is staged is the user's.)
    code, out, _said = core._in(project, git, "ls-files", "-z", "--cached")
    if code != 0 or out:
        raise core.Refused(core.FIRST_STAGED)
    return True


def first_commit(project: Path, no_hooks: Path) -> str | None:
    """Make the folder a git repository (`git init`) where it is none, and its first commit; what
    was done, said for the user. None where there is nothing to do (`first_wanted`). Refused, with
    why, where it is not done - `FIRST_BUSY` where it is being made already. Nothing is made where
    it is refused before `git init`; a `.git` made before git failed later is left for a retry."""
    key = os.path.normcase(os.path.realpath(project))
    with core._FIRST_GUARD:
        lock = core._FIRST_LOCKS.setdefault(key, threading.Lock())
    if not lock.acquire(blocking=False):
        raise core.Refused(core.FIRST_BUSY)
    try:
        return core._first_made(project, no_hooks) if core.first_wanted(project) else None
    finally:
        lock.release()


def _first_made(project: Path, no_hooks: Path) -> str:
    """`first_commit`, its folder wanting one: weighed in a git folder of KOLONİ's own first."""
    from app.workspace import copies  # (here: copies imports git where it uses it)

    made = not os.path.lexists(project / ".git")
    git = core.find() or "git"
    # (Before git walks the folder: what is never committed is never walked.)
    plain = not os.path.lexists(project / ".gitignore")
    names = sorted(copies.NOT_COPIED - {".git"} | copies.LINKED) if plain else []
    lines = [*copies.EXCLUDED, *(f"{name}/" for name in names)]
    until = time.monotonic() + core.SNAPSHOT_SECONDS
    no_hooks.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty,
        tempfile.TemporaryDirectory(prefix="first-", dir=no_hooks) as probe,
    ):
        own = (
            *core.UNASKED,
            *("-c", f"core.hooksPath={empty}", "-c", "commit.gpgsign=false"),
            *("-c", "gc.auto=0", "-c", "maintenance.auto=false"),
        )
        if made:  # (a git folder of KOLONİ's own, the folder its work tree: nothing made in it)
            core._first_init(project, git, own, empty, probe, bare=True)
            Path(probe, "info").mkdir(exist_ok=True)
            Path(probe, "info", "exclude").write_text("".join(f"{one}\n" for one in lines))
            place = {"GIT_DIR": probe, "GIT_WORK_TREE": str(project)}
        else:
            copies.exclude(project, lines)
            place = {}
        look = core._snapshot_git(project, git, until, own, {**core.UNASKED_ENV, **place})
        takes, left = core._first_taker(project)
        listed = core._untracked(project, look, takes)
        if too := core._over(project, listed, (copies.MAX_FILES, copies.MAX_BYTES)):
            raise core.Refused(f"it is too big for KOLONİ to commit ({too}): commit it yourself")
        if made and not core._first_owned(project, git):
            raise core.Refused(core.NOT_OWNED)
        forms = core._first_forms()
        taken, stamps = core._first_scanned(project, listed, left, until, forms)
        if plain:  # (the folders git was told to leave out, as it finds them)
            left[core.LEFT_DEPENDENCIES] = [
                one
                for one in core._listed(
                    look(
                        "ls-files",
                        None,
                        *("ls-files", "-z", "--others", "--ignored", "--exclude-standard"),
                        "--directory",
                    )
                )
                if one.endswith("/") and one.rstrip("/").rsplit("/", 1)[-1].casefold() in names
            ]
        if made:
            core._first_init(project, git, own, empty, str(project), bare=False)
            copies.exclude(project, lines)
        kept_out = [one for kind in core.LEFT_EXCLUDED for one in left.get(kind, [])]
        # (Not a name that is not UTF-8, nor one with a line break - it would be two lines there:
        # either stays in sight, untracked, as `?? "…"`.)
        copies.exclude(
            project,
            [
                core._pattern(one)
                for one in kept_out
                if one.encode("utf-8", "replace").decode() == one and not set(one) & {"\n", "\r"}
            ],
        )
        sha = core._first_committed(project, git, own, until, taken, stamps, left)
    return core._first_said(
        made, len(taken) - len(left.get(core.LEFT_CHANGED, [])), sha, left, forms
    )


def _first_init(project: Path, git: str, own: tuple, empty: str, where: str, bare: bool) -> None:
    """`git init` there - KOLONİ's own git folder (`bare`) or the project's -, with no hook and no
    template of the user's (an empty folder for both): nothing of theirs is copied in or run."""
    code, out, said = core.run(
        [git, *own, "init", "-q", *(["--bare"] if bare else []), f"--template={empty}", where],
        project,
        core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(f"git init failed: {core._text(out, said)[-core.TAIL :]}")


def _first_committed(
    project: Path,
    git: str,
    own: tuple,
    until: float,
    taken: list[str],
    stamps: dict[str, tuple[int, int]],
    left: dict[str, list[str]],
) -> str:
    """Commit `taken` as KOLONİ, from an index of its own that becomes the repository's once the
    commit is made (a commit that fails leaves the user's as it was). A file whose size or time
    differs, after git read it, from when it was scanned (`stamps`) is taken out again: what is
    committed is what was looked at. Returns the commit's short id."""
    _git, folder = core.repository(project)
    index = folder / f"koloni-first-index-{os.urandom(8).hex()}"
    more = {
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS),
        "GIT_INDEX_FILE": str(index),
    }
    call = core._snapshot_git(project, git, until, own, more)
    try:
        if taken:
            call("update-index", core._nul(taken), "update-index", "--add", "-z", "--stdin")
        changed = [one for one in taken if core._first_stamp(project / one) != stamps[one]]
        if changed:
            call(
                "update-index",
                core._nul(changed),
                "update-index",
                "--force-remove",
                "-z",
                "--stdin",
            )
            left[core.LEFT_CHANGED] = changed
        call(
            "commit",
            None,
            *("commit", "-q", "--no-verify", "--allow-empty", "-m", core.FIRST_MESSAGE),
            **core.KOLONI_ID,
        )
        if index.exists():
            # shortcut: a `git add` of the user's in the milliseconds since the look is replaced.
            os.replace(index, folder / "index")
        return call("rev-parse", None, "rev-parse", "--short", "HEAD").decode("ascii").strip()
    finally:
        for stale in (index, index.with_name(index.name + ".lock")):
            stale.unlink(missing_ok=True)


def _first_stamp(place: Path) -> tuple[int, int] | None:
    """A file's size and time, as compared before and after git reads it; None where it is gone."""
    try:
        found = os.lstat(place)
    except OSError:
        return None
    return found.st_size, found.st_mtime_ns


def _first_owned(project: Path, git: str) -> bool:
    """Whether git will work in this folder once it is a repository (its safe.directory check),
    asked before `git init` makes anything there: owned by this user - on Windows by Administrators
    too, this user being one of them, as git has it - or named by git's `safe.directory`. git's own
    switch for its tests (`GIT_TEST_ASSUME_DIFFERENT_OWNER`) is honoured as git honours it."""
    if os.environ.get("GIT_TEST_ASSUME_DIFFERENT_OWNER") != "1":
        if sys.platform == "win32":
            if core._first_owner_is_user(project):
                return True
        elif os.stat(project).st_uid == os.geteuid():
            return True
    code, out, _said = core.run(
        [git, "config", "--get-all", "safe.directory"], project, core.SHORT_SECONDS
    )
    here = os.path.normcase(os.path.realpath(project))
    for named in out.decode("utf-8", "replace").splitlines() if code == 0 else []:
        if (
            named == "*"
            or named.endswith("/*")
            and here.startswith(os.path.normcase(os.path.realpath(named[:-2])))
        ):
            return True
        if os.path.normcase(os.path.realpath(named)) == here:
            return True
    return False


def _first_owner_is_user(project: Path) -> bool:
    """Windows: whether the folder's owner is this user, or Administrators with this user in it -
    git's own test (`is_path_owned_by_current_sid`). False where it cannot be read."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    advapi, kernel = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")
    pointer = ctypes.POINTER(ctypes.c_void_p)
    advapi.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        pointer,
        *[ctypes.c_void_p] * 3,
        pointer,
    ]
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    advapi.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = kernel.LocalFree.argtypes = [ctypes.c_void_p]
    owner, described = ctypes.c_void_p(), ctypes.c_void_p()
    # (1: a file or folder; 1: its owner.)
    if advapi.GetNamedSecurityInfoW(str(project), 1, 1, owner, None, None, None, described):
        return False
    token, size = wintypes.HANDLE(), wintypes.DWORD()
    try:
        if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
            return False  # (8: TOKEN_QUERY)
        advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))  # (1: TokenUser)
        user = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 1, user, size, ctypes.byref(size)):
            return False
        # (TOKEN_USER begins with the user's SID's address.)
        if advapi.EqualSid(owner, ctypes.c_void_p.from_buffer(user)):
            return True
        member = wintypes.BOOL()
        # (26: WinBuiltinAdministratorsSid.)
        return bool(
            advapi.IsWellKnownSid(owner, 26)
            and advapi.CheckTokenMembership(None, owner, ctypes.byref(member))
            and member.value
        )
    finally:
        if token:
            kernel.CloseHandle(token)
        kernel.LocalFree(described)


def _first_taker(project: Path):
    """What a first commit takes of the paths git lists (`takes(path)`, as `_untracked` asks it),
    by their names and sizes - nothing is read -, and what it leaves out, by why (`left`) - filled
    as it is asked."""
    seen: dict[str, bool] = {}
    left: dict[str, list[str]] = {}

    def takes(path: str, link: bool = False) -> bool:
        why, named = core._first_left(project, path, seen)
        if why is not None and named not in left.setdefault(why, []):
            left[why].append(named)
        return why is None

    return takes, left


def _first_left(project: Path, path: str, seen: dict[str, bool]) -> tuple[str | None, str]:
    """Why a path git lists is left out of a first commit (None: taken), and the path named for
    it - the link it is through. A folder git lists whole is walked, but a repository inside (git
    lists one as `name/`). A secret by its name is one in an installed folder too (`INSTALLED`:
    a copy never takes those, this commit may - where a .gitignore does not leave them out)."""
    if path.endswith("/"):
        return core.LEFT_REPOSITORY, path
    if path.replace("\\", "/").split("/")[0].casefold() == ".koloni":
        return core.LEFT_OWN, ".koloni/"
    if through := core._through_link(project, path, seen):
        return core.LEFT_LINK, through
    place = project / path
    if place.is_dir():
        return None, path
    bare = "/".join(part for part in path.split("/") if part.casefold() not in INSTALLED)
    if secret_in_branch(path) or secret_in_branch(bare):
        return core.LEFT_SECRET, path
    try:
        big = os.lstat(place).st_size > core.FIRST_MOST
    except OSError:
        return core.LEFT_UNREAD, path
    return (core.LEFT_BIG if big else None), path


def _first_forms() -> list[bytes]:
    """The secrets KOLONİ knows, as take_in looks for them: UTF-8 and UTF-16-LE."""
    from app.shell import secret_set  # (here: it reads commands, which reads app.git)

    return [
        form for one in secret_set.checked() for form in (one.encode(), one.encode("utf-16-le"))
    ]


def _first_scanned(
    project: Path, paths: list[str], left: dict[str, list[str]], until: float, forms: list[bytes]
) -> tuple[list[str], dict[str, tuple[int, int]]]:
    """Of these paths, those holding no secret KOLONİ knows (`forms`, in a file's bytes or its
    name) and none shaped like a key or a token (`commands.holds_a_key`: a private key's first
    line, a token's shape - read as UTF-8, and as UTF-16-LE where a NUL is in it); and the size and
    time of each as it was read. One that cannot be read is left out - it may hold one -; what is
    left out goes to `left`, by why. Refused past `until` (the monotonic clock)."""
    from app.shell import commands  # (here: it reads app.git)

    taken, stamps = [], {}
    for path in paths:
        if time.monotonic() > until:
            raise core.Refused(core.TOO_LONG.format(seconds=core.SNAPSHOT_SECONDS))
        try:
            with open(project / path, "rb") as file:
                read = os.fstat(file.fileno())
                data = file.read()
        except OSError:
            left.setdefault(core.LEFT_UNREAD, []).append(path)
            continue
        name = path.encode("utf-8", "surrogateescape")
        texts = [data.decode("utf-8", "replace")]
        texts += [data.decode("utf-16-le", "replace")] if b"\0" in data else []
        if any(form in data or form in name for form in forms):
            left.setdefault(core.LEFT_HOLDS, []).append(path)
        elif any(commands.holds_a_key(text) for text in texts):
            left.setdefault(core.LEFT_SHAPED, []).append(path)
        else:
            taken.append(path)
            stamps[path] = (read.st_size, read.st_mtime_ns)
    return taken, stamps


def _first_said(
    made: bool, count: int, sha: str, left: dict[str, list[str]], forms: list[bytes]
) -> str:
    """What the user is told of a first commit: what was done, and what was left untracked - a
    name holding a secret KOLONİ knows (`forms`) counted, never named."""
    files = f"{count} file{'' if count == 1 else 's'}"
    said = (
        f"KOLONİ made this folder a git repository and committed {files} as its first commit"
        if made
        else f"KOLONİ committed {files} as this repository's first commit"
    ) + f" ({sha})"
    told, hidden = [], len(left.get(core.LEFT_HOLDS, []))
    for why, paths in left.items():
        named = [
            one
            for one in paths
            if not any(form in one.encode("utf-8", "surrogateescape") for form in forms)
        ]
        hidden += len(paths) - len(named) if why != core.LEFT_HOLDS else 0
        if named and why != core.LEFT_HOLDS:  # (a name that is not UTF-8 said with a mark)
            shown = [
                one.encode("utf-8", "surrogateescape").decode("utf-8", "replace") for one in named
            ]
            more = len(shown) - core.FIRST_FEW
            few = ", ".join(shown[: core.FIRST_FEW])
            told.append(f"{few}{f' and {more} more' if more > 0 else ''} ({why})")
    if hidden:
        told.append(f"{hidden} file{'' if hidden == 1 else 's'} {core.LEFT_HOLDS}")
    return f"{said}; left untracked: {'; '.join(told)}." if told else f"{said}."
