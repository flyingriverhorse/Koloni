"""The git tool's stage of only the chat Orchestrator's own changes of a file (`stage` with `own`,
G114): live, a cheap model asked to commit only its own lines of a file that held the user's
unfinished block too wrote a patch by hand twice ("corrupt patch at line 17"), and the job stayed
half done. KOLONİ has what that takes - the text of each of its writes (`FileChange`) - so it builds
the content itself, mechanically: the file as the index holds it with what is uncommitted of the
chat's own writes (`own_lines`: told from the record alone, so whatever was committed since, by
whom and when, is no question), and writes that to the index alone (`git hash-object`, `git
update-index`: exact bytes on stdin, no shell, none of the repository's hooks or filters). The file
in the folder is not touched: the rest of its changes stays there, uncommitted.

Where it cannot be done exactly it guesses nothing: the file is left as it was and why is said in
one sentence (`WHY_*`), with what is left to do (`OTHER_WAY`): the whole file where its diff is all
the chat's own, a patch by a command, or asking the user. One
reading it does make, and says so (`LOOK_BESIDE`): where a change of its own went among lines
equal to it, or beside lines others took out. A line whose text only the user wrote is never staged.
"""

import difflib
import hashlib
import os
import re
import time
from pathlib import Path

from app import git
from app.agent import own_lines, waiting
from app.llm.told_changes import BESIDE
from app.workspace import copies, is_secret, sha256_text

MOST = 2**20  # (a write's text is kept up to 1 MiB: a bigger file is never built)
# (a file's look, by the wall clock, as git's own merge of a file of 1 MiB - `git.SHORT_SECONDS`:
# 50 writes of a 4000-line file took 1 s here; past it the file is refused, `own_lines.WHY_SLOW`:
# it runs in a thread a stopped answer cannot stop)
MOST_SECONDS = 15.0
# Why a file's own changes were not staged alone - after "{path}: nothing of it was staged - ";
# `own_lines` has those of whose lines are whose.
WHY_STAGED = "it is staged already: unstage it first (the git tool), then stage your own changes"
WHY_MOVED = "it changed while it was staged: call stage again"
WHY_GONE = "it is not in the folder"
WHY_FOLDER_LINK = "it is a link in the folder, not a file"
WHY_LINK = "git holds it as a link or a submodule, not as a file"
WHY_CONFLICT = "it is in conflict"
WHY_BIG = "it is over 1 MiB"
WHY_LONG = f"it is over {own_lines.MOST_LINES} lines long"
WHY_TEXT = "it is not text KOLONİ can read line by line"
WHY_FILTER = "its attributes run the filter {} as it is staged"
WHY_DIGESTS = "KOLONİ keeps only digests of a write of yours there, not its text"
WHY_DELETED = "a write of yours there deleted it"
WHY_WATCHED = (
    "part of your changes there were recorded by watching the folder while a CLI worked, which can "
    "hold the user's own save: KOLONİ cannot stage them exactly"
)
LONE_CR = re.compile(r"\r(?!\n)")
WHY_ENDS = (
    "its line ends in the folder and in git differ, and git keeps them as they are: whose lines "
    "are whose cannot be told"
)
WHY_NONE = "no change of yours is left in it beyond what git holds already"
# What the tool says of each file (`staged`): as KOLONİ's record has them - and the model is told
# to look (a check it can make); in so many words where one of its changes was put among lines
# equal to it, or beside lines others took out (`own_lines.own`'s `beside`: where it went there is
# KOLONİ's reading, not a fact).
LOOK = " Look at git diff --cached -- {path} before you commit."
LOOK_BESIDE = (
    " One of your changes stands beside lines equal to it, so where it was put among them is "
    "KOLONİ's reading: look at git diff --cached -- {path} before you commit."
)
OWN_STAGED = (
    "Staged your own changes in {path} ({n} changed part{s}) as KOLONİ's record has them; the rest "
    "stays uncommitted in the file: {rest} (git diff -- {path} shows it)."
)
OWN_WHOLE = (
    "Staged your own changes in {path} ({n} changed part{s}) as KOLONİ's record has them: the "
    "whole of its change."
)
NOT_STAGED = "{path}: nothing of it was staged - {why}."
OTHER_WAY = (
    " Look at git diff -- {path} (a new file: read it whole): where all of it is yours, stage the "
    "file without own. Where it is not, stage a patch of your own lines with a command (git apply "
    "--cached - KOLONİ's judge looks at a patch), or ask the user."
)
# ...for one whose sandbox keeps `.git` closed to its shell (`_git_closed`; seen live, 22 Dec 2026:
# Codex made that patch as told, and git could not write index.lock).
OTHER_WAY_CLOSED = (
    " Look at git diff -- {path} (a new file: read it whole): where all of it is yours, stage the "
    "file without own. Where it is not, ask the user: your sandbox keeps `.git` closed, so no "
    "command of yours can stage a part of it."
)
STAGED_BESIDE = (
    "Staged as said, and they stay staged: {files}. A patch of your own lines must hold only "
    "{refused} - one that covers a file staged here too does not apply to what is staged now."
)
THEIRS = (
    "{path}: nothing of it was staged - KOLONİ has no record of you changing it in this chat. "
    "Where a command of yours made it, stage it without own; else its "
    "uncommitted changes are not yours."
)
# The blob each file's own changes went into the index as, by (project, `path_key`): a commit of
# it is no file "staged only in part" whose lines KOLONİ cannot tell (`ours`).
# shortcut: in memory only - after a restart it is told from the record again, on HEAD's (`ours`):
# one the chat wrote to since its stage is then said as staged in part; keep it on the command's
# record if that misleads.
_STAGED: dict[tuple[str, str], str] = {}


