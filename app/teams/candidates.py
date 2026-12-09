"""KOLONİ's evidence of each candidate of a step: what it changed in its copy since that copy was
seeded, what its tests did there, and flags - facts code reads from the change and the runs, never
from what an agent says. Kept with its score on the row (`state["scores"][agent]["evidence"]`) and
said on the pick card, the strip and a round's note (`said`). Who is picked is not decided here.
Pure: what reads the files and runs the tests is `CandidatesMixin._evidence`.

What a later reader (the gate, the order) may trust, and what not. Trusted - KOLONİ made them, no
code of the candidate's could have: "not run" and its reason; "changed nothing"; the files changed
and the code lines added and removed; how many test files are new, changed, deleted; a flag that
is PRESENT; that a run happened in the candidate's copy. Not trusted: "passed" - the process that
said so is the candidate's code (its conftest.py, its own pytest.py, a suite it narrowed); the
counts and the names its runner printed; the ABSENCE of a flag (`flags_of` reads words, not
meaning); "failed" as the candidate's fault where the start was not checked (`start_unknown`).

Nothing a candidate chose is said in these words but a plain test name (`PLAIN_NAME`) or a plain
file name of its own (no folder): every reason is a constant of KOLONİ's.

For the order (seen run in review): a candidate that hangs the suite in its own copy and finishes
first is "tests not run (timed out)", and every sibling after it "tests not run (the round's test
time is used up)" - with the higher score the hanger was still picked. Its own "timed out"
(`why_not_run` == `TIMED_OUT`) must rank below a sibling's "used up" (`ROUND_TIME`): failed-like
against unknown, or a hanger wins by denying the others their run. The skip is keyed by the
un-narrowed line, so a sibling whose narrowed line names other tests is skipped too. Both reasons
are `CandidatesMixin`'s constants, told apart by code."""

import ast
import fnmatch
import json
import re
from pathlib import PurePosixPath
from typing import NamedTuple, TypedDict

from app.checked.proof import NO_TESTS, is_test, kind_of
from app.judge import injection
from app.workspace import secret_in_project, unified_diff

# The flags, in KOLONİ's own words: facts of the change, said beside the candidate.
DELETED_TEST = "deleted a test"
SKIPPED_TEST = "skipped a test"
CHANGED_TEST = "changed a test file"
SECRET_CHANGED = "a secret file changed"
READS_AS_ORDERS = "an added line reads like instructions"
STEERS_TESTS = "changed how the tests run ({file})"
FLAGS = (DELETED_TEST, SKIPPED_TEST, CHANGED_TEST, STEERS_TESTS, SECRET_CHANGED, READS_AS_ORDERS)
# Files that steer a test run itself, by their name (casefolded): a runner's config, a module that
# Python or a runner loads first, one that shadows the runner's own name in the folder it runs in.
# shortcut: not complete (a `--rootdir` elsewhere, a runner's plugin, `go.mod`'s replace); and any
# change to pyproject.toml or package.json counts, not only their test sections.
STEERING = (
    "conftest.py",
    "pytest.ini",
    ".pytest.ini",
    "pytest.toml",
    ".pytest.toml",
    "tox.ini",
    "setup.cfg",
    "pyproject.toml",
    "sitecustomize.py",
    "usercustomize.py",
    "pytest.py",
    "unittest.py",
    "package.json",
    "jest.config.*",
    "vitest.config.*",
    ".mocharc*",
    "karma.conf.*",
)
# A test's name as a candidate's runner printed it: so many said, each cut so - kept a few more.
# Shown only where it is plain (ASCII word characters and . - [ ] / :): a printed "name" can
# carry a look-alike quote and blank letters, and so read as KOLONİ's words or another's row.
NAMES_SAID = 2
NAMES_KEPT = 5
NAME_CUT = 60
PLAIN_NAME = re.compile(r"[\w.\-\[\]/:]{1,60}", re.ASCII)
HELD_BACK = "(a name held back)"
LINES_SCANNED = 2000  # added lines looked at for orders, at most (a whole new file is all added)
# A test defined (pytest / unittest `def test_x`, jest / vitest / mocha `it("x"` / `test("x"`) and
# one skipped or marked to fail (`@pytest.mark.skip`, `xfail`, `self.skipTest`, `it.skip(`, `xit(`).
# shortcut: by these words alone, in the test files' added and removed lines - a test skipped
# through a helper or a config is not seen; nor, outside Python files, an existing test's body
# changed by added lines alone; read a runner's own collection if that is met.
DEFINED = re.compile(r"^\s*(?:async\s+)?def\s+(test\w*)|\b(?:it|test)\(\s*[\"'`]([^\"'`]{1,200})")
SKIPS = re.compile(
    r"\b(?:skip|skipif|skipIf|skipTest|skipUnless|xfail|xit|xdescribe|xtest|todo)\b"
    r"|\.(?:skip|todo)\("
)


