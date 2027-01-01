"""What the user does to their own repository from KOLONİ's page. Part of `app.git`.
The Source Control view: see what changed and where it stands, stage and unstage, throw a
change away (KOLONİ keeps it, to bring it back), commit as themselves (or amend the last
commit), take the last commit back, and say who they are to git.

Each is the user's own click (the routes take it from the app's own page only) or an action of the
Orchestrator's `git` tool, held by the same gate as a command: nothing here decides who may. A path
is a path of the project, given to git after `--` or on its stdin, never as an option; a message is
read from stdin; no shell reads any of it. What git says is passed on in a `Refused`, as everywhere
in the package.
"""

import contextlib
import hashlib
import os
import re
import stat
import sys
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import TypedDict

from app import git as core
from app.workspace import (
    DEVICES,
    _name,
    has_other_names,
    in_trees,
    is_secret,
    stray_in_koloni,
    write_bytes,
)
from app.workspace.project_view import _is_link

NOT_A_PATH = "not a path of the project"
NO_IDENTITY = "git does not know who commits here: say a name and an e-mail for this repository"
NOTHING_STAGED = "nothing is staged: stage what the commit is to hold first"
NO_MESSAGE = "a commit needs a message"
AMEND_PUSHED = "the last commit is on a remote already: changing it would rewrite what others have"
A_NEWER_ONE = "a newer commit came, “{subject}”: it is the last one now, and nothing was changed"
NO_COMMIT = "there is no commit yet"
# The most files `filters_on_index` reads the attributes of; past it, every driver counts.
FILTERS_LOOKED = 200_000
FILTER_NAMED = (
    "a filter its attributes name now was not asked about (staged without it, it would be its raw "
    "bytes): not staged - call stage again"
)
FIRST_COMMIT = "it is the repository's first commit: there is nothing before it to go back to"
A_MERGE = "the last commit is a merge: undo it with git itself"
CHANGED_SINCE = "it changed since you discarded it: KOLONİ will not write over that"
NO_ANSWER_HERE = "git does not answer in this folder"
NOT_LISTED = "not a file the repository lists there"
STAGED_ALREADY = "staged already, with nothing more of it to stage"
NOT_KEPT = (
    "KOLONİ cannot bring these back once discarded (too big, a link, a secret, or more at once "
    "than it keeps)"
)
BECAME_A_FOLDER = "it became a folder while it was staged: nothing of it is staged"
NOT_WRITTEN = "it could not be written"
# The most of one discarded file KOLONİ keeps to bring back (a bigger one is gone for good).
DISCARD_MOST = 1024 * 1024
# The most of one file in conflict that is looked through for git's marks.
MARKS_LOOKED = 4 * 1024 * 1024
# What a project keeps of its discards to bring back: the newest `DISCARDS_KEPT`, of at most
# `DISCARDS_BYTES` together - older ones go as new ones come, and of one request what does not
# fit is not kept (asked about first, as a file too big is).
DISCARDS_KEPT = 200
DISCARDS_BYTES = 64 * 1024 * 1024
# `left` of a record whose discard has not ended; and of a path where something stands that is
# no plain file, or cannot be read: nothing is brought back over that.
PENDING = "pending"
OTHER = "other"
IDENTITY_CHARS = 200
# The most of a merge's ready message that is shown (what a commit's may be: `GitCommitIn`).
MESSAGE_CHARS = 20_000
# `status --show-stash` says the stashes in its v2 form since this git; before, none.
STASH_COUNTED = (2, 35)
_NOT_IN_A_NAME = re.compile(r"[\x00-\x1f\x7f<>]")


class Discarded(TypedDict):
    """One change `thrown` read and `discard` throws away - what `put_back` brings back."""

    path: str
    kind: str  # "changed" | "deleted" | "untracked"
    content: bytes | None  # None: there was no file (a deletion), or it is not kept (`kept`)
    mode: int
    kept: bool  # whether `put_back` can bring it back
    gone: bool  # whether `discard` threw it away
    # The sha256 of what stands there after the discard; None: no file; `OTHER`; `PENDING` until
    # `discard` has looked.
    left: str | None


def _rel(rel: str) -> str:
    """A path of the project as git names it; Refused (`NOT_A_PATH`) where it is none.
    It is relative, with `/`, no empty part, `.` or `..` in it, no control character, nothing of
    git's own folder (`.git`, in any spelling Windows opens as it) or of KOLONİ's (`_hidden`) - and
    on Windows nothing it would open as something else (a drive, a device's name, a part that ends
    in a dot or a space), as `views._vetted` has it. (Elsewhere a backslash is a character of a
    name.)"""
    named = rel.replace("\\", "/") if sys.platform == "win32" else rel
    parts = named.split("/")
    odd = sys.platform == "win32" and any(
        ":" in part or part.endswith((".", " ")) or DEVICES.fullmatch(part) for part in parts
    )
    if (
        odd
        or core._hidden(named)
        or any(
            part in ("", ".", "..")
            or _name(part) in (".git", "git~1")
            or any(ord(c) < 32 for c in part)
            for part in parts
        )
    ):
        raise core.Refused(f"{core.NOT_A_PATH}: {rel[:200]!r}")
    return named


def _hidden(rel: str) -> bool:
    """What no list of the project's changes shows: KOLONİ's trees and `.koloni/`'s own."""
    return in_trees(rel) or stray_in_koloni(rel)


def _under_way(folder: Path) -> str | None:
    """What is under way in a git folder (a merge, a rebase, ...: `_UNDER_WAY`); None if nothing."""
    return next((what for name, what in core._UNDER_WAY.items() if (folder / name).exists()), None)