def whole(factory, cid: str | None, root: Path, paths: list[str]) -> dict[str, str | None]:
    """Of `paths`, those whose change is wholly the chat's own writes (`waiting.whose`): `staged`
    stages them whole - not one where a write since HEAD was recorded by watching a CLI at work
    (`WHY_WATCHED`: it can hold the user's own save; `built` says so). Each with the digest of the
    file that was looked at (`_whole_in`). Blocking: it reads git."""
    if cid is None:
        return {}
    writes = waiting.own_writes(factory, cid)
    return {
        path: now
        for path in paths
        for now in [copies.digest(root / path)]
        if waiting.whose(root, path, writes.get(waiting.path_key(path)), now={now}) == "yours"
        and not watched(factory, cid, root, path)
    }


def watched(factory, cid: str, root: Path, path: str) -> bool:
    """Whether a write of `path` since HEAD is on record only as seen while a CLI worked: it can be
    the user's own save (`WHY_WATCHED`). Blocking: it reads git."""
    rows = _since(root, path, waiting.own_texts(factory, cid, path))[0]
    return any(row[5] in ("cli", BESIDE) for row in rows)


def _whole_in(
    root: Path, mine: dict[str, str | None], filters: list[str], no_hooks: Path
) -> tuple[list[str], list[str]]:
    """Stage `mine` (`whole`'s) whole: the files staged, and those `git.stage` left out. git reads
    each file again, so a save of the user's since `whole` looked could go in as the chat's own:
    what the index holds after must be the bytes that were looked at (`_holds`); one that is not
    is put back as the index had it, and is in neither."""
    exe, _folder = git.repository(root)
    was = _entries(root, exe)
    read = {path: copies._bytes(root / path) for path in mine}
    same = [
        path
        for path, held in read.items()
        if mine[path] == (None if held is None else hashlib.sha256(held).hexdigest())
    ]
    later, refused = [], None
    try:
        if same:
            later = git.stage(root, same, no_hooks=no_hooks, filters=filters, names_too=True)
    except git.Refused as why:  # (it can have staged some of them)
        refused = why
    now = _entries(root, exe)
    off = git._no_filters(root, exe, git.SHORT_SECONDS, filters)
    taken = [
        path
        for path in same
        if path not in later and _holds(root, exe, path, read[path], now.get(path, []), off)
    ]
    back = [path for path in same if path not in taken and now.get(path) != was.get(path)]
    if back:
        _put_back(root, exe, back, was, now, no_hooks)
    if refused is not None:
        words = f" ({', '.join(back)[:300]}: {WHY_MOVED})" if back else ""
        raise git.Refused(f"{refused}{words}") from None
    return taken, later


