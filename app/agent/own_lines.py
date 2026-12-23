"""Whose each uncommitted line of a file is, told from KOLONİ's record of the chat's writes alone
(`own_stage`: the git tool's stage with `own`). No git, no clock, no history: lists of lines in,
lines out.

The record holds the file's text before and after each write of the chat's. What changed between
one write's after and the next one's before is someone else's save. Laid over one another
(`_woven`) those texts give every line the file has had since, in one order: who put it there, who
took it out. git's copy is then read on them (`_readings`): a line it holds is committed, whoever
committed it, when and with what command. What is left is what is uncommitted now: the chat's own
part of it goes on git's copy (`_built`), everyone else's stays out. Where lines repeat that reads
more than one way: each is built, and where they give different texts nothing is (`own`)."""

import functools
import time
from collections import Counter
from contextvars import ContextVar

MINE, OTHERS = "mine", "others"
MOST_LINES = 4000
MOST_CELLS = 400_000  # (of a table over a stretch with no line that stands once in both, `_paired`)
UNTIL: ContextVar[float] = ContextVar("own_lines_until", default=float("inf"))

WHY_OVERLAP = (
    "a change of yours touches lines that changes KOLONİ has no record of you making changed too "
    "(near line {n})"
)
WHY_PLACE = (
    "which of its lines git holds already, or where a change of yours goes in what git holds, "
    "cannot be told: the lines there repeat, and changes KOLONİ has no record of you making stand "
    "beside them (near line {n})"
)
WHY_AGAIN = (
    "lines you wrote there were changed again after you wrote them, by changes KOLONİ has no "
    "record of you making (near line {n})"
)
WHY_BACK = (
    "lines you took out there stand there again: changes KOLONİ has no record of you making, saved "
    "after you took them out, hold them (near line {n})"
)
WHY_MOVED_PAST = (
    "a change of yours moved lines there that KOLONİ has no record of you writing (lines moved "
    "past others' lines can read so; near line {n})"
)
WHY_TAKEN = (
    "which lines a change of yours took out cannot be told: it took out lines git holds together "
    "with lines that changes KOLONİ has no record of you making put there (near line {n})"
)
WHY_MANY = (
    "too many of its lines repeat, or differ from what git holds, to tell whose lines are whose"
)
WHY_SLOW = (
    "telling whose lines are whose would take too long in a file with this many changes and "
    "repeated lines"
)


class Unclear(Exception):
    """Why whose lines are whose cannot be told (`WHY_*`)."""


class Aside(Unclear):
    """A reading of repeated lines that gives a change of the chat's no place: another may."""


def in_time() -> None:
    """Unclear where the look is past its time (`UNTIL`; none: no bound)."""
    if time.monotonic() > UNTIL.get():
        raise Unclear(WHY_SLOW)


class Line:
    """A line the file has had: its text, who put it there and at which step (-1: there before the
    chat's first write); `gone`: who took it out (None: it stands), at which step (`died`); `run`:
    the lines put there with it, `over`: those they took the place of; `cut`: those taken out with
    it; `above` and `below`: the lines with any text it was put between; `at`: its line in git's
    copy (None: git does not hold it)."""

    __slots__ = ("above", "at", "below", "born", "by", "cut", "died", "gone", "over", "run", "text")

    def __init__(self, text: str, by: str, born: int):
        self.text, self.by, self.born = text, by, born
        self.gone: str | None = None
        self.died = float("inf")
        self.run: list[Line] = []
        self.over: list[Line] = []
        self.cut: list[Line] = []
        self.above: Line | None = None
        self.below: Line | None = None
        self.at: int | None = None


Step = tuple[list[str], str]  # (the file's lines, whose change made them so)
Reading = tuple[list[Line], list[int | None]]  # (the lines the file has had, git's line of each)


