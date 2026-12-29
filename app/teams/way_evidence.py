"""KOLONİ's evidence of each way of a chat's `/best`: what it changed in
its copy since that copy was seeded - facts code reads from the change, never from what an agent
says. Kept with its values (`AgentRunner._scored`) and said in KOLONİ's order and a round's note
(`said`). Pure: what reads the files is `BestWayMixin._evidence`. KOLONİ runs no test of a
way's (since 0.2.1): what a way ran is its own report's, and KOLONİ's record of its
commands under it (`ledger.did`), which its opener reads as it reads any agent's.

The facts (`facts_of`) are by a file's NAME alone and claim no more than "it changed <file>": the
test files it changed and deleted (`proof.is_test`, any language), a file that steers the tests
(`STEERING`) or that a measure's command names (`measured`: `way_values.names_one`), a file named
like a secret (never read), and an added line that reads like orders to a model (`injection.scan`, a
mark). Whether such a change weakened a test or moved a value in the way's favour is a
judgement: the Orchestrator's, or the user's - it reads the facts and the change. No fact puts a
way out (`gate`: it finished, it changed something), and KOLONİ puts none before another.
Nothing a way chose is said in these words but a plain path or file name of its own (`_plain`)
and its name as `shown_name` says it: every reason is a constant of KOLONİ's."""

import fnmatch
import re
import unicodedata
from pathlib import PurePosixPath
from typing import NamedTuple, TypedDict

from app.checked.proof import NO_TESTS, is_test, kind_of
from app.judge import injection
from app.workspace import secret_in_project, unified_diff

