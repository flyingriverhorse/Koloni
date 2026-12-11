"""Score candidates with the project's measure command and pick the best.
Several candidates (agents working on the same part) are each scored by a command the project
names; this module reads a score from the command's output and says which candidate is best.
Pure: what runs the command and what is done with the winner live in `app.agent`."""

import posixpath
import re
from pathlib import PurePosixPath

from app.judge import injection
from app.teams import candidates, recipe_run
from app.teams.board import as_data

_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_SENTENCE = re.compile(r"(?<=[.!?])\s")
# What KOLONİ's note of a round of candidates starts with: the next round's lead is given it
# (`AgentRunner._noted_for_team`), and what notes stored before 0.1.12 start with.
ROUND_RESULT = "Evolve round "
ROUND_RESULT_OLD = "K-evrim round "


def score_of(output: str) -> float | None:
    """The score a measure command printed: its last non-empty line, a single number from 0 to
    100. Anything else - words, a sign, a percent, a number out of range - is no score."""
    last = next((line.strip() for line in reversed(output.splitlines()) if line.strip()), "")
    if not _NUMBER.fullmatch(last):
        return None
    score = float(last)
    return score if score <= 100 else None


# A score of the Judge's, said after it (`table`, `recipe_run.number`), and what a round's note
# says of it (`lessons`): its words on the work kept, quoted as data - held back where they, or what
# the Judge read, read like orders.
BY_JUDGE = recipe_run.BY_JUDGE
JUDGE_SCORED = (
    " The Judge's scores are a small model's reading of the diffs against the request, {which} -"
    " not a test."
)
LOWER = "the lower of its two readings"
ONE_READING = "its one reading"
MISSING = " What the Judge found missing in the work kept, in its own words: {items}."
MISSING_NONE = " The Judge found nothing missing in the work kept."
MISSING_HELD = " The Judge's note on what the work kept misses is held back: it reads like orders."


def readings_said(readings: list[float]) -> str:
    """The Judge's readings of one work as KOLONİ says them, in the order read: "92 · 86"."""
    return " · ".join(f"{one:g}" for one in readings)


def table(
    scores: dict[str, float | None],
    why: dict[str, str | None],
    models: dict[str, str | None] | None = None,
    evidence: dict[str, candidates.Evidence | None] | None = None,
    by: dict[str, str | None] | None = None,
    first: list[str] | None = None,
    readings: dict[str, list[float] | None] | None = None,
) -> str:
    """The candidates' scores as a card says them, best first - `first`'s names before them, in
    that order (a card with no pick: as its buttons, `candidates.listed`).
    For example "Coder 2: 85 · Coder: 70 · Coder 3: no score (no number)". `why` gives the reason a
    candidate has no score. With `models`, each name is followed by its model: "Coder 2
    (gpt-luna): 85". With `evidence`, each by KOLONİ's own words on it (`candidates.said`): "Coder
    2: 85 - tests passed: 4; 1 file, +3 −0". `by`: a score's source where it is the Judge's
    (`recipe_run.JUDGE`), said after it: "Coder 2: 85 by the Judge". `readings`: where the Judge's
    readings of one differ, both in the order read, as the canvas shows them (Q7, F605: "92" beside
    "it scored them level" was one reading's): "Coder 2: 92 · 86 by the Judge"."""

    def shown(name: str) -> str:
        return f"{name} ({model})" if models and (model := models.get(name)) else name

    def told(name: str) -> str:
        words = candidates.said((evidence or {}).get(name))
        return f" - {words}" if words else ""

    def whose(name: str) -> str:
        return BY_JUDGE if (by or {}).get(name) == recipe_run.JUDGE else ""

    def number(name: str, score: float) -> str:
        read = (readings or {}).get(name) or []
        return readings_said(read) if len(set(read)) > 1 else f"{score:g}"

    return " · ".join(
        f"{shown(name)}: {number(name, score)}{whose(name)}{told(name)}"
        if (score := scores[name]) is not None
        else f"{shown(name)}: no score ({why.get(name) or 'none'}){told(name)}"
        for name in [*(first or []), *(one for one in best(scores) if one not in (first or []))]
    )


def measured(held: dict[str, dict], part: str, round_no: int) -> str | None:
    """The candidates of a part's round that were measured so far, as the strip shows them.
    The text is `table` with the models, made from what each row of `held` keeps. None when no
    candidate of that `part` and `round_no` has been measured yet."""
    mine = [
        one
        for one in held.values()
        if one["part"] == part and one.get("round") == round_no and one.get("name")
    ]
    return (
        table(
            {one["name"]: one["score"] for one in mine},
            {one["name"]: one.get("why") for one in mine},
            {one["name"]: one.get("model") for one in mine},
            {one["name"]: one.get("evidence") for one in mine},
            {one["name"]: one.get("by") for one in mine},
        )
        or None
    )