def own(
    was: list[str], there: list[str], writes: list[tuple], beside: list[int] | None = None
) -> list[str] | str:
    """git's lines `was` with what of the chat's own `writes` they do not hold yet - each (its
    lines before, after: None, a text that is not kept; and a third, why, where it cannot be used:
    only where git holds it all is the file built) -, the folder's lines now `there`; or why not.
    In `beside`, near which line more than one reading of repeated lines was left, all giving this
    text but for blank lines."""
    if not writes:
        return was
    steps: list[Step] = []
    others = OTHERS  # (whose what changed up to the next text is)
    for before, after, *why in writes:
        mine = why[0] if why and why[0] else MINE
        if before is None or after is None:
            steps, others = steps or [(was, OTHERS)], mine
        else:
            steps, others = [*steps, (before, others), (after, mine)], OTHERS
    try:
        made = _own(was, [*steps, (there, others)], beside)
    except Unclear as why:
        return str(why)
    # (a last line with no end of its own, others' line after it: not a text of these lines)
    whole = "".join(made).splitlines(keepends=True) == made
    return made if whole else WHY_PLACE.format(n=len(made))


def _own(was: list[str], steps: list[Step], beside: list[int] | None) -> list[str]:
    # (git's copy is a text the file had: what came before that is no question any more)
    since = [n for n, (text, _who) in enumerate(steps) if text == was]
    woven = _weaves(steps[since[-1] if since else 0 :])
    made, chosen, doubt, near = [], False, None, []
    for late in (False, True):  # (git's copy read from either end of lines that repeat)
        built = []
        whole, rest = _readings(was, woven, late) if not since else (_known(woven), False)
        chosen = chosen or rest
        for reading in whole:
            try:
                built.append(_built(was, reading, near))
            except Aside as why:
                doubt = why
        if not built and doubt is not None:
            raise doubt
        made += built
    kept: set[tuple[str, int]] = set()
    for text, _who in steps if len(made) > 1 else []:
        in_time()
        kept |= _blanks(text)
    best = min(made, key=lambda one: (one != was, len(_blanks(one) - kept), len(one)))
    there = steps[-1][0]
    for one in made:
        if _full(one) != _full(best):
            raise Unclear(WHY_PLACE.format(n=_first_off(one, best)))
    if chosen and not _between(was, best, there):
        raise Unclear(WHY_PLACE.format(n=_first_off(best, there)))
    near += [_first_off(one, best) for one in made if one != best]
    if beside is not None and (near or doubt is not None):
        beside.append(near[0] if near else 1)
    return best


def _between(was: list[str], own: list[str], there: list[str]) -> bool:
    """Whether what is staged and what stays are together no more than what is uncommitted: nothing
    is taken out or put in that the rest would have to undo (blank lines aside)."""

    def apart(one: list[str], other: list[str]) -> int:
        pairs = _paired(one, other, [False] * len(other), [0] * len(other), 0, False)
        return len(one) + len(other) - 2 * len(pairs)

    was, own, there = _full(was), _full(own), _full(there)
    return apart(was, own) + apart(own, there) <= apart(was, there)


def _full(lines: list[str]) -> list[str]:
    """The lines that hold any text."""
    return [one for one in lines if one.strip()]


def _first_off(one: list[str], other: list[str]) -> int:
    """The first line (1-based) where two lists of lines differ."""
    pairs = enumerate(zip(one, other, strict=False))
    return next((n + 1 for n, (a, b) in pairs if a != b), min(len(one), len(other)) + 1)


def _blanks(lines: list[str]) -> set[tuple[str, int]]:
    """Each line that holds text with how many blank ones stand above it (whose a blank line beside
    another is, is often no fact: the reading is taken that keeps most as the file has had them)."""
    found, n = set(), 0
    for line in lines:
        if line.strip():
            found.add((line, n))
        n = 0 if line.strip() else n + 1
    return found


# --- The lines the file has had ------------------------------------------------------------------


def _weaves(steps: list[Step]) -> list[list[Line]]:
    """`_woven` each way a change of repeated lines reads, no two alike."""
    found = {}
    for late in (False, True):
        for first in (False, True):
            lines = _woven(steps, late, first)
            found.setdefault(tuple((x.text, x.by, x.born, x.gone, x.died) for x in lines), lines)
    return [*found.values()]


