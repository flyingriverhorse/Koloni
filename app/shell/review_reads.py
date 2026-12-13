"""What a Reviewer may run beside a plain read (`commands.reads_here`) - seen live (k-kayit-3): the
Coder's `rg -n -C 8 "…" app/index.html` and `git show koloni/x:f | Select-Object -First 175` ran,
the Reviewer's same lines were refused. An rg search of named files, and a read piped into stages
that only pick from its text, each stage what it is alone: no stage writes, runs what it is handed
or names a path outside the folder. The secret shield is every agent's: a secret's name in the
line, or a search whose reach holds a secret file, is refused after this
(`ReviewMixin._asked_anyway`: `names_secret`, `search_reason`)."""

import contextlib
import re
from pathlib import Path

from app.shell import commands
from app.shell.read_edges import SINKS

# rg's options that run a program: a decompressor (`-z`; `--pre` is `only_searches`').
_RUNS = re.compile(r"-[^-\s]*z\S*|--search-zip")
# PowerShell's Format-* that only lay out what they are handed (not Format-Hex: it takes a path).
_FORMATS = frozenset({"format-table", "format-list", "format-wide", "format-custom"})
# What a later stage may be beside a sink: POSIX's filters of the text a pipe hands them, judged
# as each is alone (`only_reads`: `grep -r`, `head *` are not).
_FILTERS = frozenset({"head", "tail", "wc", "grep", "egrep", "fgrep", "findstr"})
# Select-String's options that only shape its match of the pipe's text (never `-Path`).
_SLS_OPTIONS = frozenset(
    {"-pattern", "-simplematch", "-casesensitive", "-notmatch", "-allmatches", "-context"}
    | {"-quiet", "-list", "-raw"}
)


def reviewer_reads(command: str, root: Path, cwd: str = ".") -> bool:
    """Whether a Reviewer's command only reads: a plain read (`reads_here`), a search kept to the
    folder (`_search`), or either piped into stages that only pick from its text (`_picks`).
    Blocking: it follows the paths named, as `reads_here` does."""
    stages = _stages(command)
    if not stages:
        return False
    first, *rest = stages
    if not (commands.reads_here(first, root, cwd == ".", cwd) or _search(first, root, cwd)):
        return False
    return all(_picks(stage, root, cwd) for stage in rest)


def _stages(command: str) -> list[str] | None:
    """A line's stages, split at each `|` outside quotes; None where it is more than one pipeline
    or redirects (`;`, `&`, `||`, a line break, `<`, `>` outside quotes) or an empty stage."""
    stages, stage, quote = [], "", ""
    for char in command:
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"":
            quote = char
        elif char in ";&<>\r\n":
            return None
        elif char == "|":
            stages, stage = [*stages, stage.strip()], ""
            continue
        stage += char
    stages.append(stage.strip())
    return None if quote or not all(stages) else stages


def _search(part: str, root: Path, cwd: str) -> bool:
    """A lone rg search (`only_searches`) of named files alone (`_files_only`) - never a folder:
    an ignore file can bring `.git` (`.git/config` may hold a remote's token) into its reach - in
    the folder, no secret path among them (`_named_here`), doing no harm (`_harm`). Not a grep's:
    `grep -r` reads `.git` too (a grep of named files is `only_reads`')."""
    words = [word.strip("'\"") for word in commands._words(part)]
    return (
        bool(words)
        and commands._program(words[0]) in ("rg", "ripgrep")
        and not any(_RUNS.fullmatch(word) for word in words[1:])
        # (a wildcard or `~` sh expands - `.g*` is `.git` - only quoted)
        and not any(
            re.search(r"[*?\[]|^~", word)
            for word in commands._words(part)[1:]
            if word[:1] not in "'\""
        )
        and not any(".git" in re.split(r"[\\/]", word.casefold()) for word in words)
        and commands.only_searches(part)
        and not commands._harm(part)
        and commands._named_here(part, root, cwd)
        and _files_only(words[1:], root / cwd)
    )


def _files_only(words: list[str], here: Path) -> bool:
    """Whether the words that name something on disk (from `here`) name files alone, one at
    least: the pattern and the options' values name nothing there."""
    found = []
    for word in words:
        with contextlib.suppress(OSError, ValueError):
            if (here / word).exists():
                found.append((here / word).is_file())
    return bool(found) and all(found)


def _picks(stage: str, root: Path, cwd: str) -> bool:
    """A later stage that only picks from the text it is handed: a sink that opens no file
    (`_sink`, Select-String with only `_SLS_OPTIONS`) or one of `_FILTERS` that only reads,
    as alone (`only_reads`, in the folder: `_named_here`)."""
    words = commands._words(stage)
    program = commands._program(words[0]) if words else ""
    if program in ("select-string", "sls"):
        return commands._sink(stage) and _pattern_only(words[1:])
    if program in SINKS | _FORMATS:  # (not every Format-*: Format-Hex opens a file)
        return commands._sink(stage)
    return (
        program in _FILTERS
        and commands.only_reads(stage)
        and commands._named_here(stage, root, cwd)
    )


def _pattern_only(rest: list[str]) -> bool:
    """Whether Select-String's words give it a pattern and `_SLS_OPTIONS` alone - no file: one
    word that is no option's value at most (a second is its `-Path`), none beside `-Pattern`."""
    plain, value = 0, False
    for word in rest:
        low = word.casefold()
        if value:
            value = False
        elif low.startswith("-"):
            if low not in _SLS_OPTIONS:
                return False
            value = low in ("-pattern", "-context")
            plain += low == "-pattern"
        else:
            plain += 1
    return plain <= 1 and not value