def _merge_message(project: Path, git: str, folder: Path, until: float) -> str | None:
    """The message git has ready for the merge under way (`MERGE_MSG`), without its comment lines -
    the files in conflict; None where it has none."""
    try:
        with open(folder / "MERGE_MSG", "rb") as file:
            ready = file.read(core.MESSAGE_CHARS)
    except OSError:
        return None
    code, out, _said = core._fed(
        project, git, ready, "stripspace", "--strip-comments", seconds=core._left(until)
    )
    return out.decode("utf-8", "replace").strip() or None if code == 0 else None


def identity(project: Path) -> dict | None:
    """Who git takes the user for in this repository (`user.name`, `user.email`, from any of git's
    settings), or None where either is missing: a commit would be refused, or carry a made-up
    name."""
    git, _folder = core.repository(project)
    found = {}
    for key in ("name", "email"):
        code, out, _said = core._in(project, git, "config", "--get", f"user.{key}")
        value = out.decode("utf-8", "replace").strip()
        if code != 0 or not value:
            return None
        found[key] = value
    return found


def nameless(project: Path) -> bool:
    """Whether git has no name to commit with here and the repository has no remote: a commit is
    KOLONİ's then, unasked, as nothing goes out under its name. False where git does not say."""
    try:
        if core.identity(project) is not None:
            return False
        git, _folder = core.repository(project)
        code, out, _said = core._in(project, git, "remote")
    except core.Refused:
        return False
    return code == 0 and not out.strip()


def set_identity(project: Path, name: str, email: str) -> dict:
    """Set the user's name and e-mail for this repository alone (`git config --local`); return them.
    Each is stripped, then one line of 1 to `IDENTITY_CHARS` characters with no `<`, `>` or control
    character; the e-mail has an `@` and no space. Refused otherwise, and where git does not set
    them."""
    name, email = name.strip(), email.strip()
    for value, what in ((name, "the name"), (email, "the e-mail")):
        if not value or len(value) > core.IDENTITY_CHARS or core._NOT_IN_A_NAME.search(value):
            raise core.Refused(f"{what} is one line of at most {core.IDENTITY_CHARS} characters")
    if "@" not in email or " " in email:
        raise core.Refused("the e-mail is an address: name@example.com")
    git, _folder = core.repository(project)
    for key, value in (("name", name), ("email", email)):
        code, out, said = core._in(project, git, "config", "--local", f"user.{key}", value)
        if code != 0:
            raise core.Refused(f"git config failed: {core._text(out, said)[-core.TAIL :]}")
    return {"name": name, "email": email}


def _entry(path: str, letter: str, was: str | None = None, shown: bool = True) -> dict:
    """One file of a list. A secret by its name - or by the name it had (`was`): renamed, its
    bytes are the same. `shown` False: the old name is not said (it is said on the other list)."""
    secret = is_secret(path) or bool(was and is_secret(was))
    return {"path": path, "letter": letter, "from": was if shown else None, "secret": secret}


def _branch_line(seen: dict, field: str) -> None:
    """One `# ...` line of `status --porcelain=v2 --branch --show-stash` into `seen`."""
    key, _, value = field.removeprefix("# ").partition(" ")
    if key == "branch.oid":
        seen["born"] = value != "(initial)"
        seen["head"] = value if seen["born"] else None
    elif key == "branch.head":
        seen["detached"] = value == "(detached)"
        seen["branch"] = None if seen["detached"] else value
    elif key == "branch.upstream":
        seen["upstream"] = value
    elif key == "branch.ab":
        ahead, behind = value.split()
        seen["ahead"], seen["behind"] = int(ahead.lstrip("+")), int(behind.lstrip("-"))
    elif key == "stash":
        seen["stashes"] = int(value)


def _parsed(listed: str) -> dict:
    """`status --porcelain=v2 --branch --show-stash -z`, read: the branch's lines and each entry
    in the list it belongs to - one that is staged and changed again is in both."""
    seen: dict = {
        "branch": None,
        "detached": False,
        "born": True,
        "head": None,
        "upstream": None,
        "ahead": None,
        "behind": None,
        "stashes": None,
        "staged": [],
        "changed": [],
        "untracked": [],
        "conflicted": [],
    }
    fields = iter(listed.split("\0"))
    for field in fields:
        kind = field[:2]
        if kind == "# ":
            core._branch_line(seen, field)
            continue
        if kind not in ("1 ", "2 ", "u ", "? "):
            continue
        # (an entry's path is its last field; a renamed one's old path is the next NUL-ended one)
        path = field.split(" ", {"1 ": 8, "2 ": 9, "u ": 10, "? ": 1}[kind])[-1]
        was = next(fields, None) if kind == "2 " else None
        if core._hidden(path):
            continue
        xy = field[2:4]
        if kind == "u ":
            seen["conflicted"].append(core._entry(path, "U"))
        elif kind == "? ":
            seen["untracked"].append(core._entry(path, "?"))
        else:
            if xy[0] != ".":
                seen["staged"].append(core._entry(path, xy[0], was))
            if xy[1] != ".":
                seen["changed"].append(core._entry(path, xy[1], was, xy[0] == "."))
    for name in ("staged", "changed", "untracked", "conflicted"):
        seen[name].sort(key=lambda one: one["path"])
    return seen


