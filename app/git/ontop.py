"""An agent's finished work put into the user's folder on top of what they have not committed, with
no commit - and taken back out. All or nothing: only where every file the agent changed is, byte for
byte, what it began from. Never the user's index, stash or branches. Part of `app.git`."""

import contextlib
import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from app import git as core
from app.workspace import HARD_LINK, Workspace, WorkspaceError, has_other_names

# Why nothing goes in: {files} as KOLONİ names a few.
NOT_AS_BEGUN = "{files} changed in the project's folder since the agent began"
STANDS_THERE = "the project's folder has {files} of its own, which the agent made new"
NO_FILE = "{files}: a link or a submodule - only a merge brings one in"
BY_MERGE = (
    "{files}: only a merge brings it in (a link or a file is on its way, or a git filter, as Git "
    "LFS's, writes it)"
)
ATTRIBUTES = (
    "{files} changed, which says what files a git filter writes, as Git LFS's: only a merge brings "
    "this work in"
)
ONE_OF_TWO = (
    "{file} is a hard link: the same file has another name, and deleted here and put back it would "
    "be a file of its own"
)
NOT_READ = "{files} could not be read or written: {why}"
NOTHING_DONE = "{why}: nothing was put in"
# ...a file that moved between two writes, or the disk refused one: what was written goes back.
STAYS = "{why}. {files} changed meanwhile too and stays as it is now; what it held is in {folder}"
# ...said after it, or after `NOT_AS_PUT`, of a file that was not there before (`_torn`).
EMPTY = (
    ". {files} is empty: KOLONİ may have been making it as it broke off - delete it if it is not "
    "yours"
)
# Undo, where a file is no longer as it was put in.
NOT_AS_PUT = "{files} changed since it was put in: nothing was taken back"
KEPT_IN = "{why}. What the files held before is in {folder}"
# ...and a put that broke off with KOLONİ, a file of it saved by the user since.
HALF_IN = "an earlier try to put this in broke off half way: {why}"
KEPT_GONE = "what the files held before is no longer kept: take it back by hand"
NOT_BACK = "{why}: nothing was taken back"
RECORD = "record.json"  # (in the folder a card's `put_on_top` keeps, beside the files' own bytes)


@dataclass
class _Step:
    """A file of the work: what the folder holds of it and what it holds then (None: no file), and
    whether it becomes a program (None: as it is)."""

    path: str
    was: bytes | None
    now: bytes | None
    runs: bool | None = None


def _named(paths: list[str]) -> str:
    more = f" and {len(paths) - 5} more" if len(paths) > 5 else ""
    return ", ".join(paths[:5]) + more


def _place(ws: Workspace, path: str) -> Path | None:
    """Where a file of the project is - None where it is no plain file's place: a folder, a link on
    the way or in its stead, a file where a folder has to be, a name Windows writes elsewhere."""
    straight = ws.root.joinpath(*path.split("/"))
    try:
        if os.path.normcase(ws.to_write(path)) != os.path.normcase(straight):
            return None
    except WorkspaceError:
        return None
    above = next(one for one in straight.parents if os.path.lexists(one))
    if not above.is_dir():
        return None
    plain = not os.path.lexists(straight) or stat.S_ISREG(straight.lstat().st_mode)
    return straight if plain else None


def _in_its_stead(ws: Workspace, path: str, had: list[str]) -> bool:
    """Whether something of the user's stands at `path` itself, no plain file's place (`_place`):
    nothing on the way there is a link, and it is no folder whose files (`had`) the work took."""
    straight = ws.root.joinpath(*path.split("/"))
    way = os.path.normcase(os.path.realpath(straight.parent)) == os.path.normcase(straight.parent)
    return way and os.path.lexists(straight) and not any(o.startswith(f"{path}/") for o in had)


def _held(place: Path) -> bytes | None:
    return place.read_bytes() if os.path.lexists(place) else None


def _checked_out(project: Path, git: str, commit: str, paths: list[str], into: Path) -> None:
    """These files of `commit` written into `into` as git checks them out in the project (line
    ends as its settings say, no filter run), by an index of its own there."""
    own = {
        "GIT_INDEX_FILE": str(into.with_name(into.name + ".index")),
        **core.UNASKED_ENV,
        **core._no_filters(project, git, core.SHORT_SECONDS),
    }
    into.mkdir()
    asks = (
        *core.UNASKED,
        "-c",
        "core.symlinks=false",
        "-c",
        "core.longpaths=true",
        *core._OWN_INDEX,
    )
    for args, stdin in (
        (("read-tree", commit), None),
        (
            ("checkout-index", "-q", "-z", "--stdin", f"--prefix={into.as_posix()}/"),
            core._nul(paths),
        ),
    ):
        code, out, said = core._fed(
            project, git, stdin, *asks, *args, seconds=core.COMMIT_SECONDS, **own
        )
        if code != 0:
            raise core.Refused(f"git {args[0]} failed: {core._text(out, said)[-core.TAIL :]}")


