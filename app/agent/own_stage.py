"""The git tool's stage of only the chat Orchestrator's own changes of a file (`stage` with `own`,
G114): live, a cheap model asked to commit only its own lines of a file that held the user's
unfinished block too wrote a patch by hand twice ("corrupt patch at line 17"), and the job stayed
half done. KOLONİ has what that takes - the text of each of its writes (`FileChange`) - so it builds
the content itself, mechanically: the file as the index holds it with the chat's own writes it does
not hold yet (`_since`, `_own_left`) replayed on it (`_applied`: each changed run of lines where it
stands there unchanged), and writes that to the index alone (`git hash-object`, `git update-index`:
exact bytes on stdin, no shell, none of the repository's hooks or filters). The file in the folder
is not touched: the rest of its changes stays there, uncommitted.

Where it cannot be done exactly it guesses nothing: the file is left as it was and why is said in
one sentence (`WHY_*`), with what is left to do (`OTHER_WAY`): the whole file where its diff is all
the chat's own, a patch by a command, or asking the user. One
reading it does make, and says so (`LOOK_BESIDE`): where a change of its own went among lines
equal to it. A line whose text only the user wrote is never staged.
"""

import contextlib
import difflib
import hashlib
import os
import re
import time
from array import array
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Collection
from contextvars import ContextVar
from itertools import accumulate
from pathlib import Path

from app import git
from app.agent import waiting
from app.workspace import copies, sha256_text

MOST = 2**20  # (a write's text is kept up to 1 MiB: a bigger file is never built)
# (the replay's time grows with a file's lines and how many differ: measured on this project's
# machine, a write's build and check of a 4000-line file took 0.5 s - 1.6 s, 480 of its lines the
# user's; difflib's pairing alone grows with the square of the lines. Where nearly every line
# repeats - four kinds of line, 500 the user's and the chat's -, two writes took 32 s before the
# check followed the record and 18 s after it; 39 s with the user's saves between and after them,
# against 32 s; at most 19 MiB, 20 Dec 2026)
MOST_LINES = 4000
MOST_OFF = 500  # (lines that differ between two texts `_fewest` pairs: its time and memory grow so)
# (`_unread`: the cells of the tables that count the ways a write reads - 2000 lines, 250 of them
# taken out among repeats, took 2.7 s here; past it, as many ways as can be)
MOST_COUNTED = 10**6
# (a file's look, by the wall clock, as git's own merge of a file of 1 MiB - `git.SHORT_SECONDS`:
# code at the 4000-line cap builds in 0.5 s - 1.6 s here, ten times that is room on a loaded
# machine; where nearly every line repeats one write took 88 s and three 171 s in the review, in a
# thread a stopped answer cannot stop. Past it the file is refused, `WHY_SLOW`.)
MOST_SECONDS = 15.0
MOST_WRITES = 50  # (writes followed since HEAD, each a whole replay: past it, `WHY_WRITES`)
_UNTIL: ContextVar[float] = ContextVar("own_stage_until", default=float("inf"))
# Why a file's own changes were not staged alone - after "{path}: nothing of it was staged - ".
WHY_STAGED = "it is staged already: unstage it first (the git tool), then stage your own changes"
WHY_MOVED = "it changed while it was staged: call stage again"
WHY_GONE = "it is not in the folder"
WHY_FOLDER_LINK = "it is a link in the folder, not a file"
WHY_LINK = "git holds it as a link or a submodule, not as a file"
WHY_CONFLICT = "it is in conflict"
WHY_BIG = "it is over 1 MiB"
WHY_LONG = f"it is over {MOST_LINES} lines long"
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
WHY_OVERLAP = (
    "a change of yours touches lines that changes KOLONİ has no record of you making changed too "
    "(near line {n})"
)
WHY_PLACE = (
    "where a change of yours goes in what git holds cannot be told: the lines around it repeat, "
    "and changes KOLONİ has no record of you making leave it more than one place (near line {n})"
)
WHY_AGAIN = (
    "lines you wrote there were changed again after you wrote them, by changes KOLONİ has no "
    "record of you making (near line {n})"
)
WHY_BACK = (
    "lines you took out there stand there again: changes KOLONİ has no record of you making, saved "
    "after you took them out, hold them (near line {n})"
)
WHY_UNPLACED = (
    "where lines you wrote stand in the file as it is now cannot be told: the lines around them "
    "repeat, and changes KOLONİ has no record of you making were saved beside them, so its record "
    "does not pin them (near line {n})"
)
WHY_MANY = (
    f"over {MOST_OFF} of its lines differ from what git holds: too many to tell whose lines are "
    "whose"
)
WHY_SAVED_MANY = (
    f"over {MOST_OFF} of its lines were changed after a write of yours there, by changes KOLONİ "
    "has no record of you making: too many to follow your lines through"
)
WHY_SLOW = (
    "placing your lines exactly would take too long in a file this repetitive (nearly every line "
    "repeats)"
)
WHY_WRITES = (
    f"over {MOST_WRITES} writes of yours there since its last commit: too many to follow one by one"
)
WHY_HELD = (
    "which of your writes there git holds already cannot be told: it holds a part of one, or lines "
    "equal to theirs, or they were committed and taken out again"
)
WHY_NONE = "no change of yours is left in it beyond what git holds already"
WHY_UNWRITTEN = (
    "what it would stage adds or takes out lines KOLONİ has no record of you writing or taking out "
    "(lines moved past others' lines can read so)"
)
WHY_TAKEN = (
    "which lines a change of yours took out cannot be told: read one way, it takes out lines that "
    "are not as git holds them - changes KOLONİ has no record of you making put them there or "
    "changed them (near line {n})"
)
# What the tool says of each file (`staged`): as KOLONİ's record has them - and the model is told
# to look (a check it can make); in so many words where one of its changes was put among lines
# equal to it (`_applied`'s `beside`: a reading of it set aside, or a pairing that gives it no
# place - where it went among them is KOLONİ's reading, not a fact).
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
    "{path}: nothing of it was staged - KOLONİ has no record of you changing it in this chat: its "
    "uncommitted changes are not yours."
)
# The blob each file's own changes went into the index as, by (project, `path_key`): a commit of
# it is no file "staged only in part" whose lines KOLONİ cannot tell (`ours`).
# shortcut: in memory only - after a restart such a commit is said as staged in part; keep it on the
# command's record if that misleads.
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
        and _refused(_since(root, path, waiting.own_texts(factory, cid, path))[0]) != WHY_WATCHED
    }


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
        made = (
            WHY_STAGED
            if waiting.path_key(path) in on
            else built(root, path, waiting.own_texts(factory, cid, path))
        )
        if isinstance(made, str):
            said.append(not_staged(path, made, git_closed))
            if made not in NO_PATCH and not git_closed:
                patch.append(path)
            continue
        content, mode, words = made
        put(root, path, content, mode, no_hooks)
        said.append(words)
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