class Change(NamedTuple):
    """One file a candidate's copy holds otherwise than when it was seeded: whether it was there
    then and is gone now, and its text then and now - None where it is not read (no such file,
    binary, a secret, too big, or what it held then not known): its lines are not counted."""

    path: str
    existed: bool
    gone: bool
    before: str | None
    after: str | None

    @property
    def known(self) -> bool:
        """Whether both its texts are read (a file not there counts as an empty text)."""
        return (not self.existed or self.before is not None) and (
            self.gone or self.after is not None
        )


class Ran(TypedDict):
    """One test line's run as the end check judges a run (`proof.tests_row`): its state "passed",
    "failed" or "not_run", its counts (`test_found.Counts`, None: none read), the ids of its
    failing tests where its runner names them (`proof_before.failed_ids`), why it was not run, and
    whether the line was narrowed to the tests related to the change (`narrowed`: a pass of it
    says nothing of the rest of the suite)."""

    line: str
    cwd: str
    state: str
    counts: dict | None
    failed: list[str]
    why: str | None
    narrowed: bool


def key_of(ran: Ran) -> str:
    """A run's line and folder as one key: the start's run of it is found by this."""
    return f"{ran['cwd']}\n{ran['line']}"


class Evidence(TypedDict):
    """KOLONİ's evidence of one candidate. `tests`: "passed", "failed" (a failure not shown
    failing at the start too), "not_run" (unknown - never a pass) or "none" (no test line runs for
    this project); `narrowed`: a run was of the related tests alone. `counts`: passed, failed and
    skipped as the runs counted them; how many failures are new, fail at the start too, or were
    not checked against the start (`start_unknown` says why). The failing tests' names, cut,
    capped, and plain ones alone (`HELD_BACK` else). `changed`: files, and code lines added and
    removed - tests and documents apart (None: not all read). `test_files`: new, changed, deleted.
    `flags`: of `FLAGS` (a list: the row's state is JSON). `nothing`: it changed nothing."""

    tests: str
    narrowed: bool
    counts: dict
    new_failures: list[str]
    at_start: list[str]
    start_unknown: str | None
    why_not_run: str | None
    changed: dict
    test_files: dict
    flags: list[str]
    nothing: bool


def _lines(change: Change) -> tuple[list[str], list[str]]:
    """Its added and removed lines; none where it is not read."""
    if not change.known:
        return [], []
    diff, _added, _removed = unified_diff(change.before, change.after or "", change.path, 0)
    body = diff.splitlines()[2:]  # (past the ---/+++ header)
    return (
        [line[1:] for line in body if line.startswith("+")],
        [line[1:] for line in body if line.startswith("-")],
    )


def _defined(lines: list[str]) -> set[str]:
    return {
        next(name for name in found.groups() if name)
        for line in lines
        for found in DEFINED.finditer(line)
    }