def best_said(state: dict, part: str, best: float | None) -> str | None:
    """The strip's best as KOLONİ says a number (`recipe_run.number`): "71 by the Judge" where it
    is the Judge's - the work kept's, else the best scored row's; None: no best."""
    if best is None:
        return None
    kept = state.get("kept_best", {}).get(part)
    rows = [one for one in state.get("scores", {}).values() if one["part"] == part]
    top = kept or max(
        rows, key=lambda one: -1 if one["score"] is None else one["score"], default={}
    )
    return recipe_run.number(best, top.get("by"))


def lessons(
    scores: dict[str, float | None],
    why: dict[str, str | None],
    picked: str,
    said: dict[str, str | None],
    round_no: int,
    recipe: str,
    kept: dict | None = None,
    models: dict[str, str | None] | None = None,
    unopened: list[str] | None = None,
    again: bool = True,
    evidence: dict[str, candidates.Evidence | None] | None = None,
    by: dict[str, str | None] | None = None,
    judge: dict | None = None,
    looked: str = "",
) -> str:
    """KOLONİ's note of a round of candidates, for those after it.
    It says whose work went on and how it scored, and each other candidate's score and the first
    sentence of its report, since their copies are gone. `kept` is the work kept from an earlier
    round, where this round's pick did not beat it (`candidates.beats`): it stays, and
    each of the round's candidates is a lesson. What to take from them is the next round's to
    say: nothing is merged by code. A candidate's line is its own words, quoted as data (KOLONİ's
    note is not scanned as it
    is handed on: `board.handed`); one that reads as an order to the agents after it is held back.
    `models` gives each candidate's model, said with its name. `unopened` is KOLONİ's own line on
    each candidate that was never opened; each is added at the end. `again`: a next round runs
    (`recipe_run.goes_again`) - else it says only that the recipe goes on from the work kept (a
    later step's loop back may still bring the step round). `evidence`: KOLONİ's own words on each
    (`candidates.said`) - the pick's after the head, each other's after its own line. `by`: each
    score's source, said after it (`recipe_run.number`). `judge`: where the work kept is scored
    by the Judge, how many readings its score is of and what the Judge found missing in it
    (`Judged.misses`: read strictly, masked, cut) - said after the head as its words, each quoted,
    all held back where one reads like orders, or where KOLONİ noted orders in what the Judge read
    (`noted`; `MISSING_HELD`: the Judge read candidates' text, and may echo it) - `missing` None:
    the work kept was not read in this round's request, and nothing is said of it; None: not.
    `looked`: what the Reviewer said before the pick of those it looked at - its findings quoted
    and scanned by `judge_missing`'s reader (`candidates_review.lines`) - after the head."""

    def on(name: str) -> str:
        return f"{name} on {model}" if models and (model := models.get(name)) else name

    def scored(name: str) -> str:
        score = scores.get(name)
        if score is None:
            return f"no score: {why.get(name) or 'none'}"
        return recipe_run.number(score, (by or {}).get(name))

    def told(name: str, how: str) -> str:
        words = candidates.said((evidence or {}).get(name))
        return how.format(words=words) if words else ""

    def first(name: str) -> str:
        # (Not a heading - "## Done" says nothing.)
        line = next(
            (
                _SENTENCE.split(one.strip(), maxsplit=1)[0]
                for one in (said.get(name) or "").splitlines()
                if one.strip() and not one.lstrip().startswith("#")
            ),
            "",
        )[:200]
        if not line:
            return "no report"
        hits = injection.scan(line, "agent")
        return f"(a candidate's line held back: {', '.join(hits)})" if hits else as_data(line)

    if kept is not None:
        held = recipe_run.number(kept["score"], kept.get("by"))
        head = (
            f"{ROUND_RESULT}{round_no} of {recipe}: no one beat {held}; {kept['name']}'s "
            "work stays - "
            + (
                "a next round starts from it again: beat its score, taking what worked in these."
                if again
                else "the recipe goes on from it."
            )
        )
    else:
        head = (
            f"{ROUND_RESULT}{round_no} of {recipe}: {on(picked)} went on ({scored(picked)}); "
            + (
                "a next round starts from its copy - beat its score, keeping what scored and "
                "taking what worked in the others'."
                if again
                else "the recipe goes on from its work."
            )
        )
    if judge is not None:
        which = LOWER if judge["readings"] == 2 else ONE_READING
        held_back = (
            ""  # (the work kept was not read in this round's request: nothing to say of it)
            if judge["missing"] is None
            else MISSING_HELD
            if judge["noted"]
            else judge_missing(judge["missing"])
        )
        head += JUDGE_SCORED.format(which=which) + held_back
    head += looked
    return (
        f"{head}{told(picked, ' KOLONİ on its work: {words}.') if kept is None else ''} Lessons, "
        "in each one's own words:"
        + "".join(
            f"\n- {on(name)} ({scored(name)}): {first(name)}{told(name, ' - KOLONİ: {words}')}"
            for name in best(scores)
            if name != picked or kept is not None
        )
        + "".join(f"\n- {one}" for one in unopened or [])
    )


