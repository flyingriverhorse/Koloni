"""The project's own tree, read only, for the Workspace.
It gives a folder one level at a time, a file's text, and a file a preview's frame asks for.
Nothing outside the project, no link followed, no secret (`is_secret`) and no place KOLONİ never
opens is listed or read - by its name, nor by a short name that leads to it (`ENV~1` for `.env`).
The user's own page alone is shown their files named like a secret (`to_user`, never passed for a
model; `hidden_from_user` stays hidden) - as are `find`, `diff_of` and what reads a branch, which
serve that page alone.

Plain functions: they read files, and run in the server's threads, off its loop."""

import contextlib
import os
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from app import git
from app.config import REPO_ROOT
from app.workspace import (
    INSTALLED,
    MAX_READ_BYTES,
    SKIP_DIRS,
    Workspace,
    _cased,
    _name,
    _never_places,
    copies,
    has_other_names,
    hidden_from_user,
    in_tree,
    is_kept_code,
    is_secret,
    unified_diff,
    views,
)
from app.workspace.project_view import _is_link
from app.workspace.views import Refused

# shortcut: first 2000 entries of a folder; add a "more" row if a real project needs it.
MOST_LISTED = 2000
# A search by name ends at this many files, or after this many seconds, and says there may be more.
MOST_FOUND = 200
FIND_SECONDS = 3.0
# The largest file on disk git is asked to compare.
# shortcut: a diff is held whole before it is measured; read it to a limit if larger files are met.
MOST_COMPARED = 20 * 1024 * 1024
# A file of `.koloni/` is read (`text_of`, `bytes_of`) or written (`koloni.write`) by one of the
# server's threads at a time, by the lock its path falls to: Windows refuses to replace a file
# that is open, and the Knowledge tab reads learned.json as a learning writes it. One lock at a
# time, never held across an await. (A fixed set: no lock kept for every file ever read.)
_LOCKS = tuple(threading.Lock() for _ in range(64))


def held(target: Path) -> threading.Lock:
    """The lock a file's reads and writes take (`_LOCKS`), by its path as `_where` gives it."""
    return _LOCKS[hash(os.path.normcase(str(target))) % len(_LOCKS)]


def _read_held(rel: str, target: Path) -> contextlib.AbstractContextManager:
    """`held` for a read of a file in `.koloni/` (named as Windows opens it: `_name`), the one
    folder KOLONİ writes while it may be read; none for any other: a slow read of another file
    (a cloud placeholder, a network drive) never holds up a write of `.koloni/`."""
    return held(target) if _name(rel.split("/")[0]) == ".koloni" else contextlib.nullcontext()


def _inside(root: Path) -> list:
    """The places KOLONİ never opens that lie in the project, found once for many paths of it.
    `_hidden` asks of them."""
    top = _cased(root)
    return [
        place
        for place in (_cased(one) for one, _ in _never_places())
        if place != top and place.is_relative_to(top)
    ]


def _hidden(root: Path, path: Path, places: list | None = None, to_user: bool = False) -> bool:
    """Whether a path is a secret, a link, or a place KOLONİ never opens that lies in the project.
    That place is its own record, say. Places around the project are not asked: the e2e project
    lies in one. `places` is `_inside(root)`, where the caller asks of many paths of it. `to_user`:
    a secret by its name is one only where `hidden_from_user` says so, or it is KOLONİ's own (the
    `.env` of its checkout) or really lies outside the project."""
    inside = path.is_relative_to(root)
    rel = path.relative_to(root).as_posix() if inside else str(path)
    cased = _cased(path)
    theirs = to_user and inside and cased.parent != _cased(REPO_ROOT)
    return (
        (hidden_from_user(rel) if theirs else is_secret(rel))
        or _is_link(path)
        or any(
            cased.is_relative_to(place) for place in (_inside(root) if places is None else places)
        )
    )