def _put_back(
    root: Path,
    exe: str,
    paths: list[str],
    was: dict[str, list[str]],
    now: dict[str, list[str]],
    no_hooks: Path,
) -> None:
    """`paths` in the index as it held them (`was`; `now`: as it does - `_entries`').
    shortcut: a file `git add -N` named goes back as an empty one; keep the flag if that is seen."""
    lines = [
        *(f"0 {'0' * len(now[path][0].split()[1])}\t{path}" for path in paths if path in now),
        *(f"{one}\t{path}" for path in paths for one in was.get(path, [])),
    ]
    try:
        fed = "".join(f"{line}\0" for line in lines).encode("utf-8", "surrogateescape")
        _to_index(root, exe, fed, no_hooks)
    except git.Refused as why:
        raise git.Refused(
            f"{', '.join(paths)[:300]}: it changed while it was staged, and could not be taken out "
            f"again ({why}): it is staged with changes that may not be yours - unstage it"
        ) from None


def _entries(root: Path, exe: str) -> dict[str, list[str]]:
    """What the index holds: a file's entries ("mode blob stage": more than one in a conflict)."""
    code, out, said = git._in(root, exe, "ls-files", "-s", "-z")
    if code != 0:
        raise git.Refused(f"git ls-files failed: {git._text(out, said)[-git.TAIL :]}")
    held: dict[str, list[str]] = {}
    for one in out.decode("utf-8", "surrogateescape").split("\0")[:-1]:
        entry, path = one.split("\t", 1)
        held.setdefault(path, []).append(entry)
    return held


def _holds(
    root: Path, exe: str, path: str, data: bytes | None, entries: list[str], off: dict
) -> bool:
    """Whether the index's `entries` of `path` are a file of these bytes - as they are, or as git
    turns them on staging (line ends, a filter `off` leaves on); None: no file."""
    if data is None:
        return not entries
    if len(entries) != 1 or not entries[0].startswith("100"):
        return False
    blob = entries[0].split()[1]
    kind = "sha1" if len(blob) == 40 else "sha256"  # (git's names of a blob, by the repository)
    if hashlib.new(kind, b"blob %d\0" % len(data) + data).hexdigest() == blob:
        return True
    turned = git._fed(root, exe, data, "hash-object", f"--path={path}", "--stdin", **off)
    return turned[0] == 0 and turned[1].decode("ascii", "replace").strip() == blob


def staged(
    factory,
    cid: str | None,
    root: Path,
    paths: list[str],
    filters: list[str],
    no_hooks: Path,
    mine: dict[str, str | None] | None = None,
    git_closed: bool = False,
) -> tuple[str, list[str]]:
    """The git tool's stage with `own`, of `paths` (as `git.sorted_to_stage` took them): a file
    whose change is wholly the chat's own writes (`mine`, else `whole`'s) staged whole, as a plain
    stage does (with `filters`, the ones asked about); one that holds others' changes too, its own
    alone (`built`, `put`) - or why not, and what is left to do (`git_closed`: its shell cannot
    write `.git`, so no patch by a command); one the chat never wrote, nothing.
    What was done, a line a file; and those `git.stage` left out as it ran (a hard link then).
    Blocking: it reads and writes git's index."""
    writes = waiting.own_writes(factory, cid)
    seen = git.state(root)
    if seen is None:
        raise git.Refused(git.NO_ANSWER_HERE)
    said, later, taken, patch = [], [], [], []
    mine = whole(factory, cid, root, paths) if mine is None else mine
    if mine:
        taken, later = _whole_in(root, mine, filters, no_hooks)
        said.append(f"Staged {len(taken)}: {', '.join(taken)}" if taken else "")
        moved = [path for path in mine if path not in taken and path not in later]
        said += [not_staged(path, WHY_MOVED) for path in moved]
    on = {waiting.path_key(one["path"]) for one in seen["staged"]}
    for path in [one for one in paths if one not in mine]:
        # (a file it wrote whose look says "theirs" - the user's block there first, saved again
        # after its write - is built: `built` refuses where it must)
        if cid is None or not writes.get(waiting.path_key(path)):
            said.append(THEIRS.format(path=path))
            continue
        try:
            made = (
                WHY_STAGED
                if waiting.path_key(path) in on
                else built(root, path, waiting.own_texts(factory, cid, path))
            )
            if not isinstance(made, str):
                put(root, path, *made[:2], no_hooks)
        except git.Refused as why:  # (said of this file: others may be staged already)
            made = str(why).rstrip(".")
        if isinstance(made, str):
            said.append(not_staged(path, made, git_closed))
            if made not in NO_PATCH and not git_closed:
                patch.append(path)
            continue
        said.append(made[2])
        taken.append(path)
    if taken and patch:  # (F707: one patch of both then failed on the one staged)
        files, refused = waiting.paths_said(taken), waiting.paths_said(patch)
        said.append(STAGED_BESIDE.format(files=files, refused=refused))
    return "\n".join(one for one in said if one), later


