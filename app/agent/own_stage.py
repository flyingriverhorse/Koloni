"""The git tool's stage of only the chat Orchestrator's own changes of a file (`stage` with `own`,
G114): live, a cheap model asked to commit only its own lines of a file that held the user's
unfinished block too wrote a patch by hand twice ("corrupt patch at line 17"), and the job stayed
half done. KOLONİ has what that takes - the text of each of its writes (`FileChange`) - so it builds
the content itself, mechanically: the file as the index holds it with the chat's own writes since
then replayed on it (`_applied`: each changed run of lines where it stands there unchanged), and
writes that to the index alone (`git hash-object`, `git update-index`: exact bytes on stdin, no
shell, none of the repository's hooks or filters). The file in the folder is not touched: the
rest of its changes stays there, uncommitted.

Where it cannot be done exactly it guesses nothing: the file is left as it was and why is said in
one sentence (`WHY_*`) - the old way (a patch by a command, or asking the user) stands for it.
"""

import bisect
import difflib
import itertools
import os
import re
from pathlib import Path

from app import git
from app.agent import waiting
from app.workspace import copies, sha256_text

MOST = 2**20  # (a write's text is kept up to 1 MiB: a bigger file is never built)
# (the replay's time grows with the square of a file's lines: measured on this project's machine, a
# write's build and check of a 4000-line file took 0.8 s - 2.4 s where nearly every line repeats)
MOST_LINES = 4000
MOST_TRIES = 5000  # (other pairings read for one change: past that it has no one place)
MOST_OFF = 500  # (lines that differ between two texts `_fewest` pairs: its time and memory grow so)
# Why a file's own changes were not staged alone - after "{path}: nothing of it was staged - ".
WHY_STAGED = "it is staged already: unstage it first (the git tool), then stage your own changes"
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
WHY_AGAIN = (
    "lines you wrote there were changed again after you wrote them, by changes KOLONİ has no "
    "record of you making (near line {n})"
)
WHY_MANY = (
    f"over {MOST_OFF} of its lines differ from what git holds: too many to tell whose lines are "
    "whose"
)
WHY_NONE = "no change of yours is left in it beyond what git holds already"
# What the tool says of each file (`staged`).
OWN_STAGED = (
    "Staged your own changes in {path} ({n} changed part{s}); the rest stays uncommitted in the "
    "file: {rest} (git diff -- {path} shows it)."
)
OWN_WHOLE = "Staged your own changes in {path} ({n} changed part{s}): the whole of its change."
NOT_STAGED = "{path}: nothing of it was staged - {why}."
OTHER_WAY = (
    " To commit only your own lines, stage a patch of them with a command (git apply --cached - "
    "the user is asked about a patch), or ask the user."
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


def whole(factory, cid: str | None, root: Path, paths: list[str]) -> list[str]:
    """Of `paths`, those whose change is wholly the chat's own writes (`waiting.whose`): `staged`
    stages them whole - not one where a write since HEAD was recorded by watching a CLI at work
    (`WHY_WATCHED`: it can hold the user's own save; `built` says so). Blocking: it reads git."""
    writes = waiting.own_writes(factory, cid)
    return [
        path
        for path in paths
        if waiting.whose(root, path, writes.get(waiting.path_key(path))) == "yours"
        and _since(root, path, waiting.own_texts(factory, cid, path)) != WHY_WATCHED
    ]


def staged(
    factory,
    cid: str | None,
    root: Path,
    paths: list[str],
    filters: list[str],
    no_hooks: Path,
    mine: list[str] | None = None,
) -> tuple[str, list[str]]:
    """The git tool's stage with `own`, of `paths` (as `git.sorted_to_stage` took them): a file
    whose change is wholly the chat's own writes (`mine`, else `whole`'s) staged whole, as a plain
    stage does (with `filters`, the ones asked about); one that holds others' changes too, its own
    alone (`built`, `put`) - or why not, and the old way for it; one the chat never wrote, nothing.
    What was done, a line a file; and those `git.stage` left out as it ran (a secret's link then).
    Blocking: it reads and writes git's index."""
    writes = waiting.own_writes(factory, cid)
    seen = git.state(root)
    if seen is None:
        raise git.Refused(git.NO_ANSWER_HERE)
    said, later = [], []
    mine = whole(factory, cid, root, paths) if mine is None else mine
    if mine:
        later = git.stage(root, mine, no_hooks=no_hooks, filters=filters)
        taken = [path for path in mine if path not in later]
        said.append(f"Staged {len(taken)}: {', '.join(taken)}" if taken else "")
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
            said.append(not_staged(path, made))
            continue
        content, mode, words = made
        put(root, path, content, mode, no_hooks)
        said.append(words)
    return "\n".join(one for one in said if one), later


def not_staged(path: str, why: str) -> str:
    """`NOT_STAGED` of a file, with the way to its own lines left (`OTHER_WAY`) - none where there
    is none to stage that way: staged already (unstage, then stage with own), nothing of its own
    left, not in the folder, a link there."""
    done = why in (WHY_STAGED, WHY_NONE, WHY_GONE, WHY_FOLDER_LINK)
    return NOT_STAGED.format(path=path, why=why) + ("" if done else OTHER_WAY)


class Unclear(Exception):
    """A change that cannot be put on the lines it is given exactly: near which line."""

    def __init__(self, line: int):
        super().__init__(line)
        self.line = line


class Many(Unclear):
    """Too many lines differ to pair them (`MOST_OFF`)."""


def _applied(
    target: list[str], before: list[str], after: list[str], sure: bool = True
) -> list[str]:
    """`after`'s change from `before` put on `target` (lists of lines): each changed run of
    `before` replaced where it stands in `target` unchanged; one inserted goes beside the line it
    followed or the one it came before, whichever `target` still holds unchanged; one `target`
    holds already as `after` has it is left. Unclear (near a line of `after`) where `target` changed
    that run otherwise, or nothing tells where it goes - and, `sure`, where the lines `before` and
    `target` share pair otherwise too (`_pairings`, `_Pairs`) and it lands elsewhere then. Where
    the change itself reads otherwise too (`_readings`: lines that repeat), each reading that has
    one place must give the same lines."""
    if target == before:
        return list(after)
    pairs = [_Pairs(one, before, target) for one in _pairings(before, target, sure)]
    done: list[str] | None = None
    why = None
    for changes in _readings(before, after, sure):
        try:
            one = _put(target, before, after, changes, pairs[0].at, pairs if sure else [])
        except Many:
            raise
        except Unclear as unclear:  # (read so, it has no one place: another reading may)
            why = why or unclear
            continue
        if done is not None and one != done:
            raise Unclear(_first_off(one, done))
        done = one
    if done is None:
        raise why or Unclear(1)
    return done


def _put(target, before, after, changes, at: dict[int, int], pairs: list) -> list[str]:
    """`_applied` of one reading of the change (`changes`: (i1, i2, j1, j2) of `before`, `after`):
    each part where `at` puts it, checked against `pairs`."""
    edits: list[tuple[int, int, list[str]]] = []
    for i1, i2, j1, j2 in changes:
        lines = after[j1:j2]
        place = _place(at.get, len(before), target, i1, i2, lines)
        # (the same lines paired as another diff pairs them, or with a run on no record moved over
        # lines equal to it: where it lands then too, or it has no one place - nor where there are
        # more such pairings than are read)
        others = itertools.chain.from_iterable(
            itertools.chain((one.at.get,), one.others(i1, i2)) for one in pairs
        )
        if place is None or any(
            n >= MOST_TRIES or _place(get, len(before), target, i1, i2, lines) != place
            for n, get in enumerate(others)
        ):
            raise Unclear(j1 + 1)
        if place is not True:
            edits.append((*place, lines))
    done = list(target)
    for (start, end, _lines), later in zip(edits, [one[0] for one in edits[1:]], strict=False):
        if end > later:  # (two runs on one place: never guessed in what order)
            raise Unclear(start + 1)
    for start, end, lines in reversed(edits):
        done[start:end] = lines
    return done


def _readings(before: list[str], after: list[str], sure: bool):
    """The ways the change from `before` to `after` reads, as (i1, i2, j1, j2) of each changed
    part: `difflib`'s - and, `sure`, the fewest lines changed read from each end (where lines
    repeat, which of them it changed is no fact either).
    shortcut: past `MOST_OFF` changed lines only `difflib`'s - read the others in parts if a big
    rewrite beside equal lines is seen to slip."""
    yield [
        (i1, i2, j1, j2)
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, before, after, autojunk=False
        ).get_opcodes()
        if tag != "equal"
    ]
    if not sure:
        return
    n, m = len(before), len(after)
    try:
        ways = [_fewest(before, after), _turned(_fewest(before[::-1], after[::-1]), n, m)]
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