def _is_secret_by(path: Path, root: Path) -> bool:
    """Whether a path in the project is named like a secret, as it is written here."""
    return path.is_relative_to(root) and is_secret(path.relative_to(root).as_posix())


def _where(root: Path, rel: str, places: list | None = None, to_user: bool = False) -> Path:
    """A path of the project by its relative name, every part looked at from the root down.
    Each part is judged as written (a link is refused before it is followed) and as it really is
    (a short name is its long one then). Refused (400) for a name that is no path in the project
    (a drive, a way up, a backslash, a device name), and (404) for a part that is hidden - or,
    `to_user`, that is a secret's by its real name alone: what is shown is marked by the name asked.
    `places` and `to_user` as for `_hidden`."""
    if rel in ("", "."):
        return root
    try:
        views._vetted(rel)  # no drive, no way up, no backslash, no device name
    except Refused:
        raise Refused(400, "not a path in the project") from None
    at, places = root, _inside(root) if places is None else places
    for part in rel.split("/"):
        at = at / part
        real = at.resolve()
        if any(_hidden(root, one, places, to_user) for one in (at, real)):
            raise Refused(404, "not shown")
        if to_user and _is_secret_by(real, root) and not _is_secret_by(at, root):
            raise Refused(404, "not shown")
    return at


def listing(root_path: str, rel: str, to_user: bool = False) -> list[dict]:
    """One folder of the project, one level: a list of {name, kind, size, secret}, folders first.
    The kind is "dir" or "file"; the size is None for a folder; `secret`: named like one, listed
    `to_user` alone. At most `MOST_LISTED` entries are
    looked at. A secret, a link, a place KOLONİ never opens, and KOLONİ's own worktrees and
    copies in `.koloni/` are left out. Refused (404) for no such folder, or one that cannot be
    read."""
    root = Path(root_path).resolve()
    return _listed(root, rel, _inside(root), to_user)[0]


def _listed(root: Path, rel: str, places: list, to_user: bool) -> tuple[list[dict], bool]:
    """`listing`, and whether the folder holds more entries than it looks at."""
    folder = _where(root, rel, places, to_user)
    if not folder.is_dir():
        raise Refused(404, "no such folder")
    out, more = [], False
    above = () if rel in ("", ".") else tuple(rel.split("/"))
    try:
        with os.scandir(folder) as entries:
            for n, entry in enumerate(entries):
                if n == MOST_LISTED:
                    more = True
                    break
                child = Path(entry.path)
                try:
                    # (nor KOLONİ's worktrees and copies in `.koloni/`: whole checkouts)
                    if _hidden(root, child, places, to_user) or in_tree((*above, entry.name)):
                        continue
                    named = {
                        "name": entry.name,
                        "secret": is_secret("/".join((*above, entry.name))),
                    }
                    if entry.is_dir():
                        out.append({**named, "kind": "dir", "size": None})
                    elif entry.is_file():
                        out.append({**named, "kind": "file", "size": entry.stat().st_size})
                except OSError:
                    continue  # (one that cannot be looked at is left out, not the folder)
    except OSError:
        raise Refused(404, "it could not be read") from None
    return sorted(out, key=lambda e: (e["kind"] != "dir", e["name"].lower())), more


def find(root_path: str, words: str) -> dict:
    """The project's files whose path holds `words`, in any case: {paths, more}, those nearest the
    top first; `more` where the search ended before the tree did. Folder by folder as `listing`
    gives them, so what it leaves out is not found - nor what is in a folder of installed parts."""
    root = Path(root_path).resolve()
    places, more = _inside(root), False
    words, paths = words.strip().replace("\\", "/").lower(), []
    folders, until = deque([""] if words else []), time.monotonic() + FIND_SECONDS
    while folders and len(paths) < MOST_FOUND and time.monotonic() < until:
        folder = folders.popleft()
        try:
            entries, cut = _listed(root, folder, places, to_user=True)
        except Refused:
            continue  # (gone, or not to be read: the rest is still looked through)
        more = more or cut
        for entry in entries:
            path = f"{folder}/{entry['name']}".lstrip("/")
            if entry["kind"] == "file":
                paths += [path] if words in path.lower() else []
            elif entry["name"].lower() not in SKIP_DIRS | INSTALLED:
                folders.append(path)
    return {"paths": paths[:MOST_FOUND], "more": more or bool(folders) or len(paths) > MOST_FOUND}


