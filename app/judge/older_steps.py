"""What the judge is shown of an agent's older steps (`RiskJudgeMixin._risk_earlier`): beside its
last ones, a few of the same turn with a name in them that the judged line has too - in long work a
file is made hours before the line that runs or removes it, and the judge, not shown that, refused
an agent its own trial. They show what was done, for or against the line; how many more there are
is said."""

import json
import re
from collections.abc import Sequence

from app.judge import risk_judge
from app.shell.commands import _INTERPRETER, _program, only_reads
from app.toolbox.tools import READ_TOOLS

OLDER = 4  # (how many are shown at most, the words each begins with, and those of the rest)
OLDER_STEP = "(an older step with this name in it) "
MORE_ONE = "({least}1 more step with these names in it is not shown)"
MORE = "({least}{more} more steps with these names in them are not shown)"
# How far back the turn is looked at, how much of each step's arguments, and how much of one that
# is shown: far more, so that no secret is cut in half - and so not masked - near what is shown.
# shortcut: what is further back, or named past a step's first READ characters, is not found
MOST_STEPS, READ, SHOWN_READ = 300, 4000, 16_000
MOST_NAMES = 48  # (of a line: a script handed to a shell has thousands)
# Of a step cut round a name: its beginning, and what stands before the name (a file's address).
_START, _BEFORE, _GAP = 150, 90, " … "
# An address on this machine, by its port: what listens there is told by the step that started it.
_HERE = re.compile(r"(?i)(?<![\w.-])(?:127\.0\.0\.1|localhost|\[::1\]):(\d{4,5})(?!\d)")


def _names(line: str) -> list[str]:
    """The names of the paths a line has: each path's last part, with its folder (`data/deneme`:
    not the `deneme` of another place) and alone. A quoted path may have spaces in it.
    shortcut: a word with no slash (`python a.py`) is not looked for, but what a line deletes
    (`_risk_earlier`); add it if it is missed (a script's `os.path.join` is such a word too)."""
    words = re.findall(r"'[^'\n]*'|\"[^\"\n]*\"", line)
    words += re.findall(r"[^\s'\"`|&;<>(){}\[\],=]+", line)
    found: dict[str, None] = dict.fromkeys(_HERE.findall(line)[:OLDER])
    for word in words:
        parts = [one.strip(" '\"").rstrip(".") for one in re.split(r"[\\/:]", word)]
        *_above, folder, last = ["", "", *(one for one in parts if one)]
        if not re.search(r"[\\/]", word) or _INTERPRETER.fullmatch(_program(last)):
            continue
        # (no variable, wildcard, option or number)
        folder, last = (
            one if re.fullmatch(r"(?!-)(?=.*[^\W\d_])[^$%*?]{3,100}", one) else ""
            for one in (folder, last)
        )
        if last:
            found |= {f"{folder}/{last}": None, last: None} if folder else {last: None}
    return list(found)[:MOST_NAMES]


def port(line: str) -> re.Pattern[str] | None:
    """The port of this machine that a line speaks to, as a step has it that started what listens
    there (`serve(Book("trial/t.db"), 51577)`): shown that step's first characters alone, the judge
    took a Tester's own trial server for the user's real records (1 Jan 2027). None: none."""
    at = _HERE.search(line)
    return re.compile(rf"(?<![\w.-]){at[1]}(?![\w-]|\.\w)") if at else None


def _reads(tool: str, arguments: str) -> bool:
    """Whether a step only read (one whose arguments were cut is none: not known)."""
    try:
        return tool in READ_TOOLS or (
            tool == "run_command" and only_reads(json.loads(arguments)["command"])
        )
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False


def picked(line: str, steps: Sequence[tuple[str, str]]) -> tuple[dict[int, re.Pattern[str]], int]:
    """Of a turn's older `steps` (each a tool's name and its arguments, oldest first) those to
    show, each with the name it is shown for, and how many more have one of the line's names: the
    rarest name first, for each the oldest step (which made it, or fetched it), then the latest.
    One that only read (`ls tmp/x`) takes no place and is not counted, but where all did."""
    texts = [risk_judge.action(*one) for one in steps]
    lower = [one.lower() for one in texts]
    found: list[tuple[re.Pattern[str], list[int]]] = []
    for name in _names(line):
        whole = re.escape(name).replace("/", r"[\\/]+")  # (`serve.py`, not `serve.py.bak`)
        pattern = re.compile(rf"(?<![\w.-]){whole}(?![\w-]|\.\w)", re.I)
        last = name.rpartition("/")[2].lower()
        if at := [n for n, one in enumerate(lower) if last in one and pattern.search(texts[n])]:
            found.append((pattern, at))
    held = {n for _name, at in found for n in at}
    if did := {n for n in held if not _reads(*steps[n])}:
        held = did
        found = [(name, kept) for name, at in found if (kept := [n for n in at if n in did])]
    found.sort(key=lambda one: len(one[1]))
    chosen: dict[int, re.Pattern[str]] = {}
    for nth in (0, -1, -2, -3):
        for pattern, at in found:
            if len(chosen) < OLDER and len(at) >= -nth:
                chosen.setdefault(at[nth], pattern)
    return dict(sorted(chosen.items())), len(held - set(chosen))


def around(text: str, name: re.Pattern[str]) -> str:
    """A step's text (masked already) so that the prompt's cut (`EARLIER_CHARS`) leaves its start
    and the part round `name` in sight."""
    most = risk_judge.EARLIER_CHARS
    found = name.search(text)
    if found is None or found.end() <= most:
        return text[: risk_judge.EARLIER_READ]
    room = most - _START - len(_GAP)
    at = max(_START, min(found.start() - _BEFORE, len(text) - room))
    # (one character more than is shown, where there is one: the prompt then says it is cut)
    return f"{text[:_START]}{_GAP}{text[at : at + room + 1]}"