def state(project: Path) -> dict | None:
    """The repository as Source control shows it: the branch (None where HEAD is on none:
    `detached`; `born` False where it has no commit yet - nothing to count against an upstream),
    its last commit's id (`head`),
    its upstream and how far ahead and behind it is as git knows here (nothing is
    fetched), what the page calls its remotes and whether it follows a branch of this repository's
    own (`_remote_names`), what is staged, changed, untracked and in
    conflict - each by its path, one letter and whether its name is a secret's -,
    what is under way (a merge, a rebase) and a merge's ready message,
    how many stashes (None: this git does not say), who the
    user is to git and whether the repository has any remote (`remotes`: `git remote` lists one),
    and the remote's branch of its name where it has no upstream though that is there (`there`).
    Read only, in one look's time, no program of the repository's run. None where the project is
    no repository's top folder or git does not answer in time.
    shortcut: every row is sent, as `changes` sends them (100k untracked files: one list); cap
    both as `project_files.MOST_LISTED` caps a folder if that is seen."""
    try:
        git, until = core._looking(project)
        folder = core.repository(project)[1]
        off = core._no_filters(project, git, core._left(until))
        listed = core._said(
            project,
            git,
            until,
            "status",
            "--porcelain=v2",
            "--branch",
            "--show-stash",
            "-z",
            "--untracked-files=all",
            "--ignore-submodules=all",
            **off,
        )
        if listed is None:
            return None
        who = core.identity(project)
        # (a remote at all: where there is none, a branch has nowhere to be published)
        remotes = (core._said(project, git, until, "remote") or "").split()
        seen, there = core._parsed(listed), ""
        if remotes and seen["branch"] and not seen["upstream"]:
            there = core._there(project, git, until, seen["branch"], remotes)
        names = core._remote_names(project, git, until, seen, remotes)
        under_way = core._under_way(folder)
        merging = under_way == "a merge"
        ready = core._merge_message(project, git, folder, until) if merging else None
    except core.Refused:
        return None
    if seen["stashes"] is None and core._version(git)[1] >= core.STASH_COUNTED:
        seen["stashes"] = 0
    return {
        **seen,
        "under_way": under_way,
        "merge_message": ready,
        "identity": who,
        "remotes": bool(remotes),
        **names,
        "there": there or None,
    }


def _done(project: Path, git: str, what: str, paths: list[str], *args: str, **more: str) -> None:
    """A git command over paths, read from its stdin (any number of them, any characters).
    `more`: further variables for its environment."""
    code, out, said = core._fed(
        project,
        git,
        core._nul(paths),
        *args,
        "--pathspec-from-file=-",
        "--pathspec-file-nul",
        seconds=core.SHORT_SECONDS,
        **more,
    )
    if code != 0:
        raise core.Refused(f"git {what} failed: {core._text(out, said)[-core.TAIL :]}")


def _listed_in(project: Path, paths: list[str], *lists: str) -> tuple[list[str], set[str]]:
    """These paths, each one a file `state` lists in one of `lists` - Refused otherwise, before
    anything is done: a folder would bring every file in it, a secret too. With them, the ones
    that are secrets by their name (`_entry`). One with nothing left to stage is left out where
    others have (`STAGED_ALREADY` where none has)."""
    paths = list(dict.fromkeys(core._rel(path) for path in paths))
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    entries = [one for name in lists for one in seen[name]]
    known = {one[key] for one in entries for key in ("path", "from")}
    if strange := [path for path in paths if path not in known]:
        on = {one["path"] for one in seen["staged"]}  # (none is strange to an unstage)
        if off := [path for path in strange if path not in on]:
            raise core.Refused(f"{core.NOT_LISTED}: {', '.join(off)[:500]}")
        paths = [path for path in paths if path in known]
        if not paths:
            raise core.Refused(f"{core.STAGED_ALREADY}: {', '.join(strange)[:500]}")
    return paths, {one["path"] for one in entries if one["secret"]}


def _only_those(
    project: Path,
    git: str,
    asked: list[str],
    hooks: tuple[str, ...] = (),
    off: dict[str, str] | None = None,
) -> None:
    """After an add: nothing under one of the paths asked for is staged - a file that became a
    folder between the look and the add would have brought all that is in it. What it brought
    is taken out again, and the add Refused. (What went out under it - a folder the user put a
    file in the place of - is the add's own doing, and stays staged.) `hooks`, `off`: the add's
    own (no hook, filters off), for the reset."""
    code, out, _said = core._in(
        project,
        git,
        "diff",
        "--cached",
        "--name-only",
        "-z",
        "--diff-filter=d",
        "--no-renames",
        seconds=core.SHORT_SECONDS,
        **(off or {}),
    )
    names = out.decode("utf-8", "surrogateescape").split("\0") if code == 0 else []
    under = [name for name in names if any(name.startswith(f"{path}/") for path in asked)]
    if under:
        core._done(project, git, "reset", under, *hooks, "reset", "-q", **(off or {}))
        raise core.Refused(core.BECAME_A_FOLDER)


@contextlib.contextmanager
def _hookless(no_hooks: Path | None) -> Generator[tuple[str, ...], None, None]:
    """git's options for a run with none of the repository's hooks - its hooks folder an empty
    one, made in `no_hooks` (a folder of KOLONİ's) for this alone; none where `no_hooks` is None:
    the user's own click runs their hooks."""
    if no_hooks is None:
        yield ()
        return
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        yield ("-c", f"core.hooksPath={empty}")


def sorted_to_stage(
    project: Path, paths: list[str], secrets_too: bool = False, names_too: bool = False
) -> tuple[list[str], list[str]]:
    """Of these paths, the ones `stage` would take and the ones it would leave out (a secret by
    its name unless `names_too`, a hard link) - nothing done. Refused as `stage` refuses: what the
    repository does not list there, a path through a link."""
    paths, secret = core._listed_in(project, paths, "changed", "untracked", "conflicted")
    places = {path: core._inside(project, path, last_too=False) for path in paths}
    left = [
        path
        for path in paths
        if not secrets_too and ((path in secret and not names_too) or has_other_names(places[path]))
    ]
    return [path for path in paths if path not in left], left


def staging_filters(project: Path, paths: list[str]) -> list[str]:
    """The filter drivers staging these paths would run: each one their attributes name that
    has a clean or process program in git's settings - read only, no driver run (`check-attr`).
    All the drivers with a program where the attributes cannot be read."""
    git, _folder = core.repository(project)
    drivers = core._drivers(project, git, core.SHORT_SECONDS, "clean|process")
    if not drivers:
        return []
    named = core._filtered(project, git, paths)
    return sorted(drivers if named is None else drivers.intersection(named.values()))


