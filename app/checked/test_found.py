"""What needs no model of the test command KOLONİ runs: the counts a test runner's summary gives,
the folder a kept command is kept under, and the test commands the Orchestrator names, read as data.
The runner's part: `FoundMixin`."""

import json
import re
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from app.checked import ledger
from app.shell.commands import plain
from app.workspace import far_or_device


class Counts(NamedTuple):
    """What a run's summary says: passed, failed (errors with them), skipped - of `unit`."""

    passed: int
    failed: int
    skipped: int
    unit: str = "tests"

    @property
    def total(self) -> int:
        """Every test counted: passed, failed and skipped."""
        return self.passed + self.failed + self.skipped

    @property
    def ran(self) -> bool:
        """Whether it really ran tests: some passed or failed (skipped alone is none)."""
        return self.passed + self.failed > 0


def _n(found: re.Match, name: str) -> int:
    """The named group `name` of `found` as a number; 0 where it matched nothing."""
    return int(found.group(name) or 0)


def _words(text: str, word: str) -> int:
    """pytest's / jest's "3 failed, 11 passed": the number before `word`, 0 where none."""
    found = re.search(rf"(\d+) {word}", text)
    return int(found.group(1)) if found else 0


def _pytest_like(text: str) -> Counts | None:
    """The counts of the last line that sums a run up as pytest does ("3 failed, 10 passed"), errors
    counted as failed; None where no line does."""
    lines = [line for line in text.splitlines() if ledger.SUMS_UP.search(line)]
    if not lines:
        return None
    last = lines[-1]
    return Counts(
        _words(last, "passed"),
        _words(last, "failed") + _words(last, "errors?"),
        _words(last, "skipped"),
    )


def _vitest(text: str) -> Counts | None:
    """vitest's counts, from its last "Tests  N ..." line; None where there is none."""
    found = [line for line in text.splitlines() if re.match(r"\s*Tests\s{2,}\d", line)]
    return (
        None
        if not found
        else Counts(
            _words(found[-1], "passed"), _words(found[-1], "failed"), _words(found[-1], "skipped")
        )
    )


# go: a package that did not build or set up ran no test; one with "[no tests to run]" ran none.
_GO_NONE = re.compile(r"\[(?:build failed|setup failed|no tests to run)\]")


def _go(text: str) -> Counts | None:
    """go test's counts: its tests by their `--- PASS` / `--- FAIL` / `--- SKIP` lines, else its
    packages by their `ok` and `FAIL` lines (not one that did not build or set up, or had no tests
    to run); None where there are neither."""
    tests = tuple(
        len(re.findall(rf"^\s*--- {word}", text, re.M)) for word in ("PASS", "FAIL", "SKIP")
    )
    if any(tests):
        return Counts(tests[0], tests[1], tests[2])
    lines = [line for line in text.splitlines() if not _GO_NONE.search(line)]
    packages = (
        sum(bool(re.match(r"ok\s+\S", line)) for line in lines),
        sum(bool(re.match(r"FAIL\s+\S+\s", line)) for line in lines),
    )
    return Counts(*packages, 0, "packages") if any(packages) else None


def _cargo(text: str) -> Counts | None:
    """cargo test's counts, every "test result:" line summed (ignored ones as skipped); None where
    there is none."""
    found = re.findall(r"test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored", text)
    if not found:
        return None
    passed, failed, skipped = (sum(int(one[at]) for one in found) for at in range(3))
    return Counts(passed, failed, skipped)


def _phpunit(text: str) -> Counts | None:
    """PHPUnit's "Tests: 5, Assertions: 7, Warnings: 1, Failures: 1, Skipped: 2." - by its words."""
    lines = re.findall(r"^Tests: \d+, Assertions: \d+.*$", text, re.M)
    if not lines:
        return None
    # (`\b`: from a word's start - tried at each of its letters, a long one was quadratic)
    said = {word.casefold(): int(n) for word, n in re.findall(r"\b(\w+): (\d+)", lines[-1])}
    failed = said.get("failures", 0) + said.get("errors", 0)
    skipped = said.get("skipped", 0) + said.get("incomplete", 0)
    return Counts(said["tests"] - failed - skipped, failed, skipped)