def _woven(steps: list[Step], late: bool, first: bool) -> list[Line]:
    """Every line of `steps`' texts, in one order that each text's lines keep. Lines put where none
    was taken out go before the line below them - or, `first`, right after the one above: lines
    taken out earlier can lie between."""
    lines = [Line(text, OTHERS, -1) for text in steps[0][0]]
    for step, (now, who) in enumerate(steps[1:]):
        standing = [x for x in lines if x.gone is None]
        old = [x.text for x in standing]
        if old == now:
            continue
        put: dict[int, list[Line]] = {}  # (by the index in `standing` they go after)
        for i1, i2, j1, j2 in _changes(old, now, late):
            taken = standing[i1:i2]
            new = [Line(text, who, step) for text in now[j1:j2]]
            above = next((x for x in reversed(standing[:i1]) if x.text.strip()), None)
            below = next((x for x in standing[i2:] if x.text.strip()), None)
            for x in taken:
                x.gone, x.died, x.cut = who, step, taken
            for x in new:
                x.run, x.over, x.above, x.below = new, taken, above, below
            put[i2 - 1 if taken or first else -2 - i2] = new
        lines = _with(lines, standing, put)
        if len(lines) > 5 * MOST_LINES:
            raise Unclear(WHY_MANY)
    return lines


def _with(lines: list[Line], standing: list[Line], put: dict[int, list[Line]]) -> list[Line]:
    """`lines` with each run of `put` in its place: right after line k of `standing` (k; -1: first
    of all) or right before it (-2 - k)."""
    out = [*put.get(-1, [])]
    at = {id(x): k for k, x in enumerate(standing)}
    for x in lines:
        k = at.get(id(x))
        out += put.get(-2 - k, []) if k is not None else []
        out.append(x)
        out += put.get(k, []) if k is not None else []
    return out + put.get(-2 - len(standing), [])


def _changes(old: list[str], new: list[str], late: bool) -> list[tuple[int, int, int, int]]:
    """The changed parts from `old` to `new`: (start, end) in `old`, (start, end) in `new`."""
    pairs = _paired(old, new, [False] * len(new), [0] * len(new), 1, late)
    out, i, j = [], 0, 0
    for x, y in [*sorted(pairs.items()), (len(old), len(new))]:
        if (x, y) != (i, j):
            out.append((i, x, j, y))
        i, j = x + 1, y + 1
    return out


# shortcut: a commit of half a change (lines picked one by one in an editor, cut where equal lines
# follow) can read as the whole of it, the rest as the user's: it then stays unstaged. Telling the
# two apart refuses one stage in forty where nothing is left; worth it if such commits turn up.


# --- git's copy, read on them --------------------------------------------------------------------


def _known(woven: list[list[Line]]) -> list[Reading]:
    """The readings where git's copy is the first text of the woven: each line of it is known."""
    found = []
    for lines in woven:
        n = iter(range(len(lines)))
        found.append((lines, [next(n) if x.born < 0 else None for x in lines]))
    return found


def _readings(was: list[str], woven: list[list[Line]], late: bool) -> tuple[list[Reading], bool]:
    """The ways git's copy reads on the lines the file has had, each as (the lines, the line of
    git's each is), with as many of its lines as can be and no change of the chat's held only in
    part (as a commit leaves them: `_in_part`); and whether any was left out for that."""
    found = []
    for lines in woven:
        texts = [x.text for x in lines]
        # (a line taken out, or put in another's place, does not part the lines beside it)
        free = [x.gone is not None or bool(x.over) for x in lines]
        stands = [int(x.gone is None) for x in lines]
        before = [n + 4096 * (x.born < 0) for n, x in zip(stands, lines, strict=True)]
        for worth, together in ((stands, 1024), (before, 1024), ([0] * len(lines), 0)):
            held: list[int | None] = [None] * len(lines)
            for i, j in _paired(was, texts, free, worth, together, late).items():
                held[j] = i
            if not any(one[1] is lines and one[2] == held for one in found):
                found.append((len(lines) - held.count(None), lines, held))
    most = max(count for count, _lines, _held in found)
    ways = [(lines, held) for count, lines, held in found if count == most]
    whole = [one for one in ways if not _in_part(one)]
    if not whole:
        lines = _held(ways[0])
        its = (x for x in lines if x.at is None and MINE in (x.by, x.gone))
        raise Unclear(WHY_PLACE.format(n=_near(lines)(next(its, lines[0]))))
    return whole, len(whole) < len(ways)


def _held(reading: Reading) -> list[Line]:
    """The lines of a reading, each knowing its line in git's copy."""
    lines, held = reading
    for line, at in zip(lines, held, strict=True):
        line.at = at
    return lines


