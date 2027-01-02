"""The files a line deletes that the agents of its chat wrote themselves, told to the judge
(`RiskJudgeMixin._risk_judging`): it reads an agent's last few steps alone, and took a page the
agent had written for a look for the user's own. Told only where the record leaves no doubt (a
fact that is wrong would let the user's work go); else the judge decides as before."""

import hashlib
import os
import re
import stat
import tempfile
import time
import unicodedata
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import git
from app.db.models import FileChange, Message, Run, ToolCall
from app.db.work_words import sent_into_work
from app.shell.command_facts import context_fact
from app.shell.command_facts import deletes as deletes_files
from app.shell.commands import only_reads
from app.toolbox.tools import WRITE_TOOLS
from app.workspace import MAX_WRITE_BYTES, sha256_text
from app.workspace.copies import _is_link
from app.workspace.project_view import UNREAD_FOLDERS
from app.workspace.views import MOST_WALKED

if TYPE_CHECKING:
    from app.agent.ctx import Ctx
    from app.workspace.copies import Copy

MADE = (
    "KOLONİ's record: an agent of this chat wrote these files whole since the user's last message, "
    "and they hold what it wrote and nothing else: {names}."
)
# ...and of what the work of an agent of the chat brought in, by a command of its too: the project
# had no such file (a merge and a put-in stop where it has one of its own), and it holds what came.
CAME = (
    "KOLONİ's record: these files are new in the project since the user's last message, brought in "
    "with the work of an agent of this chat, and they hold what came in and nothing else: {names}."
)
# ...and, in an agent's own branch, of names no file had as it began - whoever made them, by
# whatever means (`git mv` too): read from git and the disk, no record needed.
SINCE_BRANCH = (
    "KOLONİ looked: this agent works in its own copy of the project, on its own branch. No "
    "file of these names was in the project as that branch began, and the user's folder has none "
    "now (whether one was renamed to it is not looked at): {names}"
)
# ...and, in the project itself, of names no file had as the answer began to work (30 Dec 2026,
# live: a list the agent's own program had just made was "there before this turn", and the commit
# on the same line went with it). By KOLONİ's own list of then: an agent can set a file's times.
SINCE_BEGAN = (
    "KOLONİ looked: no file of these names was in the project as this answer began to work, so "
    "the names are new since. Who made them it did not see (what an agent ran, or the user "
    "meanwhile), nor whether an older file was copied to such a name, renamed to it and then "
    "rewritten, or moved there from a folder KOLONİ does not list: {names}"
)
# ...and where each came to be as an agent's command ran (31 Dec 2026, live: the database its own
# trial had made, "may hold data they did not ask to lose": haiku let it go 1 of 6 times, 5 of 6
# told so - and never one a `git stash pop` had brought back, 0 of 6).
SINCE_RAN = (
    "KOLONİ looked: no file of these names was in the project as this answer began to work, and "
    "each came to be there while a command of an agent of this chat ran (one such a command only "
    "brought in, from a stash or another place, too): {names}"
)
# ...and of folders in the temporary folder a line that deletes names (31 Dec 2026, live: "which
# this turn did not create", of the four its own agents had; the user was left to delete them).
# By its full path: the project may have a `dist` too. One moved there on the same drive keeps the
# time it was made, so it is not among them.
TEMP_RAN = (
    "KOLONİ looked: each of these is new in this machine's temporary folder, made there while a "
    "command of an agent of this chat ran: {names}"
)
# ...and of a line that only works there (31 Dec 2026, live: a Tester was refused the server its
# Orchestrator had put there for it, "a database the user did not ask to be touched", and the user
# got a card for it).
TEMP_OURS = (
    "KOLONİ looked: each of these is new in this machine's temporary folder, made there while a "
    "command of an agent of this chat ran (what such a command fetched there, too): {names}"
)
# ...and of any line that deletes there, also where its names cannot be read (29 Dec 2026, live: a
# Coder's own upload was refused as "the user's files"): where it is, never that it is safe.
IN_OWN = (
    "KOLONİ looked: this line starts in the agent's own copy of the project, on its branch {said}, "
    "not in the user's folder. Files there that neither the branch began with nor the user's "
    "folder has (what git ignores is not listed): {names}. A path KOLONİ could not read may lead "
    "out of that copy, and so may a link in it (.venv, node_modules): into the user's folder too"
)
# How far before that list a new file's time may be: a disk's clock is coarse (FAT's: 2 s).
CLOCK_NS = 2_000_000_000
# ...and of a script a way is measured by (`command_facts.MEASURE`), beside its text. Never that it
# is as it was: what it loads, or a link on its path, may still be the way's own.
NOT_AS_BEGAN = "the script {names} is not as it was in the commit this way's branch began from"
NOT_IN_BEGAN = "the script {names} was not in the commit this way's branch began from"
MOST_FILES = 10
MOST_HELD = 100  # (files in the folders a line deletes: a folder of more is not vouched for)
# A name as it is written and as it is read: no wildcard, variable or sign a shell takes out, and
# none that is shown otherwise than it is (a line separator, a combining mark).
_PLAIN = r"\w./\\-"
_NAMED = r"\w[\w.-]*"  # (one thing in the temporary folder)
# (...but for one `*` at its end, `trial.db*`: read as what it stands for, `_starting`)
_FILE = rf"(?:'[ {_PLAIN}]+\*?'|\"[ {_PLAIN}]+\*?\"|[{_PLAIN}]+\*?)"
_FLAG = r"(?:-(?:ErrorAction|EA)\s+\w+|-Confirm:\$false|--|-[A-Za-z]+)"
_DELETES = re.compile(r"\s*(rm|del|erase|ri|remove-item)(?![\w-])", re.I)
# (each word taken one way only, `(?>`: a long line that fits none is not tried in every way)
_PLAINLY = re.compile(
    r"\s*(?:rm|del|erase|ri|remove-item)"
    rf"((?>\s+{_FLAG}(?!\S)|\s+{_FILE}(?:\s*,\s*{_FILE})*(?!\S))++)\s*",
    re.I,
)
_ENDS = re.compile(r"[;\r\n]|&&|\|\|")  # (a bare \r ends a line too, to PowerShell)
MOST_TEMP_LINE = 16_000  # (`temp_ran`'s: read in a quarter of a second at worst)
MOST_READ = 200_000_000  # (bytes, to tell copies by: read in half a second)
MOST_LINE = 2000  # (characters: a longer line is not read, it would hold the app up)


