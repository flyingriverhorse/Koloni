"""Run git for KOLONİ, and hold what the package's modules share.
KOLONİ runs git to merge one file's text line by line (`git merge-file`, on three files of
KOLONİ's own - no repository is touched), and in the user's project: to look at it; to make,
commit and merge the agents' branches, each in a worktree of its own, and push one for a pull
request; and to do what the user asks from KOLONİ's page (a commit, a stash, a switch, a fetch,
a pull, a push).

git is looked up anew at each use and started by its full path, never through a shell,
with nothing to read from unless the call feeds it, a time limit, and an environment that
says neither where KOLONİ keeps its settings nor which repository git is to work on: that is
the folder it is started in, whatever KOLONİ itself was started with.

This module runs git (finds it, starts it, reads what it says, refuses with why) and holds
what the package's other modules share; `control`, `copies`, `first`, `history`, `merge`, `ontop`,
`remote`, `secrets`, `shelf`, `status` and `sync` hold the rest, and every name of theirs is this
package's own too (`git.look`, `git.push_one`, ...). In those modules whatever a function runs
reads a name the package defines as `core.<name>` - on the package, when it is used - never by
the bare name bound in its own module: what a test replaces on `app.git` is what the package
itself calls (`tests/test_git_paket.py` holds them to it). Only a default value, or a constant
made of another, is read once, when its module is imported.
"""

import contextlib
import contextvars
import functools
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from app.executors.winjob import Job

# A merge of one file of at most 1 MiB; a look at a repository.
SHORT_SECONDS = 15.0
# The user's own hooks run in a commit, and may take their time.
COMMIT_SECONDS = 180.0
# How much of what git (or a hook) said is passed on with a refusal.
TAIL = 2000
NOT_FOUND = "git was not found on this machine"
SUBFOLDER = (
    "the project folder is a subfolder of a git repository: a commit is offered only "
    "where the project is the repository's top folder"
)
# What would send git to another repository than the one it is started in.
_ELSEWHERE = frozenset({"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"})
# What is under way in a repository while one of these is in its git folder.
_UNDER_WAY = {
    "MERGE_HEAD": "a merge",
    "CHERRY_PICK_HEAD": "a cherry-pick",
    "REVERT_HEAD": "a revert",
    "rebase-merge": "a rebase",
    "rebase-apply": "a rebase",
    "BISECT_LOG": "a bisect",
}


class Refused(Exception):
    """git could not, or may not, do what was asked: the message says why, for the user."""


class NotInTime(Refused):
    """...git did not end within its time: what was asked is not known (`looked`)."""


class Unfinished(Refused):
    """...a merge git began and left open: conflicts to settle, then a commit (`pull`)."""


class Moved(Refused):
    """...for a push of another commit than the one the user was shown (`push`)."""


class NotCommitted(Refused):
    """...for changes a worktree holds that are not committed (`merge_in`)."""


def find() -> str | None:
    """Where git is, as a full path; None where there is none.
    One found in the folder KOLONİ happens to stand in comes back as a relative path, and is not
    taken. Nor is a batch file (`.cmd`, `.bat` - a wrapper around git): Windows runs one through
    its command interpreter, which reads the line once more, and an `&` in a file's name or in a
    commit's message would be a command of its own there."""
    found = shutil.which("git")
    if not found or not os.path.isabs(found):
        return None
    # (Windows drops the dots and spaces a name ends with: `git.cmd.` is `git.cmd`.)
    return None if found.rstrip(". ").lower().endswith((".cmd", ".bat")) else found


def run(
    argv: list[str],
    cwd: Path,
    seconds: float,
    stdin: bytes | None = None,
    /,
    *,
    program: str = "git",
    **more: str,
) -> tuple[int, bytes, bytes]:
    """Run git (or `program`: gh) to its end: its exit code, what it wrote and what it said.
    `stdin`: what it reads - a list of paths, which no command line on Windows holds a few hundred
    of. `more`: further variables for its environment. Refused when it cannot be started, or does
    not end within `seconds` - then it, and whatever it started (a hook), is killed."""
    process, job = _started(
        argv,
        cwd,
        subprocess.DEVNULL if stdin is None else subprocess.PIPE,
        subprocess.PIPE,
        program,
        more,
    )
    try:
        out, err = process.communicate(stdin, timeout=seconds)
    except subprocess.TimeoutExpired:
        _kill(process, job)
        process.communicate()
        raise NotInTime(
            f"{program} did not end within {seconds:.0f} seconds and was stopped"
        ) from None
    finally:
        if job is not None:
            job.terminate()  # nothing it started is left running; the job is released
    return process.returncode, out, err