class Unclear(Exception):
    """A change that cannot be put on the lines it is given exactly: near which line."""

    def __init__(self, line: int):
        super().__init__(line)
        self.line = line


class Many(Unclear):
    """Too many lines differ to pair them (`MOST_OFF`)."""


class Repeats(Unclear):
    """A change with more than one place: the lines around it repeat (`WHY_PLACE`)."""


class Late(Unclear):
    """The file's look took longer than `MOST_SECONDS` (`WHY_SLOW`)."""


class _Matcher(difflib.SequenceMatcher):
    """`difflib`'s, Late past the file's time: its longest-match search alone took 44 s at the cap
    where lines of two kinds fall in runs of falling length (the review's shape)."""

    def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
        _late()
        return super().find_longest_match(alo, ahi, blo, bhi)


def _late() -> None:
    """Late where the file's look is past its time (`built` sets it; none: no bound)."""
    if time.monotonic() > _UNTIL.get():
        raise Late(0)


class Taken(Unclear):
    """A reading of a change takes out lines with no place in git's copy (`WHY_TAKEN`)."""


def _applied(
    target: list[str], before: list[str], after: list[str], beside: list[int] | None = None
) -> list[str]:
    """`_placed`; and where it has more than one place, those that give the same text but for blank
    lines are one (`_but_blank`: said as any place that is a reading, by `beside`)."""
    try:
        return _placed(target, before, after, beside)
    except Repeats as unclear:
        done = _but_blank(target, before, after)
        if done is None:
            raise
        if beside is not None:
            beside.append(unclear.line)
        return done


def _full(lines: list[str]) -> list[str]:
    """The lines that hold any text."""
    return [one for one in lines if one.strip()]


def _but_blank(target: list[str], before: list[str], after: list[str]) -> list[str] | None:
    """`after`'s change put on `target` where only whose blank lines are whose is in doubt (seen
    live, 22 Dec 2026: a function put between git's last line and the user's note, two blank lines
    above each): without the blank lines the change has one place (`_placed`), and of the ways it
    reads that have a place, all giving that text, the one is taken that best keeps the blank
    lines above each line as `after` has them. None where more than blank lines is in doubt, or
    those between two new lines next to each other are not as it wrote them (a string's, say)."""
    try:
        only = _placed(_full(target), _full(before), _full(after))
        pairs = _Longest(before, target)
    except Late:
        raise
    except Unclear:
        return None
    new, made = set(Counter(after) - Counter(before)), []
    form = Counter(one[1:] for one in _blanks(after))

    def inside(lines: list[str]) -> Counter:
        return Counter(one for one in _blanks(lines) if one[0] in new and one[2] in new)

    def off(lines: list[str]) -> int:
        return (Counter(one[1:] for one in _blanks(lines)) - form).total()

    for changes in _readings(before, after):
        edits = []
        for i1, i2, j1, j2 in changes:
            spots = pairs.outcomes(i1, i2, after[j1:j2]) - {None}
            if not spots or MIXED in spots:
                break
            places = [one for one in spots if one is not True]
            # (new lines that bring their blank lines go right after the text above, others past
            # the blank lines that stand there)
            pick = max if after[j1:j2] and after[j1].strip() else min
            edits += [(*pick(places), after[j1:j2])] if places else []
        else:
            with contextlib.suppress(Unclear):
                made.append(_put(target, edits))
    if any(_full(one) != only for one in made):
        return None
    kept = [one for one in made if inside(one) == inside(after)]
    return min(kept, key=off) if kept else None


def _blanks(lines: list[str]):
    """Each line that holds text, after the one above that does ("" for none) and the blank lines
    between the two."""
    at = -1
    for n, line in enumerate(lines):
        if line.strip():
            yield lines[at] if at >= 0 else "", tuple(lines[at + 1 : n]), line
            at = n