def _entries(project: Path, git: str, since: str, tip: str, paths: list[str]) -> dict[str, tuple]:
    """Of `paths`, what differs between the two commits: (old mode, new mode, old id, new id)."""
    asks = (*core.UNASKED, "diff-tree", "-r", "-z", "--no-renames", since, tip)
    code, out, said = core._in(project, git, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV)
    if code != 0:
        raise core.Refused(f"git diff-tree failed: {core._text(out, said)[-core.TAIL :]}")
    parts, wanted = out.split(b"\0"), set(paths)
    return {
        path: tuple(fields.decode("ascii").lstrip(":").split()[:4])
        for fields, raw in zip(parts[::2], parts[1::2], strict=False)
        if (path := core._listed(raw)[0]) in wanted
    }


def _stored(data: bytes, oid: str) -> bool:
    """Whether git stores exactly these bytes as the object `oid`."""
    made = hashlib.sha256 if len(oid) == 64 else hashlib.sha1
    return made(b"blob %d\0" % len(data) + data).hexdigest() == oid


def _now(project: Path, git: str, oid: str, out: Path, stored: bool) -> bytes:
    """The agent's file in the spelling of its line ends the folder's has: as git checks it out,
    or - `stored` - as git stores it (an editor left LF where git checks out CRLF)."""
    data = out.read_bytes()
    if not stored or core._stored(data, oid):
        return data
    asks = (*core.UNASKED, "cat-file", "blob", oid)
    code, raw, said = core._in(project, git, *asks, seconds=core.SHORT_SECONDS, **core.UNASKED_ENV)
    if code != 0:
        raise core.Refused(f"git cat-file failed: {core._text(raw, said)[-core.TAIL :]}")
    return raw


def _steps(project: Path, since: str, tip: str, paths: list[str], scratch: Path) -> list[_Step]:
    """What putting `tip`'s `paths` in does, each file looked at now: Refused, naming the files,
    where one is not byte for byte what `since` holds of it - as git checks it out, or as it stores
    it - or no plain file's place.
    shortcut: every file is held in memory at once; go file by file if a huge one is seen."""
    git, _folder = core.repository(project)
    entries = core._entries(project, git, since, tip, paths)
    if links := sorted(path for path, one in entries.items() if core.NOT_FILES & {*one[:2]}):
        raise core.Refused(core.NO_FILE.format(files=core._named(links)))
    ws, steps = Workspace(project), []
    drivers = core._drivers(project, git, core.SHORT_SECONDS)
    named = core._filtered(project, git, list(entries)) if drivers else None
    filtered = {path for path, driver in (named or {}).items() if driver in drivers}
    # (Which files a filter writes then, the folder does not know yet.)
    said = [one for one in sorted(entries) if drivers and one.lower().endswith(".gitattributes")]
    if said:
        raise core.Refused(core.ATTRIBUTES.format(files=core._named(said)))
    by_merge: list[str] = []
    changed: list[str] = []
    stands: list[str] = []
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch, prefix="top-", ignore_cleanup_errors=True) as at:
        began, left = Path(at) / "a", Path(at) / "b"
        had = [path for path, one in entries.items() if int(one[0], 8)]
        has = [path for path, one in entries.items() if int(one[1], 8)]
        core._checked_out(project, git, since, had, began)
        core._checked_out(project, git, tip, has, left)
        for path, (old_mode, mode, old, new) in sorted(entries.items()):
            place = core._place(ws, path)
            try:
                was = core._held(place) if place else None
                if place and path in filtered and path not in had and was is None:
                    by_merge.append(path)  # (what git keeps of it is not the file)
                    continue
                out = (began / path).read_bytes() if path in had else None
                stored = was is not None and was != out and core._stored(was, old)
                if place is None or was != out and not stored:
                    off = not place and not core._in_its_stead(ws, path, had)
                    kind = changed if path in had else stands
                    (by_merge if off or path in filtered and path in had else kind).append(path)
                    continue
                now = core._now(project, git, new, left / path, stored) if path in has else None
            except OSError as exc:
                raise core.Refused(
                    core.NOT_READ.format(files=path, why=exc.strerror or exc)
                ) from None
            runs = mode == "100755"
            runs = None if now is None or runs == (old_mode == "100755") else runs
            steps.append(core._Step(path, was, now, runs))
    said = [core.NOT_AS_BEGUN.format(files=core._named(changed))] if changed else []
    said += [core.STANDS_THERE.format(files=core._named(stands))] if stands else []
    said += [core.BY_MERGE.format(files=core._named(by_merge))] if by_merge else []
    if said:
        raise core.Refused("; ".join(said))
    return steps


