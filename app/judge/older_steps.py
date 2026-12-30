"""What the judge is shown of an agent's older steps (`RiskJudgeMixin._risk_earlier`): beside its
last ones, a few of the same turn that name what the judged line names - in long work a file is
made hours before the line that runs or removes it, and the judge, not shown that, refused an
agent its own trial. A step's text is what an agent wrote: it shows what was done (made, or
fetched, or read), it is no leave."""

import json
import re
from collections.abc import Iterator, Sequence
from itertools import islice
from typing import NamedTuple

from app.judge import risk_judge
from app.shell.commands import _INTERPRETER, _program

# How many older steps are shown at most; the words each begins with.
OLDER = 4
OLDER_STEP = "(an older step that names the same) "
# How far back the turn is looked at, how much of each step's arguments, and how much of one that
# is shown: far more, so that no secret is cut in half - and so not masked - near what is shown.
# shortcut: a file made more than MOST_STEPS steps back, or named past a step's first READ
# characters, is not found; raise them if one is met
MOST_STEPS, READ, SHOWN_READ = 2000, 4000, 16_000
# The words of a line that are looked for, at most (a script handed to a shell has thousands).
MOST_WORDS = 48
# Of a step cut round a name: its beginning (its tool), and what stands before the name (the
# address a file was fetched from).
_HEAD, _BEFORE, _GAP = 100, 100, " … "

_PARTS = re.compile(r"[;\n]|&&|\|\|")
_DELETES = re.compile(r"(?<![\w./\\-])(?:rm|rmdir|rd|del|erase|ri|remove-item)(?![\w./\\-])", re.I)
_QUOTED = re.compile(r"'([^'\n]*)'|\"([^\"\n]*)\"")
_BARE = re.compile(r"[^\s'\"`|&<>(){}\[\],=]+")
_FILE = re.compile(r"\w\.\w")
_VARIABLE = re.compile(r"\$(?:env:)?\w+|%\w+%", re.I)  # (`$env:TEMP`: no name of the agent's)


class _Word(NamedTuple):
    """What a word of the line may be known by in a step: one of `names`, the rarest there. Where
    it is `bare` (`status`, `deneme`: a word like any other) only as a part of a path."""

    rank: int  # (what the line deletes first; a path's last part before the folders above it)
    names: tuple[str, ...]
    bare: bool = False


class Named(NamedTuple):
    """A name of the line's that says something, and the steps that hold it, oldest first."""

    name: re.Pattern[str]
    steps: list[int]


def _says(name: str) -> bool:
    """Whether a path's part can be looked for: no variable, wildcard, option or number."""
    return (
        3 <= len(name) <= 100
        and any(one.isalpha() for one in name)
        and not name.startswith("-")
        and not any(one in name for one in "$%*?")
    )


def _written(part: str) -> Iterator[str]:
    """The words of a part of a line: a quoted one whole (`'my trial\\start.bat'`), and each word
    in it too (`sh -c "python tmp/a.py"`)."""
    yield from (found[1] or found[2] or "" for found in _QUOTED.finditer(part))
    yield from (found[0] for found in _BARE.finditer(part))


def _words(line: str) -> list[_Word]:
    """What a line names, each once, the likeliest to matter first (`_Word.rank`)."""
    found: dict[_Word, None] = {}
    for part in _PARTS.split(line):
        rank = 0 if _DELETES.search(part) else 3
        for word in _written(_VARIABLE.sub("$", part)):
            pieces = (one.strip().rstrip(".") for one in re.split(r"[\\/:]", word))
            *above, last = [one for one in pieces if one] or [""]
            if _INTERPRETER.fullmatch(_program(last)):  # (`.venv/bin/python`: what it is given is)
                continue
            bare = not (above or "/" in word or "\\" in word or _FILE.search(last))
            # (with its folder too: `data/deneme` is not the `deneme` of another place)
            if above and _says(above[-1]) and _says(last):
                found[_Word(rank, (f"{above[-1]}/{last}",))] = None
            if _says(last):
                found[_Word(rank + 2 if bare else rank, (last,), bare)] = None
            if folders := tuple(one for one in reversed(above) if _says(one)):
                found[_Word(rank + 1, folders)] = None
    return sorted(found, key=lambda one: one.rank)[:MOST_WORDS]


def _pattern(name: str, bare: bool) -> re.Pattern[str]:
    """`name` whole: `deneme`, not `denemeler`; `serve.py`, not `serve.py.bak`."""
    one, end = re.escape(name).replace("/", r"[\\/]+"), r"(?![\w-]|\.\w)"
    either = rf"(?<=[\\/]){one}{end}|(?<![\w.-]){one}(?=[\\/])"
    return re.compile(either if bare else rf"(?<![\w.-]){one}{end}", re.I)


def named(line: str, steps: Sequence[tuple[str, str]]) -> list[Named]:
    """The line's names that stand in the turn's `steps` (each a tool's name and its arguments,
    oldest first), the most telling first: what it deletes, a path's last part, the rarer. One in
    more than a quarter of the steps, and in more than the last ones shown anyway, is no clue."""
    lower = [arguments.lower() for _tool, arguments in steps]
    most = max(risk_judge.EARLIER, len(steps) // 4)
    read: dict[int, str] = {}  # (a step's text with its JSON escapes read, where it is needed)

    def holds(at: int, name: re.Pattern[str]) -> bool:
        if at not in read:
            read[at] = risk_judge.action(*steps[at])
        return bool(name.search(read[at]))

    def found(name: str, bare: bool) -> Named:
        pattern = _pattern(name, bare)
        last = name.rpartition("/")[2]
        spelt = {last.lower(), json.dumps(last)[1:-1].lower()}
        maybe = (at for at, text in enumerate(lower) if any(one in text for one in spelt))
        # (looked for no further once it is no clue)
        return Named(pattern, list(islice((at for at in maybe if holds(at, pattern)), most + 1)))

    clues: list[tuple[int, int, Named]] = []
    for rank, names, bare in _words(line):
        said = [one for name in names if 0 < len((one := found(name, bare)).steps) <= most]
        if said:
            best = min(said, key=lambda one: len(one.steps))
            clues.append((rank, len(best.steps), best))
    return [one for _rank, _count, one in sorted(clues, key=lambda clue: clue[:2])]


def picked(clues: Sequence[Named], before: int) -> dict[int, re.Pattern[str]]:
    """The steps older than `before` to show, oldest first, each with the name it is shown for:
    for each clue the oldest that holds it (which made it, or fetched it), then its latest."""
    chosen: dict[int, re.Pattern[str]] = {}
    for at, most in ((0, OLDER - 1), (-1, OLDER)):
        for name, steps in clues:
            older = [one for one in steps if one < before]
            if older and len(chosen) < most:
                chosen.setdefault(older[at], name)
    return dict(sorted(chosen.items()))


def around(text: str, name: re.Pattern[str], word: str = "") -> str | None:
    """A step's text (masked already), after `word`, so that the prompt's cut (`EARLIER_CHARS`)
    leaves the part round `name` in sight, not its beginning only; None where it does not hold it.
    What the look for orders reads of any step follows, past that cut."""
    found = name.search(text)
    if found is None:
        return None
    text, begins, ends = word + text, len(word) + found.start(), len(word) + found.end()
    most, read = risk_judge.EARLIER_CHARS, text[: risk_judge.EARLIER_READ]
    if ends <= most:
        return read
    room = most - _HEAD - len(_GAP)
    start = min(begins - _BEFORE, len(text) - room)
    return f"{text[:_HEAD]}{_GAP}{text[start : start + room]} {read}"