def _placed(
    target: list[str], before: list[str], after: list[str], beside: list[int] | None = None
) -> list[str]:
    """`after`'s change from `before` put on `target` (lists of lines): each changed run of
    `before` replaced where it stands in `target` unchanged; one inserted goes beside the line it
    followed or the one it came before, whichever `target` still holds unchanged; one `target`
    holds already as `after` has it is left (`_place`). Unclear (near a line of `after`) where
    nothing tells where it goes; Repeats where it has more than one place: in every longest
    pairing of `before`'s lines with `target`'s (`_Longest`: where lines repeat, which are the
    user's is no fact) it must land in the same place - a change read so that has a place in none
    of them aside -, and every way the change itself reads (`_readings`) must have a place and
    give the same lines; Taken where a reading that takes lines out has no place for them. Where a
    reading or a pairing that gives it no place was set aside, near which line goes in `beside`:
    where it was put among equal lines is a reading (`LOOK_BESIDE`)."""
    if target == before:
        return list(after)
    pairs, done, whole, why = _Longest(before, target), None, False, None
    placeless, doubt, taken, read = False, False, None, []
    for changes in _readings(before, after):
        _late()
        read.append(changes)
        outs = [pairs.outcomes(i1, i2, after[j1:j2]) for i1, i2, j1, j2 in changes]
        near = [
            j1 + 1 for one, (_i1, _i2, j1, _j2) in zip(outs, changes, strict=True) if None in one
        ]
        why, doubt = why or (near[0] if near else None), doubt or bool(near)
        taken = taken or _taken(outs, changes)
        if {None} in outs:  # (read so, it has a place in no longest pairing)
            placeless = True
            continue
        for one, (_i1, _i2, j1, _j2) in zip(outs, changes, strict=True):
            if MIXED in one or len(one - {None}) != 1:
                raise Repeats(j1 + 1)
        whole = whole or all(None not in one for one in outs)
        picked = [next(iter(one - {None})) for one in outs]
        edits = [
            (*place, after[j1:j2])
            for place, (_i1, _i2, j1, j2) in zip(picked, changes, strict=True)
            if place is not True
        ]
        made = _put(target, edits)
        if done is not None and made != done:
            raise Repeats(_first_off(made, done))
        done = made
    if done is None or not whole:  # (in some longest pairing, no reading of it has a place)
        raise Unclear(why or 1)
    if taken:
        # (review: read so, it takes out lines git's copy does not hold so - the user's, or a run
        # across one the user took out -, and the other reading's lines taken out can be git's own:
        # the empty file was staged where the user had typed `}` above git's `x }`)
        raise Taken(taken)
    if placeless and _unread(before, after, read):
        # (one reading touches the user's lines, another not: readings between them, not read,
        # can land in other places)
        raise Repeats(why or 1)
    if doubt and beside is not None:
        beside.append(why or 1)
    return done


def _taken(outs: list[set], changes: list[tuple[int, int, int, int]]) -> int | None:
    """Near which line of `after` a part of a reading that takes lines out has a place in no
    longest pairing (`outs`: each part's outcomes); None where none."""
    parts = zip(outs, changes, strict=True)
    return next((j1 + 1 for one, (i1, i2, j1, _j2) in parts if one == {None} and i1 < i2), None)


def _unread(before: list[str], after: list[str], read: list) -> bool:
    """Whether the change from `before` to `after` reads in more ways of as few lines changed than
    `read` (`_readings`': past `MOST_OFF`, `difflib`'s alone - so)."""
    fewest = {tuple(one) for one in read[1:]}
    if not fewest:
        return True
    apart = sum(i2 - i1 + j2 - j1 for i1, i2, j1, j2 in read[1])
    if (len(before) + 2) * (apart + 3) > MOST_COUNTED:  # (not counted: as many as can be)
        return True
    try:
        return _Longest(before, after).count(len(fewest) + 1) > len(fewest)
    except Many:
        return True


def _put(target: list[str], edits: list[tuple[int, int, list[str]]]) -> list[str]:
    """`target` with each (start, end, lines) put in - Unclear where two fall on one place."""
    done = list(target)
    for (start, end, _lines), later in zip(edits, [one[0] for one in edits[1:]], strict=False):
        if end > later:  # (two runs on one place: never guessed in what order)
            raise Unclear(start + 1)
    for start, end, lines in reversed(edits):
        done[start:end] = lines
    return done


def _readings(before: list[str], after: list[str]):
    """The ways the change from `before` to `after` reads, as (i1, i2, j1, j2) of each changed
    part: `difflib`'s first - then the fewest lines changed read from each end, each side first
    (where lines repeat, which of them it changed is no fact either).
    shortcut: not every reading of as few lines changed is read - one between these, beside the
    user's edits, can land elsewhere. Where one of these has no place and another has, `_applied`
    refuses if a part that takes lines out has none (`Taken`) or more ways to read it are left
    (`_unread`); else it stages, and says that where it went among equal lines is its reading
    (`LOOK_BESIDE`). The review's generator (150,000 seeds): 174 builds that are not git's copy
    with exactly the chat's writes (304 before `Taken`), 164 of them with that sentence - the 10
    without, lines it wrote that copy the texts of the user's lines beside them, which no reading
    tells apart; a line whose text only the user wrote: none. Read every one (`_Longest` of
    `before` and `after`) if that is not enough. Past `MOST_OFF` changed lines only `difflib`'s."""
    yield [
        (i1, i2, j1, j2)
        for tag, i1, i2, j1, j2 in _Matcher(None, before, after, autojunk=False).get_opcodes()
        if tag != "equal"
    ]
    n, m = len(before), len(after)
    try:
        back = [before[::-1], after[::-1]]
        ways = [
            _fewest(before, after),
            _turned(_fewest(*back), n, m),
            {i: j for j, i in _fewest(after, before).items()},
            _turned({i: j for j, i in _fewest(*back[::-1]).items()}, n, m),
        ]
    except Many:
        return
    for way in ways:
        changes, i, j = [], 0, 0
        for x in [*sorted(way), n]:
            y = way.get(x, m)
            if (x, y) != (i, j):
                changes.append((i, x, j, y))
            i, j = x + 1, y + 1
        yield changes


def _turned(way: dict[int, int], n: int, m: int) -> dict[int, int]:
    """Pairs of two lists read from their ends (of `n` and `m` lines), as pairs of them."""
    return {n - 1 - i: m - 1 - j for i, j in way.items()}


def _fewest(a: list[str], b: list[str]) -> dict[int, int]:
    """Each line of `a` paired with one of `b` by the fewest lines added and taken out (Myers'
    diff: `difflib` pairs the longest run first, which is not always so); `Many` past `MOST_OFF`
    lines that differ."""
    n, m, v, seen = len(a), len(b), {1: 0}, []
    for d in range(n + m + 1):
        if d % 16 == 0:
            _late()
        if d > MOST_OFF:
            raise Many(d)
        seen.append(dict(v))
        for k in range(-d, d + 1, 2):
            x = v[k + 1] if k == -d or k != d and v[k - 1] < v[k + 1] else v[k - 1] + 1
            y = x - k
            while x < n and y < m and a[x] == b[y]:
                x, y = x + 1, y + 1
            v[k] = x
            if x >= n and y >= m:
                return _snakes(seen, n, m, d)
    return {}  # (not reached)