def _pairings(before: list[str], target: list[str], sure: bool = True) -> list[dict[int, int]]:
    """How diffs pair `before`'s lines with `target`'s (line -> line), `difflib`'s first (the
    longest run first), then the fewest lines changed, read from the start and from the end, each
    side first - where lines repeat, each may pair them otherwise: which lines are the user's is
    then no fact. Only `difflib`'s where not `sure`.
    shortcut: two such pairings of as many lines that cross (rare: lines that repeat, both edits
    beside them) are not all read - read every shortest one (an n x m table) if one is seen to
    slip."""
    if not sure:
        return [_paired(before, target)]
    n, m = len(before), len(target)
    back = [before[::-1], target[::-1]]

    def swapped(way: dict[int, int]) -> dict[int, int]:
        return {i: j for j, i in way.items()}

    return [
        _paired(before, target),
        _fewest(before, target),
        _turned(_fewest(*back), n, m),
        swapped(_fewest(target, before)),
        _turned(swapped(_fewest(*back[::-1])), n, m),
    ]


def _paired(before: list[str], target: list[str]) -> dict[int, int]:
    """Each line of `before` a diff pairs with one of `target`: its index there."""
    at: dict[int, int] = {}
    for i, j, n in difflib.SequenceMatcher(
        None, before, target, autojunk=False
    ).get_matching_blocks():
        at.update((i + k, j + k) for k in range(n))
    return at