# The names of the environment's variables a git started for an agent's doing is not given - the
# secret ones a command is not given either (`commands.held_back`): a hook, a filter or a
# credential helper it runs would read them, and what they print goes to the agent. Set for the
# call (`GitToolMixin`); empty for a look of KOLONİ's own and for the user's own click.
WITHHELD: contextvars.ContextVar[frozenset[str]] = contextvars.ContextVar(
    "WITHHELD", default=frozenset()
)


# The branches' worktrees KOLONİ made, each with its project, as its record has it (`vouch`):
# for one outside its project (`make_branch`'s other place, where `.koloni` is a link) the path
# does not say it (`_project_of`).
_VOUCHED: dict[str, Path] = {}
# The git folders `_own_tree` verified in one call of the package's (`_chained`), by worktree.
_CHAIN: contextvars.ContextVar[dict[str, str] | None] = contextvars.ContextVar(
    "_CHAIN", default=None
)
# The git folder a git in a worktree that does not verify is told: none - it does nothing there.
# (Absolute, under a file of KOLONİ's own: no folder is ever there. Not `os.devnull`, which is
# "nul" on Windows - a path from the folder git is started in, the agent's.)
NOWHERE = os.path.join(os.path.abspath(__file__), "koloni-not-its-git")


def _key(tree: Path) -> str:
    return os.path.normcase(os.path.abspath(tree))


def vouch(tree: Path, project: Path) -> None:
    """Record the project of a branch's worktree KOLONİ makes (`add_worktree`, `reopen_worktree`)
    or loads again as one after a restart (`agent.merge._as_branch`), from its own records.
    Of this process alone: one outside its project that no record has named again since a
    restart is kept unlooked at by the start's sweep (`copy_git.may_hold_work`)."""
    _VOUCHED[_key(tree)] = Path(project)


def _admin(tree: Path) -> str:
    """The git folder of KOLONİ's worktree `tree`, as `_own_tree` verified it - once in a call of
    the package's (`_chained`): a `.git` rewritten after it is never read. Refused as there."""
    chain = _CHAIN.get()
    if chain is not None and _key(tree) in chain:
        return chain[_key(tree)]
    admin = str(_own_tree(tree))
    if chain is not None:
        chain[_key(tree)] = admin
    return admin


def _pinned(cwd: Path) -> dict[str, str]:
    """For a git in a branch's worktree of KOLONİ's: its git folder and the worktree, set, so git
    never reads the worktree's `.git` - a file a command of its agent's may rewrite at any time,
    to a git folder whose settings name a program. Where it does not verify, a git folder that is
    none: git does nothing there, a look of it says nothing. A folder in such a worktree is held
    to it: the innermost one on KOLONİ's record (`vouch` - a project that is itself one of its
    worktrees holds its own), else the outermost by its path, so a folder an agent made in its
    worktree to look like one is never taken. {} elsewhere."""
    up = (cwd, *cwd.parents)
    tree = next((one for one in up if _key(one) in _VOUCHED), None) or next(
        (one for one in reversed(up) if _project_of(one)), None
    )
    if tree is None:
        return {}
    try:
        admin = _admin(tree)
    except Refused:
        admin = NOWHERE
    return {"GIT_DIR": admin, "GIT_WORK_TREE": str(tree)}