def filters_on_index(project: Path, untracked: bool = False) -> list[str]:
    """The filter drivers with a clean, process or smudge program in git's settings that the
    attributes name for a file of the index (`untracked`: or a new file git does not ignore) - git
    may run them as it writes the index (it reads its files again: a commit, a stash, a new
    branch). Read only, no driver run. Every such driver where the files are more than
    `FILTERS_LOOKED` or their attributes cannot be read."""
    git, _folder = core.repository(project)
    drivers = core._drivers(project, git, core.SHORT_SECONDS, "clean|process|smudge")
    if not drivers:
        return []
    others = ["--others", "--exclude-standard"] if untracked else []
    code, out, _said = core._in(project, git, "ls-files", "-z", "--cached", *others)
    paths = out.decode("utf-8", "surrogateescape").split("\0")[:-1] if code == 0 else []
    named = (
        core._filtered(project, git, paths)
        if code == 0 and len(paths) <= core.FILTERS_LOOKED
        else None
    )
    return sorted(drivers if named is None else drivers.intersection(named.values()))


def _filtered(project: Path, git: str, paths: list[str]) -> dict[str, str] | None:
    """Each path's `filter` attribute as git reads it (`unspecified`, `set`, `unset`, or a
    driver's name) - read only, no driver run. None where the attributes cannot be read."""
    code, out, _said = core._fed(
        project, git, core._nul(paths), *core.UNASKED, "check-attr", "-z", "--stdin", "filter"
    )
    if code != 0:
        return None
    # (`-z`: path, attribute, value, each ended by a NUL)
    said = out.decode("utf-8", "surrogateescape").split("\0")
    return dict(zip(said[0:-1:3], said[2::3], strict=False))


def stage(
    project: Path,
    paths: list[str],
    secrets_too: bool = False,
    no_hooks: Path | None = None,
    filters: list[str] | None = None,
    names_too: bool = False,
) -> list[str]:
    """Stage these files as they are in the folder (a deleted one as deleted; one in conflict is
    resolved by it). Each is a file `state` lists as changed, untracked or in conflict, reached
    through no link. A secret by its name, and a file that has another name elsewhere (a hard
    link: the other may be a key anywhere), is left out unless `secrets_too` says the user was
    asked: the paths left out. `names_too`: a secret by its name is taken, a hard link is not.
    `no_hooks`: without the repository's hooks (`_hookless`: a `post-index-change` hook runs at
    every add) - for a stage nobody was asked about.
    `filters`: the filter drivers that may run (the ones the user was asked about), every other
    one turned off - git reads again each racily clean file of the index at an add, whatever is
    added. A file whose attributes name another driver went in as its raw bytes: it is taken out
    again and the stage Refused. None: the user's own click, with all their filters."""
    take, left = core.sorted_to_stage(project, paths, secrets_too, names_too)
    if not take:
        return left
    git, _folder = core.repository(project)
    off = {} if filters is None else core._no_filters(project, git, core.SHORT_SECONDS, filters)
    with core._hookless(no_hooks) as hooks:
        core._done(project, git, "add", take, *hooks, "add", "--all", **off)
        core._only_those(project, git, take, hooks, off)
    if filters is not None and (raw := core._raw_staged(project, git, take, filters)):
        named = ", ".join(raw)[:300]
        try:
            core.unstage(project, raw, no_hooks)
        except core.Refused as refused:
            raise core.Refused(
                f"a filter its attributes name now was not asked about, and it could not be taken "
                f"out again ({refused}): {named} is staged as its raw bytes - unstage it"
            ) from None
        rest = ", ".join(path for path in take if path not in raw)[:300]
        raise core.Refused(f"{core.FILTER_NAMED}: {named}" + (f" (staged: {rest})" if rest else ""))
    return left


def still_marked(project: Path, paths: list[str]) -> list[str]:
    """Of these paths, the files in conflict that still hold a line git marks one with: staged as
    they are, the marks would go into the commit. Such a line may be the file's own text - the
    caller asks, it is no refusal. A link, what is no plain text (a NUL near its start, as git
    tells it: it marks no such file) or cannot be read is not marked.
    shortcut: a file is looked at up to `MARKS_LOOKED`, and marks of another length (the
    `conflict-marker-size` attribute) are not known; read on, or ask git for the size, if that
    bites."""
    # (from git's index alone, whatever the number of paths: no file is looked at but the clashed)
    git, _folder = core.repository(project)
    code, out, _said = core._in(
        project,
        git,
        *core.UNASKED,
        "ls-files",
        "-u",
        "-z",
        seconds=core.SHORT_SECONDS,
        **core.UNASKED_ENV,
    )
    if code != 0:
        raise core.Refused(core.NO_ANSWER_HERE)
    # (each `mode id stage<TAB>path`, once for every side of it)
    clashed = {one.split("\t", 1)[1] for one in core._listed(out)}
    marked = []
    for path in dict.fromkeys(paths):
        if (rel := core._rel(path)) not in clashed:
            continue
        place = core._inside(project, rel)
        try:
            if not stat.S_ISREG(place.lstat().st_mode):
                continue
            with open(place, "rb") as file:
                data = file.read(core.MARKS_LOOKED)
        except OSError:
            continue
        if b"\0" not in data[:8000] and any(
            line.startswith(core.MARKS) for line in data.splitlines()
        ):
            marked.append(path)
    return marked


def _raw_staged(project: Path, git: str, take: list[str], filters: list[str]) -> list[str]:
    """Of the paths just staged with only `filters` on, those whose attributes name another driver
    with a clean or process program - all of them where the attributes cannot be read."""
    drivers = core._drivers(project, git, core.SHORT_SECONDS, "clean|process") - set(filters)
    if not drivers:
        return []
    named = core._filtered(project, git, take)
    return take if named is None else [path for path in take if named.get(path) in drivers]