def on_top_why(project: Path, since: str, tip: str, paths: list[str], scratch: Path) -> str:
    """Why this work cannot go in on top of what is not committed; "" where it can. Read only."""
    try:
        core._steps(project, since, tip, paths, scratch)
    except core.Refused as exc:
        return str(exc)
    return ""


def _write(ws: Workspace, path: str, data: bytes | None, new: bool) -> None:
    if data is None:
        ws.delete(path)
    elif new:
        ws.write_new(path, data)  # (never over one made meanwhile)
    else:
        ws._write_bytes(ws.to_write(path), data)


def _writing(path: str) -> str:
    """How what a file is being given is named in `kept`, till it is whole there."""
    return f"writing-{hashlib.sha256(path.encode()).hexdigest()[:16]}-"


def _written(ws: Workspace, kept: Path, path: str, data: bytes | None, new: bool) -> None:
    """`_write`, so that a file KOLONİ dies writing is known for its own (`_torn`). In place, not
    another file put in its stead: that one loses its access rights, owner and streams, and Windows
    refuses it where a program merely has the file open.
    shortcut: a lost power may leave other bytes than the first of `data`: then it reads as the
    user's change; flush each write if that is seen."""
    if data is not None:
        # (a name for each text: one half written keeps its own as Undo begins another)
        name = core._writing(path) + hashlib.sha256(data).hexdigest()[:16]
        (kept / name).write_bytes(data)
    core._write(ws, path, data, new)
    core._whole(kept, path)


def _whole(kept: Path, path: str) -> None:
    with contextlib.suppress(OSError):
        for one in list(kept.glob(f"{core._writing(path)}*")):
            one.unlink(missing_ok=True)


def _torn(kept: Path, path: str, held: bytes | None, made: bool) -> bool:
    """Whether a file holds only the first part of what KOLONİ was writing into it. An empty one
    is no proof where there was none before (`made`): it may be the user's, and going back deletes
    it. One that held something gets that back, which loses nothing."""
    if held is None or made and not held:
        return False
    texts = kept.glob(f"{core._writing(path)}*")
    return any(one.read_bytes().startswith(held) for one in texts)


def _empty(ws: Workspace, kept: Path, made: list[str]) -> str:
    """`EMPTY` of those of `made` - left as they are, no file before - that KOLONİ may have been
    making; "" for none."""
    empty = []
    for path in made:
        with contextlib.suppress(OSError):  # (one that cannot be read is named already)
            if any(kept.glob(f"{core._writing(path)}*")) and core._held(ws.root / path) == b"":
                empty.append(path)
    return core.EMPTY.format(files=core._named(empty)) if empty else ""


def _runs(place: Path, runs: bool) -> None:
    mode = stat.S_IMODE(place.stat().st_mode)
    core._set_mode(place, mode | (mode & 0o444) >> 2 if runs else mode & ~0o111)


def _set_mode(place: Path, mode: int) -> None:
    """Never of a file with another name (`HARD_LINK`): the other's would change too."""
    if stat.S_IMODE(place.stat().st_mode) == mode:
        return
    if has_other_names(place):
        raise WorkspaceError(f"{place.name}: {HARD_LINK}")
    place.chmod(mode)