def _chained[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    """`function`, its worktrees' git folders verified once for all of its git (`_admin`) - and
    for all of a call it is made in (`merge_in`'s `undo_merge_in`)."""

    @functools.wraps(function)
    def chained(*args: P.args, **kwargs: P.kwargs) -> R:
        if _CHAIN.get() is not None:
            return function(*args, **kwargs)
        token = _CHAIN.set({})
        try:
            return function(*args, **kwargs)
        finally:
            _CHAIN.reset(token)

    return chained


def _started(
    argv: list[str], cwd: Path, stdin: int, stderr: int, program: str, more: dict[str, str]
) -> tuple[subprocess.Popen, Job | None]:
    """git started as `run` starts it, its output piped: the process, and its job (Windows).
    In a branch's worktree of KOLONİ's, told its git folder (`_pinned`)."""
    if program == "git" and "GIT_DIR" not in more:
        more = {**more, **_pinned(Path(cwd))}
    withheld = WITHHELD.get()
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("KOLONI_")
        and key.upper() not in _ELSEWHERE
        and key not in withheld
    }
    # (Windows looks for a program in the folder it is started in first: not here. And
    # a look at the user's repository takes no lock it could do without: it neither
    # rewrites their index nor stands in the way of a git command of their own. And no object
    # is read as another (`git replace`: a ref anything in the repository may write; a graft of
    # `info/grafts`, read from a file that is never there) - what is looked at, committed and
    # pushed is what its id names. No sign-in window opens (Git Credential Manager's).)
    env.update(
        {
            "NoDefaultCurrentDirectoryInExePath": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GCM_INTERACTIVE": "never",
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_NO_REPLACE_OBJECTS": "1",
            "GIT_GRAFT_FILE": os.path.join(os.path.abspath(__file__), "koloni-no-grafts"),
            **more,
        }
    )
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=stderr,
            start_new_session=sys.platform != "win32",
        )
    except (OSError, ValueError) as exc:
        why = getattr(exc, "strerror", None) or exc
        raise Refused(f"{program} could not be started: {why}") from None
    # In a job of its own (Windows): the whole tree can be ended, as a command's is.
    job = None
    if sys.platform == "win32":
        job = Job.for_process(int(getattr(process, "_handle")))  # noqa: B009
    return process, job


def fed_to(
    argv: list[str], cwd: Path, seconds: float, take: Callable[[bytes], bool], /, **more: str
) -> int | None:
    """Run git as `run` does, handing what it writes to `take` a piece at a time as it comes.
    For an output too big to hold (a listing of a tree of a million files). Where `take` answers
    False, git and what it started are ended. Returns git's exit code; None where `take` stopped
    it. Refused where git cannot be started or does not end within `seconds`."""
    process, job = _started(argv, cwd, subprocess.DEVNULL, subprocess.DEVNULL, "git", more)
    late = threading.Event()
    timer = threading.Timer(seconds, lambda: (late.set(), _kill(process, job)))
    timer.start()
    try:
        assert process.stdout is not None  # (piped)
        while chunk := os.read(process.stdout.fileno(), 65_536):
            if not take(chunk):
                _kill(process, job)
                process.wait()
                return None
        process.wait()
    except BaseException:  # (`take` failed: git is ended with it, on POSIX too)
        _kill(process, job)
        process.wait()
        raise
    finally:
        timer.cancel()
        if process.stdout is not None:
            process.stdout.close()
        if job is not None:
            job.terminate()
    if late.is_set():
        raise Refused(f"git did not end within {seconds:.0f} seconds and was stopped")
    return process.returncode


def _kill(process: subprocess.Popen, job: Job | None) -> None:
    """End git's process and whatever it started: its job (Windows) or its process group (POSIX)."""
    if job is not None:
        job.terminate()
    elif sys.platform != "win32":
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        process.kill()


def _in(project: Path, git: str, *args: str, seconds: float = SHORT_SECONDS, **more: str):
    """Run git in the user's project.
    Its file-watching hook is not started (a repository's settings name the program), a folder that
    only holds a git folder's own files is no repository to it (`repository`), and a path is a path,
    whatever characters it has. `more`: further variables for its environment (`run`)."""
    return _fed(project, git, None, *args, seconds=seconds, **more)


def _fed(
    project: Path,
    git: str,
    stdin: bytes | None,
    /,
    *args: str,
    seconds: float = SHORT_SECONDS,
    **more: str,
):
    """`_in`, with `stdin` for git to read."""
    return run(
        [
            git,
            "-c",
            "core.fsmonitor=false",
            "-c",
            "safe.bareRepository=explicit",
            "--literal-pathspecs",
            *args,
        ],
        project,
        seconds,
        stdin,
        **more,
    )


def _nul(paths: Iterable[str]) -> bytes:
    """Paths for git to read, each ended by a NUL (`-z`, `--pathspec-file-nul`)."""
    return b"".join(path.encode("utf-8", "surrogateescape") + b"\0" for path in paths)


