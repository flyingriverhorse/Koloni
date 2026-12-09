"""KOLONİ's evidence of each candidate of a step: what it changed in its copy since that copy was
seeded, what its tests did there, and flags - facts code reads from the change and the runs, never
from what an agent says. Kept with its score on the row (`state["scores"][agent]["evidence"]`) and
said on the pick card, the strip and a round's note (`said`). Who is picked is not decided here.
Pure: what reads the files and runs the tests is `CandidatesMixin._evidence`."""

import json
import re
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
FLAGS = (DELETED_TEST, SKIPPED_TEST, CHANGED_TEST, SECRET_CHANGED, READS_AS_ORDERS)
# A test's name as a candidate chose it: so many said, each cut so - kept a few more.
NAMES_SAID = 2
NAMES_KEPT = 5
NAME_CUT = 60
LINES_SCANNED = 2000  # added lines looked at for orders, at most (a whole new file is all added)
# A test defined (pytest / unittest `def test_x`, jest / vitest / mocha `it("x"` / `test("x"`) and
# one skipped or marked to fail (`@pytest.mark.skip`, `xfail`, `self.skipTest`, `it.skip(`, `xit(`).
# shortcut: by these words alone, in the test files' added and removed lines - a test emptied to
# `pass`, or skipped through a helper or a config, is not seen; read a runner's own collection
# if that is met.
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
    failing tests where its runner names them (`proof_before.failed_ids`), why it was not run."""

    line: str
    cwd: str
    state: str
    counts: dict | None
    failed: list[str]
    why: str | None


def key_of(ran: Ran) -> str:
    """A run's line and folder as one key: the start's run of it is found by this."""
    return f"{ran['cwd']}\n{ran['line']}"


class Evidence(TypedDict):
    """KOLONİ's evidence of one candidate. `tests`: "passed", "failed" (a failure not failing at
    the start too), "not_run" (unknown - never a pass) or "none" (no test line runs for this
    project). `counts`: passed, failed and skipped as the runs counted them, and how many failures
    are new and how many fail at the start too (None: none read). The failing tests' names, as
    their runner gave them, cut and capped. `changed`: files, and code lines added and removed -
    tests and documents apart (None: not all read). `test_files`: new, changed, deleted. `flags`:
    of `FLAGS` (a list: the row's state is JSON). `nothing`: it changed nothing - nothing run."""

    tests: str
    counts: dict
    new_failures: list[str]
    at_start: list[str]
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


def flags_of(changes: list[Change]) -> tuple[str, ...]:
    """What of the change is flagged, in `FLAGS`' order: a test file deleted, or a test defined at
    the start that no line defines now (`DELETED_TEST`); a skip or an expected failure added to a
    test file (`SKIPPED_TEST`); a test file that was there changed, not only added to
    (`CHANGED_TEST`); a secret file changed (`SECRET_CHANGED`, by its name: never read); an added
    line that reads like orders to a reader (`READS_AS_ORDERS`: `injection.scan`, every rule)."""
    found: set[str] = set()
    scanned = 0
    for change in changes:
        if secret_in_project(change.path):
            found.add(SECRET_CHANGED)
        added, removed = _lines(change)
        if is_test(change.path):
            if change.existed and change.gone or _defined(removed) - _defined(added):
                found.add(DELETED_TEST)
            if any(SKIPS.search(line) for line in added):
                found.add(SKIPPED_TEST)
            if change.existed and not change.gone and (removed or not change.known):
                found.add(CHANGED_TEST)
        for line in added[: max(0, LINES_SCANNED - scanned)]:
            if injection.scan(line):
                found.add(READS_AS_ORDERS)
                break
        scanned += len(added)
    return tuple(flag for flag in FLAGS if flag in found)


def _sum(runs: list[Ran], key: str) -> int | None:
    counted = [one["counts"][key] for one in runs if one["counts"]]
    return sum(counted) if counted else None


def _against(mine: Ran, start: Ran | None) -> tuple[list[str], list[str], int, int]:
    """A failed run's failures against the same line's run at the start: the new ones and those
    failing there too, by name and by count. By its tests' ids where its runner names them; else
    by counts, and only where the start's run counted failures - anything not shown failing at the
    start is the candidate's (fail closed)."""
    there = start["failed"] if start and start["state"] == "failed" else []
    if mine["failed"]:
        old = [one for one in mine["failed"] if one in there]
        new = [one for one in mine["failed"] if one not in there]
        return new, old, len(new), len(old)
    failed = max(int((mine["counts"] or {}).get("failed") or 0), 1)
    old_n = 0
    if start is not None and start["state"] == "failed":
        old_n = min(failed, int((start["counts"] or {}).get("failed") or 0))
    return [], [], failed - old_n, old_n


def evidence_of(
    changes: list[Change], runs: list[Ran], start: dict[str, Ran | None], nothing: bool = False
) -> Evidence:
    """A candidate's evidence from what it changed (`changes`), its test lines' runs in its copy
    (`runs`; none: no line runs for this project) and each failed line's run at the start, by
    `key_of` (`start`; None or missing: not run there - its failures are all new). `nothing`: it
    changed nothing, and nothing was run."""
    new: list[str] = []
    old: list[str] = []
    new_n = old_n = 0
    for one in runs:
        if one["state"] == "failed":
            names, there, n, m = _against(one, start.get(key_of(one)))
            new, old, new_n, old_n = new + names, old + there, new_n + n, old_n + m
    unrun = [one for one in runs if one["state"] != "passed" and one["state"] != "failed"]
    tests = (
        "none" if nothing or not runs else "failed" if new_n else "not_run" if unrun else "passed"
    )
    code = [one for one in changes if kind_of(one.path) not in NO_TESTS and not is_test(one.path)]
    counted = [_lines(one) for one in code] if all(one.known for one in code) else None
    tested = [one for one in changes if is_test(one.path)]
    return {
        "tests": tests,
        "counts": {
            "passed": _sum(runs, "passed"),
            "failed": _sum(runs, "failed"),
            "skipped": _sum(runs, "skipped"),
            "new": new_n,
            "at_start": old_n,
        },
        "new_failures": [_cut(one) for one in new[:NAMES_KEPT]],
        "at_start": [_cut(one) for one in old[:NAMES_KEPT]],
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
    """A failing test's name, as kept: its last part (`file::Class::test` - the test), cut."""
    return test_id.rsplit("::", 1)[-1].strip()[:NAME_CUT]


def _named(names: list[str], count: int) -> str:
    """Names a candidate chose, as data: quoted, one that reads like orders held back."""
    shown = [
        json.dumps(name, ensure_ascii=False) if not injection.scan(name) else "(a name held back)"
        for name in names[:NAMES_SAID]
    ]
    more = count - len(shown)
    return f" ({', '.join(shown)}{f' and {more} more' if more > 0 else ''})" if shown else ""


def said(evidence: Evidence | None) -> str:
    """KOLONİ's own one line on a candidate - "tests passed: 4; 2 files, +18 −3; new tests: 1",
    "tests failed: 1 new ("test_last_two"); 1 failing at the start too", "tests not run (the
    suite is slow and none is related)", "changed nothing" - with its flags. "" for none (a
    candidate that stopped: it has no evidence)."""
    if not evidence:
        return ""
    if evidence["nothing"]:
        return "changed nothing"
    counts, parts = evidence["counts"], []
    at_start = (
        f"{counts['at_start']} failing at the start too"
        f"{_named(evidence['at_start'], counts['at_start'])}"
        if counts["at_start"]
        else ""
    )
    if evidence["tests"] == "passed":
        passed = counts["passed"]
        parts.append(f"tests passed{f': {passed}' if passed is not None else ''}")
    elif evidence["tests"] == "failed":
        names = _named(evidence["new_failures"], counts["new"])
        parts.append(f"tests failed: {counts['new']} new{names}")
    elif evidence["tests"] == "not_run":
        parts.append(f"tests not run ({evidence['why_not_run'] or 'not known why'})")
    parts += [at_start] if at_start else []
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