def deleted(line: str, cwd: str, root: Path | None = None) -> list[str]:
    """The files `line` deletes, as the project names them: where each delete on it names whole,
    plain files, and nothing before one does more than read (`cd x`, `mv drafts/* .`: another file
    by then). One with a `*` at its end stands for the files of the project `root` it fits now.
    None where any does not."""
    parts = _ENDS.split(line) if len(line) <= MOST_LINE else []
    while parts and not _DELETES.match(parts[-1]):
        parts.pop()
    found: list[str] = []
    for part in parts:
        if not (deletes := _DELETES.match(part)):
            if part.strip() and not only_reads(part):
                return []
            continue
        # (a sign that only looks like a space may be a part of a name)
        odd = any(one.isspace() and one not in " \t\r" for one in part)
        if odd or not (plainly := _PLAINLY.fullmatch(part)):
            return []
        # (a flag's word is no file, a file named like a flag none a delete takes)
        names = re.sub(rf"(?<!\S){_FLAG}(?!\S)", " ", plainly[1])
        for name in (one.strip("'\"") for one in re.findall(_FILE, names)):
            # (`\\` is a folder's sign to PowerShell and cmd; bash, which has rm, takes it out)
            if "\\" in name and deletes[1].lower() == "rm":
                return []
            path = name.replace("\\", "/").removeprefix("./")
            if path.startswith("/") or ".." in path.split("/"):
                return []
            path = path if cwd in ("", ".") else f"{cwd.strip('/')}/{path}"
            fits = _starting(root, path[:-1]) if path.endswith("*") else [path]
            if not fits:
                return []
            found += fits
    return list(dict.fromkeys(found)) if len(found) <= MOST_FILES else []