# git's lock of its index in the way: a git at work now, or one killed as it wrote. KOLONİ never
# deletes it: whether a git still works there is the user's to say. git names it by its whole path,
# in the quotes of its language: read from where a path begins on the line to the file's name.
_PATH_BEGINS = re.compile(r"(?:\b[A-Za-z]:)?[/\\]")
LOCKED = (
    "git's lock file is in the way: {file} - if no git is running in this repository now, delete "
    "that file (KOLONİ does not) and try again."
)


def _text(*said: bytes) -> str:
    """What git said as one text: each non-empty part decoded and stripped, joined by newlines -
    after `LOCKED` where its index's lock file, which it names, is there."""
    text = "\n".join(part.decode("utf-8", "replace").strip() for part in said if part.strip())
    for line in text.splitlines():
        before, name, _after = line.partition("index.lock")
        begins = _PATH_BEGINS.search(before) if name else None
        if begins and os.path.exists(lock := before[begins.start() :] + name):
            return f"{LOCKED.format(file=Path(lock))}\n{text}"
    return text


def repository(project: Path, seconds: float = SHORT_SECONDS) -> tuple[str, Path]:
    """Return git, and the git folder of the repository whose top folder the project is.
    Refused, with why, where git is not there or the project is not such a folder.

    Such a folder has a `.git` of its own: a folder or - a linked worktree, a submodule - the file
    that says where its git folder is. git by itself would also take a folder that merely holds a
    git folder's files (HEAD, config, objects, refs) for one, and run what that config names: files
    of any name, which an agent may write and have taken. A `.git` is never taken from a working
    copy (`copies.NOT_COPIED`), and git is told the same (`_in`)."""
    git = find()
    if git is None:
        raise Refused(NOT_FOUND)
    if not os.path.lexists(project / ".git"):
        # (Looked for, not asked of git: the project's own files are no git folder to it.)
        raise Refused(
            SUBFOLDER
            if any(os.path.lexists(above / ".git") for above in project.parents)
            else "the project folder is not the top folder of a git repository"
        )
    code, out, _said = _in(
        project, git, "rev-parse", "--show-toplevel", "--absolute-git-dir", seconds=seconds
    )
    lines = out.decode("utf-8", "replace").splitlines()
    if code != 0 or len(lines) != 2:
        raise Refused("the project folder is not in a git repository")
    # (Each as it really is - a link, a short name -: git has been in its top folder already,
    # and the project's is KOLONİ's own record; neither is a path an agent wrote.)
    top, here = (os.path.normcase(os.path.realpath(one)) for one in (lines[0], project))
    if top != here:
        raise Refused("the project folder is not the top folder of its git repository")
    return git, Path(lines[1])


# --- a look at the project's git, read only ------------------------------------------------
# The top bar, the map and a turn's start and end look by themselves: a repository that does
# not answer within this, all its commands together, shows no git.
LOOK_SECONDS = 5.0


FILTER_KEYS = ("clean", "smudge", "process")
# What every look KOLONİ takes by itself is given (`summary` too; never the user's own
# commit): no object is fetched from a promisor remote of a partial clone - which would run
# the remote's upload-pack, or ssh, as its settings name - and no transport may be used at all.
# shortcut (security): git still reads the files its settings or .git name - include.path,
# core.excludesFile, core.attributesFile, objects/info/alternates, a worktree's gitdir,
# core.worktree -, and one on a network path makes it reach that host; no setting turns that
# off. Writing such a file takes writing .git/, which agents are kept from
# (NOT_WRITTEN_UNATTENDED, `copies.NOT_COPIED`) - by name; a command that writes one unnamed is
# not seen (since 0.2.0 no look after a command puts anything back); look at those files first
# if that changes.
UNASKED = ("-c", "protocol.allow=never")
# What the push's ancestry is read without: a commit-graph file anything in the repository may write
# (its parents are taken from it as they are) - `push_one`, `_said_or_refused`.
NO_GRAPH = ("-c", "core.commitGraph=false")
UNASKED_ENV = {"GIT_NO_LAZY_FETCH": "1"}


