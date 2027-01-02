"""A folder made a git repository, with its first commit, by KOLONİ (0.2.0): every agent works on
a branch of its own, and a branch starts from a commit. Done where a project is added that is in no
repository - and from the Project page's button for one added before. Never in a place KOLONİ does
not open, a folder inside a bigger repository, one that has a `.git` already (a repository with no
commit is the user's to commit), nor one owned by another user.

The commit is KOLONİ's, as its other commits are: its own name, no hook, template, filter or signing
of the user's. It holds what a branch's snapshot would take of the folder and no more: no secret by
its name, holding one KOLONİ knows or shaped like a key or a token, no link nor what is through
one, no repository inside, nothing of KOLONİ's own `.koloni/`, no file over `FIRST_MOST`; where the
folder has no .gitignore, no folder of dependencies or build output either (a copy's, at any depth:
`copies.NOT_COPIED`, `copies.LINKED`). Each file goes in as the bytes that were read and looked at.
What is left out is said, and - but for a file left out for what it holds, one that could not be
read, a name holding a known secret, and `.koloni/` - kept out by the repository's own
`info/exclude`, never a file of the user's: theirs gets one line alone, `.koloni/` in the folder's
.gitignore (`_first_ignores`), part of this commit. Everything is weighed before `git init`, in
a git folder of KOLONİ's own: a folder refused gets no `.git`. Part of `app.git`."""

import contextlib
import os
import stat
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
# How many names of each kind of what was left out are said, and how much of each name.
FIRST_FEW = 3
FIRST_NAME_MOST = 120
FIRST_NO_COMMIT = (
    "this repository has no commit yet: make its first commit yourself, then agents can work on "
    "branches here"
)
FIRST_BUSY = "its first commit is being made already"
NOT_OWNED = (
    "the folder belongs to another user than the one KOLONİ runs as: make it a git repository "
    "yourself"
)
# Why a path is left untracked, by kind: each said with its names (`_first_said`), but LEFT_HOLDS.
LEFT_REPOSITORY = "a git repository of its own; kept out in .git/info/exclude"
LEFT_LINK = "a link, or in one; kept out in .git/info/exclude"
LEFT_SECRET = "a secret by its name; kept out in .git/info/exclude"
LEFT_BIG = "over 50 MB; kept out in .git/info/exclude"
LEFT_DEPENDENCIES = "dependencies or build output; kept out in .git/info/exclude"
LEFT_OWN = "KOLONİ's own folder: commit what you want of it (rules.md, specs, plans) yourself"
# ...or, where KOLONİ put it into the .gitignore (`_first_ignores`), this at the end.
OWN_IGNORED = (
    " .koloni/, KOLONİ's own folder, is in .gitignore now: take that line out to have its "
    "rules.md, specs and plans in git too."
)
LEFT_SHAPED = "looks like a key or a token"
LEFT_UNREAD = "could not be read"
LEFT_HOLDS = "holding a secret KOLONİ knows, or named with one: not named"
# The kinds kept out in `info/exclude` by their path; the others stay in sight in `git status`.
LEFT_EXCLUDED = (LEFT_REPOSITORY, LEFT_LINK, LEFT_SECRET, LEFT_BIG)
# One first commit at a time in a folder (`first_commit`), by its real path.
_FIRST_LOCKS: dict[str, threading.Lock] = {}
_FIRST_GUARD = threading.Lock()


def first_wanted(project: Path) -> bool:
    """Whether KOLONİ makes this folder's first commit: no `.git` in it or any folder above it.
    False for a repository with a commit and a folder inside a bigger one; and where git is not
    there to ask a `.git` that is there. Refused, with why, where none is made: a place KOLONİ does
    not open (a home folder, a drive's root) - as the folder really is now, a link or a junction
    followed, which must be where it was -, git not found, a `.git` git cannot read, a repository
    with no commit (whatever its index holds: the user's)."""
    real = Path(os.path.realpath(project))
    if far_or_device(str(real)) or os.path.normcase(real) != os.path.normcase(project):
        raise core.Refused("the folder now leads elsewhere (a link or a junction): open it again")
    if why := not_a_project(real):
        raise core.Refused(f"KOLONİ does not work there: {why}")
    if not os.path.lexists(project / ".git"):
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
        return False  # (an orphan branch of a repository with history)
    raise core.Refused(core.FIRST_NO_COMMIT)