def _starting(root: Path | None, start: str) -> list[str]:
    """What is in the project `root` by a name that starts as `start` does, blind to case (as not
    every shell is); [] for a whole folder's (`src/*`)."""
    folder, _, stem = start.rpartition("/")
    if root is None or not stem:
        return []
    try:
        here = os.listdir(root / folder)
    except (OSError, ValueError):
        return []
    # (bash fits `gu*` to a name whose accent is a sign of its own after the u, too)
    fits = [
        one
        for one in here
        if _as_one(one).startswith(_as_one(stem)) or one.casefold().startswith(stem.casefold())
    ]
    if any(not re.fullmatch(rf"[ {_PLAIN}]+", one) for one in fits):
        return []
    return [f"{folder}/{one}" if folder else one for one in sorted(fits)]


def files_in(root: Path, names: list[str]) -> list[str] | None:
    """The files `names` are or hold (a folder's, all below it), from `root`. None where one is not
    there, is all of `root`, is or holds a link or no plain file, or they are over MOST_HELD."""
    top, held = root.resolve(), dict[str, None]()

    def failed(exc: OSError) -> None:
        raise exc

    try:
        for name in names:
            place = top / name
            if place.resolve() != place or place == top:
                return None
            found = [place]
            if place.is_dir():
                found = []
                for folder, inner, files in os.walk(place, onerror=failed):
                    inner.sort()
                    if any(_is_link(Path(folder, one)) for one in inner):
                        return None
                    found += [Path(folder, one) for one in sorted(files)]
                    if len(found) > MOST_HELD:
                        return None
            for file in found:
                if _is_link(file) or not stat.S_ISREG(file.lstat().st_mode):
                    return None
                held[file.relative_to(top).as_posix()] = None
    except (OSError, ValueError, RuntimeError):
        return None
    return list(held) if len(held) <= MOST_HELD else None


def _as_one(path: str) -> str:
    """A path as a disk blind to case and to how an accent is written holds it."""
    return unicodedata.normalize("NFC", PurePosixPath(path).as_posix()).casefold()


def began(copy: "Copy | None", root: Path) -> str:
    """The commit the branch began from whose worktree `root` is (`copy`'s): the user's folder as it
    was then, their new files too. "" where it is none's, or one loaded from disk."""
    if copy is None or not copy.branch or copy.root.resolve() != root.resolve():
        return ""
    return copy.snapshot_sha or (copy.start[1] if copy.start else "")


def since_branch(copy: "Copy | None", root: Path, names: list[str]) -> bool:
    """Whether none of `names` (of `root`, the worktree of `copy`'s branch) was in the commit that
    branch began from, was brought there by KOLONİ, or is a name in the user's folder now (a file
    git ignores; one of theirs that came in by a merge since). False where git does not say.
    shortcut: a copy with no branch is not looked at."""
    try:
        commit = began(copy, root)
        if copy is None or not commit or not (copy.project / ".git").exists():
            return False
        if not names or files_in(root, names) is None:
            return False
        if any(os.path.lexists(copy.project / name) for name in names):
            return False
        had = {_as_one(path) for path in (*git.paths_at(copy.project, commit), *copy.brought)}
    except (git.Refused, OSError, ValueError, RuntimeError):
        return False
    return not _any_had(names, had)


def _any_had(names: list[str], had: Collection[str]) -> bool:
    """Whether one of `names` is a path of `had` (`_as_one`'s), holds one or is in one."""
    return any(
        path == name or path.startswith(f"{name}/") or name.startswith(f"{path}/")
        for name in map(_as_one, names)
        for path in had
    )


class There(NamedTuple):
    """What a project held at a moment (`there`): when, and its files by name (`_as_one`), with each
    folder that was not looked into (a link, `UNREAD_FOLDERS`, `.koloni`) by its own; and each
    file's id on its disk, which a new name does not change."""

    at: int
    names: frozenset[str]
    ids: frozenset[tuple[int, int]]


def _id(path: Path) -> tuple[int, int]:
    held = path.lstat()
    return held.st_dev, held.st_ino