def _drivers(
    project: Path, git: str, seconds: float, keys: str = "[^.]*", kind: str = "filter"
) -> set[str]:
    """The filter drivers git's settings name with one of `keys`, read only, nothing run - or, of
    `kind` "merge", the merge drivers (`keys` "driver"). `keys` is a regex's alternatives
    (`clean|process`). Each name as it is (`-z`: a name may hold any character but a NUL, an empty
    one too). Refused where git cannot list them: only its "none" (exit 1) is none."""
    code, out, said = _in(
        project,
        git,
        *UNASKED,
        "config",
        "--name-only",
        "-z",
        "--get-regexp",
        rf"^{kind}\..*\.({keys})$",
        seconds=seconds,
        **UNASKED_ENV,
    )
    if code not in (0, 1):
        raise Refused(f"git's {kind} settings could not be read: {_text(out, said)[-TAIL:]}")
    names = out.decode("utf-8", "surrogateescape").split("\0")[:-1] if code == 0 else []
    return {name[len(kind) + 1 :].rpartition(".")[0] for name in names}


def _no_filters(
    project: Path, git: str, seconds: float, keep: Iterable[str] = (), merges: bool = False
) -> dict[str, str]:
    """Settings, as environment variables, that turn off every filter driver the repository names.
    The drivers in `keep` are left on. `merges`: every merge driver too (blank: git runs nothing,
    and a file whose attributes pick one counts as a clash) - for each merge KOLONİ runs on what an
    agent made (the squash, `merge-tree`'s look, `merge_in`): a branch's `.gitattributes` picks
    one, the user's config names its program. A look git takes by itself (status, diff) then runs no
    program of the repository's, as a file it finds changed would otherwise go through its clean
    filter. Listing the drivers runs nothing. Not for the user's own commit (`commit`): that keeps
    the repository's filters.
    shortcut: a file a filter keeps (Git LFS) may be counted as changed here; read its
    pointer instead if users are misled by it."""
    names = sorted(_drivers(project, git, seconds) - set(keep))
    # (Not `-c`: that is cut at the first "=", and a driver's name may hold one.)
    pairs = [(f"filter.{name}.{key}", "") for name in names for key in FILTER_KEYS]
    pairs += [(f"filter.{name}.required", "false") for name in names]
    if merges:
        pairs += [
            (f"merge.{name}.driver", "")
            for name in _drivers(project, git, seconds, "driver", "merge")
        ]
    return {
        "GIT_CONFIG_COUNT": str(len(pairs)),
        **{f"GIT_CONFIG_KEY_{n}": key for n, (key, _value) in enumerate(pairs)},
        **{f"GIT_CONFIG_VALUE_{n}": value for n, (_key, value) in enumerate(pairs)},
    }


def _left(until: float) -> float:
    """What is left of a look's time (`until`, on the monotonic clock); Refused once spent."""
    left = until - time.monotonic()
    if left <= 0:
        raise NotInTime("git did not answer in time")
    return left


def _said(project: Path, git: str, until: float, *args: str, **more: str) -> str | None:
    """What a read-only git command wrote (`UNASKED`); None where it did not end well.
    Refused once the look's time (`until`, on the monotonic clock) is spent."""
    code, out, _said = _in(
        project, git, *UNASKED, *args, seconds=_left(until), **UNASKED_ENV, **more
    )
    return out.decode("utf-8", "replace") if code == 0 else None


def _looking(project: Path, above: bool = False, seconds: float | None = None) -> tuple[str, float]:
    """Return git, and when the look's time is up; Refused where the project shows no git.
    `above`: a subfolder of a repository shows it too (`_above`). `seconds`: its time, where not
    LOOK_SECONDS."""
    seconds = LOOK_SECONDS if seconds is None else seconds
    until = time.monotonic() + seconds
    return (_above(project, seconds) if above else repository(project, seconds)[0]), until