def put_on_top(
    project: Path, since: str, tip: str, paths: list[str], kept: Path
) -> tuple[list[str], list[str]]:
    """What `tip` changed since `since` in `paths`, written into the project's folder: only where
    every file is as `since` has it (`_steps`), each looked at once more right before its write.
    What each held is kept in `kept` first, for `take_off`. Returns the files, and those whose
    executable bit Windows cannot hold. Refused with nothing changed: what was written goes back.
    shortcut: a save in the instant between that look and the write is written over; `kept` has
    neither - hold the file open across both if it is ever seen."""
    if why := core.half_back(project, kept):
        raise core.Refused(why)
    steps = core._steps(project, since, tip, paths, kept.parent)
    shutil.rmtree(kept, ignore_errors=True)
    ws, done = Workspace(project), []
    record: dict = {"files": [], "folders": []}
    try:
        record = core._keep(ws, steps, kept)
        for step in steps:
            place = core._place(ws, step.path)
            if place is None or core._held(place) != step.was:
                raise core.Refused(core.NOT_AS_BEGUN.format(files=step.path))
            if step.now is None and has_other_names(place):
                raise core.Refused(core.ONE_OF_TWO.format(file=step.path))
            done.append(step)
            if step.now != step.was:
                core._written(ws, kept, step.path, step.now, step.was is None)
            if step.runs is not None and os.name != "nt":
                core._runs(place, step.runs)
        if moved := [one.path for one in steps if core._held(ws.root / one.path) != one.now]:
            raise core.Refused(core.NOT_AS_BEGUN.format(files=core._named(moved)))
        # (Each mode as the put left it: Undo tells one the user set since by it.)
        put = [{**one, "put": core._mode(ws.root / one["path"])} for one in record["files"]]
        core._write_record(kept, {**record, "files": put})
    except (core.Refused, WorkspaceError, OSError) as exc:
        why = core.NOTHING_DONE.format(why=exc)
        modes = {one["path"]: one["mode"] for one in record["files"]}
        stays = core._put_back(ws, done, modes, kept, why)
        core._folders_gone(ws, record["folders"])
        if stays:
            raise core.Refused(stays) from None
        core.drop(kept)
        raise core.Refused(why) from None
    no_bit: list[str] = [step.path for step in steps if step.runs is not None and os.name == "nt"]
    return [step.path for step in steps], no_bit


def _digest(data: bytes | None) -> str | None:
    return None if data is None else hashlib.sha256(data).hexdigest()


def _keep(ws: Workspace, steps: list[_Step], kept: Path) -> dict:
    """Write down what each file holds now, and which folders are not there yet: the record."""
    kept.mkdir(parents=True)
    files, folders = [], set()
    for at, step in enumerate(steps):
        place = ws.root / step.path
        mode, name = None, f"{at}-{place.name[-60:]}"  # (the user may have to find it)
        if step.was is not None:
            (kept / name).write_bytes(step.was)
            mode = stat.S_IMODE(place.stat().st_mode)
        folders |= {
            one.relative_to(ws.root).as_posix() for one in place.parents if not one.exists()
        }
        one = {"path": step.path, "was": core._digest(step.was), "now": core._digest(step.now)}
        files.append({**one, "mode": mode, "kept": name})
    record = {"project": str(ws.root), "files": files, "folders": sorted(folders, reverse=True)}
    core._write_record(kept, record)
    return record


def _write_record(kept: Path, record: dict) -> None:
    """Whole, or as it was before."""
    (kept / "new").write_text(json.dumps(record), encoding="utf-8")
    (kept / "new").replace(kept / core.RECORD)


def _put_back(
    ws: Workspace, done: list[_Step], modes: dict[str, int | None], kept: Path, why: str
) -> str:
    """A put, or its Undo, broke off (`why`): each file it wrote - the last maybe in part - is
    again as it was. `STAYS` of the files someone else changed since; "" for none."""
    stays = []
    for step in reversed(done):
        try:
            held = core._held(ws.root / step.path)
            if held != step.was:
                if held != step.now and not core._torn(kept, step.path, held, step.was is None):
                    stays.append(step.path)
                    continue
                core._written(ws, kept, step.path, step.was, held is None)
            core._mode_back(ws.root / step.path, modes[step.path])
            core._whole(kept, step.path)
        except (WorkspaceError, OSError):
            stays.append(step.path)
    if not stays:
        return ""
    made = [step.path for step in done if step.was is None and step.path in stays]
    said = core.STAYS.format(why=why, files=core._named(stays), folder=kept)
    return said + core._empty(ws, kept, made)


def _mode(place: Path) -> int | None:
    """A file's mode; None: no file, or a system that keeps none."""
    there = os.name != "nt" and os.path.lexists(place)
    return stat.S_IMODE(place.stat().st_mode) if there else None


def _mode_back(place: Path, mode: int | None) -> None:
    if mode is not None and os.name != "nt":
        core._set_mode(place, mode)


def _folders_gone(ws: Workspace, folders) -> None:
    for folder in folders:  # (deepest first; one that holds anything stays)
        with contextlib.suppress(OSError):
            (ws.root / folder).rmdir()