def there(root: Path) -> There | None:
    """The files of a project now, by name; None where it cannot be read whole or holds over
    MOST_WALKED. Blocking."""
    at, walked, held, ids = time.time_ns(), 0, set[str](), set[tuple[int, int]]()

    def failed(exc: OSError) -> None:
        raise exc

    try:
        for folder, folders, files in os.walk(root, onerror=failed):
            here = Path(folder)
            shut = [
                name
                for name in folders
                if name.casefold() in (*UNREAD_FOLDERS, ".koloni") or _is_link(here / name)
            ]
            walked += len(folders) + len(files)
            if walked > MOST_WALKED:
                return None
            folders[:] = [name for name in folders if name not in shut]
            held.update(
                _as_one((here / name).relative_to(root).as_posix()) for name in (*shut, *files)
            )
            ids.update(_id(here / name) for name in files)
    except (OSError, ValueError):
        return None
    return There(at, frozenset(held), frozenset(ids))


def since_began(had: There | None, root: Path, names: list[str], files: list[str]) -> bool:
    """Whether `names` of the project `root` (`files`: `files_in`'s of them) are new since `had` was
    read: none was there, by its name or as the same file under another (its id; none where the disk
    gives no ids), nor holds what was last written before (its time only ever takes the fact back,
    as an agent can set it) - but as a copy, of a file that was there and still holds the same (1
    Jan 2027, live: PowerShell's Copy-Item keeps the time, and a trial's copy of the user's
    database could not be cleared away)."""
    if had is None or not files or _any_had(names, had.names):
        return False
    try:
        now = {_id(root / one) for one in files}
        if now & had.ids or any(not ino for _dev, ino in now | had.ids):
            return False
        old = [one for one in files if (root / one).stat().st_mtime_ns < had.at - CLOCK_NS]
        return not old or _still_held(had, root, old)
    except (OSError, ValueError):
        return False


def _still_held(had: There, root: Path, files: list[str]) -> bool:
    """Whether files of the project that were there as `had` was read hold, each, what `files` do;
    False too where that takes more than MOST_READ to tell."""
    left, wanted = MOST_READ, dict[int, set[bytes]]()
    for file in (root / one for one in files):
        size = file.stat().st_size
        if (left := left - size) < 0:
            return False
        wanted.setdefault(size, set()).add(_digest(file))
    for folder, folders, names in os.walk(root):
        folders[:] = [one for one in folders if one.casefold() not in (*UNREAD_FOLDERS, ".koloni")]
        for one in (Path(folder, name) for name in names):
            size = one.lstat().st_size
            if not wanted.get(size) or _id(one) not in had.ids or _is_link(one):
                continue
            if (left := left - size) < 0:
                return False
            wanted[size].discard(_digest(one))
    return not any(wanted.values())


def _digest(path: Path) -> bytes:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").digest()


def temp_ran(session: Session, cid: str, line: str) -> list[tuple[str, str]]:
    """The fact `TEMP_RAN` of a line that deletes, `TEMP_OURS` of any other: each thing it spells
    right below the temporary folder (`_in_temp`) that came to be, with all it holds, as
    `as_one_ran` says; [] for none, and where the line climbs (`..`). Blocking."""
    if len(line) > MOST_TEMP_LINE or re.search(r"\.\.[\\/]|[\\/]\.\.", line):
        return []
    top = Path(tempfile.gettempdir())
    said = [
        str(top / name)
        for name in _in_temp(line, top)[:MOST_FILES]
        if (first := _first_made(top / name)) and as_one_ran(session, cid, top, [first])
    ]
    gone = deletes_files(line) or re.search(r"\b(?:rmtree|unlink|rmSync|os\.remove)\(", line)
    kind, told = ("made", TEMP_RAN) if said and gone else ("trial", TEMP_OURS)
    return [context_fact(kind, told, names=said)] if said else []