# (a file with nothing to stage another way: staged already - unstage, then stage with own -,
# changed as it was staged, nothing of its own left, not in the folder, a link there)
NO_PATCH = (WHY_STAGED, WHY_MOVED, WHY_NONE, WHY_GONE, WHY_FOLDER_LINK)


def not_staged(path: str, why: str, git_closed: bool = False) -> str:
    """`NOT_STAGED` of a file, with what is left to do (`OTHER_WAY`; `git_closed`:
    `OTHER_WAY_CLOSED`) - nothing where there is nothing to stage another way (`NO_PATCH`)."""
    way = OTHER_WAY_CLOSED if git_closed else OTHER_WAY
    said = NOT_STAGED.format(path=path, why=why)
    return said if why in NO_PATCH else said + way.format(path=path)


class _Matcher(difflib.SequenceMatcher):
    """`difflib`'s, held to the file's time: its longest-match search alone took 44 s at the cap
    where lines of two kinds fall in runs of falling length (the review's shape)."""

    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        own_lines.in_time()
        return super().find_longest_match(alo, ahi, blo, bhi)


def _parts(was: list[str], now: list[str]) -> list[tuple[int, int]]:
    """The changed parts from `was` to `now`: each as the lines of `now` it spans (1-based, end
    included; (n, n - 1) for lines taken out after line n)."""
    ops = _Matcher(None, was, now, autojunk=False).get_opcodes()
    return [(j1 + 1, j2) for tag, _i1, _i2, j1, j2 in ops if tag != "equal"]


def _said(parts: list[tuple[int, int]]) -> str:
    """`_parts` as words: "lines 3-5, line 9, lines taken out after line 12"."""
    words = [
        f"line {one}"
        if one == end
        else f"lines {one}-{end}"
        if end > one
        else f"lines taken out after line {end}"
        for one, end in parts
    ]
    return ", ".join(words[:8]) + (f" and {len(words) - 8} more" if len(words) > 8 else "")


def _turns_crlf(root: Path, exe: str, path: str, off: dict) -> bool:
    """Whether git, staging this path, turns a CRLF into an LF (`core.autocrlf`, `eol`, `text` -
    asked of git itself: `hash-object --path`, no driver run, nothing written)."""
    turned = git._fed(root, exe, b"a\r\n", "hash-object", f"--path={path}", "--stdin", **off)
    plain = git._fed(root, exe, b"a\n", "hash-object", "--no-filters", "--stdin", **off)
    return turned[0] == 0 and turned[1].strip() == plain[1].strip()


def _entry(root: Path, exe: str, path: str, at: str = "") -> tuple[str, int] | None:
    """The index's entry of `path` (commit `at`'s, where one is given): (mode, stage); None where it
    holds none."""
    asked = ("ls-tree", "-z", at) if at else ("ls-files", "-s", "-z")
    code, out, _said = git._in(root, exe, *asked, "--", path)
    first = out.split(b"\0")[0].decode("utf-8", "surrogateescape") if code == 0 else ""
    if not first:
        return None
    mode, _sha, stage = first.split("\t")[0].split(" ")
    return mode, 0 if at else int(stage)