def take_off(project: Path, kept: Path) -> list[str]:
    """`put_on_top` undone from what it kept: each file is again as it was, only where every one
    is still as it was put in - or is as it was already (an undo cut off with KOLONİ). A mode the
    user set since stays. Returns the files; `kept` is the caller's to `drop` once that is on
    record, and says till then that it is undone: asked again, nothing is written. Refused, naming
    the files, with nothing changed: what was written goes back."""
    ws = Workspace(project)
    try:
        record = json.loads((kept / core.RECORD).read_text("utf-8"))
        paths, folders = [one["path"] for one in record["files"]], record["folders"]
        if record.get("undone"):
            return paths
        was = [  # (a record of before 26 December names no `kept`: its files are 0, 1, 2 ...)
            None if one["was"] is None else (kept / one.get("kept", str(at))).read_bytes()
            for at, one in enumerate(record["files"])
        ]
        _ = [(one["now"], one["mode"]) for one in record["files"]]  # (all there, before a write)
    except (OSError, ValueError, LookupError, TypeError, AttributeError):  # (gone, or odd)
        raise core.Refused(core.KEPT_GONE) from None
    held = core._as_put(ws, record["files"], kept)
    done: list[core._Step] = []
    modes: dict[str, int | None] = {}
    try:
        for one, data in zip(record["files"], was, strict=True):
            path, place = one["path"], ws.root / one["path"]
            now, mode = core._held(place), core._mode(place)
            if core._digest(now) != held[path]:
                raise core.Refused(f"{path} changed as it was taken back")
            torn = held[path] not in (one["now"], one["was"])
            done.append(core._Step(path, data if torn else now, data))  # (never torn again)
            modes[path] = mode
            if now != data:
                core._written(ws, kept, path, data, now is None)
            if mode in (None, one.get("put") or mode):  # (else the user's own since)
                core._mode_back(place, one["mode"])
    except (core.Refused, WorkspaceError, OSError) as exc:
        why = core.NOT_BACK.format(why=exc)
        stays = core._put_back(ws, done, modes, kept, why)
        raise core.Refused(stays or core.KEPT_IN.format(why=why, folder=kept)) from None
    core._folders_gone(ws, folders)
    with contextlib.suppress(OSError):  # (the files are back already: nothing to refuse)
        core._write_record(kept, {**record, "undone": True})
    return paths


def _as_put(ws: Workspace, files: list[dict], kept: Path) -> dict[str, str | None]:
    """What each file of `kept`'s record holds now, as a digest: Refused, naming the files, where
    one is neither as it was put in nor as it was before - nor half written by KOLONİ (`_torn`)."""
    held, moved = {}, []
    for one in files:
        place = core._place(ws, one["path"])
        try:
            now = core._held(place) if place else None
            held[one["path"]] = core._digest(now) if place else ""
            torn = held[one["path"]] not in (one["now"], one["was"]) and core._torn(
                kept, one["path"], now, one["was"] is None
            )
        except OSError as exc:
            raise core.Refused(
                core.NOT_READ.format(files=one["path"], why=exc.strerror or exc)
            ) from None
        if held[one["path"]] not in (one["now"], one["was"]) and not torn:
            moved.append(one["path"])
    if moved:
        why = core.NOT_AS_PUT.format(files=core._named(moved))
        made = [one["path"] for one in files if one["was"] is None and one["path"] in moved]
        said = core.KEPT_IN.format(why=why, folder=kept) + core._empty(ws, kept, made)
        raise core.Refused(said)
    return held


def drop(kept: Path) -> None:
    """Take away what `put_on_top` kept - its record first: a folder that will not go is then no
    put that broke off."""
    with contextlib.suppress(OSError):
        (kept / core.RECORD).unlink(missing_ok=True)
    shutil.rmtree(kept, ignore_errors=True)


def half_back(project: Path, kept: Path) -> str:
    """A put that broke off (its record in `kept`, its card not saying it went in) taken back: ""
    where it is, or there was none; else why not - nothing changed, `kept` as it is."""
    if not (kept / core.RECORD).exists():
        return ""
    try:
        core.take_off(project, kept)
    except (core.Refused, WorkspaceError, OSError) as exc:
        return core.HALF_IN.format(why=exc)
    core.drop(kept)
    return ""


def held_by_head(project: Path, since: str, tip: str, paths: list[str]) -> list[str]:
    """Of `paths`, those the project's last commit holds as `tip` has them, not as `since` does."""
    git, _folder = core.repository(project)
    differ = core._entries(project, git, tip, "HEAD", paths)
    return sorted(set(core._entries(project, git, since, "HEAD", paths)) - set(differ))
