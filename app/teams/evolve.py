"""What a thing looked for in the chat's `/best` measures (try_ways' `measure`): the value a command
printed (`value_of`), why there is none, and whether the command names a file a way changed
(`names_one`). Pure: what runs the command, and where, lives in `app.agent`."""

import posixpath
import re
from pathlib import PurePosixPath
from typing import NamedTuple

from app.judge import injection, masking

VALUE_LONG = 40  # (characters of a value)


class Value(NamedTuple):
    """What a command measured, as it printed it, or why nothing is known."""

    value: str | None = None
    why: str | None = None


# Why there is no value, in KOLONİ's own words: never the judge's sentence, nor a system's error.
FAILED = "its command failed (exit code {code})"
NOTHING_SAID = "its command printed nothing"
READS_AS_ORDERS = "what its command printed reads like instructions"
NO_COPY = "it has no copy of its own"
COMMANDS_OFF = "Run commands is off on the Tools page"
WEB_OFF = "web access is off on the Tools page and its command needs it"
JUDGED = "KOLONİ's judge refused its command as risky"
CAPPED = "KOLONİ's judge had refused too many commands of this answer to look at its command"
CHANGED = "what its command names changed after KOLONİ's judge looked at it"
LIMITED = "KOLONİ's own limits do not let its command run"
TIMED_OUT = "its command reached the time limit for a command, set in Settings"
STOPPED_BY_USER = "the user stopped its command"
STOPPED = "its command was stopped before its end"
NOT_STARTED = "its command could not be started"


def value_of(output: str) -> Value:
    """The value a command that ended well printed: its last line that is not empty, as it is -
    never read as a number -, its secrets masked (as in all of `output`, `commands.OutputMask`)
    before it is cut. Words of a project's own code: a line that reads as orders is not said on."""
    last = next((line for line in reversed(output.splitlines()) if line.strip()), "")
    if not (last := masking.masked(last)):
        return Value(why=NOTHING_SAID)
    if injection.scan(last):
        return Value(why=READS_AS_ORDERS)
    return Value(last if len(last) <= VALUE_LONG else last[: VALUE_LONG - 1] + "…")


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
    """Whether a measure's command names one of these changed files (a way's fact `measured`) -
    where either reading says so: the words as before 0.1.12 (`_named_before`: each word's name,
    stem and last dotted part, with one exception for an argument) or the command's shape
    (`_named_by_shape`). Over-asking is fine;
    a file the measure script imports or reads by a name of its own is not seen here
    (`python run.py measure` and a changed measure.py: an argument, exact names only) - the
    candidate's other facts and its change stand for it."""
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
    shortcut: a file the measure script imports or reads is not seen here; the candidate's other
    facts and its change stand for it."""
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