def built(root: Path, path: str, rows: list[tuple], at: str = "") -> tuple[bytes, str, str] | str:
    """The content `path` is staged with (the index's - or "HEAD"'s, `at` -, with the chat's own
    writes `rows` since - `waiting.own_texts`'s - put on it), its mode and what is said of it;
    or why not (`WHY_*`). Blocking: it reads git."""
    exe, _folder = git.repository(root)
    entry = _entry(root, exe, path, at)
    read = _texts(root, path, entry, at)
    if isinstance(read, str):
        return read
    index, now = read
    writes = [_write(row) for row in _since(root, path, rows)[0]]
    # (each text in the form git stages it in: its line ends as git turns them - asked of git)
    turn = _turns_crlf(root, exe, path, git._no_filters(root, exe, git.SHORT_SECONDS))
    if ("\r\n" in index) != ("\r\n" in now) and not turn or turn and "\r\n" in index:
        return WHY_ENDS
    # (a CR with no LF after it makes the text binary to git's own turning: `git add` keeps its
    # CRLFs, where they would be turned here)
    texts = [index, now, *(text or "" for *write, _why in writes for text in write)]
    if turn and any(LONE_CR.search(text) for text in texts):
        return WHY_ENDS
    form = (lambda text: text.replace("\r\n", "\n")) if turn else (lambda text: text)
    was, there = index.splitlines(keepends=True), form(now).splitlines(keepends=True)
    lines = [
        (*(None if text is None else form(text).splitlines(True) for text in write), why)
        for *write, why in writes
    ]
    beside: list[int] = []
    # (within the caller's own time for several files, where it has one)
    until = own_lines.UNTIL.set(min(own_lines.UNTIL.get(), time.monotonic() + MOST_SECONDS))
    try:
        target = own_lines.own(was, there, lines, beside)
        if isinstance(target, str):
            return target
        if target == was:
            return WHY_NONE
        own, rest = _parts(was, target), _parts(target, there)
    except own_lines.Unclear as why:  # (`_parts`' time)
        return str(why)
    finally:
        own_lines.UNTIL.reset(until)
    n, s = len(own), "" if len(own) == 1 else "s"
    said = (
        OWN_STAGED.format(path=path, n=n, s=s, rest=_said(rest))
        if rest
        else OWN_WHOLE.format(path=path, n=n, s=s)
    )
    if not is_secret(path):  # (a diff that shows what such a file holds may be refused)
        said += (LOOK_BESIDE if beside else LOOK).format(path=path)
    return "".join(target).encode("utf-8"), _mode(entry, root / path), said


def left(root: Path, path: str, rows: list[tuple]) -> bool | None:
    """Whether HEAD does not hold all of the chat's own writes `rows` of `path` yet - as `built`
    finds it, so what is said of the file is what stage with own does; None where that cannot be
    told. Blocking: it reads git."""
    try:
        made = built(root, path, rows, "HEAD")
        if made == WHY_NONE or not isinstance(made, str):
            return made != WHY_NONE
        # (not built: known all the same where HEAD is as one of them left it)
        since, exact = _since(root, path, rows)
        return bool(since) if exact else None
    except (git.Refused, OSError):
        return None


def alone(root: Path, path: str, rows: list[tuple], sha: str) -> bool:
    """Whether commit `sha` holds of `path` only the chat's own changes (its writes `rows`) on what
    its parent holds; False where that cannot be told. Blocking: it reads git."""
    try:
        texts = [git.blob_at(root, at, path, MOST, filters=False) for at in (f"{sha}^", sha)]
        was, there = (_plain((one or b"").decode("utf-8")) for one in texts)
    except (git.Refused, OSError, UnicodeDecodeError):
        return False
    writes = [
        (*(None if text is None else _plain(text) for text in write), why)
        for *write, why in map(_write, rows)
    ]
    until = own_lines.UNTIL.set(time.monotonic() + MOST_SECONDS)
    try:
        return texts[1] is not None and own_lines.own(was, there, writes) == there
    finally:
        own_lines.UNTIL.reset(until)


def _plain(text: str) -> list[str]:
    """Its lines, their ends as git stores text."""
    return text.replace("\r\n", "\n").splitlines(keepends=True)


def _texts(
    root: Path, path: str, entry: tuple[str, int] | None, at: str = ""
) -> tuple[str, str] | str:
    """`path` as the index (or commit `at`) holds it ("" where it holds none) and as the folder
    does, as text; or why it cannot be built (`WHY_*`)."""
    if entry is not None and entry[0] in ("120000", "160000"):
        return WHY_LINK
    if entry is not None and entry[1] != 0:
        return WHY_CONFLICT
    if names := git.staging_filters(root, [path]):
        return WHY_FILTER.format(", ".join(names))
    disk = root / path
    if copies._is_link(disk):
        return WHY_FOLDER_LINK
    if not disk.is_file():
        return WHY_GONE
    if disk.stat().st_size > MOST:
        return WHY_BIG
    held = git.blob_at(root, at, path, MOST, filters=False) if entry is not None else b""
    if held is None:
        return WHY_BIG
    try:
        index, now = held.decode("utf-8"), disk.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return WHY_TEXT
    if "\0" in index or "\0" in now:
        return WHY_TEXT
    return (
        WHY_LONG if max(index.count("\n"), now.count("\n")) > own_lines.MOST_LINES else (index, now)
    )


def _mode(entry: tuple[str, int] | None, disk: Path) -> str:
    """The index's mode for the file: its entry's; a new one's as `git add` gives it."""
    if entry is not None:
        return entry[0]
    return "100755" if os.name != "nt" and os.access(disk, os.X_OK) else "100644"