def _fewest(a: list[str], b: list[str]) -> dict[int, int]:
    """Each line of `a` paired with one of `b` by the fewest lines added and taken out (Myers'
    diff: `difflib` pairs the longest run first, which is not always so); `Many` past `MOST_OFF`
    lines that differ."""
    n, m, v, seen = len(a), len(b), {1: 0}, []
    for d in range(n + m + 1):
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


class _Pairs:
    """The other ways a diff may pair `before`'s lines with `target`'s near a change (`at`): beside
    a run of lines on one side with no pair on the other (the user's block, lines the user took
    out), the paired lines next to it taken by lines of the run equal to them - the user's `}`
    paired where the `}` above it was, the chat's line under it then inside the user's block."""

    def __init__(self, at: dict[int, int], before: list[str], target: list[str]):
        self.at, self.before, self.target = at, before, target
        self.back = {j: i for i, j in at.items()}
        self.runs = _runs([i not in at for i in range(len(before))])  # (`before`'s lines)
        self.gaps = _runs([j not in self.back for j in range(len(target))])  # (`target`'s)

    def others(self, i1: int, i2: int):
        """A getter of each other pairing that moves a run near `before[i1:i2]`."""
        at, before = self.at, self.before
        for s, e in _near(self.runs, i1 - 1, i2):
            for i, k in _moves(before, at.__contains__, s, e):
                yield _moved(at, s, e, i, k)
        # (in `target`: around the lines the change's neighbours stand on there)
        held = [one for i in range(i1 - 1, i2 + 1) if (one := at.get(i)) is not None]
        if held:
            for p, q in _near(self.gaps, min(held), max(held) + 1):
                for i, k in _moves(self.target, self.back.__contains__, p, q):
                    yield _shifted(at, p, q, i, k)


def _runs(off: list[bool]) -> list[tuple[int, int]]:
    """The runs (start, end) of True in `off`."""
    runs, start = [], None
    for i, one in enumerate([*off, False]):
        if one and start is None:
            start = i
        elif not one and start is not None:
            runs.append((start, i))
            start = None
    return runs


def _near(runs: list[tuple[int, int]], lo: int, hi: int) -> list[tuple[int, int]]:
    """Of `runs` (in order, apart), those on lines `lo`..`hi`, the last one before them and the
    first one after: no other moves over them without passing one of these."""
    first = bisect.bisect_right(runs, lo, key=lambda run: run[1]) - 1
    return runs[max(0, first) : bisect.bisect_right(runs, hi, key=lambda run: run[0]) + 1]


def _moves(lines: list[str], paired, s: int, e: int):
    """The other pairings beside the run `lines[s:e]` (no pair), as (i, k): the k paired lines
    after it taken by the lines from i on that equal them (k > 0; i in the run), or the k paired
    lines before it by the lines up to i (k < 0; i - 1 in the run)."""
    for i in range(s, e):
        k = 0
        while e + k < len(lines) and paired(e + k) and lines[i + k] == lines[e + k]:
            k += 1
            yield i, k
    for i in range(s + 1, e + 1):
        k = 0
        while s - k > 0 and paired(s - k - 1) and lines[i - k - 1] == lines[s - k - 1]:
            k += 1
            yield i, -k