def _in_part(reading: Reading) -> bool:
    """Whether git's copy would hold only a part of a change of the chat's: one of the lines it put
    there or took out, and not another that stood there whenever the first did, nor what took its
    place. (Blank lines tell nothing.)"""
    lines = _held(reading)
    # (each run once, by its first line; and the run that took a line's place)
    runs = {id(x.run): x.run for x in lines if x.run}
    after = {id(old): run for run in runs.values() for old in run[0].over}

    late = sorted((x for x in lines if x.text.strip()), key=lambda x: -x.born)

    @functools.cache
    def lost(till: float) -> set[int]:
        """The lines git lacks, holding a line of their run that stood till step `till`: those that
        stood as long, or whose place lines took that are all lost (the later ones looked at first:
        a line's place is taken by later lines)."""
        in_time()
        found: set[int] = set()
        for x in late:
            took = after.get(id(x)) if x.at is None and x.died < till else None
            if x.at is None and (x.died >= till or took and all(id(y) in found for y in took)):
                found.add(id(x))
        return found

    def is_part(run: list[Line]) -> bool:
        some = [x for x in run if x.at is not None and x.text.strip()]
        if not some:
            return False
        till = min(x.died for x in some)
        over = any(x.at is not None and x.text.strip() for x in run[0].over)
        return over or any(id(x) in lost(till) for x in run)

    def is_half(cut: list[Line]) -> bool:
        born = [x.born for x in cut if x.at is not None and x.text.strip()]
        without = [x.born for x in cut if x.at is None and x.text.strip()]
        return bool(born and without) and min(without) <= max(born)

    cuts = {id(x.cut): x.cut for x in lines if x.gone == MINE}
    return any(is_part(run) for run in runs.values() if run[0].by != OTHERS) or any(
        map(is_half, cuts.values())
    )


# --- What is uncommitted, and whose --------------------------------------------------------------


def _built(was: list[str], reading: Reading, beside: list[int]) -> list[str]:
    """git's copy `was` with the chat's own uncommitted changes, by one reading of it (`Line.at`).
    Unclear where one of them stands on others'; in `beside`, where one stands beside lines others
    took out (before or after them: a reading)."""
    lines = _held(reading)
    near = _near(lines)
    _whole(was, lines, near)
    _not_back(lines, near)
    _not_over(lines, near)
    under = _under(lines)
    out: list[str] = []
    at, gap, last = 0, [], None
    for line in [*lines, None]:
        if line is not None and line.at is None:
            gap.append(line)
            continue
        in_time()
        end = len(was) if line is None or line.at is None else line.at
        loose = was[at:end]  # (lines of git's the record never saw: others took them out before it)
        mine = [x for x in gap if x.gone is None and x.by == MINE]
        _own_alone(gap, mine, under, near)
        if loose:
            around = [x for x in (last, *gap, line) if x is not None]
            _not_across(around, near)
            _not_parted(around, near)
        put = [x.text for x in mine]
        if put and loose:
            beside.append(near(mine[0]))
        if not put or not loose:
            out += loose + put
        elif last is not None and gap[: len(mine)] == mine:  # (right after git's)
            out += put + loose
        elif line is not None and gap[-len(mine) :] == mine:
            out += loose + put
        else:
            raise Aside(WHY_OVERLAP.format(n=near(mine[0])))
        if line is not None:
            out += [] if line.gone == MINE else [line.text]
            at, gap, last = end + 1, [], line
    return out


def _near(lines: list[Line]):
    """The line of the folder's file (1-based) a line stands at, or where it was taken out."""
    place, n = {}, 1
    for x in lines:
        place[id(x)] = n
        n += x.gone is None
    return lambda line: place[id(line)]


def _whole(was: list[str], lines: list[Line], near) -> None:
    """Unclear where a change that cannot be used is not in git's copy whole (its own word why),
    where a write of the chat's moved a line of others' (or the other way round), or where a line of
    git's copy read as one the file never had is one of these lines all the same, elsewhere."""
    for x in lines:
        by = x.by if x.gone is None and x.at is None else x.gone if x.at is not None else None
        if by not in (None, MINE, OTHERS) and x.text.strip():
            raise Unclear(by)
    new = [x for x in lines if x.at is None and x.text.strip()]
    moved = {(x.text, x.died, x.gone) for x in new if x.by != x.gone}
    for x in new:
        if x.gone is None and (x.text, x.born, x.by) in moved:
            why = WHY_MOVED_PAST if x.by == MINE else WHY_AGAIN
            raise Unclear(why.format(n=near(x)))
    held = {x.at for x in lines}
    lost = Counter(text for n, text in enumerate(was) if n not in held)
    now, git = Counter(x.text for x in lines if x.gone is None), Counter(was)
    for x in new:
        # (its own line too, where it stands once in each: put in, git would hold it twice)
        once = lost[x.text] == now[x.text] == git[x.text] == 1
        if x.text in lost and (x.gone is not None or x.by != MINE or once):
            raise Unclear(WHY_PLACE.format(n=near(x)))