def unstage(project: Path, paths: list[str], no_hooks: Path | None = None) -> None:
    """Take these files out of what is staged (each one `state` lists as staged, or a renamed
    one's old name); the folder's files stay as they are. `no_hooks`: as `stage`'s - and with no
    filter of the repository's either: git reads the index's files again as it writes it (all of
    them at a `reset`, a racily clean one at any write), and a file a clean filter is named for
    would run it. Taking a file out of the index reads none of its bytes: no filter is needed."""
    paths, _secret = core._listed_in(project, paths, "staged")
    if not paths:
        return
    git, _folder = core.repository(project)
    born = core._in(project, git, "rev-parse", "--verify", "-q", "HEAD")[0] == 0
    off = core._no_filters(project, git, core.SHORT_SECONDS) if no_hooks else {}
    with core._hookless(no_hooks) as hooks:
        if born:
            core._done(
                project, git, "restore --staged", paths, *hooks, "restore", "--staged", **off
            )
        else:  # (no commit yet: nothing to restore from - `rm --cached` refuses a changed file)
            core._done(project, git, "reset", paths, *hooks, "reset", "-q", **off)


def _inside(project: Path, rel: str, last_too: bool = True) -> Path:
    """The file a path of the project names, no part of the way a link (a link may lead out of
    the project; it is refused before it is followed). `last_too` False: the last part may be
    one - for what only removes it, never reads or writes through it."""
    place = Path(project)
    parts = rel.split("/")
    for at, part in enumerate(parts, 1):
        place = place / part
        if (last_too or at < len(parts)) and _is_link(place):
            raise core.Refused(f"{core.NOT_A_PATH}: {rel[:200]!r} is, or goes through, a link")
    return place


def _sha(place: Path) -> str | None:
    """The sha256 of the file there, read a piece at a time; None where there is nothing,
    `OTHER` for what is no plain file (a link is not followed) or cannot be read."""
    digest = hashlib.sha256()
    try:
        if not stat.S_ISREG(place.lstat().st_mode):
            return core.OTHER
        with open(place, "rb") as file:
            while piece := file.read(1024 * 1024):
                digest.update(piece)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return core.OTHER
    return digest.hexdigest()


def _kept_bytes(place: Path) -> bytes | None:
    """A plain file's bytes, for KOLONİ to keep - None for what it does not keep: over
    `DISCARD_MOST`, no plain file, a file with another name (a hard link: the other may be a
    key anywhere). Looked at and read through one handle, which follows no link where the
    system can be told so: what is looked at is what is read, and no more than the most.
    shortcut: Windows cannot be told not to follow a link at an open; a link put there between
    the look and the open is followed. Open it by handle (CreateFile, no reparse) if that bites."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        if not stat.S_ISREG(place.lstat().st_mode):
            return None
        with os.fdopen(os.open(place, flags), "rb") as file:
            found = os.fstat(file.fileno())
            plain = stat.S_ISREG(found.st_mode) and found.st_nlink <= 1
            if not plain or found.st_size > core.DISCARD_MOST:
                return None
            data = file.read(core.DISCARD_MOST + 1)
    except OSError:
        return None
    return data if len(data) <= core.DISCARD_MOST else None


def _thrown(project: Path, path: str, kind: str, keep: bool) -> Discarded:
    """What a discard would throw away of one path, read and nothing touched. `keep` False: its
    bytes are not read (a secret; more than is kept at once)."""
    place = core._inside(project, path, last_too=False)
    mode = 0
    with contextlib.suppress(OSError):
        found = place.lstat()
        if stat.S_ISDIR(found.st_mode):
            raise core.Refused(f"{path[:200]!r} is a folder: KOLONİ discards files")
        mode = stat.S_IMODE(found.st_mode)
    content = core._kept_bytes(place) if keep else None
    # (a deletion is kept by its being one: there is no file to read)
    kept = content is not None or (keep and kind == "deleted" and core._sha(place) is None)
    return {
        "path": path,
        "kind": kind,
        "content": content,
        "mode": mode,
        "kept": kept,
        "gone": False,
        "left": core.PENDING,
    }


def _kind(seen: dict, path: str) -> tuple[str, bool]:
    """What a discard of this path throws away, by `state`'s lists, and whether it is a secret."""
    for one in seen["untracked"]:
        if one["path"] == path:
            return "untracked", one["secret"]
    for one in seen["changed"]:
        if one["path"] == path:
            return ("deleted" if one["letter"] == "D" else "changed"), one["secret"]
    raise core.Refused(f"nothing unstaged to discard in {path[:200]!r}")


def thrown(project: Path, paths: list[str], for_good: bool = False) -> list[Discarded]:
    """What a discard of these paths would throw away, read and nothing touched: each one's
    record (`Discarded`), for the caller to keep before `discard` is asked - a discard whose
    record was lost could not be brought back. Not kept: what is over `DISCARD_MOST`, no plain
    file, a file with another name, a secret by its name - and, of one request, what is past
    `DISCARDS_KEPT` files or `DISCARDS_BYTES` together (not even read). That would be gone for
    good, so it is refused (`NOT_KEPT` and the paths) unless `for_good` says the user was
    asked. Refused too for a path with nothing unstaged in it, and for a folder."""
    paths = list(dict.fromkeys(core._rel(path) for path in paths))
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    records: list = []
    size = 0
    for path in paths:
        kind, secret = core._kind(seen, path)
        fits = len(records) < core.DISCARDS_KEPT and size <= core.DISCARDS_BYTES
        one = core._thrown(project, path, kind, fits and not secret)
        size += len(one["content"] or b"")
        if size > core.DISCARDS_BYTES:  # (this one took it over)
            one["content"], one["kept"] = None, False
        records.append(one)
    lost = [one["path"] for one in records if not one["kept"]]
    if lost and not for_good:
        raise core.Refused(f"{core.NOT_KEPT}: {', '.join(lost)[:500]}")
    return records