def _snakes(seen: list[dict[int, int]], x: int, y: int, d: int) -> dict[int, int]:
    """`_fewest`'s pairs, read back from its end (`seen`: its furthest reach on each diagonal before
    each step)."""
    pairs: dict[int, int] = {}
    for step in range(d, 0, -1):
        v, k = seen[step], x - y
        down = k == -step or k != step and v[k - 1] < v[k + 1]
        px = v[k + 1 if down else k - 1]
        py = px - (k + 1 if down else k - 1)
        sx, sy = (px, py + 1) if down else (px + 1, py)
        while x > sx and y > sy:
            x, y = x - 1, y - 1
            pairs[x] = y
        x, y = px, py
    while x > 0 and y > 0:
        x, y = x - 1, y - 1
        pairs[x] = y
    return pairs


def _place(get, n: int, target: list[str], i1: int, i2: int, lines: list[str]):
    """Where `before[i1:i2]` (of `n` lines) replaced by `lines` goes in `target`, by `get` (a line
    of `before` -> its line in `target`, None: on no record there): (start, end) of `target`; True
    where `target` holds it already as it has it (a write committed since, or done twice); None
    where nothing tells (a run `target` changed otherwise, an insertion with neither line beside it
    there unchanged)."""
    prev = get(i1 - 1) if i1 else -1
    nxt = get(i2) if i2 < n else len(target)
    inner = [get(i) for i in range(i1, i2)]
    first = inner[0] if inner else None
    if first is not None and inner == list(range(first, first + len(inner))):
        return first, first + len(inner)  # (there, unchanged)
    if (
        all(one is None for one in inner)
        and prev is not None
        and nxt is not None
        and _within(target[prev + 1 : nxt], lines)
    ):
        return True
    if not inner and (prev is None or nxt is None or nxt == prev + 1):
        spot = prev + 1 if prev is not None else nxt
        return None if spot is None else (spot, spot)  # (beside the line it still has)
    return None


_OFF = -(10**9)  # (a place no longest pairing passes)
MIXED = "mixed"  # (`_Longest`: more than one, not read one by one)


class _Longest:
    """Every longest pairing of `before`'s lines with `target`'s - an end line added at each side,
    paired with each other -, read from two tables: the most lines the two share before each pair
    of places and after it (on the diagonals alone a longest pairing can pass: as far apart as the
    lines that differ, `_fewest`'s count)."""

    def __init__(self, before: list[str], target: list[str]):
        # (no line holds a NUL: such a file is no text here - `WHY_TEXT`)
        a, b = ["\0start", *before, "\0end"], ["\0start", *target, "\0end"]
        self.a, self.b, self.n, self.m, self.target = a, b, len(a), len(b), target
        self.most = most = len(_fewest(a, b))
        self.lo, self.hi = most - self.m, self.n - most  # (line - line, along such a pairing)
        self.width = self.hi - self.lo + 1
        self.ahead = self._table(forward=True)
        self.behind = self._table(forward=False)

    def _cols(self, i: int) -> range:
        return range(max(0, i - self.hi), min(self.m, i - self.lo) + 1)

    def _table(self, forward: bool) -> list[array]:
        """A row of ints a line of `a`, its place j in `b` at j - i + hi (a dict a row held 64 MiB
        at 2000 lines, 240 of them apart; this holds 4 bytes a place)."""
        a, b, n, m, hi, width = self.a, self.b, self.n, self.m, self.hi, self.width
        rows = [array("i", [_OFF]) * width for _ in range(n + 1)]
        for i in range(n + 1) if forward else range(n, -1, -1):
            if i % 64 == 0:
                _late()
            row, cols = rows[i], self._cols(i)
            if forward:
                up = rows[i - 1]
                for j in cols:
                    d = j - i + hi
                    row[d] = (
                        0
                        if i == 0 or j == 0
                        else up[d] + 1
                        if a[i - 1] == b[j - 1]
                        else max(up[d + 1] if d + 1 < width else _OFF, row[d - 1] if d else _OFF)
                    )
                continue
            down = rows[i + 1] if i < n else row
            for j in reversed(cols):
                d = j - i + hi
                row[d] = (
                    0
                    if i == n or j == m
                    else down[d] + 1
                    if a[i] == b[j]
                    else max(down[d - 1] if d else _OFF, row[d + 1] if d + 1 < width else _OFF)
                )
        return rows

    def _f(self, i: int, j: int) -> int:
        d = j - i + self.hi
        return self.ahead[i][d] if 0 <= d < self.width else _OFF

    def _g(self, i: int, j: int) -> int:
        d = j - i + self.hi
        return self.behind[i][d] if i <= self.n and 0 <= d < self.width else _OFF

    def _pairs(self, x: int, y: int, x_next: int) -> bool:
        """Whether line x pairs with y in a longest pairing that leaves the lines up to x_next
        unpaired."""
        return (
            y < self.m
            and self.a[x] == self.b[y]
            and (self._f(x, y) + 1 + self._g(x_next, y + 1) == self.most)
        )

    def count(self, most: int) -> int:
        """How many longest pairings there are - `most` where there are as many or more. (A pair
        on one has as many pairs before it as `_f` counts; those of one count stand apart - none
        both before and above another -, so the ones a pair can follow are a run of them.)"""
        ranks: list[list[tuple[int, int]]] = [[] for _ in range(self.most)]
        for x in range(self.n):
            if x % 64 == 0:
                _late()
            for y in self._cols(x):
                if self._pairs(x, y, x + 1):
                    ranks[self._f(x, y)].append((x, y))
        ways = dict.fromkeys(ranks[0], 1)
        for rank in ranks[1:]:
            prev = sorted(ways, key=lambda one: (one[0], -one[1]))
            xs, ys = [x for x, _y in prev], [-y for _x, y in prev]
            sums = list(accumulate((ways[one] for one in prev), initial=0))
            ways = {
                (x, y): min(most, sums[hi] - sums[lo])
                for x, y in rank
                if (hi := bisect_left(xs, x)) > (lo := bisect_right(ys, -y))
            }
        return min(most, sum(ways.values()))

    def partners(self, x: int) -> tuple[list[int], bool]:
        """Line x's partners in some longest pairing, and whether one leaves it unpaired."""
        ys = [y for y in self._cols(x) if self._pairs(x, y, x + 1)]
        return ys, any(self._f(x, c) + self._g(x + 1, c) == self.most for c in self._cols(x))

    def _forced(self, x: int) -> int | str | None:
        """Line x's one place in every longest pairing: its partner, None (paired in none), or
        MIXED where it has more than one."""
        ys, free = self.partners(x)
        if len(ys) == 1 and not free:
            return ys[0]
        return None if not ys and free else MIXED

    def outcomes(self, i1: int, i2: int, lines: list[str]) -> set:
        """What `_place` gives `before[i1:i2]` replaced by `lines` in each longest pairing:
        (start, end) of `target`, True (there already, or only the user's lines taken out), None
        (no place) - {MIXED} where that is not read line by line."""
        got = {x: self._forced(x) for x in range(i1, i2 + 2)}  # (with an end line: x - 1)
        inner = [got[x] for x in range(i1 + 1, i2 + 1)]
        if inner and not lines and all(one is None for one in inner):
            return {True}
        if MIXED not in got.values():

            def get(i: int) -> int | None:
                one = got[i + 1]
                return one - 1 if isinstance(one, int) else None

            return {_place(get, self.n - 2, self.target, i1, i2, lines)}
        if not inner:
            return self._spots(i1, i1 + 1)
        ints = [one for one in inner if isinstance(one, int)]
        if len(ints) == len(inner):
            run = ints == list(range(ints[0], ints[0] + len(ints)))
            return {(ints[0] - 1, ints[0] - 1 + len(ints))} if run else {None}
        return {None} if None in inner and ints else {MIXED}

    def _spots(self, xp: int, xn: int) -> set:
        """`outcomes` of lines put between lines xp and xn: (spot, spot) of `target`, None."""
        most, f, g, out = self.most, self._f, self._g, set()
        if any(f(xp, c) + g(xn + 1, c) == most for c in self._cols(xp)):
            out.add(None)  # (neither paired: inside lines with no pair)
        out |= {(p, p) for p in self._cols(xp) if self._pairs(xp, p, xn + 1)}
        cols = self._cols(xn)
        out |= {
            (q - 1, q - 1)
            for q in cols
            if q < self.m and self.a[xn] == self.b[q] and f(xp, q) + 1 + g(xn + 1, q + 1) == most
        }
        best, tail = _OFF, {}
        for q in reversed(cols):  # (the most lines after a partner of xn from q on)
            if q < self.m and self.a[xn] == self.b[q]:
                best = max(best, g(xn + 1, q + 1))
            tail[q] = best
        for p in self._cols(xp):
            if p >= self.m or self.a[xp] != self.b[p]:
                continue
            if p + 2 < cols.stop and f(xp, p) + 2 + tail.get(max(p + 2, cols.start), _OFF) == most:
                out.add(None)  # (both paired, lines apart: lines between taken out)
            if (
                p + 1 < self.m
                and self.a[xn] == self.b[p + 1]
                and (f(xp, p) + 2 + g(xn + 1, p + 2) == most)
            ):
                out.add((p, p))
        return out