def first_commit(project: Path, no_hooks: Path) -> str | None:
    """Make the folder a git repository (`git init`) and its first commit; what was done, said for
    the user. None where there is nothing to do (`first_wanted`). Refused, with why, where it is not
    done - `FIRST_BUSY` where it is being made already. Nothing is made where it is refused before
    `git init`; a `.git` made before git failed later stays (never deleted)."""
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
    """`first_commit`, its folder wanting one: weighed in a git folder of KOLONİ's own first, the
    folder its work tree, and each file read once - its bytes looked at, then kept aside for git to
    write as they were read."""
    from app.workspace import copies  # (here: copies imports git where it uses it)

    git = core.find() or "git"
    # (Before git walks the folder: what is never committed is never walked.)
    plain = not os.path.lexists(project / ".gitignore")
    names = sorted(copies.NOT_COPIED - {".git"} | copies.LINKED) if plain else []
    lines = [*copies.EXCLUDED, *(f"{name}/" for name in names)]
    until = time.monotonic() + core.SNAPSHOT_SECONDS
    no_hooks.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty,
        tempfile.TemporaryDirectory(prefix="first-", dir=no_hooks) as aside,
    ):
        own = (
            *core.UNASKED,
            *("-c", f"core.hooksPath={empty}", "-c", "commit.gpgsign=false"),
            *("-c", "gc.auto=0", "-c", "maintenance.auto=false"),
        )
        probe = Path(aside, "git")
        core._first_init(project, git, own, empty, str(probe), bare=True)
        (probe / "info").mkdir(exist_ok=True)
        (probe / "info" / "exclude").write_text("".join(f"{one}\n" for one in lines))
        place = {"GIT_DIR": str(probe), "GIT_WORK_TREE": str(project)}
        look = core._snapshot_git(project, git, until, own, {**core.UNASKED_ENV, **place})
        takes, left = core._first_taker(project)
        listed = core._untracked(project, look, takes, unopened := set())
        if unopened:
            left[core.LEFT_UNREAD] = sorted(unopened)
        if too := core._over(project, listed, (copies.MAX_FILES, copies.MAX_BYTES)):
            raise core.Refused(f"it is too big for KOLONİ to commit ({too}): commit it yourself")
        if not core._first_owned(project):
            raise core.Refused(core.NOT_OWNED)
        forms = core._first_forms()
        taken = core._first_scanned(project, listed, left, until, forms, Path(aside))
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
        core._first_init(project, git, own, empty, str(project), bare=False)
        kept_out = [one for kind in core.LEFT_EXCLUDED for one in left.get(kind, [])]
        # (Not a name that is not UTF-8, has a line break - two lines there - or holds a known
        # secret: each stays in sight, untracked, as `?? "…"`.)
        copies.exclude(
            project,
            [
                *lines,
                *(
                    core._pattern(one)
                    for one in kept_out
                    if one.encode("utf-8", "replace").decode() == one
                    and not set(one) & {"\n", "\r"}
                    and not any(form in one.encode() for form in forms)
                ),
            ],
        )
        added = core._first_ignores(project, git, taken, Path(aside))
        if added:
            left.pop(core.LEFT_OWN, None)
        sha = core._first_committed(project, git, own, until, taken)
    return core._first_said(len(taken), sha, left, forms) + (core.OWN_IGNORED if added else "")


def _first_covered(had: bytes, git: str, aside: Path) -> bool:
    """Whether a .gitignore holding `had` has its word on `.koloni/` already: it leaves the folder
    out, or one of its lines on what is in it names it (`.koloni/*` beside `!.koloni/rules.md`: a
    line after those would undo them; `!.koloni/`). Not a line on a part of it alone
    (`.koloni/tmp/`), nor git's settings on this computer. Asked of git in a folder of its own, with
    the folder there: git reads `!*/` of none that is not."""
    alone = aside / "ignores"
    (alone / ".koloni").mkdir(parents=True)
    (alone / ".gitignore").write_bytes(had)
    asks = ("check-ignore", "-v", "-z", "--no-index", "--stdin")
    place = {"GIT_DIR": str(aside / "git"), "GIT_WORK_TREE": str(alone)}
    code, out, _said = core.run(
        [git, "-c", "core.fsmonitor=false", *core.UNASKED, *asks],
        alone,
        core.SHORT_SECONDS,
        core._nul([".koloni", ".koloni/-"]),
        **{**core.UNASKED_ENV, **place},
    )
    if code not in (0, 1):
        return True  # (not known: left as it is; 1 is none)
    said = out.decode("utf-8", "surrogateescape").split("\0")
    # (Of each path a line is on: the file, the line's number, the line and the path.)
    return any(
        source == ".gitignore"
        and (".koloni" in line.casefold() or (path == ".koloni" and not line.startswith("!")))
        for source, line, path in zip(said[::4], said[2::4], said[3::4], strict=False)
    )