def _not_back(lines: list[Line], near) -> None:
    """Unclear where lines of git's the chat took out stand there again, others having put them
    back: to take them out is no change that is uncommitted now."""
    cut: list[Line] = []
    back: list[str] = []
    for line in [*lines, None]:
        if line is None or line.gone is None and line.at is not None:
            texts = [x.text for x in cut]
            starts = range(len(back) - len(cut) + 1) if cut else ()
            if any(back[at : at + len(cut)] == texts for at in starts):
                raise Unclear(WHY_BACK.format(n=near(cut[0])))
            cut, back = [], []
        elif line.text.strip() and line.at is not None and line.gone == MINE:
            cut.append(line)
        elif line.text.strip() and line.gone is None and line.by != MINE:
            back.append(line.text)


def _under(lines: list[Line]) -> dict[int, tuple[bool, bool]]:
    """Of each line's `over` (by its id): whether, through the chat's own uncommitted lines before
    it, it took the place of others' uncommitted lines, and of lines git holds."""
    found: dict[int, tuple[bool, bool]] = {}
    for x in sorted(lines, key=lambda x: x.born):  # (what a line is over was there before it)
        if id(x.over) in found:
            continue
        in_time()
        theirs = gits = False
        for one in x.over:
            if one.at is None and one.by == MINE:
                deeper = found[id(one.over)]
            else:
                deeper = one.at is None, one.at is not None and bool(one.text.strip())
            theirs, gits = theirs or deeper[0], gits or deeper[1]
        found[id(x.over)] = theirs, gits
    return found


def _own_alone(
    gap: list[Line], mine: list[Line], under: dict[int, tuple[bool, bool]], near
) -> None:
    """Unclear where a change of the chat's among `gap` (lines git does not hold, side by side) does
    not stand by itself: others changed its lines after, it was put over others' uncommitted lines,
    or inside them (not in the place of a line git holds: it goes there)."""
    standing = {x.born for x in gap if x.gone is None}
    first = min((x.born for x in mine if x.text.strip()), default=float("inf"))
    for x in gap:
        again = x.by == MINE and x.gone not in (None, MINE) and x.text.strip()
        # (its lines written after that are written on it; git's line it took the place of would be
        # taken out alone)
        if again and (first < x.died or x.died in standing or under[id(x.over)][1]):
            raise Unclear(WHY_AGAIN.format(n=near(x)))
    for x in mine:
        theirs, gits = under[id(x.over)]
        if theirs:
            raise Unclear(WHY_OVERLAP.format(n=near(x)))
        sides = [one for one in (x.above, x.below) if one and one.at is None and one.by != MINE]
        if len(sides) == 2 and not gits:
            raise Aside(WHY_OVERLAP.format(n=near(x)))


def _not_across(lines: list[Line], near) -> None:
    """Unclear where a change of the chat's took out, in one, lines git holds and others' beside a
    line others took out."""
    for cut in {id(x.cut): x.cut for x in lines if x.gone == MINE}.values():
        gits = next((x for x in cut if x.at is not None), None)
        if gits and any(x.at is None and x.by != MINE for x in cut):
            raise Unclear(WHY_TAKEN.format(n=near(gits)))


def _not_over(lines: list[Line], near) -> None:
    """Unclear where a change of the chat's took out lines git holds together with what others had
    put in the place of the lines between: git's copy would keep those alone (half a function)."""
    for cut in {id(x.cut): x.cut for x in lines if x.gone == MINE}.values():
        gits = next((x for x in cut if x.at is not None and x.text.strip()), None)
        theirs = (x for x in cut if x.at is None and x.by != MINE and x.text.strip())
        over = {id(x.over): x.over for x in theirs}.values() if gits else ()
        if gits and any(z.at is not None and z.text.strip() for one in over for z in one):
            raise Unclear(WHY_TAKEN.format(n=near(gits)))