def text_of(root_path: str, rel: str, to_user: bool = False) -> dict:
    """A file's text as a dict {text, size, binary, too_large}, at most MAX_READ_BYTES.
    A larger or not-UTF-8 file says so instead (its text is None). Refused (404) for no such
    file, for one that has another name elsewhere (a hard link: that name may be a key anywhere),
    and for one that cannot be read. `to_user` as for `_hidden`."""
    root = Path(root_path).resolve()
    target = _where(root, rel, to_user=to_user)
    if not rel or not target.is_file():
        raise Refused(404, "no such file")
    if has_other_names(target):  # a hard link: another name of it may be a key anywhere
        raise Refused(404, "not shown")
    try:
        with _read_held(rel, target), open(target, "rb") as file:
            size = os.fstat(file.fileno()).st_size
            data = file.read(MAX_READ_BYTES + 1)
    except OSError:
        raise Refused(404, "it could not be read") from None
    return _shown(data, size)


def _shown(data: bytes, size: int) -> dict:
    """A file's bytes as `text_of` tells them: text (CRLF as LF), `binary` or `too_large`."""
    if len(data) > MAX_READ_BYTES:
        return {"text": None, "size": size, "binary": False, "too_large": True}
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")  # shown, not written
    except UnicodeDecodeError:
        return {"text": None, "size": size, "binary": True, "too_large": False}
    return {"text": text, "size": size, "binary": False, "too_large": False}


def diff_of(root_path: str, rel: str, side: str = "head") -> dict:
    """A file's unified diff against the project's git HEAD, for the Workspace's Changes tab: whole,
    or its changed parts alone where that is over MAX_READ_BYTES. It follows `text_of`'s rules: over
    it still, or not text, 413 / 415 say so instead. An untracked file is all added. 404 where the
    project shows no git. `side` is "head" (against HEAD, the default), "staged" (what is staged of
    it) or "worktree" (what is not yet staged): `git.SIDES`."""
    root = Path(root_path).resolve()
    target = _where(root, rel, to_user=True)
    if not rel or target.is_dir():
        raise Refused(404, "no such file")
    if target.is_file() and has_other_names(target):  # a hard link: another name may be a key
        raise Refused(404, "not shown")
    size = target.stat().st_size if target.is_file() else 0
    # (Before git is asked: all of it may have changed, and that is held in memory.)
    if size > MOST_COMPARED:
        raise Refused(413, "too large to show: a file over 20 MB")
    try:
        said = _whole_or_parts(lambda around: git.diff(root, rel, side, around), size)
    except git.Refused as refused:
        raise Refused(404, str(refused)) from None
    if said is None and side == "staged":
        raise Refused(404, "nothing of it is staged")
    if said is None:
        read = text_of(root_path, rel, to_user=True)
        if read["binary"]:
            raise Refused(415, "not text: there is no diff to show")
        if read["too_large"]:
            raise Refused(413, "too large to show: over 256 KB")
        return {"diff": unified_diff("", read["text"] or "", rel)[0]}
    return _diff_shown(said)


def _whole_or_parts(ask: Callable[[int], str | None], size: int = 0) -> str | None:
    """A diff with all of the file in it - or, over MAX_READ_BYTES (as a file of more than that is,
    by its `size`), its changed parts with a few lines beside them."""
    if size <= MAX_READ_BYTES:
        said = ask(git.WHOLE)
        if said is None or len(said.encode()) <= MAX_READ_BYTES:
            return said
    return ask(git.PARTS)


