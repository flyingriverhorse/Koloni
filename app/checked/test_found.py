"""What needs no model of a test run on record: the counts a test runner's summary gives
(`counts`), read by the record of what an agent ran (`ledger`)."""

import re
from collections.abc import Callable
from typing import NamedTuple

from app.checked import ledger
from app.shell.commands import plain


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