def _first_ignores(
    project: Path, git: str, taken: list[tuple[str, str, Path]], aside: Path
) -> bool:
    """Put the line `.koloni/` into the folder's .gitignore, and that file into `taken` as it is
    then: made where there is none, else added after what it holds - whose bytes stay, with its line
    ends and a last line that ends in none. False, nothing written: one that has its word on the
    folder (`_first_covered`), one the commit does not take (a link, one holding a secret), one
    changed since it was read or with another name elsewhere, one that is not plain text, or that
    cannot be written."""
    at, name = project / ".gitignore", ".gitignore"
    mine = next((one for one in taken if one[0] == name), None)
    had = mine[2].read_bytes() if mine else b""
    ends = b"\r\n" if b"\r\n" in had else b"\n"
    whole = not had or had.endswith(b"\n")
    line = b".koloni/" + ends if whole else ends + b".koloni/"
    flags = os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    flags |= 0 if mine else os.O_CREAT | os.O_EXCL  # (never through a link, or over one's file)
    with contextlib.suppress(OSError):
        if b"\0" in had or at.is_symlink() or (had and core._first_covered(had, git, aside)):
            return False
        with os.fdopen(os.open(at, flags, 0o666), "r+b") as file:
            now = os.fstat(file.fileno())
            if not stat.S_ISREG(now.st_mode) or now.st_nlink > 1 or file.read() != had:
                return False
            file.write(line)
        (kept := aside / "gitignore.blob").write_bytes(had + line)
        taken[:] = [one for one in taken if one[0] != name] + [
            (name, mine[1] if mine else "100644", kept)
        ]
        return True
    return False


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
    project: Path, git: str, own: tuple, until: float, taken: list[tuple[str, str, Path]]
) -> str:
    """Commit `taken` - (path, mode, the copy of the bytes that were read) - as KOLONİ: each blob
    written from that copy (`hash-object --no-filters`), put into the new repository's index by its
    id (`--index-info`); the index is then given what the disk says of each file (no filter run), so
    that `git status` is clean where nothing changed since. Returns the commit's short id."""
    more = {**core.UNASKED_ENV, **core._no_filters(project, git, core.SHORT_SECONDS)}
    call = core._snapshot_git(project, git, until, own, more)
    if taken:
        copies = "".join(f"{copy.as_posix()}\n" for _path, _mode, copy in taken).encode()
        blobs = call(
            "hash-object", copies, "hash-object", "-w", "--no-filters", "--stdin-paths"
        ).split()
        entries = b"".join(
            f"{mode} {blob.decode('ascii')}\t".encode() + core._nul([path])
            for (path, mode, _copy), blob in zip(taken, blobs, strict=True)
        )
        call("update-index", entries, "update-index", "-z", "--index-info")
    call(
        "commit",
        None,
        *("commit", "-q", "--no-verify", "--allow-empty", "-m", core.FIRST_MESSAGE),
        **core.KOLONI_ID,
    )
    # (Exit 1 where a file changed since it was read: it shows as changed - what is in the commit
    # is what was read.)
    core._in(
        project, git, *own, "update-index", "-q", "--refresh", seconds=core.COMMIT_SECONDS, **more
    )
    return call("rev-parse", None, "rev-parse", "--short", "HEAD").decode("ascii").strip()


def _first_owned(project: Path) -> bool:
    """Whether the folder is owned by the user KOLONİ runs as. One that is not gets no `git init`:
    git would refuse to work there unless its safe.directory names it, which is not read here -
    stricter than git, never looser. git's own switch for its tests
    (`GIT_TEST_ASSUME_DIFFERENT_OWNER`) is honoured as git honours it."""
    if os.environ.get("GIT_TEST_ASSUME_DIFFERENT_OWNER") == "1":
        return False
    if sys.platform == "win32":
        return core._first_owner_is_user(project)
    else:  # (an `else`: pyrefly reads `os.geteuid` as POSIX's only so)
        return os.stat(project).st_uid == os.geteuid()


