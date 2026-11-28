"""inspect_failure (0.1.11): what KOLONİ reads of a failing test run for the Orchestrator, before
the end of its output - each failing test by its id, where the output says it failed and its
failing assertion as the runner wrote it (pytest's `E` lines, Playwright's `Error:` / `Expected` /
`Received` lines: never an expected or actual value it did not print) - and whether the failure
looks like the environment rather than the code. Only pytest's and Playwright's forms are read.
Only reads text (the bomb rule): the output's end, each line cut before a pattern sees it."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from app import finish_tests, ledger

MOST = 10  # failing tests named, then "+N more"
MOST_CHARS = 2000  # of the whole block
MOST_ITEM = 300  # of one test's line
MOST_SAID = 4  # assertion lines of one test
MOST_LINE = 500  # of an output line, before any pattern reads it
READ_CHARS = 20_000  # of the output's end (as `proof_before.failed_ids`)
# The runners read: pytest, Playwright, and a package's test script or a line KOLONİ knows no
# runner of, by their forms. shortcut: another runner's own line (vitest, go test, make test that
# runs pytest) gets nothing; read its form here when one is met.
_READ = frozenset({"pytest", "playwright test", "npm test", "pnpm test", "yarn test", "bun test"})
HEAD = "What KOLONİ read of the failures:"
TAIL_HEAD = "The end of their output:"
ENVIRONMENT = "Looks like the environment rather than the code - {what}: {line}"
# Each cue of the environment, and what it says. (A run whose program is not there is "not run",
# never sent back, `finish_tests.did_not_start`; said here where its tests still counted a failure;
# a command that ran out of time is a row of its own, never sent back: no cue.)
_CUES = (
    (
        re.compile(rf"(?:{'|'.join(map(re.escape, finish_tests.NOT_FOUND))})(?!\w)"),
        "the test program or its runner is not there",
    ),
    (
        re.compile(r"address already in use|only one usage of each socket address", re.IGNORECASE),
        "a port the tests need is taken",
    ),
    (
        re.compile(r"Executable doesn't exist|npx playwright install"),
        "Playwright's browsers are not installed",
    ),
)
# pytest: its summary's `FAILED <id> - <reason>`; a section's location `path.py:12: ...`; the
# headline of an error's section, `ERROR collecting <file>` / `ERROR at setup of <test>`.
_SUMMARY = re.compile(r"(?:FAILED|ERROR) (\S.*?)(?: - (.*))?")
_PY_AT = re.compile(r"(\S+\.py:\d+):(?:\s|$)")
_ERROR_HEAD = re.compile(r"ERROR (?:collecting|at \w+ of) ")
# Playwright: a failure's header `1) [chromium] › a.spec.ts:10:5 › title`, a place `a.spec.ts:10:5`,
# an `Error:` line (`TimeoutError:` too) and its `Expected …:` / `Received …:` lines.
_PW_HEAD = re.compile(r"\d+\) (.+)")
_PW_AT = re.compile(r"\S+:\d+:\d+")
_PW_SAID = re.compile(r"\w*Error:|Expected[\w ]*:|Received[\w ]*:")


@dataclass
class Failure:
    test: str
    where: str | None = None
    said: list[str] = field(default_factory=list)


def read(command: str, output: str) -> list[Failure]:
    """The failing tests a run's output names, in its order: pytest's and Playwright's; [] for
    another runner, or where none is read."""
    found = ledger.read_test(command)
    if found is not None and found[0] not in _READ:
        return []
    lines = _lines(output)
    return _pytest(lines, len(output) > READ_CHARS) + _playwright(lines)


def environment(output: str) -> str | None:
    """Where a failure looks like the environment - the runner or a browser not there, a port
    taken -, what says so and the line that shows it; None: nothing does (never a guess)."""
    lines = _lines(output)
    for cue, what in _CUES:
        line = next((" ".join(one.split()) for one in lines if cue.search(one)), None)
        if line:
            return ENVIRONMENT.format(what=what, line=_cut(line, 200))
    return None


def said(failed: Iterable[tuple[str, str]]) -> str:
    """What goes before the end of the failing runs' output (each its command and output): the
    environment's hint, each failing test on a line of its own - at most MOST, and MOST_CHARS in
    all, then "+N more" - and the line that heads that end; "" where nothing was read."""
    found: list[Failure] = []
    hints: list[str] = []
    for command, output in failed:
        found += read(command, output)
        hint = environment(output)
        if hint and hint not in hints:
            hints.append(hint)
    if not (found or hints):
        return ""
    lines = [HEAD, *hints]
    size = sum(len(one) + 1 for one in lines)
    for n, one in enumerate(found):
        line = _item(one)
        if n == MOST or size + len(line) + 1 > MOST_CHARS - len("- +99 more"):
            lines.append(f"- +{len(found) - n} more")
            break
        lines.append(line)
        size += len(line) + 1
    return "\n".join(lines) + f"\n\n{TAIL_HEAD}\n"


def _lines(output: str) -> list[str]:
    return [line[:MOST_LINE] for line in ledger.tail(output, READ_CHARS).splitlines()]


def _cut(text: str, most: int) -> str:
    """`text` as one line (an unprintable character in it as its escape), at most `most` long."""
    text = text if text.isprintable() else repr(text)[1:-1]
    return text if len(text) <= most else text[: most - 1] + "…"


def _item(one: Failure) -> str:
    where = f" (at {one.where})" if one.where else ""
    said = f": {' | '.join(one.said)}" if one.said else ""
    return "- " + _cut(f"{one.test}{where}{said}", MOST_ITEM)


def _pytest(lines: list[str], cut: bool) -> list[Failure]:
    """pytest's failing tests: by its summary's ids, each with its section's `E` lines and last
    location (the summary's reason where no section is there); its sections alone where it printed
    no summary (`-rN`) - under a banner seen. `cut`: the output's start is not read (its sections'
    banner may be in it)."""
    sections, banner = _sections(lines, cut)
    by_key: dict[str, list[Failure]] = {}
    for one in sections:
        by_key.setdefault(_key(one.test), []).append(one)
    found: dict[str, Failure] = {}
    for line in lines:
        hit = _SUMMARY.fullmatch(line)
        if hit is None or hit[1] in found or not ("::" in hit[1] or hit[1].endswith(".py")):
            continue
        twins = by_key.get(_key(hit[1])) or [Failure(hit[1])]
        section = twins.pop(0)
        reason = [hit[2]] if hit[2] else []
        found[hit[1]] = Failure(hit[1], section.where, section.said or reason)
    return list(found.values()) or (sections if banner else [])


def _sections(lines: list[str], inside: bool) -> tuple[list[Failure], bool]:
    """pytest's FAILURES and ERRORS sections - from the start where `inside` - each its headline,
    `E` lines and last `path.py:N` location (where it failed), up to its captured output; and
    whether their banner was seen."""
    found: list[Failure] = []
    now: Failure | None = None
    banner = False
    for line in lines:
        if line.startswith("=") and line.endswith("="):
            inside, now = line.strip("= ") in ("FAILURES", "ERRORS"), None
            banner = banner or inside
        elif inside and line.startswith("___") and line.endswith("___"):
            now = Failure(line.strip("_").strip())
            found.append(now)
        elif now is None:
            continue
        elif line.startswith("---"):  # (its captured output: the test's own words)
            now = None
        elif line.startswith("E ") and line[1:].strip():
            if len(now.said) < MOST_SAID:
                now.said.append(line[1:].strip())
        elif at := _PY_AT.match(line):
            now.where = at[1]
    return found, banner


def _key(said: str) -> str:
    """A failing test as both of pytest's names for it read: its summary's id
    (`t.py::TestK::test_x[2]`, `t.py`) and its section's headline (`TestK.test_x[2]`,
    `ERROR at setup of test_x`, `ERROR collecting t.py`)."""
    if "::" in said:
        return said.split("::", 1)[1].replace("::", ".")
    return _ERROR_HEAD.sub("", said, count=1)


def _playwright(lines: list[str]) -> list[Failure]:
    """Playwright's failures (`1) [project] › file:line:col › title`, as its list, line and dot
    reporters print them): each its header (its test's place in it), the first `at` place under
    it (where it failed) and its `Error:`, `Expected` and `Received` lines, once each."""
    found: list[Failure] = []
    now: Failure | None = None
    for line in lines:
        said = line.strip()
        head = _PW_HEAD.fullmatch(said)
        parts = head[1].rstrip("─ ").split(" › ") if head else []
        if any(_PW_AT.fullmatch(one) for one in parts[:-1]):
            now = Failure(" › ".join(parts))
            found.append(now)
        elif now is None:
            continue
        elif said.startswith("at ") and now.where is None:
            word = said.rsplit(" ", 1)[-1].strip("()")
            now.where = word if _PW_AT.fullmatch(word) else None
        elif _PW_SAID.match(said) and said not in now.said and len(now.said) < MOST_SAID:
            now.said.append(said)
    return found