def _above(project: Path, seconds: float) -> str:
    """git, where the project is a repository's top folder (`repository`) or a folder in one.
    That is for what a working copy holds, never a commit: the repository's top folder must have a
    `.git` of its own. Refused where it is neither.
    shortcut: a project in a home folder that is a dotfiles repository (`*` ignored) is copied
    with what that repository tracks of it; ask before copying so if that is ever seen."""
    try:
        return repository(project, seconds)[0]
    except Refused as exc:
        if str(exc) != SUBFOLDER:
            raise
    git = find()
    if git is None:
        raise Refused(NOT_FOUND)
    code, out, _said = _in(
        project, git, *UNASKED, "rev-parse", "--show-toplevel", seconds=seconds, **UNASKED_ENV
    )
    top = out.decode("utf-8", "replace").strip()
    if (
        code != 0
        or not top
        or not os.path.lexists(Path(top) / ".git")
        or not Path(os.path.realpath(project)).is_relative_to(os.path.realpath(top))
    ):
        raise Refused("the project folder is not in a git repository")
    return git


_VERSIONS: dict[str, tuple[str, tuple[int, int]]] = {}


def _version_of(said: str) -> tuple[str, tuple[int, int]]:
    """What `git --version` says, as (the version, its first two numbers); (0, 0) if none.
    Apple's and Windows' words after the number are not the version's."""
    words = said.split()
    version = words[2] if words[:2] == ["git", "version"] and len(words) > 2 else said.strip()
    found = re.match(r"(\d+)\.(\d+)", version)
    return version, ((int(found[1]), int(found[2])) if found else (0, 0))


def _version(git: str) -> tuple[str, tuple[int, int]]:
    """This git's version (`_version_of`), asked once and kept.
    Where git does not answer: ("of an unknown version", (0, 0)), which is not kept."""
    if git not in _VERSIONS:
        try:
            code, out, _said = run([git, "--version"], Path(git).parent, SHORT_SECONDS)
        except Refused:
            code, out = 1, b""
        if code != 0:
            return "of an unknown version", (0, 0)
        _VERSIONS[git] = _version_of(out.decode("utf-8", "replace"))
    return _VERSIONS[git]


def _listed(out: bytes) -> list[str]:
    """Paths git listed with `-z`, as they are spelt (a name not UTF-8 too, `_nul`)."""
    return [one.decode("utf-8", "surrogateescape") for one in out.split(b"\0") if one]


def _said_or_refused(project: Path, git: str, stdin: bytes | None, *args: str) -> bytes:
    """What a read-only git command wrote (`UNASKED`, `NO_GRAPH`), `stdin` fed to it.
    Refused with the tail of what git said where it fails."""
    code, out, said = _fed(
        project, git, stdin, *UNASKED, *NO_GRAPH, *args, seconds=SHORT_SECONDS, **UNASKED_ENV
    )
    if code != 0:
        raise Refused(f"git {args[0]} failed: {_text(out, said)[-TAIL:]}")
    return out