# The facts, in KOLONİ's own words, said beside the way: (one file, many).
TESTS_CHANGED = ("it changed a test file: {names}", "it changed {n} test files: {names}")
TESTS_DELETED = ("it deleted a test file: {names}", "it deleted {n} test files: {names}")
STEERS = (
    "it changed a file that steers the tests: {names}",
    "it changed {n} files that steer the tests: {names}",
)
MEASURE_NAMES = (
    "it changed a file the measure names: {names}",
    "it changed {n} files the measure names: {names}",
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
# Why a way is out (`gate`): never an option.
NOT_FINISHED = "it did not finish"
CHANGED_NOTHING = "it changed nothing"
OUT = "{name} is out: {why}"
# A name KOLONİ will not say as given, said by its place instead (`shown_name`).
STAND_IN_NAME = "way {n}"
STAND_IN = re.compile(r"way \d+", re.IGNORECASE)
SHOWN_MOST = 64


class Change(NamedTuple):
    """One file a way's copy holds otherwise than when it was seeded: whether it was there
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
    """KOLONİ's evidence of one way. `changed`: files, and code lines added and removed -
    tests and documents apart, but where it changed no code every file's (None: not all read).
    `new_tests`: test files it made. `facts`: the sentences of `facts_of`; `measured`: the one of
    `MEASURE_NAMES`. `nothing`: it changed nothing."""

    changed: dict
    new_tests: int
    facts: list[str]
    measured: list[str]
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
    (the folder is the way's choice), else `HELD_BACK`."""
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


def facts_of(changes: list[Change]) -> list[str]:
    """What KOLONİ says of the change, by name: test files changed (there at the start and still
    there) and deleted, files that steer the tests (`STEERING`) made, changed or deleted, files
    named like a secret changed (never read), and an added line that reads like orders
    (`READS_AS_ORDERS`: `injection.scan`, the first
    `ORDERS_LINES` added lines of each of the first `ORDERS_FILES` files). Facts, never a verdict:
    nothing is decided by them."""
    tests = [one for one in changes if is_test(one.path)]
    facts = [
        *_fact(TESTS_CHANGED, [one.path for one in tests if one.existed and not one.gone]),
        *_fact(TESTS_DELETED, [one.path for one in tests if one.existed and one.gone]),
        *_fact(STEERS, [one.path for one in changes if _steers(one.path)]),
        *_fact(SECRETS, [one.path for one in changes if secret_in_project(one.path)]),
    ]
    added = [lines for lines in (_lines(one)[0] for one in changes) if lines]
    looked = added[:ORDERS_FILES]
    if any(injection.scan(line) for lines in looked for line in lines[:ORDERS_LINES]):
        cut = len(added) > ORDERS_FILES or any(len(lines) > ORDERS_LINES for lines in looked)
        files = f"of the first {ORDERS_FILES} files" if len(added) > ORDERS_FILES else "file"
        facts.append(READS_AS_ORDERS + (LOOKED.format(lines=ORDERS_LINES, files=files) * cut))
    return facts


def evidence_of(
    changes: list[Change],
    nothing: bool = False,
    measured: tuple[str, ...] = (),
) -> Evidence:
    """A way's evidence from what it changed (`changes`). `nothing`: it changed nothing.
    `measured`: the changed files a measure's command names."""
    code = [one for one in changes if kind_of(one.path) not in NO_TESTS and not is_test(one.path)]
    # (a job of texts or tests alone: live, a new notice of 13 lines was said as "+0 −0")
    code = code or changes
    counted = [_lines(one) for one in code] if all(one.known for one in code) else None
    return {
        "changed": {
            "files": len(changes),
            "plus": None if counted is None else sum(len(a) for a, _r in counted),
            "minus": None if counted is None else sum(len(r) for _a, r in counted),
        },
        "new_tests": sum(is_test(one.path) and not one.existed and not one.gone for one in changes),
        "facts": facts_of(changes),
        "measured": _fact(MEASURE_NAMES, [one.path for one in changes if one.path in measured]),
        "nothing": nothing,
    }


def said(evidence: Evidence | None, told: bool = False) -> str:
    """KOLONİ's own line on a way - "2 files, +18 −3; new test files: 1", "changed nothing" -
    with its facts. "" for none (a way that stopped: it has no evidence). `told`: to the
    Orchestrator, which hears of a file the measure names too. (To the user that was noise: the
    file they asked to make faster is the one the measure runs, and every way changes it.)"""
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
    return "; ".join(parts + evidence["facts"] + (evidence["measured"] if told else []))


class Way(NamedTuple):
    """One way of a round as the gate sees it: its agent's name, whether it finished and
    KOLONİ's evidence of it (None: none made)."""

    name: str
    finished: bool
    evidence: Evidence | None


def gate(one: Way) -> str | None:
    """Why `one` is out - it did not finish, or it changed nothing -; None: it passes. KOLONİ's
    facts alone (`Evidence`): no evidence says nothing of it, and passes."""
    found = one.evidence
    if not one.finished:
        return NOT_FINISHED
    return CHANGED_NOTHING if found and found["nothing"] else None


def outs(cands: list[Way]) -> list[str]:
    """Each way that is out, and why (`OUT`)."""
    return [OUT.format(name=one.name, why=why) for one in cands if (why := gate(one))]


def shown_name(name: str, at: int) -> str:
    """An agent's name as KOLONİ's sentences about ways say it - the card, its options, the
    tool result, a row's why, a round's note, the Checked row: NFC, letters and digits of any
    script, spaces, "-" and "_", at most `SHOWN_MOST` characters, no word that reads as KOLONİ, not
    a card's own word ("Stop"), nothing that reads as orders; else the stand-in of its
    position, "way 2" - never one string for two."""
    name = unicodedata.normalize("NFC", name)
    plain = (
        0 < len(name) <= SHOWN_MOST
        and all(char.isalnum() or char in " -_" for char in name)
        and name.strip() == name
        and not any(_folded(word) == "koloni" for word in name.split())
        and _folded(name) != "stop"
        and not STAND_IN.fullmatch(name)
        and not injection.scan(name)
    )
    return name if plain else STAND_IN_NAME.format(n=at + 1)


def _folded(text: str) -> str:
    """`text` case-folded, its marks dropped ("KOLONİ" is "koloni")."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def shown(cands: list[Way]) -> list[Way]:
    """`cands` with their names as KOLONİ says them (`shown_name`)."""
    return [one._replace(name=shown_name(one.name, at)) for at, one in enumerate(cands)]
