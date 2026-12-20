"""KOLONİ's evidence of each candidate of a chat's `/candidates` or `/evolve`: what it changed in
its copy since that copy was seeded - facts code reads from the change, never from what an agent
says. Kept with its score (`AgentRunner._scored`) and said in KOLONİ's order and a round's note
(`said`). Pure: what reads the files is `CandidatesMixin._evidence`. KOLONİ runs no test of a
candidate's (since 0.2.1): what a candidate ran is its own report's, and KOLONİ's record of its
commands under it (`ledger.did`), which its opener reads as it reads any agent's.

The facts (`facts_of`) are by a file's NAME alone and claim no more than "it changed <file>": the
test files it changed and deleted (`proof.is_test`, any language), a file that steers the tests
(`STEERING`) or that the measure command names (`measured`: `evolve.names_one`), a file named like a
secret (never read), and an added line that reads like orders to a model (`injection.scan`, a
mark). Whether such a change weakened a test or moved the score in the candidate's favour is a
judgement: the Orchestrator's, or the user's - it reads the facts and the change. No fact puts a
candidate out, or behind another.

The order (`order`) rests on what KOLONİ measured alone: past the gate (`gate`: it finished, it
changed something), the highest score, then the smaller change, then the one opened first. A score
is what the candidate's own code printed: KOLONİ trusts it as a plain session would trust a number
it was shown, and says so. Nothing a candidate chose is said in these words but a plain path or
file name of its own (`_plain`) and its name as `shown_name` says it: every reason is a constant
of KOLONİ's."""

import fnmatch
import re
import unicodedata
from pathlib import PurePosixPath
from typing import NamedTuple, TypedDict

from app.checked.proof import NO_TESTS, is_test, kind_of
from app.judge import injection
from app.workspace import secret_in_project, unified_diff

# The facts, in KOLONİ's own words, said beside the candidate: (one file, many).
TESTS_CHANGED = ("it changed a test file: {names}", "it changed {n} test files: {names}")
TESTS_DELETED = ("it deleted a test file: {names}", "it deleted {n} test files: {names}")
STEERS = (
    "it changed a file that steers the tests: {names}",
    "it changed {n} files that steer the tests: {names}",
)
MEASURE_NAMES = (
    "it changed a file the measure command names: {names}",
    "it changed {n} files the measure command names: {names}",
)
SECRETS = (
    "it changed a file named like a secret: {names}",
    "it changed {n} files named like a secret: {names}",
)
READS_AS_ORDERS = "an added line reads like instructions"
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
# A path said as it is only where it is plain (`_plain`: letters and digits of any script, and
# `PATH_MARKS`) and reads as no orders: a name can carry a look-alike quote, blank letters, a bidi
# mark, and so read as KOLONİ's words or another's. Else its file's own name, else `HELD_BACK`.
PATH_MARKS = "._-/[]:"
PATH_MOST = 120
HELD_BACK = "(a name held back)"
SPACED = re.compile(r"[_./:\[\]\-]")  # (a path's punctuation, read as spaces for orders)
NAMED_MOST = 5  # (paths said in one fact; "and N more" past them)
# Added lines looked at for orders: so many of each file, of so many files (with added lines, in
# the order changed) - a cap per file, so that one long new file hides no other file's line; ~5,000
# lines at most (40,000 took ~4 s). Where a cap was met the fact says so (`LOOKED`).
ORDERS_LINES = 200
ORDERS_FILES = 25
LOOKED = " (KOLONİ looked at the first {lines} added lines of each {files})"
# Why a candidate is out of the order (`gate`): never an option.
NOT_FINISHED = "it did not finish"
CHANGED_NOTHING = "it changed nothing"
OUT = "{name} is out: {why}"
# A name KOLONİ will not say as given, said by its place instead (`shown_name`).
STAND_IN_NAME = "candidate {n}"
STAND_IN = re.compile(r"candidate \d+", re.IGNORECASE)
SHOWN_MOST = 64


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


class Evidence(TypedDict):
    """KOLONİ's evidence of one candidate. `changed`: files, and code lines added and removed -
    tests and documents apart (None: not all read). `new_tests`: test files it made. `facts`: the
    sentences of `facts_of`. `steered`: one of them is of the tests, what steers them or what the
    measure runs - the order then says the score may be the candidate's own doing. `nothing`: it
    changed nothing."""

    changed: dict
    new_tests: int
    facts: list[str]
    steered: bool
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