def _unittest(text: str) -> Counts | None:
    """unittest's "Ran 6 tests in 0.1s" and, after it, "OK (skipped=1)" or "FAILED (failures=1,
    errors=1)"."""
    found = re.search(r"^Ran (\d+) tests? in [\d.]+s\s+(?:OK|FAILED)(?: \(([^)]*)\))?", text, re.M)
    if not found:
        return None
    said = {word: int(n) for word, n in re.findall(r"([a-z][a-z ]*)=(\d+)", found.group(2) or "")}
    failed = said.get("failures", 0) + said.get("errors", 0)
    skipped = said.get("skipped", 0) + said.get("expected failures", 0)
    return Counts(int(found.group(1)) - failed - skipped, failed, skipped)


def _last(pattern: str, make: Callable[[re.Match], Counts]) -> Callable[[str], Counts | None]:
    """A reader of a text's last match of `pattern`, made into counts by `make`; it gives None where
    nothing matches."""

    def read(text: str) -> Counts | None:
        found = list(re.finditer(pattern, text))
        return make(found[-1]) if found else None

    return read


# Each runner's summary, tried in this order (`counts`): the end of a run's output - its whole for
# go's and cargo's, whose counts are spread over it.
# shortcut: as each prints by default with its quiet flags left out - none measured here but
# pytest's, jest's and vitest's; a summary seen worded otherwise is "no count", never invented.
PARSERS: tuple[tuple[Callable[[str], Counts | None], bool], ...] = (
    (_cargo, True),
    (
        _last(
            r"Failed:\s+(?P<f>\d+), Passed:\s+(?P<p>\d+), Skipped:\s+(?P<s>\d+)",  # dotnet
            lambda m: Counts(_n(m, "p"), _n(m, "f"), _n(m, "s")),
        ),
        False,
    ),
    (
        _last(
            r"Test summary: total: \d+, failed: (?P<f>\d+), succeeded: (?P<p>\d+), "  # dotnet 9
            r"skipped: (?P<s>\d+)",
            lambda m: Counts(_n(m, "p"), _n(m, "f"), _n(m, "s")),
        ),
        False,
    ),
    (
        _last(
            r"Tests run: (?P<r>\d+), Failures: (?P<f>\d+), Errors: (?P<e>\d+), "  # maven
            r"Skipped: (?P<s>\d+)",
            lambda m: Counts(
                _n(m, "r") - _n(m, "f") - _n(m, "e") - _n(m, "s"),
                _n(m, "f") + _n(m, "e"),
                _n(m, "s"),
            ),
        ),
        False,
    ),
    (
        _last(
            # gradle
            r"(?P<r>\d+) tests completed(?:, (?P<f>\d+) failed)?(?:, (?P<s>\d+) skipped)?",
            lambda m: Counts(_n(m, "r") - _n(m, "f") - _n(m, "s"), _n(m, "f"), _n(m, "s")),
        ),
        False,
    ),
    (
        _last(
            r"(?P<r>\d+) examples?, (?P<f>\d+) failures?(?:, (?P<s>\d+) pending)?",  # rspec
            lambda m: Counts(_n(m, "r") - _n(m, "f") - _n(m, "s"), _n(m, "f"), _n(m, "s")),
        ),
        False,
    ),
    (_unittest, False),
    (
        _last(
            r"OK \((?P<r>\d+) tests?, \d+ assertions?\)",  # phpunit, passing
            lambda m: Counts(_n(m, "r"), 0, 0),
        ),
        False,
    ),
    (_phpunit, False),
    (
        _last(
            r"Tests:\s+(?P<line>.*\d+ total)",  # jest
            lambda m: Counts(
                _words(m["line"], "passed"),
                _words(m["line"], "failed"),
                _words(m["line"], "skipped"),
            ),
        ),
        False,
    ),
    (_vitest, False),
    (
        _last(
            # node --test: its TAP (`# tests 3`) and spec reporter's (`ℹ tests 3`) summary
            r"(?m)^[#ℹ] tests \d+\s*$(?:\n^[#ℹ] suites \d+\s*$)?\n^[#ℹ] pass (?P<p>\d+)\s*$"
            r"\n^[#ℹ] fail (?P<f>\d+)\s*$(?:\n^[#ℹ] cancelled (?P<c>\d+)\s*$)?"
            r"(?:\n^[#ℹ] skipped (?P<s>\d+)\s*$)?(?:\n^[#ℹ] todo (?P<t>\d+)\s*$)?",
            lambda m: Counts(_n(m, "p"), _n(m, "f") + _n(m, "c"), _n(m, "s") + _n(m, "t")),
        ),
        False,
    ),
    (_go, True),
    (_pytest_like, False),
)