# The rest of the package, by its own names here too (after the above: each module reads this one).
from app.git.control import (  # noqa: E402, F401
    _HEX,
    _NOT_IN_A_NAME,
    A_MERGE,
    A_MERGE_COMMIT,
    A_NEWER_ONE,
    AMEND_PUSHED,
    BECAME_A_FOLDER,
    CHANGED_SINCE,
    DISCARD_MOST,
    DISCARDS_BYTES,
    DISCARDS_KEPT,
    FILTER_NAMED,
    FILTERS_LOOKED,
    FIRST_COMMIT,
    IDENTITY_CHARS,
    MARKS_LOOKED,
    MESSAGE_CHARS,
    NO_ANSWER_HERE,
    NO_COMMIT,
    NO_IDENTITY,
    NO_MESSAGE,
    NOT_A_PATH,
    NOT_CLEAN,
    NOT_IN_HISTORY,
    NOT_KEPT,
    NOT_LISTED,
    NOT_WRITTEN,
    NOTHING_LEFT,
    NOTHING_STAGED,
    OTHER,
    PENDING,
    STAGED_ALREADY,
    STAGED_FIRST,
    STASH_COUNTED,
    THE_ABORT,
    YOURS_IN_IT,
    Discarded,
    _as_read,
    _branch_line,
    _done,
    _entry,
    _filtered,
    _hidden,
    _hookless,
    _inside,
    _kept_bytes,
    _kind,
    _listed_in,
    _may_commit,
    _merge_message,
    _only_those,
    _parsed,
    _pushed,
    _raw_staged,
    _rel,
    _restored,
    _reverted,
    _settled,
    _sha,
    _thrown,
    _under_way,
    commit_own,
    discard,
    filters_on_index,
    filters_on_revert,
    identity,
    left_after,
    may_revert,
    nameless,
    put_back,
    revert,
    set_identity,
    sorted_to_stage,
    stage,
    staging_filters,
    state,
    still_marked,
    thrown,
    undo_commit,
    unstage,
)
from app.git.copies import (  # noqa: E402, F401
    _OWN_INDEX,
    BRANCH_CHARS,
    BRANCH_PREFIX,
    IGNORED_AT_ONCE,
    KOLONI_ID,
    LOCK_REASON,
    LONG_PATH,
    MOST_LINKS,
    NOT_TAKEN,
    NOT_WHOLE,
    OLD_GIT,
    PATH_TOO_LONG,
    SNAPSHOT_MESSAGE,
    SNAPSHOT_SECONDS,
    TOO_LONG,
    TOO_MANY,
    UNOPENED,
    WHY_CHARS,
    _addable,
    _cut,
    _gone_under,
    _left_staged,
    _merge_brings,
    _merge_without,
    _named_since,
    _names_said,
    _on_a_branch,
    _ours,
    _over,
    _pattern,
    _slugged,
    _snapshot,
    _snapshot_git,
    _snapshot_of,
    _taker,
    _through_link,
    _unlocked,
    _unopened,
    _untracked,
    _worktree_add,
    add_worktree,
    branch_name,
    built_since,
    commit_branch,
    committed_already,
    committed_since,
    forget_worktrees,
    gitlinks,
    ignored,
    listed,
    matching,
    merge_base_known,
    paths_since,
    real_tops,
    reopen_worktree,
    tracked,
    within,
)
from app.git.first import (  # noqa: E402, F401
    _FIRST_GUARD,
    _FIRST_LOCKS,
    FIRST_BUSY,
    FIRST_FEW,
    FIRST_MESSAGE,
    FIRST_MOST,
    FIRST_NAME_MOST,
    FIRST_NO_COMMIT,
    LEFT_BIG,
    LEFT_DEPENDENCIES,
    LEFT_EXCLUDED,
    LEFT_HOLDS,
    LEFT_LINK,
    LEFT_OWN,
    LEFT_REPOSITORY,
    LEFT_SECRET,
    LEFT_SHAPED,
    LEFT_UNREAD,
    NOT_OWNED,
    OWN_IGNORED,
    _first_committed,
    _first_covered,
    _first_forms,
    _first_ignores,
    _first_init,
    _first_left,
    _first_made,
    _first_owned,
    _first_owner_is_user,
    _first_said,
    _first_scanned,
    _first_taker,
    first_commit,
    first_wanted,
)
from app.git.history import (  # noqa: E402, F401
    _FIELDS,
    _REVERTS,
    AN_ID,
    LOG_MOST,
    NAME_MOST,
    READ_PLAIN,
    SUBJECT_MOST,
    _refs,
    log,
    reverted,
)
from app.git.merge import (  # noqa: E402, F401
    _PLAIN_ATTRIBUTES,
    ASSUMED,
    GIT_OWN,
    HALF_SAID,
    HALF_SQUASH,
    MARKS,
    MOST_ATTRIBUTES,
    MOST_CARRIED,
    NOT_FILES,
    NOT_OWN_TREE,
    SHARE_MESSAGE,
    TEXT_MODES,
    WRITTEN_OVER,
    _assumed,
    _carried,
    _commit_of,
    _entries_at,
    _favoured,
    _from_head,
    _from_snapshot,
    _head,
    _in_the_way,
    _kolonis_links,
    _letters,
    _line_of,
    _marked,
    _merged,
    _names_between,
    _on,
    _own_tree,
    _plain_attributes,
    _project_of,
    _rewritten,
    _share,
    _status,
    _theirs_stand,
    _touched,
    _unmerged,
    _without,
    agents_share,
    blob_at,
    branch_diffs,
    branch_look,
    branch_tip,
    drop_branch,
    merge_base,
    merge_branch,
    merge_file,
    merge_in,
    paths_at,
    resolved,
    tip_with,
    undo_merge_in,
)
from app.git.ontop import (  # noqa: E402, F401
    ATTRIBUTES,
    BY_MERGE,
    EMPTY,
    HALF_IN,
    KEPT_GONE,
    KEPT_IN,
    NO_FILE,
    NOT_AS_BEGUN,
    NOT_AS_PUT,
    NOT_BACK,
    NOT_READ,
    NOTHING_DONE,
    ONE_OF_TWO,
    RECORD,
    STANDS_THERE,
    STAYS,
    _as_put,
    _checked_out,
    _digest,
    _empty,
    _entries,
    _folders_gone,
    _held,
    _in_its_stead,
    _keep,
    _mode,
    _mode_back,
    _named,
    _now,
    _place,
    _put_back,
    _runs,
    _set_mode,
    _Step,
    _steps,
    _stored,
    _torn,
    _whole,
    _write,
    _write_record,
    _writing,
    _written,
    drop,
    half_back,
    held_by_head,
    on_top_why,
    put_on_top,
    take_off,
)
from app.git.remote import (  # noqa: E402, F401
    _MADE_HERE,
    FETCH_FIRST,
    GH_ENV,
    KEEP_REFLOG,
    NAMED_COMMITS,
    NO_ADDRESS,
    NO_ANSWER,
    NO_GH,
    NOT_IN,
    PUSH_OWN,
    PUSH_SECONDS,
    REWRITTEN,
    SYMBOLIC_TRACKING,
    TAKEN_IN_UNKNOWN,
    TAKEN_IN_UNPUSHED,
    USERS_CONTENT,
    _gh_env,
    _logged,
    _made_on,
    _names,
    _new_blobs,
    _no_symbolic_tracking,
    _not_rewritten,
    _origin,
    _origin_held,
    _origin_holds,
    _origin_nots,
    _reflog,
    _taken_in_unpushed,
    _users_content,
    _users_heads,
    _users_unpushed,
    _users_worktrees,
    _verified,
    gh,
    gh_repo,
    github_remote,
    open_pr,
    origin_held,
    pr_ready,
    push_address,
    push_one,
    remote_held,
    unpushed_count,
    unpushed_places,
)
from app.git.secrets import (  # noqa: E402, F401
    OutOfTime,
    _in_time,
    held_since,
    holding,
)
from app.git.shelf import (  # noqa: E402, F401
    BACK_NOT_DROPPED,
    KOLONI_HELD,
    KOLONI_STAGED,
    KOLONI_STAYS,
    MOST_STASHES,
    NO_STASH_MADE,
    NO_SUCH_STASH,
    NOT_KOLONI,
    NOTHING_TO_STASH,
    PARTLY_BACK,
    STASH_MADE,
    STASH_MESSAGE,
    _koloni_in,
    _nth,
    _stash,
    stash_apply,
    stash_drop,
    stash_put,
    stashes,
)
from app.git.status import (  # noqa: E402, F401
    BRANCHES,
    EMPTY_TREE,
    FIELD_CHARS,
    MOST_BRANCHES,
    MOST_LISTED,
    PARTS,
    RECENT,
    REFS,
    SIDES,
    STALE_SECONDS,
    WHOLE,
    _branch,
    _changed_count,
    _compared,
    _drop_stale_indexes,
    _letter,
    _raw,
    _said_lines,
    _tree,
    _where,
    _worktrees,
    changes,
    changes_at,
    diff,
    diff_at,
    file_at,
    folder_at,
    folder_key,
    foreign_folder,
    look,
    looked,
    recent,
    reported,
    summary,
    switch,
    turn_note,
    unsaved,
    where,
)
from app.git.sync import (  # noqa: E402, F401
    _IN_AN_ADDRESS,
    _QUIET,
    ABORTED,
    MERGE_OPEN,
    NO_BRANCH,
    NO_MERGE,
    NO_REMOTE,
    NO_UPSTREAM,
    NOT_TRACKED,
    NOTHING_TO_TRACK,
    ON_GITHUB,
    PROTECTED,
    SYNC_SECONDS,
    WAS_MOVED,
    _at,
    _default,
    _goes,
    _head_branch,
    _home,
    _home_of,
    _marked_in,
    _one_file,
    _open_there,
    _ran,
    _remote_names,
    _stands_on,
    _there,
    _ways,
    _written_over,
    fetch,
    give_up_merge,
    outgoing,
    pull,
    push,
    target,
    there,
    track,
    without_login,
)