def _within(gap: list[str], lines: list[str]) -> bool:
    """Whether `lines` stand in `gap`, one after the other (none: always)."""
    n = len(lines)
    return any(gap[at : at + n] == lines for at in range(len(gap) - n + 1)) if n else True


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


def _entry(root: Path, exe: str, path: str) -> tuple[str, int] | None:
    """The index's entry of `path`: (mode, stage); None where it holds none."""
    code, out, _said = git._in(root, exe, "ls-files", "-s", "-z", "--", path)
    first = out.split(b"\0")[0].decode("utf-8", "surrogateescape") if code == 0 else ""
    if not first:
        return None
    mode, _sha, stage = first.split("\t")[0].split(" ")
    return mode, int(stage)


def built(root: Path, path: str, rows: list[tuple]) -> tuple[bytes, str, str] | str:
    """The content `path` is staged with (the index's, with the chat's own writes `rows` since -
    `waiting.own_texts`'s - replayed on it), its mode and what is said of it; or why not
    (`WHY_*`). Blocking: it reads git."""
    exe, _folder = git.repository(root)
    entry = _entry(root, exe, path)
    read = _texts(root, path, entry)
    if isinstance(read, str):
        return read
    index, now = read
    rows, exact = _since(root, path, rows)
    why = _refused(rows)
    # (some may be committed, the user's lines in the file all the while: told below)
    most, held = (0, []) if exact else _commits(root, exe, path, rows)
    if why and not (most and all(_kept(row) for row in rows)):
        return why
    writes = [(row[3] or "", "" if row[0] == "delete" else row[4]) for row in rows]
    # (each text in the form git stages it in: its line ends as git turns them - asked of git)
    turn = _turns_crlf(root, exe, path, git._no_filters(root, exe, git.SHORT_SECONDS))
    if ("\r\n" in index) != ("\r\n" in now) and not turn or turn and "\r\n" in index:
        return WHY_ENDS
    # (a CR with no LF after it makes the text binary to git's own turning: `git add` keeps its
    # CRLFs, where they would be turned here)
    texts = [index, now, *(text for write in writes for text in write)]
    if turn and any(LONE_CR.search(text) for text in texts):
        return WHY_ENDS
    form = (lambda text: text.replace("\r\n", "\n")) if turn else (lambda text: text)
    was, there = index.splitlines(keepends=True), form(now).splitlines(keepends=True)
    lines = [
        (form(before).splitlines(True), form(after).splitlines(True)) for before, after in writes
    ]
    beside: list[int] = []
    until = _UNTIL.set(time.monotonic() + MOST_SECONDS)
    try:
        held = [form(one).splitlines(True) for one in held]
        target = _own_left(rows, was, there, lines, (most, held), beside)
        if isinstance(target, str):
            return target
        if target == was:
            return WHY_NONE
        own, rest = _parts(was, target), _parts(target, there)
    except Late:
        return WHY_WRITES if len(rows) > MOST_WRITES else WHY_SLOW
    finally:
        _UNTIL.reset(until)
    n, s = len(own), "" if len(own) == 1 else "s"
    said = (
        OWN_STAGED.format(path=path, n=n, s=s, rest=_said(rest))
        if rest
        else OWN_WHOLE.format(path=path, n=n, s=s)
    ) + (LOOK_BESIDE if beside else LOOK).format(path=path)
    return "".join(target).encode("utf-8"), _mode(entry, root / path), said