def _not_parted(lines: list[Line], near) -> None:
    """Unclear where git's copy, beside lines the record never saw, would hold only a part of what
    the chat put there: more likely lines of theirs that only read like its own."""
    for whole in {id(x.run): x.run for x in lines if x.by == MINE}.values():
        run = [x for x in whole if x.gone is None]
        if any(x.at is None for x in run) and any(x.at is not None for x in run):
            raise Unclear(WHY_PLACE.format(n=near(run[0])))


# --- Lines paired --------------------------------------------------------------------------------


def _paired(
    one: list[str], other: list[str], free: list[bool], worth: list[int], together: int, late: bool
) -> dict[int, int]:
    """Each line of `one` with its line of `other`, in order: as many as can be; of those, by the
    most `worth` (of each line of `other`) and pairs side by side (`together` each - lines of
    `other` that are `free` do not part two); of those still equal, the first ones - `late`: the
    last. Lines that stand once in both and cross no other such pair are paired first, the rest
    between."""
    pairs: dict[int, int] = {}
    i = j = 0
    for x, y in [*_once(one, other), (len(one), len(other))]:
        in_time()
        end = x < len(one)
        table = one[i : x + end], other[j : y + end], free[j : y + end], worth[j : y + end]
        for a, b in _tabled(*table, together, late, not i + j or i - 1 in pairs).items():
            pairs[i + a] = j + b
        i, j = x + 1, y + 1
    return pairs


def _once(one: list[str], other: list[str]) -> list[tuple[int, int]]:
    """The lines that stand once in both, as (index, index), but for any that cross another."""
    here, there = Counter(one), Counter(other)
    at = {line: n for n, line in enumerate(other)}
    pairs = [(n, at[x]) for n, x in enumerate(one) if here[x] == 1 and there[x] == 1]
    least, after = len(other), []
    for _n, y in reversed(pairs):
        after.append(least)
        least = min(least, y)
    most, out = -1, []
    for (n, y), low in zip(pairs, reversed(after), strict=True):
        if most < y < low:
            out.append((n, y))
        most = max(most, y)
    return out


def _tabled(
    one: list[str],
    other: list[str],
    free: list[bool],
    worth: list[int],
    together: int,
    late: bool,
    joined: bool,
) -> dict[int, int]:
    """`_paired` of a stretch, by a table of the best from each two lines on - with the two lines
    before them paired (`beside`), or not (`apart`); `joined`: whether those before the stretch
    are."""
    n, m = len(one), len(other)
    if one == other and not any(free):
        return {k: k for k in range(n)}
    if n * m > MOST_CELLS:
        raise Unclear(WHY_MANY)
    pair = 1 << 32
    apart = [[0] * (m + 1) for _ in range(n + 1)]
    beside = [[0] * (m + 1) for _ in range(n + 1)]
    beside[n][m] = together  # (the ends stand side by side too)
    for j in range(m - 1, -1, -1):
        beside[n][j] = beside[n][j + 1] if free[j] else 0
    for i in range(n - 1, -1, -1):
        if i % 32 == 0:
            in_time()
        line, row, near = one[i], apart[i], beside[i]
        below, nearer = apart[i + 1], beside[i + 1]
        for j in range(m - 1, -1, -1):
            best = max(below[j], row[j + 1])
            close = max(below[j], near[j + 1] if free[j] else row[j + 1])
            if line == other[j]:
                taken = nearer[j + 1] + pair + worth[j]
                best, close = max(best, taken), max(close, taken + together)
            row[j], near[j] = best, close
    return _traced(one, other, free, worth, together, late, joined, apart, beside)


def _traced(
    one, other, free, worth, together: int, late: bool, joined: bool, apart, beside
) -> dict[int, int]:
    """The pairs `_tabled`'s tables are of, from the first line on."""
    pairs, i, j = {}, 0, 0
    while i < len(one) and j < len(other):
        best = (beside if joined else apart)[i][j]
        stays = joined and free[j]
        past = (beside if stays else apart)[i][j + 1] == best
        taken = beside[i + 1][j + 1] + (1 << 32) + worth[j] + together * joined
        takes = one[i] == other[j] and taken == best
        if takes and not (late and (past or apart[i + 1][j] == best)):
            pairs[i] = j
            i, j, joined = i + 1, j + 1, True
        elif past:
            j, joined = j + 1, stays
        else:
            i, joined = i + 1, False
    return pairs