def judge_missing(
    missing: list[str], said: str = MISSING, held: str = MISSING_HELD, none: str = MISSING_NONE
) -> str:
    """What the Judge found missing, as a round's note says it (`lessons`): each item quoted as
    data; none: `MISSING_NONE`; any that reads like orders - to the agents after it, or to KOLONİ -
    holds back them all (`MISSING_HELD`), never said in part. The Reviewer's findings before a
    pick are said by the same reader, in their own words (`said`, `held`, `none`)."""
    items = [one for one in missing if isinstance(one, str) and one.strip()]
    # (Every rule, not only an agent's; read together: an order split across two items too.)
    if injection.scan(" ".join(items)):
        return held
    return said.format(items="; ".join(map(as_data, items))) if items else none


def best(scores: dict[str, float | None]) -> list[str]:
    """The candidates, best first: the highest score first, those with none last; of equal
    ones, the first opened (`scores` is in the order they were opened)."""
    return sorted(scores, key=lambda name: (scores[name] is None, -(scores[name] or 0)))


# A command's words, and its parts a shell runs one after another (`_named`).
_WORD = re.compile(r"[^\s\"'`;&|()<>$]+")
_PARTS = re.compile(r"[;&|\n]+")
# Words that run the next word as a program or script; `import`, `from`: code given with -c.
_RUNNERS = frozenset(
    ("-c", "/c", "/k", "call", "start", "exec", "env", "time", "nohup", "node", "bash", "sh")
    + ("zsh", "cmd", "pwsh", "powershell", "python", "python3", "py", "import", "from")
)
# What a launcher adds to a program named with no extension: Windows' PATHEXT, node's.
_IMPLIED = (".py", ".cmd", ".bat", ".exe", ".com", ".ps1", ".js", ".cjs", ".mjs")
_MAINS = ("__main__.py", "index.js")
# A wrapper, and the files that say what it runs.
_WRAPPERS = {
    **dict.fromkeys(("npm", "pnpm", "yarn", "bun"), ("package.json",)),
    **dict.fromkeys(("uv", "poetry", "pdm", "hatch"), ("pyproject.toml",)),
    "make": ("makefile", "gnumakefile"),
}


def _name(word: str) -> str:
    """A word's file name, casefolded: "/" and "\\" alike, "./" and ".." read away."""
    return PurePosixPath(posixpath.normpath(word.replace("\\", "/") or ".")).name.casefold()


def _named(command: str) -> tuple[set[str], set[str], set[str]]:
    """What `command` names: file names (each word's, each piece of one after "=" ":" "@" or ","
    - an option's value, a test's node id -, and a wrapper's files), programs given with no
    extension (the first word of each part, or the word after a runner) and -m's module paths
    ("tools/measure"); and each quoted text's, whole (a path with a space in it)."""
    files, programs, modules = set(), set(), set()
    quoted = re.findall(r'"([^"]*)"', command) + re.findall(r"'([^']*)'", command)
    files.update(map(_name, quoted))
    for part in _PARTS.split(command):
        words, launch = _WORD.findall(part), True
        for at, word in enumerate(words):
            low = word.casefold()
            files.update(_name(one) for one in re.split(r"[=:@,]", word))
            files.update(_WRAPPERS.get(PurePosixPath(_name(word)).stem, ()))
            if low.startswith("-m"):  # ("-m tools.measure", "-mtools.measure")
                module = low[2:] or (words[at + 1].casefold() if at + 1 < len(words) else "")
                modules.add(module.replace(".", "/"))
            if (low.startswith("-") and low not in _RUNNERS) or "=" in word:
                continue  # (an option, an env setting: the program comes after it)
            if launch and not PurePosixPath(_name(word)).suffix:
                programs.add(_name(word))
            launch = low in _RUNNERS or PurePosixPath(_name(word)).stem in _RUNNERS
    return files, programs, modules


# A script file by its extension (`_named_before`): a plain word after it is an argument to it.
_SCRIPT = re.compile(r"\.(?:py|pyw|js|cjs|mjs|ts|sh|bash|zsh|ps1|rb|pl|php|bat|cmd)$", re.I)