def _diff_shown(said: str) -> dict:
    """A diff as `diff_of` gives it; Refused 413 past MAX_READ_BYTES, 415 for a binary file's."""
    if len(said.encode()) > MAX_READ_BYTES:  # (a deleted file: its size is HEAD's)
        raise Refused(413, "too large to show: over 256 KB")
    if "@@" not in said and any(line.startswith("Binary files ") for line in said.splitlines()):
        raise Refused(415, "not text: there is no diff to show")
    return {"diff": said}


# A branch of the project, read from git without switching to it - nothing checked
# out, nothing written - for the user's page, by its rules: nothing `hidden_from_user`, no link.
def _in_branch(rel: str) -> str:
    """A path of a branch by its relative name ("" its top), vetted as `_where` vets one.
    Refused (400) for no path in the project, (404) for what is `hidden_from_user`."""
    if rel in ("", "."):
        return ""
    try:
        views._vetted(rel)  # no drive, no way up, no backslash, no device name
    except Refused:
        raise Refused(400, "not a path in the project") from None
    if hidden_from_user(rel):
        raise Refused(404, "not shown")
    return rel


def _from_git(read, *args):
    """Call a git reader; a refusal of git becomes Refused (404)."""
    try:
        return read(*args)
    except git.Refused as refused:
        raise Refused(404, str(refused)) from None


def listing_at(root_path: str, ref: str, rel: str) -> list[dict]:
    """One folder of a branch, read from git: as `listing` lists one `to_user`."""
    rel = _in_branch(rel)
    found = _from_git(git.folder_at, Path(root_path), ref, rel)
    if found is None:
        raise Refused(404, "no such folder")
    named = [(f"{rel}/{one['name']}".lstrip("/"), one) for one in found]
    shown = [{**one, "secret": is_secret(at)} for at, one in named if not hidden_from_user(at)]
    return sorted(shown[:MOST_LISTED], key=lambda e: (e["kind"] != "dir", e["name"].lower()))


def text_at(root_path: str, ref: str, rel: str) -> dict:
    """A file of a branch as `text_of` gives it, read from git."""
    rel = _in_branch(rel)
    data = _from_git(git.file_at, Path(root_path), ref, rel, MAX_READ_BYTES) if rel else None
    if data is None:
        raise Refused(404, "no such file")
    if isinstance(data, int):  # (over the size: not read)
        return {"text": None, "size": data, "binary": False, "too_large": True}
    return _shown(data, len(data))


def changes_at(root_path: str, ref: str) -> list[dict] | None:
    """What a branch or a commit changed (`git.changes_at`); Refused (404) where git refuses."""
    return _from_git(git.changes_at, Path(root_path), ref)


def diff_at(root_path: str, ref: str, rel: str) -> dict:
    """One change of a branch or a commit as a diff; Refused (404) where there is none."""
    rel = _in_branch(rel)
    said = (
        _whole_or_parts(lambda around: _from_git(git.diff_at, Path(root_path), ref, rel, around))
        if rel
        else None
    )
    if said is None:
        raise Refused(404, "no such change")
    return _diff_shown(said)


def bytes_of(root_path: str, rel: str, most: int) -> bytes:
    """A file of the project as it is, by the same rules: for one attached to a message.
    Refused (413) past `most` bytes."""
    root = Path(root_path).resolve()
    target = _where(root, rel)
    if not rel or not target.is_file() or has_other_names(target):
        raise Refused(404, "no such file")
    try:
        with _read_held(rel, target), open(target, "rb") as file:
            data = file.read(most + 1)
    except OSError:
        raise Refused(404, "it could not be read") from None
    if len(data) > most:
        raise Refused(413, f"a file is {most // 2**20} MB at most")
    return data