def counts(output: str, command: str = "") -> Counts | None:
    """What a run's output counts, by the first runner whose summary it holds (pytest's own first
    where the command is pytest's); None: none known, so the run is judged by its exit code alone,
    and says so. Its colours are set aside (`commands.plain`)."""
    output = plain(output)
    tail = output[-4000:]
    read = ledger.read_test(command) if command else None
    if read is not None and read[0] == "pytest" and (own := _pytest_like(tail)) is not None:
        return own
    return next(
        (
            found
            for parse, whole in PARSERS
            if (found := parse(output if whole else tail)) is not None
        ),
        None,
    )


def ran_some(counts: dict | None) -> bool:
    """Whether a row's counts (`Counts._asdict()`, read from what its runner printed - not checked
    against anything) say a test ran, one that passed or failed: a pass counted so needs nothing
    more to be green; none read, or a count of none that ran ("OK (0 tests, 0 assertions)"), is no
    count."""
    return counts is not None and counts["passed"] + counts["failed"] > 0


# An uncounted pass is green only for the user's own command - said where it is not.
NO_COUNT = (
    " - KOLONİ read no count from this runner, so the checks are not complete: make the command "
    "yours on the project map and its exit code is enough"
)
# ...and one whose runner counted no test that ran ("OK (0 tests)"): a count was read - no advice.
RAN_NONE_COUNTED = " - its runner counted no test that ran, so the checks are not complete"


def unread(counts: dict | None) -> str:
    """What a pass of a command that is not the user's own says where its counts show no test
    that ran (`ran_some`): none read (`NO_COUNT`), a count of none (`RAN_NONE_COUNTED`); "" else."""
    return "" if ran_some(counts) else NO_COUNT if counts is None else RAN_NONE_COUNTED


def unread_of(text: str) -> str:
    """Which of the two a row's text ends with ("" neither): kept where its line is said anew."""
    return next((one for one in (NO_COUNT, RAN_NONE_COUNTED) if text.endswith(one)), "")


MOST_LINE = 200  # characters of a command line run


MOST_SAID = 5


# Why a test command the Orchestrator named is not taken - said, never run.
NOT_A_LIST = 'not a list of {"command", "folder"}'
NOT_AN_ENTRY = 'not {"command", "folder"}'
EMPTY = "no command in it"
NOT_ONE_LINE = f"not one plain line of at most {MOST_LINE} characters"
NOT_INSIDE = "its folder is not a folder inside the project"
ONE_A_FOLDER = "one test command a folder"
TOO_MANY = f"at most {MOST_SAID} test commands"
MOST_WHAT = 60  # characters of what is left out, said
MOST_READ = 32_000  # characters of an answer's JSON read


def named(tests: object, root: Path) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """The test commands the Orchestrator named (`run_checks`' `tests`, or its answer to KOLONİ's
    question) as data: the (command, folder)s taken - each one printable line of at most MOST_LINE
    characters, run as it is written, in a folder inside the project (`inside`, "." the root), one
    a folder, at most MOST_SAID - and the (what, why)s left out, a few rows at most. Never
    raises."""
    if not isinstance(tests, list):
        return [], [(what_of(tests), NOT_A_LIST)]
    taken: list[tuple[str, str]] = []
    left: list[tuple[str, str]] = []
    for one in tests[: 2 * MOST_SAID]:
        command = one.get("command") if isinstance(one, dict) else None
        folder = one.get("folder", ".") if isinstance(one, dict) else None
        if not isinstance(command, str) or not isinstance(folder, str):
            left.append((what_of(command if isinstance(command, str) else one), NOT_AN_ENTRY))
            continue
        line = command.strip()
        # (a quote: no key `FoundMixin` can keep it under)
        place = inside(root, folder) if folder.isprintable() and '"' not in folder else None
        why = _why_not(line, place, taken)
        if why or place is None:
            left.append((what_of(line), why or NOT_INSIDE))
        else:
            taken.append((line, place))
    if len(tests) > 2 * MOST_SAID:
        left.append((f"{len(tests) - 2 * MOST_SAID} more", TOO_MANY))
    return taken, left


def _why_not(line: str, place: str | None, taken: list[tuple[str, str]]) -> str | None:
    # (blank, or the question's own `"..."` echoed - but "" a part's "no tests", never the root's)
    """Why a named command is left out: empty, not one plain line, not inside the project, a second
    one for its folder, or past MOST_SAID; None: it is taken."""
    if not any(one.isalnum() for one in line) and (line or place in (None, ".")):
        return EMPTY
    if len(line) > MOST_LINE or not line.isprintable():  # (a newline, a NUL, U+2028: no line)
        return NOT_ONE_LINE
    if place is None:
        return NOT_INSIDE
    if any(folder_key(folder) == folder_key(place) for _command, folder in taken):
        return ONE_A_FOLDER
    return TOO_MANY if len(taken) >= MOST_SAID else None