def _as_read(project: Path, one: Discarded) -> bool:
    """Whether a kept record's file is still what `thrown` read (what is not kept is not asked:
    the user said it may go)."""
    if not one["kept"]:
        return True
    place = core._inside(project, one["path"], last_too=False)
    if one["content"] is None:
        return core._sha(place) is None
    return core._sha(place) == hashlib.sha256(one["content"]).hexdigest()


def _restored(project: Path, git: str, paths: list[str], hooks: tuple[str, ...]) -> set[str]:
    """`git restore --worktree` of these paths: the ones git says it restored. One by one where
    it refused them together (a file another program holds open), so the rest still go."""
    if not paths:
        return set()
    try:
        core._done(project, git, "restore", paths, *hooks, "restore", "--worktree")
        return set(paths)
    except core.Refused:
        if len(paths) == 1:
            return set()
    done = set()
    for path in paths:
        with contextlib.suppress(core.Refused):
            core._done(project, git, "restore", [path], *hooks, "restore", "--worktree")
            done.add(path)
    return done


def _settled(project: Path, one: Discarded, tried: bool) -> None:
    """How a record's file stands in the end, written into it: `left`, and whether it went - by
    the file itself, not by what git said (git may write a file and then fail: a hook, a
    filter): a kept one that was tried and is no longer what was read is gone, and its record
    is to stay. One that was not tried - written since it was read - did not go."""
    try:
        place = core._inside(project, one["path"], last_too=False)
        one["left"] = core._sha(place)
        if tried and one["kept"]:
            one["gone"] = one["gone"] or not core._as_read(project, one)
    except (core.Refused, OSError):  # (a link stands on the way now: nothing is known of it)
        one["left"], one["gone"] = core.OTHER, tried and (one["gone"] or one["kept"])


def discard(project: Path, records: list[Discarded], no_hooks: Path) -> list[Discarded]:
    """Throw away what `thrown` read: a changed or deleted file goes back to what is staged of
    it (or to HEAD), an untracked one is deleted. Each record says whether it went (`gone`) -
    one written since it was read, or one git or the system would not let go, stays - and what
    stands there now (`left`, for `put_back`); it says so whatever happened meanwhile, an error
    too (`_settled`): no record says "untouched" of a file that was thrown away.
    The repository's hooks are not run (a post-checkout hook would run at the restore): git's
    hooks folder is an empty one, made in `no_hooks` - a folder of KOLONİ's - for this alone.
    Its filters are: a file comes back as a checkout would write it."""
    tried: list = []
    try:
        git, _folder = core.repository(project)
        tried += [one for one in records if core._as_read(project, one)]
        no_hooks.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
            restored = core._restored(
                project,
                git,
                [one["path"] for one in tried if one["kind"] != "untracked"],
                ("-c", f"core.hooksPath={empty}"),
            )
        for one in tried:
            if one["kind"] != "untracked":
                one["gone"] = one["path"] in restored
                continue
            with contextlib.suppress(OSError, core.Refused):
                core._inside(project, one["path"], last_too=False).unlink()
                one["gone"] = True
    finally:
        for one in records:
            core._settled(project, one, any(one is other for other in tried))
    return records


def left_after(project: Path, rel: str, kind: str, content: bytes | None) -> str | None:
    """For a record whose discard was cut short before what it left was written down (`PENDING`:
    the server stopped): what stands at the path, where that is what a discard leaves - nothing,
    of a new file; of a changed or deleted one, the file as it is staged: one git tracks and
    watches (`ls-files -v` says H - not an untracked or ignored file of that name, nor one
    flagged assume-unchanged or skip-worktree, of which git would find nothing unstaged whatever
    they hold), with nothing unstaged in it. `PENDING` where the file is still what was read:
    nothing was thrown away. Refused (`CHANGED_SINCE`) for anything else."""
    rel = core._rel(rel)
    now = core._sha(core._inside(project, rel, last_too=False))
    if now == (None if content is None else hashlib.sha256(content).hexdigest()):
        return core.PENDING
    if kind == "untracked" and now is None:
        return None
    if kind != "untracked" and now != core.OTHER:
        git, _folder = core.repository(project)
        code, out, _said = core._in(project, git, "ls-files", "-v", "-z", "--", rel)
        watched = code == 0 and out.decode("utf-8", "surrogateescape") == f"H {rel}\0"
        if (
            watched
            and core._in(project, git, "diff", "--quiet", "--no-ext-diff", "--", rel)[0] == 0
        ):
            return now
    raise core.Refused(core.CHANGED_SINCE)


def put_back(project: Path, rel: str, content: bytes | None, mode: int, left: str | None) -> None:
    """Bring a discarded change back (`discard`'s record): the file as it was thrown away -
    `content`, or no file where it was a deletion. Refused where the file is no longer as the
    discard left it (`left`): something was written there since. Never through a link, nor
    into a file that has another name (`workspace.write_bytes`, as every write into a project)."""
    rel = core._rel(rel)
    place = core._inside(project, rel)
    if left in (core.OTHER, core.PENDING) or core._sha(place) != left or has_other_names(place):
        raise core.Refused(core.CHANGED_SINCE)
    try:
        if content is None:
            place.unlink(missing_ok=True)
            return
        place.parent.mkdir(parents=True, exist_ok=True)
        write_bytes(place, content)
        if mode and os.name != "nt":
            place.chmod(mode)
    except OSError as error:
        raise core.Refused(f"{core.NOT_WRITTEN}: {error.strerror or error}") from None


def _pushed(project: Path, git: str) -> bool:
    """Whether HEAD is on a branch of a remote as git knows here (nothing is fetched). True too
    where git does not answer (fails closed: the amend or undo is refused)."""
    code, out, _said = core._in(
        project, git, *core.NO_GRAPH, "branch", "--remotes", "--contains", "HEAD"
    )
    return code != 0 or bool(out.strip())