def _own_left(
    rows: list[tuple],
    was: list[str],
    there: list[str],
    writes: list[tuple[list[str], list[str]]],
    commits: tuple[int, list[list[str]]],
    beside: list[int],
) -> list[str] | str:
    """`_own` with those of `writes` (`rows`: their record) that git's copy `was` does not hold
    yet, by the file's `commits` since (`_commits`): after the first ones that, replayed on what
    git held before them, give it exactly (`_replayed`: as this module's own stages went in); else
    after those its lines tell (`_committed`: others' changes were committed too, or a part of
    them) - where that can be more than one number of them, each must build the same. Or why not."""
    most, held = commits
    sure = _replayed(writes[:most], was, held)
    tried: list[tuple[list[str] | str, list[int]]] = []
    for cut in [sure] if sure or not most else sorted(_committed(writes, was, there, most)):
        near: list[int] = []
        tried.append((_refused(rows[cut:]) or _own(was, there, writes[cut:], near), near))
    made = [one for one, _near in tried]
    if not made or (
        any(one != made[0] for one in made) and any(isinstance(one, list) for one in made)
    ):
        return WHY_WATCHED if any(row[5] == "cli" for row in rows) else WHY_HELD
    beside[:] = tried[-1][1]
    return made[-1]


def _replayed(
    writes: list[tuple[list[str], list[str]]], was: list[str], held: list[list[str]]
) -> int:
    """How many of the chat's first `writes`, replayed on one of the file's earlier texts in git
    (`held`), give git's copy `was` exactly; 0 where none do."""
    for target in [one for one in held if one != was]:
        sure = 0
        with contextlib.suppress(Unclear):
            for n, (before, after) in enumerate(writes, 1):
                _late()
                target = _applied(target, before, after)
                sure = n if target == was else sure
        if sure:
            return sure
    return 0