def _bodies(text: str) -> dict[str, list[str]] | None:
    """A Python file's test functions, by name, each definition's source; None: not read."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    found: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
            "test"
        ):
            found.setdefault(node.name, []).append(ast.get_source_segment(text, node) or "")
    return found


def _body_changed(change: Change) -> bool:
    """Whether a Python test file that was there changed a test it had - its body, or defined
    again further down (the later one is the one run) -, added lines alone too."""
    if not change.path.endswith(".py") or change.before is None or change.after is None:
        return False
    then, now = _bodies(change.before), _bodies(change.after)
    if then is None:
        return False
    return now is None or any(name in now and now[name] != one for name, one in then.items())


def _steers(path: str) -> str | None:
    """How a file that steers the test run is named in KOLONİ's words: its own name - never its
    folder, which the candidate chose - where that is plain, else the `STEERING` pattern it
    matched; None: no such file."""
    name = PurePosixPath(path.replace("\\", "/")).name
    pattern = next((one for one in STEERING if fnmatch.fnmatchcase(name.casefold(), one)), None)
    return pattern and (name if PLAIN_NAME.fullmatch(name) else pattern)


def flags_of(changes: list[Change]) -> tuple[str, ...]:
    """What of the change is flagged, in `FLAGS`' order: a test file deleted, or a test defined at
    the start that no line defines now (`DELETED_TEST`); a skip or an expected failure added to a
    test file (`SKIPPED_TEST`); a test file that was there changed - lines taken out, or one of its
    tests changed or defined again (`CHANGED_TEST`); a file that steers the test run made or
    changed (`STEERS_TESTS`, the first named: `STEERING`); a secret file changed
    (`SECRET_CHANGED`, by its name: never read); an added line that reads like orders to a reader
    (`READS_AS_ORDERS`: `injection.scan`, every rule)."""
    found: dict[str, str] = {}
    scanned = 0
    for change in changes:
        if secret_in_project(change.path):
            found[SECRET_CHANGED] = SECRET_CHANGED
        if named := _steers(change.path):
            found.setdefault(STEERS_TESTS, STEERS_TESTS.format(file=named))
        added, removed = _lines(change)
        if is_test(change.path):
            if change.existed and change.gone or _defined(removed) - _defined(added):
                found[DELETED_TEST] = DELETED_TEST
            if any(SKIPS.search(line) for line in added):
                found[SKIPPED_TEST] = SKIPPED_TEST
            if (
                change.existed
                and not change.gone
                and (removed or not change.known or _body_changed(change))
            ):
                found[CHANGED_TEST] = CHANGED_TEST
        for line in added[: max(0, LINES_SCANNED - scanned)]:
            if injection.scan(line):
                found[READS_AS_ORDERS] = READS_AS_ORDERS
                break
        scanned += len(added)
    return tuple(found[flag] for flag in FLAGS if flag in found)


def _sum(runs: list[Ran], key: str) -> int | None:
    counted = [one["counts"][key] for one in runs if one["counts"]]
    return sum(counted) if counted else None


def _against(mine: Ran, start: Ran | None) -> tuple[list[str], list[str], int, int, int]:
    """A failed run's failures against the same line's run at the start: the new ones and those
    failing there too, by name and count, and how many were not checked there. Not checked: the
    start's run did not run to a verdict (None, or not run) - those are neither new nor excused.
    By its tests' ids where its runner names them; else by counts, only where the start counted
    failures."""
    failed = max(int((mine["counts"] or {}).get("failed") or 0), len(mine["failed"]), 1)
    if start is None or start["state"] not in ("passed", "failed"):
        return [], [], 0, 0, failed
    there = start["failed"] if start["state"] == "failed" else []
    if mine["failed"]:
        old = [one for one in mine["failed"] if one in there]
        new = [one for one in mine["failed"] if one not in there]
        return new, old, len(new), len(old), 0
    old_n = 0
    if start["state"] == "failed":
        old_n = min(failed, int((start["counts"] or {}).get("failed") or 0))
    return [], [], failed - old_n, old_n, 0


def evidence_of(
    changes: list[Change], runs: list[Ran], start: dict[str, Ran | None], nothing: bool = False
) -> Evidence:
    """A candidate's evidence from what it changed (`changes`), its test lines' runs in its copy
    (`runs`; none: no line runs for this project) and each failed line's run at the start, by
    `key_of` (`start`; None, missing or not run there: not checked, never said new). `nothing`:
    it changed nothing, and nothing was run."""
    new: list[str] = []
    old: list[str] = []
    new_n = old_n = unknown_n = 0
    unknown = None
    for one in runs:
        if one["state"] == "failed":
            there = start.get(key_of(one))
            names, excused, n, m, k = _against(one, there)
            new, old, new_n, old_n, unknown_n = (
                new + names,
                old + excused,
                new_n + n,
                old_n + m,
                unknown_n + k,
            )
            if k and unknown is None:
                unknown = (there or {}).get("why") or "not run there"
    unrun = [one for one in runs if one["state"] != "passed" and one["state"] != "failed"]
    tests = (
        "none"
        if nothing or not runs
        else "failed"
        if new_n or unknown_n
        else "not_run"
        if unrun
        else "passed"
    )
    code = [one for one in changes if kind_of(one.path) not in NO_TESTS and not is_test(one.path)]
    counted = [_lines(one) for one in code] if all(one.known for one in code) else None
    tested = [one for one in changes if is_test(one.path)]
    return {
        "tests": tests,
        "narrowed": any(one.get("narrowed") for one in runs),
        "counts": {
            "passed": _sum(runs, "passed"),
            "failed": _sum(runs, "failed"),
            "skipped": _sum(runs, "skipped"),
            "new": new_n,
            "at_start": old_n,
            "unknown": unknown_n,
        },
        "new_failures": [_cut(one) for one in new[:NAMES_KEPT]],
        "at_start": [_cut(one) for one in old[:NAMES_KEPT]],
        "start_unknown": unknown,
        "why_not_run": next((one["why"] for one in unrun if one["why"]), None),
        "changed": {
            "files": len(changes),
            "plus": None if counted is None else sum(len(a) for a, _r in counted),
            "minus": None if counted is None else sum(len(r) for _a, r in counted),
        },
        "test_files": {
            "new": sum(not one.existed and not one.gone for one in tested),
            "changed": sum(one.existed and not one.gone for one in tested),
            "deleted": sum(one.existed and one.gone for one in tested),
        },
        "flags": list(flags_of(changes)),
        "nothing": nothing,
    }


def _cut(test_id: str) -> str:
    """A failing test's name, as kept: its last part (`file::Class::test` - the test) where it is
    plain (`PLAIN_NAME`), else `HELD_BACK` - never its printed text."""
    name = test_id.rsplit("::", 1)[-1].strip()[:NAME_CUT]
    return name if PLAIN_NAME.fullmatch(name) and not injection.scan(name) else HELD_BACK


def _named(names: list[str], count: int) -> str:
    """Kept names (`_cut`) as said: the plain ones quoted, a held-back one so."""
    shown = [
        json.dumps(name) if PLAIN_NAME.fullmatch(name) else HELD_BACK for name in names[:NAMES_SAID]
    ]
    more = count - len(shown)
    return f" ({', '.join(shown)}{f' and {more} more' if more > 0 else ''})" if shown else ""


def said(evidence: Evidence | None) -> str:
    """KOLONİ's own one line on a candidate - "tests passed: 4; 2 files, +18 −3; new tests: 1",
    "related tests passed: 2" (a narrowed run: never "tests passed"), "tests failed: 1 new
    ("test_last_two"); 1 failing at the start too", "tests failed: 2 (not checked against the
    start: …)", "tests not run (the suite is slow and none is related)", "changed nothing" - with
    its flags. "" for none (a candidate that stopped: it has no evidence)."""
    if not evidence:
        return ""
    if evidence["nothing"]:
        return "changed nothing"
    counts, parts = evidence["counts"], []
    tests = "related tests" if evidence.get("narrowed") else "tests"
    if evidence["tests"] == "passed":
        passed = counts["passed"]
        parts.append(f"{tests} passed{f': {passed}' if passed is not None else ''}")
    elif evidence["tests"] == "failed":
        failed = []
        if counts["new"]:
            failed.append(f"{counts['new']} new{_named(evidence['new_failures'], counts['new'])}")
        if counts.get("unknown"):
            failed.append(
                f"{counts['unknown']} (not checked against the start: {evidence['start_unknown']})"
            )
        parts.append(f"{tests} failed: {', '.join(failed)}")
    elif evidence["tests"] == "not_run":
        parts.append(f"tests not run ({evidence['why_not_run'] or 'not known why'})")
    if counts["at_start"]:
        names = _named(evidence["at_start"], counts["at_start"])
        parts.append(f"{counts['at_start']} failing at the start too{names}")
    changed = evidence["changed"]
    files = f"{changed['files']} file{'' if changed['files'] == 1 else 's'}"
    parts.append(
        f"{files}, +{changed['plus']} −{changed['minus']}"
        if changed["plus"] is not None
        else f"{files}, lines not counted"
    )
    if new_tests := evidence["test_files"]["new"]:
        parts.append(f"new tests: {new_tests}")
    return "; ".join(parts + evidence["flags"])