def _may_commit(
    project: Path, git: str, folder: Path, amend: str | None, as_koloni: bool = False
) -> None:
    """Refused, with why, where `commit_own` would make no commit worth the name."""
    under_way = core._under_way(folder)
    if under_way and under_way != "a merge":
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    if not as_koloni and core.identity(project) is None:
        raise core.Refused(core.NO_IDENTITY)
    code, head, _said = core._in(project, git, "rev-parse", "--verify", "-q", "HEAD")
    has_head = code == 0
    staged = core._in(project, git, "diff", "--cached", "--quiet", "--no-ext-diff")[0] != 0
    if amend and not has_head:
        raise core.Refused(core.NO_COMMIT)
    if amend and not head.decode("ascii", "replace").startswith(amend):
        _code, out, said = core._in(
            project, git, "log", "-1", "--no-show-signature", "--format=%s", "HEAD"
        )
        raise core.Refused(core.A_NEWER_ONE.format(subject=core._text(out, said)[:200]))
    if amend and core._pushed(project, git):
        raise core.Refused(core.AMEND_PUSHED)
    if not amend and not staged and has_head and under_way is None:
        raise core.Refused(core.NOTHING_STAGED)


def commit_own(
    project: Path,
    message: str,
    *,
    amend: str | None = None,
    signoff: bool = False,
    no_hooks: Path | None = None,
    as_koloni: bool = False,
) -> str:
    """The user's own commit of what is staged, as themselves (`as_koloni`: an agent's, where git is
    `nameless`), with their hooks: the new commit's id.
    `amend` changes the last commit instead (its message, and whatever is staged into it): the
    id the user was shown, whole or its start - Refused where another one is the last by now
    (`A_NEWER_ONE`), and only while it is on no remote. `no_hooks`: the user's
    choice to commit without the repository's hooks - git's hooks folder is then an empty one, made
    in that folder of KOLONİ's for this commit alone. Refused with no message, nothing staged (but
    an amend), no identity, a rebase or the like under way, or by git and its hooks,
    in their words.
    shortcut: the hooks run unless the user says not; a hook an agent changed is not pointed out
    here - an agent's write of one is asked about when it is made (`workspace.standing_names`).
    Ask here too if that is not enough."""
    if not message.strip():
        raise core.Refused(core.NO_MESSAGE)
    git, folder = core.repository(project)
    core._may_commit(project, git, folder, amend, as_koloni)
    if no_hooks is not None:
        no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        code, out, said = core._fed(
            project,
            git,
            message.encode("utf-8"),
            *(("-c", f"core.hooksPath={empty}") if no_hooks is not None else ()),
            "commit",
            "--file=-",
            *(["--amend"] if amend else []),
            *(["--signoff"] if signoff else []),
            seconds=core.COMMIT_SECONDS,
            GIT_TERMINAL_PROMPT="0",
            **(core.KOLONI_ID if as_koloni else {}),
        )
    if code != 0:
        raise core.Refused(f"git commit failed: {core._text(out, said)[-core.TAIL :]}")
    code, out, _said = core._in(project, git, "rev-parse", "HEAD")
    return out.decode("ascii", "replace").strip()


def undo_commit(project: Path) -> str:
    """Take the last commit back and keep its changes staged (`git reset --soft HEAD~1`): the
    commit HEAD is at afterwards. Only a commit that is on no remote, is no merge and has one
    before it - and not while a merge, a rebase or the like is under way."""
    git, folder = core.repository(project)
    if under_way := core._under_way(folder):
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    code, out, _said = core._in(project, git, "rev-list", "--parents", "-n", "1", "HEAD")
    if code != 0:
        raise core.Refused(core.NO_COMMIT)
    parents = out.decode("ascii", "replace").split()[1:]
    if not parents:
        raise core.Refused(core.FIRST_COMMIT)
    if len(parents) > 1:
        raise core.Refused(core.A_MERGE)
    if core._pushed(project, git):
        raise core.Refused(core.AMEND_PUSHED)
    code, out, said = core._in(project, git, "reset", "--soft", "HEAD~1")
    if code != 0:
        raise core.Refused(f"git reset failed: {core._text(out, said)[-core.TAIL :]}")
    return parents[0]


NOT_IN_HISTORY = "the commit {sha} is not in the history of the branch you are on"
A_MERGE_COMMIT = "it is a merge commit: revert it with git itself, choosing its side (-m)"
STAGED_FIRST = "something is staged (ticked) for a commit: commit or unstage it first"
YOURS_IN_IT = "changes in {files} are not committed yet: commit them or set them aside first"
NOT_CLEAN = "it does not revert cleanly: later changes are in the same place of {files}"
NOTHING_LEFT = "its changes are no longer there: there is nothing to take out"
THE_ABORT = "the user ends it themselves (git revert --abort)"
_HEX = re.compile(r"[0-9a-fA-F]{4,64}")


def may_revert(project: Path, sha: str, merges: bool = False) -> str:
    """The full id of the commit `sha` names, where `revert` would make one revert commit of it;
    else Refused, saying why: a merge, a rebase, a revert or the like under way, no identity, a
    sha that is no commit of HEAD's history (only hex: never an option, never `HEAD~1`), a merge
    commit (`merges`: taken too, for what it brought), something staged, or the user's uncommitted
    work in a file it touches - changed, any file (new, ignored) standing where git does not track
    one, or a folder above it that is no plain folder git does not track (a file, a link, a
    junction: `_in_the_way`). Read only."""
    git, folder = core.repository(project)
    if under_way := core._under_way(folder):
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    if core.identity(project) is None and not core.nameless(project):  # (KOLONİ's there: `revert`)
        raise core.Refused(core.NO_IDENTITY)
    code, out, _said = (
        core._in(project, git, "rev-parse", "--verify", "-q", f"{sha}^{{commit}}")
        if core._HEX.fullmatch(sha)
        else (1, b"", b"")
    )
    full = out.decode("ascii", "replace").strip()
    if (
        code != 0
        or core._in(project, git, *core.NO_GRAPH, "merge-base", "--is-ancestor", full, "HEAD")[0]
    ):
        raise core.Refused(core.NOT_IN_HISTORY.format(sha=sha[:12] or "''"))
    merge = len(core._in(project, git, "rev-list", "--parents", "-n", "1", full)[1].split()) > 2
    if merge and not merges:
        raise core.Refused(core.A_MERGE_COMMIT)
    seen = core.state(project)
    touched = core._reverted(project, git, *((f"{full}^1", full) if merge else (full,)))
    if seen is None or touched is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    if seen["staged"]:
        raise core.Refused(core.STAGED_FIRST)
    changed = {one["path"] for name in ("changed", "conflicted") for one in seen[name]}
    way = core._in_the_way(project, git, touched)
    if yours := [path for path in touched if path in changed or path in way]:
        raise core.Refused(core.YOURS_IN_IT.format(files=", ".join(yours)[:300]))
    return full