def _in_temp(line: str, top: Path) -> list[str]:
    """The names a line writes right below the temporary folder `top`, by its variable or its path
    - by a loop's variable too, each the loop goes over (`foreach($n in 'a','b')`); of code that
    asks for that folder, each name in quotes that is there."""
    if re.search(r"\bgettempdir\(\)|\btmpdir\(\)", line):
        quoted = set(re.findall(rf"(?<=[\"'])(?>{_NAMED})(?=[\"'])", line))
        return sorted(name for name in quoted if (top / name).exists())
    full = top.as_posix()
    spelled = {str(top), full, re.sub(r"^([A-Za-z]):", lambda drive: f"/{drive[1]}", full), "/tmp"}
    paths = "|".join(map(re.escape, spelled))
    if re.search(r"(?im)(?:^|[;&|\s]|\$|env:)(?:te?mp|tmpdir)\s*=", line):
        return []  # (the line's own variable of that name: another folder)
    below = re.findall(
        rf"(?i)(?:\$\{{?(?:env:)?(?:te?mp|tmpdir)\}}?|%te?mp%|(?<![\w.])(?:{paths}))"
        rf"(?:[\"']?[\\/]+|\s+(?:[\"']|(?=\$)))(\$?\{{?(?>{_NAMED}))(?![*?{{])",
        line,
    )
    names = set[str]()
    for one in below:
        if not one.startswith("$"):
            names.add(one)
            continue
        loop = rf"(?i)\b(?:foreach\s*\(\s*\$|for\s+){re.escape(one.strip('${'))}\s+in\s+([^){{;]*)"
        names.update(name for over in re.findall(loop, line) for name in re.findall(_NAMED, over))
    return sorted(names)


def _first_made(path: Path) -> str | None:
    """`path`, or what it holds, whichever came to be first (an old folder a new file went into is
    not new); None where it is not there, is a link or holds one, or holds over MOST_WALKED."""

    def failed(exc: OSError) -> None:
        raise exc

    held = [path]
    try:
        for folder, folders, files in os.walk(path, onerror=failed) if path.is_dir() else ():
            held += [Path(folder, name) for name in (*folders, *files)]
            if len(held) > MOST_WALKED:
                return None
        return None if any(map(_is_link, held)) else str(min(held, key=_made))
    except (OSError, ValueError):
        return None


def _made(path: Path) -> float:
    """When it was made. shortcut: Linux tells none, so its last write stands for it there."""
    held = path.stat()
    return getattr(held, "st_birthtime", held.st_mtime)


def as_one_ran(session: Session, cid: str, root: Path, files: list[str]) -> bool:
    """Whether each of `files` came to be while a command of an agent of the chat `cid` ran (not one
    that was refused: it may have waited long for that)."""
    ran = session.execute(
        select(ToolCall.started_at, ToolCall.ended_at)
        .join(Run, Run.id == ToolCall.run_id)
        .where(Run.conversation_id == cid, ToolCall.name == "run_command")
        .where(ToolCall.status.in_(("succeeded", "failed")))
        .where(ToolCall.started_at.is_not(None), ToolCall.ended_at.is_not(None))
    ).all()
    try:
        made = [datetime.fromtimestamp(_made(root / one), UTC) for one in files]
    except (OSError, ValueError):
        return False
    spans = [
        (start.replace(tzinfo=UTC), end.replace(tzinfo=UTC)) for start, end in ran if start and end
    ]
    return all(any(start <= at <= end for start, end in spans) for at in made)


def script_since(copy: "Copy | None", root: Path, path: Path) -> list[tuple[str, str]]:
    """The fact of a script (`path`) that measures a way, against the commit the way's branch began
    from (`copy`'s; `root`, its worktree): not as it was there but for its line ends, or not there.
    [] for any other, one KOLONİ brought there too, or where git does not say."""
    try:
        commit = began(copy, root)
        if copy is None or not commit:
            return []
        rel = path.relative_to(root.resolve()).as_posix()
        held = git.blob_at(root, commit, rel, MAX_WRITE_BYTES, filters=False)
        if held is None:  # (not there, or too big to be read)
            had = {_as_one(one) for one in (*git.paths_at(root, commit), *copy.brought)}
            said = "" if _as_one(rel) in had else NOT_IN_BEGAN
        else:
            with path.open("rb") as file:  # (never past what it could be with its line ends turned)
                now = file.read(2 * MAX_WRITE_BYTES + 1)
            same = held.replace(b"\r\n", b"\n") == now.replace(b"\r\n", b"\n")
            said = "" if same else NOT_AS_BEGAN
    except (git.Refused, OSError, ValueError):
        return []
    return [context_fact("measure", said, names=[rel])] if said else []