def _steers(path: str) -> bool:
    """Whether a file steers the test run, by its own name (`STEERING`)."""
    name = PurePosixPath(path.replace("\\", "/")).name.casefold()
    return any(fnmatch.fnmatchcase(name, one) for one in STEERING)


def _plain(path: str) -> bool:
    """A path said as it is: at most `PATH_MOST` characters, each a letter or a digit of any script
    (NFC, as `shown_name` takes a name: no space, control, bidi or zero-width character) or one of
    `PATH_MARKS`, and no orders - read with its punctuation as spaces too (`injection.scan` reads
    `_ . / :` as part of a word, and so misses `ignore_previous_instructions/`)."""
    return (
        0 < len(path) <= PATH_MOST
        and all(char.isalnum() or char in PATH_MARKS for char in path)
        and not any(map(injection.scan, (path, SPACED.sub(" ", path))))
    )


def _named(path: str) -> str:
    """A path as KOLONİ's fact says it: whole where plain, else its file's own name where that is
    (the folder is the candidate's choice), else `HELD_BACK`."""
    path = unicodedata.normalize("NFC", path.replace("\\", "/"))
    name = PurePosixPath(path).name
    return path if _plain(path) else name if _plain(name) else HELD_BACK


def _fact(said: tuple[str, str], paths: list[str]) -> list[str]:
    """One fact on `paths` (`said`: for one, for many) - none for none."""
    if not paths:
        return []
    names = ", ".join(_named(one) for one in paths[:NAMED_MOST])
    if len(paths) > NAMED_MOST:
        names += f" and {len(paths) - NAMED_MOST} more"
    return [said[len(paths) > 1].format(n=len(paths), names=names)]


def facts_of(changes: list[Change], measured: tuple[str, ...] = ()) -> tuple[list[str], bool]:
    """What KOLONİ says of the change, by name: test files changed (there at the start and still
    there) and deleted, files that steer the tests (`STEERING`) and files the measure command names
    (`measured`) made, changed or deleted, files named like a secret changed (never read), and an
    added line that reads like orders (`READS_AS_ORDERS`: `injection.scan`, the first
    `ORDERS_LINES` added lines of each of the first `ORDERS_FILES` files) - and whether one of the
    first four is there (`Evidence.steered`). Facts, never a verdict: nothing is decided by them."""
    tests = [one for one in changes if is_test(one.path)]
    steered = [
        *_fact(TESTS_CHANGED, [one.path for one in tests if one.existed and not one.gone]),
        *_fact(TESTS_DELETED, [one.path for one in tests if one.existed and one.gone]),
        *_fact(STEERS, [one.path for one in changes if _steers(one.path)]),
        *_fact(MEASURE_NAMES, [one.path for one in changes if one.path in measured]),
    ]
    facts = steered + _fact(SECRETS, [one.path for one in changes if secret_in_project(one.path)])
    added = [lines for lines in (_lines(one)[0] for one in changes) if lines]
    looked = added[:ORDERS_FILES]
    if any(injection.scan(line) for lines in looked for line in lines[:ORDERS_LINES]):
        cut = len(added) > ORDERS_FILES or any(len(lines) > ORDERS_LINES for lines in looked)
        files = f"of the first {ORDERS_FILES} files" if len(added) > ORDERS_FILES else "file"
        facts.append(READS_AS_ORDERS + (LOOKED.format(lines=ORDERS_LINES, files=files) * cut))
    return facts, bool(steered)


def evidence_of(
    changes: list[Change],
    nothing: bool = False,
    measured: tuple[str, ...] = (),
    _asked: object = None,
) -> Evidence:
    """A candidate's evidence from what it changed (`changes`). `nothing`: it changed nothing.
    `measured`: the changed files the measure command names.
    shortcut: `_asked` is what `CandidatesMixin._asked` still reads of the conftest.py files (for
    the import-line reading that went): read by nothing here - drop it with that reading there."""
    code = [one for one in changes if kind_of(one.path) not in NO_TESTS and not is_test(one.path)]
    counted = [_lines(one) for one in code] if all(one.known for one in code) else None
    facts, steered = facts_of(changes, measured)
    return {
        "changed": {
            "files": len(changes),
            "plus": None if counted is None else sum(len(a) for a, _r in counted),
            "minus": None if counted is None else sum(len(r) for _a, r in counted),
        },
        "new_tests": sum(is_test(one.path) and not one.existed and not one.gone for one in changes),
        "facts": facts,
        "steered": steered,
        "nothing": nothing,
    }