def _moved(at: dict[int, int], s: int, e: int, i: int, k: int):
    """`at` with `_moves`' (i, k) of `before`'s run `s:e`."""
    if k > 0:  # (lines i..i+k take the pairs of e..e+k; the rest of s..e+k has none)
        return lambda x: at[e + x - i] if i <= x < i + k else None if s <= x < e + k else at.get(x)
    # (lines i-k..i take the pairs of s-k..s; the rest of s-k..e has none)
    return lambda x: at[s - i + x] if i + k <= x < i else None if s + k <= x < e else at.get(x)


def _shifted(at: dict[int, int], p: int, q: int, i: int, k: int):
    """`at` with `_moves`' (i, k) of `target`'s run `p:q`: what was paired with the lines taken
    is paired with the lines that took them."""

    def get(x: int) -> int | None:
        j = at.get(x)
        if j is not None and k > 0 and q <= j < q + k:
            return j - q + i
        if j is not None and k < 0 and p + k <= j < p:
            return j - p + i
        return j

    return get


def _within(gap: list[str], lines: list[str]) -> bool:
    """Whether `lines` stand in `gap`, one after the other (none: always)."""
    n = len(lines)
    return any(gap[at : at + n] == lines for at in range(len(gap) - n + 1)) if n else True


def _parts(was: list[str], now: list[str]) -> list[tuple[int, int]]:
    """The changed parts from `was` to `now`: each as the lines of `now` it spans (1-based, end
    included; (n, n - 1) for lines taken out after line n)."""
    ops = difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes()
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
    writes = _since(root, path, rows)
    if isinstance(writes, str):
        return writes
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
    target = _own(was, there, lines)
    if isinstance(target, str):
        return target
    if target == was:
        return WHY_NONE
    own, rest = _parts(was, target), _parts(target, there)
    n, s = len(own), "" if len(own) == 1 else "s"
    said = (
        OWN_STAGED.format(path=path, n=n, s=s, rest=_said(rest))
        if rest
        else OWN_WHOLE.format(path=path, n=n, s=s)
    )
    return "".join(target).encode("utf-8"), _mode(entry, root / path), said


def _own(
    was: list[str], there: list[str], writes: list[tuple[list[str], list[str]]]
) -> list[str] | str:
    """The index's lines `was` with the chat's own `writes` (before, after: lines) replayed on it,
    each of its changes checked to stand in the folder's lines `there` unchanged; or why not
    (`WHY_OVERLAP`, `WHY_AGAIN`). No git: lines alone."""
    target = was
    try:
        for before, after in writes:
            target = _applied(target, before, after)
    except Many:
        return WHY_MANY
    except Unclear as unclear:
        return WHY_OVERLAP.format(n=unclear.line)
    # (what it stages must be in the file as it is now: each of its changes there, unchanged)
    try:
        if (again := _applied(there, was, target, sure=False)) != there:
            return WHY_AGAIN.format(n=_first_off(again, there))
    except Unclear as unclear:
        return WHY_AGAIN.format(n=unclear.line)
    return target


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


def _since(root: Path, path: str, rows: list[tuple]) -> list[tuple[str, str]] | str:
    """The chat's own writes of `path` since what HEAD holds of it, as texts (before, after) - those
    before the last that left the file as HEAD has it, or began from that, are in HEAD already; or
    why they cannot be used (`WHY_DIGESTS`, `WHY_DELETED`, `WHY_WATCHED`)."""
    start = waiting.held_as(root, "HEAD", path) or set()
    cut = 0
    for n, (_kind, before_sha, after_sha, *_rest) in enumerate(rows):
        if after_sha in start:
            cut = n + 1
        elif before_sha in start:
            cut = n
    texts = []
    for kind, before_sha, after_sha, before, after, origin in rows[cut:]:
        if kind == "delete":
            return WHY_DELETED
        if origin == "cli":  # (`whose` may say "probably"; this is a claim of exact lines)
            return WHY_WATCHED
        if sha256_text(before) != before_sha or sha256_text(after) != after_sha:
            return WHY_DIGESTS
        texts.append((before or "", after))
    return texts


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
    with git._hookless(no_hooks) as hooks:
        code, out, said = git._fed(
            root,
            exe,
            line,
            *hooks,
            "update-index",
            "-z",
            "--index-info",
            seconds=git.SHORT_SECONDS,
            **off,
        )
    if code != 0:
        raise git.Refused(f"git update-index failed: {git._text(out, said)[-git.TAIL :]}")
    _STAGED[(os.path.normcase(str(root.resolve())), waiting.path_key(path))] = blob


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