def names_one(command: str, paths: list[str]) -> bool:
    """Whether a measure command names one of these changed files (`AgentRunner._measure`, a
    candidate's flag `measured`, a test line's yes) - where either reading says so: the words as
    before 0.1.12 (`_named_before`: each word's name, stem and last dotted part, with one
    exception for an argument) or the command's shape (`_named_by_shape`). Over-asking is fine;
    a file the measure script imports or reads by a name of its own is not seen here
    (`python run.py measure` and a changed measure.py: an argument, exact names only) - the
    gate's other flags and the card stand for it."""
    return _named_before(command, paths) or _named_by_shape(command, paths)


def _named_before(command: str, paths: list[str]) -> bool:
    """The rule before 0.1.12: a changed file whose name or stem is a word of the command, that
    word's stem or its last dotted part ("-m tools.measure" names measure.py) - but a plain word
    (no extension, no "/") handed to a script as an argument names a file only by its exact
    name (`_arguments`). Case kept, as it was."""
    named: set[str] = set()
    for part in _PARTS.split(command):
        words = [one for one in re.split(r"[\s\"']+", part) if one]
        given = _arguments(words)
        for at, raw in enumerate(words):
            word = PurePosixPath(raw.replace("\\", "/"))
            if at in given and not word.suffix and "/" not in raw.replace("\\", "/"):
                named.add(f"\0{word.name}")  # (an argument: its exact name alone)
            else:
                named.update((word.name, word.stem, word.name.rsplit(".")[-1]))
    return any(
        PurePosixPath(path).name in named
        or PurePosixPath(path).stem in named
        or f"\0{PurePosixPath(path).name}" in named
        for path in paths
    )


_PACKAGERS = frozenset(("npm", "pnpm", "yarn", "bun"))
_PYTEST = frozenset(("pytest", "py.test", "pytest.exe"))


def _arguments(words: list[str]) -> set[int]:
    """Which words of a command part are plainly arguments handed to a script it runs: those after
    the first word that names a script file by its extension (`python measure_size.py shipping`)
    - one with no "=" (`CFG=a.py`, `--import=./setup.mjs`) that is no option's value (`node
    --import ./setup.mjs`; pwsh's `-File m.ps1` is the script) and starts with no "-" -; those
    after a bare "--" where npm, pnpm, yarn or bun runs a package script before it (`npm run
    measure -- cart`: not `npx -- tsx measure`, `uv run -- measure`); and -k's value where the
    part runs pytest (`pytest -k cart`, `python -m pytest -k cart`; not `tsx -k measure`) - under
    pytest a test file's path is no script handed arguments (`pytest tests/test_a.py -p measure`
    loads measure)."""
    first = _name(words[0]) if words else ""
    pytest = any(_name(one) in _PYTEST for one in words)
    found: set[int] = set()
    value = ran = False
    for at, raw in enumerate(words):
        script = bool(_SCRIPT.search(raw)) and not value and "=" not in raw
        script = script and not raw.startswith("-") and not pytest
        dashes = raw == "--" and first in _PACKAGERS and ran
        if script or dashes:
            found.update(range(at + 1, len(words)))
            break
        if raw == "-k" and pytest and at + 1 < len(words):
            found.add(at + 1)
        ran = ran or (raw == "run" and at + 1 < len(words) and words[at + 1] != "--")
        value = raw.startswith("-") and raw.casefold() != "-file"
    return found


def _named_by_shape(command: str, paths: list[str]) -> bool:
    """The command's shape (0.1.12): a changed file's name is a word of the command - a path or
    a name it gives, "./" or ".." or "\\" in it, case aside -, the file of a module
    after -m ("-m tools.measure": tools/measure.py, its package's __init__.py, its __main__.py),
    a program the command runs by a name with no extension (`measure`: measure.cmd, `node
    measure`: measure.js), or the file a wrapper runs from (`npm run`: package.json). A bare
    word - "shipping", a -k expression - names no other file: shop/shipping.py is not it.
    shortcut: a file the measure script imports or reads is not seen here; the gate's other
    flags and the card stand for it."""
    files, programs, modules = _named(command)
    for path in paths:
        low = PurePosixPath(path.replace("\\", "/").casefold())
        within = ["/".join(low.parts[at:]) for at in range(len(low.parts))]
        if (
            low.name in files
            or (low.suffix in _IMPLIED and low.stem in programs)
            or (low.name in _MAINS and low.parent.name in programs)
            or any(
                one in (f"{m}.py", f"{m}/__init__.py", f"{m}/__main__.py")
                or (one.endswith("/__init__.py") and f"{m}/".startswith(one[:-11]))
                for m in modules
                for one in within
            )
        ):
            return True
    return False