def what_of(value: object) -> str:
    """What was left out, as one short printable line: a command quoted (its control characters
    escaped), anything else by its kind."""
    if not isinstance(value, str):
        return (
            "an object"
            if isinstance(value, dict)
            else "a list"
            if isinstance(value, list)
            else "a value"
        )
    shown = value[: 4 * MOST_WHAT]
    shown = shown if shown.isprintable() else repr(shown)[1:-1]
    return f'"{shown[:MOST_WHAT]}"' + ("…" if len(shown) > MOST_WHAT else "")


def named_in(said: str) -> object | None:
    """The `tests` of the Orchestrator's answer to KOLONİ's question: its JSON from the first `{` to
    the last `}` (in a code fence or not), at most MOST_READ characters. None where none can be
    read: no JSON, broken, nested past what json reads, or no "tests" in it; never the "no tests" of
    an empty list."""
    start, end = said.find("{"), said.rfind("}")
    if start < 0 or end <= start or end - start >= MOST_READ:
        return None
    try:
        given = json.loads(said[start : end + 1])
    except (ValueError, RecursionError):
        return None
    return given.get("tests") if isinstance(given, dict) else None


def green_forgotten(green: dict, found: dict, yours: dict) -> dict:
    """The project's last green runs (`Project.tests_green`, by "<folder> <command>") once KOLONİ
    forgets the commands it kept (`found`: Settings' Forget it): theirs go, so no later name is held
    to a count that is no longer its folder's; never one of the user's own map commands (`yours`:
    `Project.test_commands`).
    shortcut: a folder named with a space keeps its run."""

    def at(folder: str, command: object) -> tuple[str, object]:
        return folder_key(folder.removeprefix("./").rstrip("/") or "."), command

    gone = {at(where, one.get("command")) for where, one in found.items() if isinstance(one, dict)}
    gone -= {at(part, line) for part, line in yours.items()}
    return {key: run for key, run in green.items() if at(*key.partition(" ")[::2]) not in gone}


def folder_key(folder: str) -> str:
    """A folder of the project as the key a saved test command is kept under
    (`Project.tests_found`): POSIX, "." the root, in one case where the file system has one (on
    Windows and macOS `SUB` and `sub` are one folder, never two saves)."""
    key = str(PurePosixPath(folder.replace("\\", "/").strip() or "."))
    return key.casefold() if sys.platform in ("win32", "darwin") else key


def saved(
    found: dict | None, off: bool, parts: dict | None = None, refused: bool = False
) -> dict[str, dict]:
    """The test commands kept with the project (`Project.tests_found`: the Orchestrator's, and ones
    an earlier KOLONİ kept itself) by their folder: the map part's own spelling where one matches by
    its key (`parts`, the map: a run's files are found by it), else the key.
    Not the root's where the user said the whole project has none (`off`), nor one an older save
    kept for a share's or a device's folder: never run nor looked up there (a share would be
    dialled). Never one the user turned down on its "Use it?" card ("refused", Not this): no reader
    runs it; those alone with `refused`."""
    spelt = {
        folder_key(at): at
        for at in (one["path"].removeprefix("./").rstrip("/") or "." for one in _parts(parts))
    }
    return {
        spelt.get(folder_key(folder), folder_key(folder)): one
        for folder, one in (found or {}).items()
        if not (off and folder_key(folder) == ".")
        and not far_or_device(folder)
        and bool(one.get("refused")) == refused
    }


def _parts(found: dict | None) -> list[dict]:
    """The map's parts (`found`'s "parts"); [] where it has none."""
    return (found or {}).get("parts", [])


def inside(root: Path, folder: str) -> str | None:
    """A folder named as the project's relative POSIX path ("." the root) - where it is a folder
    inside the project, through no link; None: not."""
    rel = PurePosixPath(folder.replace("\\", "/").strip() or ".")
    if rel.is_absolute() or ".." in rel.parts or ":" in folder:
        return None
    place = root / rel
    try:  # (Python 3.12 off Windows re-raises a name too long, or one it may not read)
        if not place.is_dir() or not _within(root, place):
            return None
    except OSError:
        return None
    return str(rel)


def _within(root: Path, place: Path) -> bool:
    """Whether `place` is `root` or under it, links resolved; False where they cannot be."""
    try:
        return place.resolve().is_relative_to(root.resolve())
    except OSError:
        return False