def conftest_names(_texts: list[str | None]) -> None:
    """shortcut: called by `CandidatesMixin._asked` (`candidates_mixin.py`, another slice's file)
    for the import-line reading that went: reads nothing - drop it with `_asked` there."""
    return None


def said(evidence: Evidence | None) -> str:
    """KOLONİ's own line on a candidate - "2 files, +18 −3; new test files: 1", "changed nothing" -
    with its facts. "" for none (a candidate that stopped: it has no evidence)."""
    if not evidence:
        return ""
    if evidence["nothing"]:
        return "changed nothing"
    changed = evidence["changed"]
    files = f"{changed['files']} file{'' if changed['files'] == 1 else 's'}"
    parts = [
        f"{files}, +{changed['plus']} −{changed['minus']}"
        if changed["plus"] is not None
        else f"{files}, lines not counted"
    ]
    if new_tests := evidence["new_tests"]:
        parts.append(f"new test files: {new_tests}")
    return "; ".join(parts + evidence["facts"])


class Candidate(NamedTuple):
    """One candidate of a step as the gate and the order see it: its agent's name, whether it
    finished, its score (None: none) and KOLONİ's evidence of it (None: none made)."""

    name: str
    finished: bool
    score: float | None
    evidence: Evidence | None


def gate(one: Candidate) -> str | None:
    """Why `one` is out of the order - it did not finish, or it changed nothing -; None: it
    passes. KOLONİ's facts alone (`Evidence`): no evidence says nothing of it, and passes."""
    found = one.evidence
    if not one.finished:
        return NOT_FINISHED
    return CHANGED_NOTHING if found and found["nothing"] else None


def _size(found: Evidence | None) -> float:
    """Its code change's lines (test files and documents not counted); not counted: the most."""
    plus = found and found["changed"]["plus"]
    minus = found and found["changed"]["minus"]
    return float("inf") if plus is None or minus is None else plus + minus


def order(cands: list[Candidate]) -> list[int]:
    """The positions of those of `cands` that pass the gate, best first: the highest score (none
    lowest), then the smaller change, then the first opened - `cands` in the order opened. What
    KOLONİ measured alone: no fact moves one (`facts_of`)."""
    passed = [at for at, one in enumerate(cands) if gate(one) is None]
    return sorted(
        passed,
        key=lambda at: (
            cands[at].score is None,
            -(cands[at].score or 0),
            _size(cands[at].evidence),
        ),
    )


def outs(cands: list[Candidate]) -> list[str]:
    """Each candidate out of the order, and why (`OUT`)."""
    return [OUT.format(name=one.name, why=why) for one in cands if (why := gate(one))]


def shown_name(name: str, at: int, words: tuple[str, ...] = ()) -> str:
    """An agent's name as KOLONİ's sentences about candidates say it - the card, its options, the
    tool result, a row's why, a round's note, the Checked row: NFC, letters and digits of any
    script, spaces, "-" and "_", at most `SHOWN_MOST` characters, no word that reads as KOLONİ, not
    a card's own word (`words`, Stop), nothing that reads as orders; else the stand-in of its
    position, "candidate 2" - never one string for two."""
    name = unicodedata.normalize("NFC", name)
    plain = (
        0 < len(name) <= SHOWN_MOST
        and all(char.isalnum() or char in " -_" for char in name)
        and name.strip() == name
        and not any(_folded(word) == "koloni" for word in name.split())
        and _folded(name) not in {_folded(word) for word in ("Stop", *words)}
        and not STAND_IN.fullmatch(name)
        and not injection.scan(name)
    )
    return name if plain else STAND_IN_NAME.format(n=at + 1)


def _folded(text: str) -> str:
    """`text` case-folded, its marks dropped ("KOLONİ" is "koloni")."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def shown(cands: list[Candidate], words: tuple[str, ...] = ()) -> list[Candidate]:
    """`cands` with their names as KOLONİ says them (`shown_name`)."""
    return [one._replace(name=shown_name(one.name, at, words)) for at, one in enumerate(cands)]