def bytes_in(root_path: str, folder: str, names: Iterable[str], most: int) -> Iterator[bytes]:
    """The files of one folder of the project, as `bytes_of` reads each - but the folder is looked
    at once, not again at every file: hundreds of kept pages are read at a time. `names`: the
    caller's own plain names. One that is a link, has another name, is over `most` bytes or cannot
    be read is left out."""
    try:
        at = _where(Path(root_path).resolve(), folder)
    except Refused:
        return
    for name in names:
        target = at / name
        try:  # (the look too: Windows refuses one at a file just being deleted)
            if _is_link(target) or not target.is_file() or has_other_names(target):
                continue
            with _read_held(folder, target), open(target, "rb") as file:
                data = file.read(most + 1)
        except OSError:
            continue
        if len(data) <= most:
            yield data


def raw(root_path: str, rel: str) -> tuple[bytes, str]:
    """A file a preview's frame asks for, with its media type: a page, or what is beside it.
    It follows the rules of the preview (`views.read_file`, served with `views.HEADERS`) and is
    of a kind a page is drawn with only (Refused 404 for any other)."""
    root = Path(root_path).resolve()
    kind = views.type_of(_where(root, rel).resolve().name)
    if kind is None:
        raise Refused(404, "not a kind a preview shows")
    return views.read_file(Workspace(root), rel), kind


# What CLI agents load by themselves from the folders they work in, and
# Copilot's in `.github/`: below the project's root, another project's. (agy reads .agents/,
# .agent/, _agents/, _agent/ - `model_agy`; Codex its skills from .agents/skills.)
INSTRUCTIONS = frozenset(
    name.casefold()
    for name in (
        *copies.MARKS[1:],
        "CLAUDE.local.md",
        ".codex",
        ".gemini",
        ".agents",
        ".agent",
        "_agents",
        "_agent",
    )
)
IN_GITHUB = frozenset({"copilot-instructions.md", "skills"})
# shortcut: the first 10 found, 8 folders deep, 5000 folders or 2 s; deeper is not looked in.
MOST_SHOWN, MOST_DEEP, MOST_FOLDERS, MOST_SECONDS = 10, 8, 5000, 2.0


def others_instructions(root_path: str) -> dict:
    """Another project's agent instruction files below the project's root.
    The root's own are never listed: they are the user's. The result has the first MOST_SHOWN
    paths, how many more, and whether a cap stopped the walk first. Names only: no file is read,
    no link followed."""
    root = Path(root_path).resolve()
    skipped = copies.NOT_COPIED | copies.LINKED
    deadline = time.monotonic() + MOST_SECONDS
    found: list[str] = []
    todo, looked = deque([("", 0)]), 0
    while todo and looked < MOST_FOLDERS and time.monotonic() < deadline:
        rel, depth = todo.popleft()
        looked += 1
        try:
            with os.scandir(root / rel) as entries:
                listed = sorted(entries, key=lambda entry: entry.name)
        except OSError:
            continue
        for entry in listed:
            name, path = entry.name.rstrip(" .").casefold(), f"{rel}{entry.name}"
            folder = entry.is_dir(follow_symlinks=False)
            if name in INSTRUCTIONS:  # (not gone into: one is enough to say)
                if depth:
                    found.append(f"{path}/" if folder else path)
            elif depth > 1 and name in IN_GITHUB and rel.casefold().endswith(".github/"):
                found.append(f"{path}/" if folder else path)
            elif (
                folder
                and depth < MOST_DEEP
                and name not in skipped
                and not _hidden(root, Path(entry.path))
                and not is_kept_code(parts := path.split("/"))
                and not in_tree(parts)  # (KOLONİ's worktrees and copies: the project's own files)
            ):
                todo.append((f"{path}/", depth + 1))
    return {
        "paths": found[:MOST_SHOWN],
        "more": max(len(found) - MOST_SHOWN, 0),
        "partial": bool(todo),
    }
