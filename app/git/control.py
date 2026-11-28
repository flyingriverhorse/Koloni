"""Source Control (0.1.11): what the user does to their own repository from KOLONİ's page - see what
changed and where it stands, stage and unstage, throw a change away (KOLONİ keeps it, to bring it
back), commit as themselves, and say who they are to git. Part of `app.git`.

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
from pathlib import Path, PurePosixPath
from typing import TypedDict

from app import git as core
from app.project_view import _is_link
from app.workspace import DEVICES, has_other_names, in_scratch, is_secret, stray_in_koloni

NOT_A_PATH = "not a path of the project"
NO_IDENTITY = "git does not know who commits here: say a name and an e-mail for this repository"
NOTHING_STAGED = "nothing is staged: stage what the commit is to hold first"
NO_MESSAGE = "a commit needs a message"
AMEND_PUSHED = "the last commit is on a remote already: changing it would rewrite what others have"
NO_COMMIT = "there is no commit yet"
FIRST_COMMIT = "it is the repository's first commit: there is nothing before it to go back to"
A_MERGE = "the last commit is a merge: undo it with git itself"
CHANGED_SINCE = "it changed since you discarded it: KOLONİ will not write over that"
NO_ANSWER_HERE = "git does not answer in this folder"
NOT_LISTED = "not a file the repository lists there"
NOT_KEPT = "KOLONİ cannot bring these back once discarded (too big, a link or a secret)"
# The most of one discarded file KOLONİ keeps to bring back (a bigger one is gone for good).
DISCARD_MOST = 1024 * 1024
IDENTITY_CHARS = 200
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
    left: str | None  # the sha256 of what stands there after the discard; None: no file


def _rel(rel: str) -> str:
    """A path of the project as git names it: relative, with `/`, no `.` or `..` in it, no
    control character - and on Windows nothing it would open as something else (a drive, a
    device's name, a part that ends in a dot or a space), as `views._vetted` has it."""
    parts = PurePosixPath(rel.replace("\\", "/")).parts
    odd = sys.platform == "win32" and any(
        ":" in part or part.endswith((".", " ")) or DEVICES.fullmatch(part) for part in parts
    )
    if (
        not parts
        or odd
        or parts[0] == "/"
        or any(part in (".", "..") or any(ord(c) < 32 for c in part) for part in parts)
    ):
        raise core.Refused(f"{core.NOT_A_PATH}: {rel[:200]!r}")
    return "/".join(parts)


def _hidden(rel: str) -> bool:
    """What no list of the project's changes shows: the agents' scratch and `.koloni/`'s own."""
    return in_scratch(rel) or stray_in_koloni(rel)


def _under_way(folder: Path) -> str | None:
    return next((what for name, what in core._UNDER_WAY.items() if (folder / name).exists()), None)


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


def set_identity(project: Path, name: str, email: str) -> dict:
    """The user's name and e-mail for this repository alone (`git config --local`): one line each,
    no `<`, `>` or control character, an `@` in the e-mail. Refused otherwise."""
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


def _entry(path: str, letter: str, was: str | None = None) -> dict:
    return {"path": path, "letter": letter, "from": was, "secret": is_secret(path)}


def _branch_line(seen: dict, field: str) -> None:
    """One `# ...` line of `status --porcelain=v2 --branch --show-stash` into `seen`."""
    key, _, value = field.removeprefix("# ").partition(" ")
    if key == "branch.head":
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
                seen["changed"].append(core._entry(path, xy[1], was if xy[0] == "." else None))
    for name in ("staged", "changed", "untracked", "conflicted"):
        seen[name].sort(key=lambda one: one["path"])
    return seen


def state(project: Path) -> dict | None:
    """The repository as the Source Control bar shows it: the branch (None where HEAD is on none:
    `detached`), its upstream and how far ahead and behind it is as git knows here (nothing is
    fetched), what is staged, changed, untracked and in conflict - each by its path, one letter
    and whether its name is a secret's -, what is under way (a merge, a rebase), how many
    stashes (None: this git does not say), and who the user is to git. Read only, in one
    look's time, no program of the repository's run. None where the project is no repository's
    top folder or git does not answer in time.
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
    except core.Refused:
        return None
    seen = core._parsed(listed)
    if seen["stashes"] is None and core._version(git)[1] >= core.STASH_COUNTED:
        seen["stashes"] = 0
    return {**seen, "under_way": core._under_way(folder), "identity": who}


def _done(project: Path, git: str, what: str, paths: list[str], *args: str) -> None:
    """A git command over paths, read from its stdin (any number of them, any characters)."""
    code, out, said = core._fed(
        project,
        git,
        core._nul(paths),
        *args,
        "--pathspec-from-file=-",
        "--pathspec-file-nul",
    )
    if code != 0:
        raise core.Refused(f"git {what} failed: {core._text(out, said)[-core.TAIL :]}")


def _listed_in(project: Path, paths: list[str], *lists: str) -> list[str]:
    """These paths, each one a file `state` lists in one of `lists` - Refused otherwise, before
    anything is done: a folder would bring every file in it, a secret too."""
    paths = list(dict.fromkeys(core._rel(path) for path in paths))
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    known = {one[key] for name in lists for one in seen[name] for key in ("path", "from")}
    if strange := [path for path in paths if path not in known]:
        raise core.Refused(f"{core.NOT_LISTED}: {', '.join(strange)[:500]}")
    return paths


def stage(project: Path, paths: list[str], secrets_too: bool = False) -> list[str]:
    """Stage these files as they are in the folder (a deleted one as deleted; one in conflict is
    resolved by it). Each is a file `state` lists as changed, untracked or in conflict. A secret
    by its name is left out unless `secrets_too` says the user was asked: the paths left out."""
    paths = core._listed_in(project, paths, "changed", "untracked", "conflicted")
    left = [] if secrets_too else [path for path in paths if is_secret(path)]
    take = [path for path in paths if path not in left]
    if take:
        git, _folder = core.repository(project)
        core._done(project, git, "add", take, "add", "--all")
    return left


def unstage(project: Path, paths: list[str]) -> None:
    """Take these files out of what is staged (each one `state` lists as staged, or a renamed
    one's old name); the folder's files stay as they are."""
    paths = core._listed_in(project, paths, "staged")
    if not paths:
        return
    git, _folder = core.repository(project)
    if core._in(project, git, "rev-parse", "--verify", "-q", "HEAD")[0] == 0:
        core._done(project, git, "restore --staged", paths, "restore", "--staged")
    else:  # (no commit yet: nothing to restore from)
        core._done(project, git, "rm --cached", paths, "rm", "--cached", "-q")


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
    """The sha256 of the file there; None where there is nothing, "other" for what is no file
    (a link is not followed)."""
    try:
        found = place.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(found.st_mode):
        return "other"
    return hashlib.sha256(place.read_bytes()).hexdigest()


def _thrown(project: Path, path: str, kind: str) -> Discarded:
    """What a discard would throw away of one path, read and nothing touched. Not kept: what is
    over `DISCARD_MOST`, no plain file, a file with another name (a hard link: the other may be
    a key anywhere) and a secret by its name - KOLONİ holds no copy of those."""
    place = core._inside(project, path, last_too=False)
    content, mode, kept = None, 0, kind == "deleted"
    with contextlib.suppress(OSError):
        found = place.lstat()
        mode = stat.S_IMODE(found.st_mode)
        if stat.S_ISDIR(found.st_mode):
            raise core.Refused(f"{path[:200]!r} is a folder: KOLONİ discards files")
        plain = stat.S_ISREG(found.st_mode) and found.st_size <= core.DISCARD_MOST
        if plain and not is_secret(path) and not has_other_names(place):
            content, kept = place.read_bytes(), True
    return {
        "path": path,
        "kind": kind,
        "content": content,
        "mode": mode,
        "kept": kept,
        "gone": False,
        "left": None,
    }


def _kind(seen: dict, path: str) -> str:
    """What a discard of this path throws away, by `state`'s lists."""
    if any(one["path"] == path for one in seen["untracked"]):
        return "untracked"
    letter = next((one["letter"] for one in seen["changed"] if one["path"] == path), None)
    if letter is None:
        raise core.Refused(f"nothing unstaged to discard in {path[:200]!r}")
    return "deleted" if letter == "D" else "changed"


def thrown(project: Path, paths: list[str], for_good: bool = False) -> list[Discarded]:
    """What a discard of these paths would throw away, read and nothing touched: each one's
    record (`Discarded`), for the caller to keep before `discard` is asked - a discard whose
    record was lost could not be brought back. What is not kept (`_thrown`) would be gone for
    good, so it is refused (`NOT_KEPT` and the paths) unless `for_good` says the user was
    asked. Refused too for a path with nothing unstaged in it, and for a folder."""
    paths = list(dict.fromkeys(core._rel(path) for path in paths))
    seen = core.state(project)
    if seen is None:
        raise core.Refused(core.NO_ANSWER_HERE)
    records = [core._thrown(project, path, core._kind(seen, path)) for path in paths]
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


def _restored(project: Path, git: str, paths: list[str]) -> set[str]:
    """`git restore --worktree` of these paths: the ones it did restore. One by one where git
    refused them together (a file another program holds open), so the rest still go."""
    if not paths:
        return set()
    try:
        core._done(project, git, "restore", paths, "restore", "--worktree")
        return set(paths)
    except core.Refused:
        if len(paths) == 1:
            return set()
    done = set()
    for path in paths:
        with contextlib.suppress(core.Refused):
            core._done(project, git, "restore", [path], "restore", "--worktree")
            done.add(path)
    return done


def discard(project: Path, records: list[Discarded]) -> list[Discarded]:
    """Throw away what `thrown` read: a changed or deleted file goes back to what is staged of
    it (or to HEAD), an untracked one is deleted. Each record says whether it went (`gone`) -
    one written since it was read, or one git or the system would not let go, stays - and what
    stands there now (`left`, for `put_back`)."""
    git, _folder = core.repository(project)
    still = [one for one in records if core._as_read(project, one)]
    restored = core._restored(
        project, git, [one["path"] for one in still if one["kind"] != "untracked"]
    )
    for one in still:
        place = core._inside(project, one["path"], last_too=False)
        if one["kind"] == "untracked":
            with contextlib.suppress(OSError):
                place.unlink()
                one["gone"] = True
        else:
            one["gone"] = one["path"] in restored
        one["left"] = core._sha(place)
    return records


def put_back(project: Path, rel: str, content: bytes | None, mode: int, left: str | None) -> None:
    """Bring a discarded change back (`discard`'s record): the file as it was thrown away -
    `content`, or no file where it was a deletion. Refused where the file is no longer as the
    discard left it (`left`): something was written there since. Never through a link, nor
    into a file that has another name."""
    rel = core._rel(rel)
    place = core._inside(project, rel)
    if core._sha(place) != left or left == "other" or has_other_names(place):
        raise core.Refused(core.CHANGED_SINCE)
    if content is None:
        place.unlink(missing_ok=True)
        return
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_bytes(content)
    if mode and os.name != "nt":
        place.chmod(mode)


def _pushed(project: Path, git: str) -> bool:
    """Whether HEAD is on a branch of a remote as git knows here (nothing is fetched)."""
    code, out, _said = core._in(project, git, "branch", "--remotes", "--contains", "HEAD")
    return code != 0 or bool(out.strip())


def _may_commit(project: Path, git: str, folder: Path, amend: bool) -> None:
    """Refused, with why, where `commit_own` would make no commit worth the name."""
    under_way = core._under_way(folder)
    if under_way and under_way != "a merge":
        raise core.Refused(f"{under_way} is under way in the repository: finish or abort it first")
    if core.identity(project) is None:
        raise core.Refused(core.NO_IDENTITY)
    has_head = core._in(project, git, "rev-parse", "--verify", "-q", "HEAD")[0] == 0
    staged = core._in(project, git, "diff", "--cached", "--quiet", "--no-ext-diff")[0] != 0
    if amend and not has_head:
        raise core.Refused(core.NO_COMMIT)
    if amend and core._pushed(project, git):
        raise core.Refused(core.AMEND_PUSHED)
    if not amend and not staged and has_head and under_way is None:
        raise core.Refused(core.NOTHING_STAGED)


def commit_own(
    project: Path,
    message: str,
    *,
    amend: bool = False,
    signoff: bool = False,
    no_hooks: Path | None = None,
) -> str:
    """The user's own commit of what is staged, as themselves, with their hooks: the new commit's
    id. `amend` changes the last commit instead (its message, and whatever is staged into it) -
    only while it is on no remote. `no_hooks`: the user's choice to commit without the
    repository's hooks - git's hooks folder is then an empty one, made in that folder of
    KOLONİ's for this commit alone (as `status.commit` has it). Refused with no message, nothing
    staged (but an amend), no identity, a rebase or the like under way, or by git and its hooks,
    in their words.
    shortcut: the hooks run unless the user says not; a hook an agent changed is not pointed out
    here as the Take in commit points it out (`status.commit`) - an agent's write of one is
    asked about when it is made (`workspace.standing_names`). Ask here too if that is not enough."""
    if not message.strip():
        raise core.Refused(core.NO_MESSAGE)
    git, folder = core.repository(project)
    core._may_commit(project, git, folder, amend)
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
        )
    if code != 0:
        raise core.Refused(f"git commit failed: {core._text(out, said)[-core.TAIL :]}")
    code, out, _said = core._in(project, git, "rev-parse", "HEAD")
    return out.decode("ascii", "replace").strip()


def undo_commit(project: Path) -> str:
    """Take the last commit back and keep its changes staged (`git reset --soft HEAD~1`): the
    commit HEAD is at afterwards. Only a commit that is on no remote, is no merge and has one
    before it."""
    git, _folder = core.repository(project)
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