def _first_owner_is_user(project: Path) -> bool:
    """Windows: whether the folder's owner is this user, or Administrators with this user in it -
    git's own test (`is_path_owned_by_current_sid`). False where it cannot be read."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    advapi, kernel = ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")  # pyrefly: ignore[missing-attribute]  # (Windows only)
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
    if path.replace("\\", "/").split("/")[0].casefold() == ".koloni":
        return core.LEFT_OWN, ".koloni/"
    if path.endswith("/"):
        return core.LEFT_REPOSITORY, path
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
    project: Path,
    paths: list[str],
    left: dict[str, list[str]],
    until: float,
    forms: list[bytes],
    aside: Path,
) -> list[tuple[str, str, Path]]:
    """Of these paths, those holding no secret KOLONİ knows (`forms`, in a file's bytes or its
    name) and none shaped like a key or a token (`commands.holds_a_key`: a private key's first
    line, a token's shape - read as UTF-8, and as UTF-16-LE where a NUL is in it): each as (path,
    its mode as git records it, a copy in `aside` of the very bytes that were read and looked at).
    A file is read once, whole: at most `FIRST_MOST`, so one held in memory at a time. One that
    cannot be read is left out - it may hold one -; what is left out goes to `left`, by why.
    Refused past `until` (the monotonic clock)."""
    from app.shell import commands  # (here: it reads app.git)

    taken = []
    for at, path in enumerate(paths):
        if time.monotonic() > until:
            raise core.Refused(core.TOO_LONG.format(seconds=core.SNAPSHOT_SECONDS))
        try:
            with open(project / path, "rb") as file:
                read = os.fstat(file.fileno())
                data = file.read(core.FIRST_MOST + 1)
        except OSError:
            left.setdefault(core.LEFT_UNREAD, []).append(path)
            continue
        name = path.encode("utf-8", "surrogateescape")
        texts = [data.decode("utf-8", "replace")]
        texts += [data.decode("utf-16-le", "replace")] if b"\0" in data else []
        if len(data) > core.FIRST_MOST:  # (grown since it was listed)
            left.setdefault(core.LEFT_BIG, []).append(path)
        elif any(form in data or form in name for form in forms):
            left.setdefault(core.LEFT_HOLDS, []).append(path)
        elif any(commands.holds_a_key(text) for text in texts):
            left.setdefault(core.LEFT_SHAPED, []).append(path)
        else:
            copy = aside / f"{at}.blob"
            copy.write_bytes(data)
            # (As git records it: run bits where the disk keeps them - never on Windows.)
            mode = "100755" if os.name != "nt" and read.st_mode & 0o100 else "100644"
            taken.append((path, mode, copy))
    return taken


def _first_said(count: int, sha: str, left: dict[str, list[str]], forms: list[bytes]) -> str:
    """What the user is told of a first commit: what was done, and what was left untracked - a
    name holding a secret KOLONİ knows (`forms`) counted, never named; each name shown on one line
    and cut (`FIRST_NAME_MOST`)."""
    from app.memory import one_line  # (here: app.memory reads app.git)

    files = f"{count} file{'' if count == 1 else 's'}"
    said = f"KOLONİ made this folder a git repository and committed {files} as its first commit"
    told, hidden = [], len(left.get(core.LEFT_HOLDS, []))
    for why, paths in left.items():
        named = [
            one
            for one in paths
            if not any(form in one.encode("utf-8", "surrogateescape") for form in forms)
        ]
        hidden += len(paths) - len(named) if why != core.LEFT_HOLDS else 0
        if named and why != core.LEFT_HOLDS:
            shown = [one_line(one.encode("utf-8", "replace").decode()) for one in named]
            cut = [
                one if len(one) <= core.FIRST_NAME_MOST else one[: core.FIRST_NAME_MOST] + "…"
                for one in shown
            ]
            more = len(cut) - core.FIRST_FEW
            few = ", ".join(cut[: core.FIRST_FEW])
            told.append(f"{few}{f' and {more} more' if more > 0 else ''} ({why})")
    if hidden:
        told.append(f"{hidden} file{'' if hidden == 1 else 's'} {core.LEFT_HOLDS}")
    return f"{said} ({sha}); left untracked: {'; '.join(told)}." if told else f"{said} ({sha})."