def _reverted(project: Path, git: str, *sha: str) -> list[str] | None:
    """The paths the commit `sha` (a full id; a merge's after its first parent) touches - those its
    revert brings back, changes or takes out. None where git does not answer."""
    words = ("diff-tree", "--root", "--no-commit-id", "--no-renames", "--name-only", "-r", "-z")
    code, out, _said = core._in(
        project, git, *core.UNASKED, *words, *sha, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV
    )
    return out.decode("utf-8", "surrogateescape").split("\0")[:-1] if code == 0 else None


def filters_on_revert(project: Path, sha: str, every: bool = False) -> list[str]:
    """`filters_on_index`, and the drivers the attributes name for a path the revert of `sha` (a
    full id) brings back or changes - every driver with a program where the commit touches a
    `.gitattributes` (`check-attr` reads them as they are, not as the revert leaves them), where
    `every` (a `.gitattributes` changed in the folder: git's checkout reads the index's), or where
    git does not answer. Read only, no driver run."""
    git, _folder = core.repository(project)
    drivers = core._drivers(project, git, core.SHORT_SECONDS, "clean|process|smudge")
    if not drivers:
        return []
    touched = core._reverted(project, git, sha)
    named = (
        core._filtered(project, git, touched)
        if touched is not None and len(touched) <= core.FILTERS_LOOKED and not every
        else None
    )
    if named is None or any(path.rpartition("/")[2] == ".gitattributes" for path in named):
        return sorted(drivers)
    found = drivers.intersection(named.values()).union(core.filters_on_index(project))
    return sorted(found)


def revert(project: Path, sha: str, no_hooks: Path, merges: bool = False) -> str:
    """`git revert --no-edit` of the commit `sha` names, where `may_revert` lets it (looked at
    here, as it is done): one new commit that takes its changes out, as the user - KOLONİ's
    where it is `nameless`, as the commit it takes out was -, none of the repository's hooks
    (git's hooks folder an empty one, in `no_hooks`, a folder of KOLONİ's), no signing, no merge
    driver (as KOLONİ's own merges); its filters run, as the user's commit's do (asked about
    first: `GitToolMixin._filters_asked`; the user's own click asks for it). `merges`: a merge
    commit too, back to its first parent (`-m 1`). The new commit's id. Where it does not apply
    cleanly, the revert it started - and only that one: nothing was under way before it, and
    git's REVERT_HEAD names this commit - is taken back (`git revert --abort`; nothing of the
    user's was in those files, by `may_revert`) and Refused (`NOT_CLEAN`); where git refused
    before starting one, Refused in its words."""
    full = core.may_revert(project, sha, merges)
    # (git takes -m of a commit with one parent too)
    how = ("revert", "--no-edit", *(("-m", "1") if merges else ()), full)
    git, folder = core.repository(project)
    seconds = core.COMMIT_SECONDS
    off = core._no_filters(project, git, seconds, core._drivers(project, git, seconds), merges=True)
    no_hooks.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="no-hooks-", dir=no_hooks) as empty:
        own = (
            *core.UNASKED,
            "-c",
            f"core.hooksPath={empty}",
            "-c",
            "commit.gpgsign=false",
            # (else a file comes back where its folder was renamed to: `may_revert` looked at its
            # own place, and git writes over a file it ignores)
            "-c",
            "merge.directoryRenames=false",
            *core.KEEP_REFLOG,
        )
        # (LC_ALL: what it says is read)
        more = {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", **core.UNASKED_ENV, **off}
        more |= core.KOLONI_ID if core.nameless(project) else {}
        code, out, said = core._in(project, git, *own, *how, seconds=seconds, **more)
        if code == 0:
            return core._in(project, git, "rev-parse", "HEAD")[1].decode("ascii", "replace").strip()
        started = folder / "REVERT_HEAD"
        if not started.is_file() or started.read_text("ascii", "replace").strip() != full:
            # (git's status: "nothing to commit", "nothing added to commit but untracked files ...")
            if b"\nnothing " in out:
                # (its message, which the user's next commit would take)
                (folder / "MERGE_MSG").unlink(missing_ok=True)
                raise core.Refused(core.NOTHING_LEFT)
            raise core.Refused(f"git revert failed: {core._text(out, said)[-core.TAIL :]}")
        words = ("diff", "--name-only", "--diff-filter=U", "-z")
        clashed = core._in(project, git, *words, seconds=core.SHORT_SECONDS, **off)[1]
        aborted = core._in(project, git, *own, "revert", "--abort", seconds=seconds, **more)
    names = clashed.decode("utf-8", "surrogateescape").split("\0")[:-1]
    said = core.NOT_CLEAN.format(files=", ".join(names)[:300]) if names else core.NOTHING_LEFT
    if aborted[0] != 0:  # (said plainly: the revert is still under way)
        said += f"; and git revert --abort failed, the revert is still under way: {core.THE_ABORT}"
    raise core.Refused(said)