def _since(root: Path, path: str, rows: list[tuple]) -> tuple[list[tuple], bool]:
    """The chat's own writes of `path` since what HEAD holds of it, by digest - those before the
    last that left the file as HEAD has it, or began from that, are in HEAD already -, and whether
    one did: where none did, HEAD may hold some of them all the same (`own_lines`)."""
    start = waiting.held_as(root, "HEAD", path) or set()
    cut = None
    for n, (_kind, before_sha, after_sha, *_rest) in enumerate(rows):
        if after_sha in start:
            cut = n + 1
        elif before_sha in start:
            cut = n
    return rows[cut or 0 :], cut is not None


def _write(row: tuple) -> tuple[str | None, str | None, str | None]:
    """A write of the chat's (`own_texts`' row) for `own_lines.own`: its text before and after
    (None: not kept) and why it cannot be used where git does not hold it all (`WHY_*`)."""
    kind, before_sha, after_sha, *texts, origin = row[:6]
    before, after = (one() if callable(one) else one for one in texts)  # (`own_texts`: put in)
    # (a watched write can hold a save of the user's; `whose` may say "probably", this claims lines)
    why = WHY_WATCHED if origin in ("cli", BESIDE) else WHY_DELETED if kind == "delete" else None
    after = "" if kind == "delete" else after
    if sha256_text(before) != before_sha or kind != "delete" and sha256_text(after) != after_sha:
        return None, None, why or WHY_DIGESTS
    return before or "", after, why


def put(root: Path, path: str, content: bytes, mode: str, no_hooks: Path) -> None:
    """`content` into the index as `path` - exact bytes, no filter, none of the repository's hooks;
    the file in the folder untouched. Refused with git's words."""
    exe, _folder = git.repository(root)
    off = git._no_filters(root, exe, git.SHORT_SECONDS)
    code, out, said = git._fed(
        root,
        exe,
        content,
        "hash-object",
        "-w",
        "--no-filters",
        "--stdin",
        seconds=git.SHORT_SECONDS,
        **off,
    )
    if code != 0:
        raise git.Refused(f"git hash-object failed: {git._text(out, said)[-git.TAIL :]}")
    blob = out.decode("ascii").strip()
    line = f"{mode} {blob}\t".encode() + path.encode("utf-8", "surrogateescape") + b"\0"
    _to_index(root, exe, line, no_hooks)
    _STAGED[(os.path.normcase(str(root.resolve())), waiting.path_key(path))] = blob


def _to_index(root: Path, exe: str, lines: bytes, no_hooks: Path) -> None:
    """Entries put into the index (`git update-index --index-info`'s lines), no filter and none of
    the repository's hooks run. Refused with git's words."""
    off = git._no_filters(root, exe, git.SHORT_SECONDS)
    with git._hookless(no_hooks) as hooks:
        code, out, said = git._fed(
            root,
            exe,
            lines,
            *hooks,
            "update-index",
            "-z",
            "--index-info",
            seconds=git.SHORT_SECONDS,
            **off,
        )
    if code != 0:
        raise git.Refused(f"git update-index failed: {git._text(out, said)[-git.TAIL :]}")


def forget(root: Path, paths: list[str]) -> None:
    """What `put` wrote of `paths` is committed (or is no more): no later commit is said by it."""
    for path in paths:
        _STAGED.pop((os.path.normcase(str(root.resolve())), waiting.path_key(path)), None)


def ours(factory, cid: str | None, root: Path, path: str) -> bool:
    """Whether what the index holds of `path` is what `put` last wrote there (a commit of it holds
    only the chat's own changes of it, as staged by the git tool) - or, that not known (KOLONİ
    started again since), what it would write there on HEAD's now."""
    blob = _STAGED.get((os.path.normcase(str(root.resolve())), waiting.path_key(path)))
    try:
        if blob is None:
            rows = waiting.own_texts(factory, cid, path) if cid else []
            made = built(root, path, rows, "HEAD") if rows else WHY_NONE
            held = git.blob_at(root, "", path, MOST, filters=False)
            return not isinstance(made, str) and made[0] == held
        exe, _folder = git.repository(root)
        code, out, _said = git._in(root, exe, "rev-parse", "-q", "--verify", f":{path}")
    except (git.Refused, OSError):
        return False
    return code == 0 and out.decode("ascii", "replace").strip() == blob