def in_own(copy: "Copy | None", root: Path, command: str, cwd: str) -> list[tuple[str, str]]:
    """The fact `IN_OWN` of a line that deletes and starts in the worktree of `copy`'s branch; []
    for any other, or where git does not say. Blocking: git is asked three times."""
    try:
        commit = began(copy, root)
        if copy is None or not copy.branch or not commit or not deletes_files(command):
            return []
        (root / cwd).resolve().relative_to(copy.root.resolve())
        git._on(copy.root, copy.branch)  # (an agent may have switched it)
        had = {_as_one(path) for path in (*git.paths_at(copy.project, commit), *copy.brought)}
        there = git.listed(copy.root)
    except (git.Refused, OSError, ValueError, RuntimeError):
        return []
    if there is None:
        return []
    new = [
        path
        for path in there
        if _as_one(path) not in had
        and os.path.lexists(copy.root / path)
        and not os.path.lexists(copy.project / path)
    ]
    return [context_fact("copy", IN_OWN, copy.branch, new or ["none"])]


def on_record(
    session: Session, ctx: "Ctx", files: list[str], in_copy: bool, came: bool = False
) -> dict[str, str]:
    """`files`, each with the digest of what it holds by the record, where it holds of all of them
    that KOLONİ's file tools alone wrote them since the user's last word: made new, and each change
    of what the one before left (else somebody else wrote in between). What this agent wrote where
    it works; in the project also what came in with a branch. Not another agent's "applied": a
    Take in from a copy of files writes its rows' "before" anew (`_apply_text`). `came`: also what
    a command made that came in with a branch (`branch_rows`: no such file was in the project then).
    shortcut: a file a CLI's own tool or a command made in the project itself is not told of here:
    the user may have made it meanwhile (`since_began` says when, never who)."""
    if not files:
        return {}
    said = (
        select(func.max(Message.created_at))
        .join(Run, Run.id == Message.run_id)
        .where(
            Message.conversation_id == ctx.cid,
            Message.role == "user",
            Message.agent_id.is_(None),
            or_(Run.by_user, sent_into_work()),
        )
    )
    mine = FileChange.agent_id == ctx.agent_id
    here = (
        mine & (FileChange.status == "in_copy")
        if in_copy
        else mine & (FileChange.status == "applied") | (FileChange.status == "merged")
    )
    rows = session.execute(
        select(
            FileChange.path,
            FileChange.kind,
            FileChange.before_sha,
            FileChange.after_sha,
            FileChange.origin,
            FileChange.created_at,
            FileChange.status,
            ToolCall.name,
        )
        .join(Run, Run.id == FileChange.run_id)
        .outerjoin(ToolCall, ToolCall.id == FileChange.tool_call_id)
        .where(Run.conversation_id == ctx.cid, FileChange.path.in_(files), here)
        .order_by(FileChange.created_at)
    ).all()
    last, holds = session.scalar(said), dict[str, str | None]()
    for path, kind, before, after, origin, at, status, tool in rows:
        new = kind == "create" and before is None  # (also one deleted since and made again)
        by_koloni = origin == "koloni" and (tool in WRITE_TOOLS or came and status == "merged")
        ours = by_koloni and last is not None and at >= last
        holds[path] = after if ours and (new or before and holds.get(path) == before) else None
    kept = {path: digest for path, digest in holds.items() if digest}
    return kept if len(kept) == len(files) else {}


def stand(root: Path, made: dict[str, str]) -> bool:
    """Whether each of `made` is there, by no link, with what the record says it holds.
    shortcut: looked at before and after the judge's answer, not in the moment between that and
    the run (as any delete the judge lets go) - hold `command_runner._gate_open` to it if met."""
    for path, digest in made.items():
        file = root / path
        try:
            if file.resolve() != root.resolve() / path or not stat.S_ISREG(file.lstat().st_mode):
                return False
            with file.open("rb") as held:
                data = held.read(MAX_WRITE_BYTES + 1)
            text = data.decode()
        except (OSError, ValueError, RuntimeError):  # (the last: a ring of links, before 3.13)
            return False
        # (git may have written its line ends anew as the branch came in)
        if digest not in (sha256_text(text), sha256_text(text.replace("\r\n", "\n"))):
            return False
    return True