def _committed(
    writes: list[tuple[list[str], list[str]]], was: list[str], there: list[str], most: int
) -> set[int]:
    """How many of the chat's first `writes` (up to `most`) git's copy `was` can hold, where the
    user's uncommitted lines in the file let no text of the record equal it: read from the lines
    themselves. Each is followed along the record (write 1's before, its after, ..., the file now:
    `there`) from the write that put it there to the one that took it out, and looked for in `was`
    where it stood last, in every longest pairing (`_Longest`; in some only: it tells nothing). One
    write t put there: in `was`, t is committed and the write that took it out is not; not in it,
    the other way round. One that was there before: in `was`, the write that took it out is not
    committed. A line of the user's in place of one of the chat's, in `was`: that write was
    committed. Empty where they contradict each other (a part of a write committed); blank lines
    are asked last (`_but_blank` can put them elsewhere)."""
    said = {blank: set(range(most + 1)) for blank in (False, True)}
    texts = set(was)

    def look(
        state: list[str], whose: list[int | None], gone: Collection[int], by: int | None
    ) -> None:
        """What lines `gone` of `state` tell, taken out by write `by` (0: the user; None: they
        stand in the file now), by the write each is of (`whose`; 0: none, None: not known)."""
        asked = {
            x: t for x in gone if (t := whose[x]) is not None and (by if t == 0 else abs(t) <= most)
        }
        pairs = None
        if any(state[x] in texts for x in asked):
            try:
                pairs = _Longest(state, was)
            except Many:  # (nothing told by lines with the text of one there)
                asked = {x: t for x, t in asked.items() if state[x] not in texts}
        for x, t in asked.items():
            ys, free = pairs.partners(x + 1) if pairs and state[x] in texts else ([], True)
            held, left = range(abs(t), by or most + 1), said[not state[x].strip()]
            if ys and not free:
                left &= set(held)
            elif not ys and t > 0 and by != 0:
                left -= set(held)

    state = writes[0][0]
    whose: list[int | None] = [0] * len(state)
    steps = [one for k, (b, a) in enumerate(writes, 1) for one in ((0, b), (k, a))]
    # (a text a later write put there again tells nothing of the one taken out)
    added = [set((Counter(a) - Counter(b)).keys()) for b, a in writes]
    for n, (by, now) in enumerate([*steps, (0, there)], 1):
        if now != state:
            after, gone = _followed(state, now, whose, by)
            again = set().union(*added[n // 2 :])
            look(state, whose, [x for x in gone if state[x] not in again], by)
            state, whose = now, after
    look(state, whose, range(len(state)), None)
    return said[False] & said[True] or said[False]


def _followed(
    was: list[str], now: list[str], whose: list[int | None], by: int
) -> tuple[list[int | None], set[int]]:
    """The write each line of `now` is of, by that of each line of `was` (`_committed`'s `whose`),
    where write `by` (0: the user) changed one into the other; and the lines of `was` it took out.
    Of a line the ways the change reads (`_readings`) differ on: None, and it is in neither."""
    read, taken = [], []
    for parts in _readings(was, now):
        one: list[int | None] = [by] * len(now)
        for i, j in _stretches(parts, len(was)):
            one[j] = whose[i]
        for i1, i2, j1, j2 in parts if not by else []:
            one[j1:j2] = [-max((abs(t) for t in whose[i1:i2] if t), default=0)] * (j2 - j1)
        read.append(one)
        taken.append({i for i1, i2, _j1, _j2 in parts for i in range(i1, i2)})
    whole = [one[0] if len(set(one)) == 1 else None for one in zip(*read, strict=True)]
    return whole, set.intersection(*taken)


def _own(
    was: list[str],
    there: list[str],
    writes: list[tuple[list[str], list[str]]],
    beside: list[int] | None = None,
) -> list[str] | str:
    """The index's lines `was` with the chat's own `writes` (before, after: lines) replayed on it,
    each of its changes checked to stand in the folder's lines `there` unchanged (`_standing`); or
    why not (`WHY_*`). `beside`: as `_applied`'s. No git: lines alone."""
    target = was
    try:
        for before, after in writes:
            done = _applied(target, before, after, beside)
            if not _only_written(target, done, before, after):
                return WHY_UNWRITTEN
            target = done
        # (nothing of its own left - all in HEAD, or only others' lines taken out: nothing to
        # follow, `built` says WHY_NONE)
        return target if target == was else _standing(writes, there) or target
    except Late:
        return WHY_SLOW
    except Many:
        return WHY_MANY
    except Taken as unclear:
        return WHY_TAKEN.format(n=unclear.line)
    except Repeats as unclear:
        return WHY_PLACE.format(n=unclear.line)
    except Unclear as unclear:
        return WHY_OVERLAP.format(n=unclear.line)


# (`_standing`: lines of a text the chat wrote, by index; lines it took out - (lo, hi, lines):
# they stood between lines lo - 1 and hi of the text, the user's lines between them now)
Cuts = list[tuple[int, int, list[str]]]


def _standing(writes: list[tuple[list[str], list[str]]], there: list[str]) -> str | None:
    """Why a change of the chat's own `writes` no longer stands in the folder's lines `there`
    (`WHY_AGAIN`, `WHY_BACK`, `WHY_UNPLACED`, `WHY_SAVED_MANY`); None where each does. Followed
    along the record - after write 1, before write 2, ..., after the last, the file now: a write's
    lines are where its own change puts them (`_written`), and only where the file changed between
    two records (a save of the user's, on no record) are they sought by content (`_carried`):
    before, the check was a diff of git's copy and the folder's, and lines that repeat beside the
    user's block (`}`, a blank line) read the chat's two adjacent writes as one change the block
    split."""
    laters = [*(before for before, _after in writes[1:]), there]
    if all(later == after for later, (_before, after) in zip(laters, writes, strict=True)):
        return None  # (the record pins every stretch: nobody saved the file after its writes)
    mine: set[int] = set()
    cuts: Cuts = []
    for k, (before, after) in enumerate(writes):
        mine, cuts = _written(before, after, mine, cuts)
        later = writes[k + 1][0] if k + 1 < len(writes) else there
        if later != after:  # (the record does not pin this stretch)
            carried = _carried(after, later, mine, cuts)
            if isinstance(carried, str):
                return carried
            mine, cuts = carried
    return None


def _written(
    before: list[str], after: list[str], mine: set[int], cuts: Cuts
) -> tuple[set[int], Cuts]:
    """`mine` and `cuts` of `before` as they stand in `after`, with a write's own change from one to
    the other (`difflib`'s reading): the lines it put are its own; lines of others it took out are
    a cut - where every reading of it (`_readings`) takes them out there and puts nothing in their
    place (lines that repeat can read as a line replaced as well). One it took out that it puts
    back itself is no cut."""
    ways = _readings(before, after)
    parts = next(ways)
    # (the other readings only where `difflib`'s takes lines out with nothing in their place)
    readings = [parts, *(ways if any(j1 == j2 for _i1, _i2, j1, j2 in parts) else [])]
    kept = dict(_stretches(parts, len(before)))
    new = {kept[x] for x in mine if x in kept}
    new.update(j for _i1, _i2, j1, j2 in parts for j in range(j1, j2))
    out = []
    for lo, hi, run in cuts:
        lo, hi = _moved(parts, lo)[0], _moved(parts, hi)[1]
        if not _within(after[lo:hi], run):
            out.append((lo, hi, run))
    taken = [{(j1, i1, i2) for i1, i2, j1, j2 in one if j1 == j2} for one in readings]
    for j1, i1, i2 in set.intersection(*taken):
        if run := [before[x] for x in range(i1, i2) if x not in mine]:
            out.append((j1, j1, run))
    return new, out


def _stretches(parts: list[tuple[int, int, int, int]], n: int):
    """Each line of a text of `n` lines that `parts` (a reading of its change) leave as they are,
    with its index in the changed text."""
    i = j = 0
    for i1, i2, _j1, j2 in [*parts, (n, n, n, n)]:
        yield from ((i + k, j + k) for k in range(i1 - i))
        i, j = i2, j2


def _moved(parts: list[tuple[int, int, int, int]], b: int) -> tuple[int, int]:
    """The first and the last place the place before line `b` of a text may have in the text
    `parts` changed it into (one where it is no changed part's inside)."""
    shift = 0
    for i1, i2, j1, j2 in parts:
        if b < i1 or b == i1 < i2:
            break
        if b == i2 > i1:
            return j2, j2
        if b <= i2:  # (inside a changed part, or where one was put)
            return j1, j2
        shift = j2 - i2
    return b + shift, b + shift


def _carried(
    text: list[str], later: list[str], mine: set[int], cuts: Cuts
) -> tuple[set[int], Cuts] | str:
    """`mine` and `cuts` of `text` as they stand in `later`, where the file changed between two
    records - by content: each line the chat wrote must be paired in every longest pairing of the
    two (`_Longest`: in none it was changed again, `WHY_AGAIN`; in some only, which line is its own
    is no fact, `WHY_UNPLACED`), and lines it took out not stand again between the lines that were
    beside them (`WHY_BACK`). Carried by one longest pairing (`_fewest`'s: every such line is paired
    in it). Or why not."""
    try:
        pairs, way = _Longest(text, later), _fewest(text, later)
    except Many:
        return WHY_SAVED_MANY
    for x in sorted(mine):
        ys, free = pairs.partners(x + 1)  # (`_Longest` counts an end line first)
        if free:
            after_line = max((way[i] + 1 for i in range(x) if i in way), default=0)
            near = max(1, min(len(later), after_line + 1))
            return (WHY_UNPLACED if ys else WHY_AGAIN).format(n=near)
    out = []
    for lo, hi, run in cuts:
        lo = max((way[i] + 1 for i in range(lo) if i in way), default=0)
        hi = min((way[i] for i in range(hi, len(text)) if i in way), default=len(later))
        if _within(later[lo:hi], run):
            return WHY_BACK.format(n=lo + 1)
        out.append((lo, hi, run))
    return {way[x] for x in mine}, out


def _only_written(target: list[str], done: list[str], before: list[str], after: list[str]) -> bool:
    """Whether `done` (a write's change put on `target`) adds to it, by count, only lines the write
    added and takes out only lines it took out: where a move of lines past the user's reads as fewer
    lines moving the other way, the placed change would carry the user's lines along. (Per write is
    enough: what the whole replay adds to git's copy is within what its writes added, by count.)"""
    was, now = Counter(target), Counter(done)
    added, taken = Counter(after) - Counter(before), Counter(before) - Counter(after)
    return not (now - was) - added and not (was - now) - taken


def _texts(root: Path, path: str, entry: tuple[str, int] | None) -> tuple[str, str] | str:
    """`path` as the index holds it ("" where it holds none) and as the folder does, as text; or
    why it cannot be built (`WHY_*`)."""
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
    held = git.blob_at(root, "", path, MOST, filters=False) if entry is not None else b""
    if held is None:
        return WHY_BIG
    try:
        index, now = held.decode("utf-8"), disk.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return WHY_TEXT
    if "\0" in index or "\0" in now:
        return WHY_TEXT
    return WHY_LONG if max(index.count("\n"), now.count("\n")) > MOST_LINES else (index, now)


def _mode(entry: tuple[str, int] | None, disk: Path) -> str:
    """The index's mode for the file: its entry's; a new one's as `git add` gives it."""
    if entry is not None:
        return entry[0]
    return "100755" if os.name != "nt" and os.access(disk, os.X_OK) else "100644"


def _first_off(one: list[str], other: list[str]) -> int:
    """The first line (1-based) where two lists of lines differ."""
    pairs = enumerate(zip(one, other, strict=False))
    return next((n + 1 for n, (a, b) in pairs if a != b), min(len(one), len(other)) + 1)


def _since(root: Path, path: str, rows: list[tuple]) -> tuple[list[tuple], bool]:
    """The chat's own writes of `path` since what HEAD holds of it, by digest - those before the
    last that left the file as HEAD has it, or began from that, are in HEAD already -, and whether
    one did: where none did, HEAD may hold some of them all the same (`_committed`)."""
    start = waiting.held_as(root, "HEAD", path) or set()
    cut = None
    for n, (_kind, before_sha, after_sha, *_rest) in enumerate(rows):
        if after_sha in start:
            cut = n + 1
        elif before_sha in start:
            cut = n
    return rows[cut or 0 :], cut is not None


def _commits(root: Path, exe: str, path: str, rows: list[tuple]) -> tuple[int, list[str]]:
    """What HEAD's history tells of the chat's writes of `path`: how many of the first were made by
    the time of the last commit that changed it - no later one is in HEAD (2 s let: git keeps whole
    seconds) -, and the file as git held it before and after the first commit since write 1 (or
    just before it). All of them, and nothing held, where a row does not say when or git does not
    answer."""
    if not rows or not all(row[6:] for row in rows):
        return len(rows), []
    since = f"--since=@{int(rows[0][6].timestamp()) - 2}"
    code, out, _said = git._in(
        root,
        exe,
        *(*git.UNASKED, "rev-list", "--timestamp", since, "HEAD", "--", path),
        seconds=git.SHORT_SECONDS,
        **git.UNASKED_ENV,
    )
    if code != 0:
        return len(rows), []
    made = [one.split() for one in out.decode("ascii", "replace").splitlines()]
    if not made:
        return 0, []
    last, oldest = int(made[0][0]) + 2, made[-1][1]
    blobs = [git.blob_at(root, at, path, MOST, filters=False) for at in (f"{oldest}^", oldest)]
    texts = [(blob or b"").decode("utf-8", "replace") for blob in blobs]
    return sum(row[6].timestamp() < last for row in rows), texts


def _kept(row: tuple) -> bool:
    """Whether KOLONİ keeps the texts of a write (`own_texts`' row), not digests of them alone."""
    kind, before_sha, after_sha, before, after = row[:5]
    return sha256_text(before) == before_sha and (
        kind == "delete" or sha256_text(after) == after_sha
    )


def _refused(rows: list[tuple]) -> str | None:
    """Why the chat's own writes `rows` cannot be used (`WHY_WATCHED`, `WHY_WRITES`, `WHY_DELETED`,
    `WHY_DIGESTS`); None where they can."""
    # (a watched write anywhere: before a delete's answer, which `whole` would stage whole -
    # `whose` may say "probably"; this is a claim of exact lines)
    if any(row[5] == "cli" for row in rows):
        return WHY_WATCHED
    if len(rows) > MOST_WRITES:
        return WHY_WRITES
    for row in rows:
        if row[0] == "delete":
            return WHY_DELETED
        if not _kept(row):
            return WHY_DIGESTS
    return None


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


def ours(root: Path, path: str) -> bool:
    """Whether what the index holds of `path` is what `put` last wrote there (a commit of it holds
    only the chat's own changes of it, as staged by the git tool)."""
    blob = _STAGED.get((os.path.normcase(str(root.resolve())), waiting.path_key(path)))
    if blob is None:
        return False
    try:
        exe, _folder = git.repository(root)
        code, out, _said = git._in(root, exe, "rev-parse", "-q", "--verify", f":{path}")
    except git.Refused:
        return False
    return code == 0 and out.decode("ascii", "replace").strip() == blob
