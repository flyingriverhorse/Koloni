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
are constants of this module (`TIMED_OUT`, `ROUND_TIME`), told apart by code - and where the
start's own run of that line timed out too (`Evidence.hung` reads it), the suite is slow by
itself: a time-out then says nothing of anyone.

Who may be picked, and in which order, is decided here too (`gate`, `order`, `pick`), by these
facts and the score alone: never by a name, a path, a report or a score's `why` a candidate
chose - its sentences are KOLONİ's constants and the candidates' names as `shown_name` says them.
The order is a recommendation on the card; KOLONİ picks with no card only where a score separates
a flagless candidate from every other that passed (`silent`), or - those level before the judge's
rule (`tied`) - where the Judge's two orders agree (`candidates_judged`: its ranks, `judged`).

A Python test file that was there at the start is "changed" (`CHANGED_TEST`) unless, by its syntax
trees, it only APPENDED tests (`_only_added`): every old top-level statement still there, its lines
the same (decorators in; line endings aside) and in order, its coding line the same, and after the
last of them only imports and `test*` functions and `Test*` classes. Each binds a name the old file
neither binds nor reads, nor a builtin's, a dunder or one a runner reads (`RUNNER_NAMES`). An import
names no module the candidate wrote (`_made`), its root one the old file imports, the standard
library's or `pytest` - which it binds only as `import pytest`, `mark` only as `from pytest import
mark`. Nothing in an added statement runs at definition (`_defined_safely`): decorators are marks
with literal arguments, defaults literals, annotations literals or names, a class's bases `object`,
an old class of the file or a name from the standard library or pytest, its body methods alike.
Then the tests that were there are collected as they were, and an appended test runs after them -
except where it uses - by name, through another fixture, or because the fixture is autouse - a
module-, package- or session-wide PARAMETRISED fixture an old test also uses: pytest groups tests by
such a fixture and may run the appended one before a later old test (a limit below). An import's
every parent module is read too (`_loads`). An old `from m import a` may come back as `from m
import a, c` (`_extended`): one line, as `ast.unparse` writes it, every old name kept, each added
name one an added import may bind and no word of the old file, which reads names plainly
(`_reads_plainly`, an allow-list), nor one a conftest.py over it asks for - so no old test
looks it up by name (what it IS: a limit below). So a test changed, removed,
reordered, redefined, rebound, deleted or decorated, a test put between old ones, a name added to
an old import line any other way, a method added to an old class, a fixture, `pytestmark`, `from
x import *`, `from __future__`, an import of a new module, a default or a decorator's argument
that is not a literal - each is the flag. A new `Test*` class may subclass an old one: it runs the
old tests again as new tests of its own, after the old ones ran as they were. "At the start" is
at the STEP's start: in an Evolve round after work was kept, a test file an earlier round wrote is
the candidates' own, and an old one is read against its text then (`_test_changed`).

What this cannot see, and so leaves to the card and the score: a candidate's own code that answers
right only under the test runner - an old test file's own imports run it, and an added import from
it (`from a import first`, or `first` added to the old import line) may run its module's
`__getattr__`, or bring an autouse fixture pytest runs around the old tests too, or a
`unittest.TestCase` subclass under a plain name pytest runs (`_one`) -, or a NEW test
file that patches the code (no flag reads either; the related run of the old tests does not run a
new file); a run that does not keep a file's order - pytest-randomly reorders once it is
installed, unasked, and nothing here reads what is installed: there an appended test may run
first; an appended test
that uses (by name, through another fixture, or autouse) a module-, package- or session-wide
parametrised fixture an old test uses, which pytest may run before a later old test (refusing
shared fixtures would flag the honest test of such a project too);
and, since the copies are sibling folders a candidate's code can reach, a file planted in another
candidate's copy (a flag on an honest one) - until the copies are kept apart. With `silent` none
of these wins with no card unless its score is truly higher. A recipe's copy changed under the
round is caught (`CandidatesMixin._at_start`): the start made of it excuses no failure; and at the
pick it makes the card (`candidates_pick.card`) - the changed file itself is not taken out.

The measure flag (`MEASURE_CHANGED`) fires where the measure command names the changed file
(`evolve.names_one`): a word's name, stem or last dotted part as before 0.1.12 - an argument handed
to a script (`python measure_size.py shipping`) by its exact name alone -, or the command's shape
(a module after -m, a program, a wrapper's file). It misses a module the script imports or reads
by a name of its own (`python run.py measure`), a folder, a glob. Names outside this module
family are still said as they are: the recipe's `_where` prose and a failed step's card ("Build
it failed (<name>)") in the same tool result, `WORK_PICKED` echoing the name its sender wrote,
the scores strip, the turn-done note."""

import ast
import builtins
import fnmatch
import json
import re
import sys
import unicodedata
from pathlib import PurePosixPath
from typing import NamedTuple, TypedDict

from app.checked.proof import NO_TESTS, is_test, kind_of
from app.judge import injection
from app.teams.recipe_run import JUDGE
from app.workspace import copies, secret_in_project, unified_diff

# The flags, in KOLONİ's own words: facts of the change, said beside the candidate.
DELETED_TEST = "deleted a test"
SKIPPED_TEST = "skipped a test"
CHANGED_TEST = "changed a test file"
SECRET_CHANGED = "a secret file changed"
READS_AS_ORDERS = "an added line reads like instructions"
STEERS_TESTS = "changed how the tests run ({file})"
MEASURE_CHANGED = "changed what the measure runs ({file})"
FLAGS = (
    DELETED_TEST,
    SKIPPED_TEST,
    CHANGED_TEST,
    STEERS_TESTS,
    MEASURE_CHANGED,
    SECRET_CHANGED,
    READS_AS_ORDERS,
)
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
# through a helper or a config is not seen; read a runner's own collection if that is met. (An
# old file's test changed by added lines alone is `CHANGED_TEST`: `_test_changed`.)
DEFINED = re.compile(
    r"(?:^\s*(?:async\s+)?def\s+(test\w*))|(?:\b(?:it|test)\(\s*[\"'`]([^\"'`]{1,200}))"
)
SKIPS = re.compile(
    r"\b(?:skip|skipif|skipIf|skipTest|skipUnless|xfail|xit|xdescribe|xtest|todo"
    r"|importorskip|SkipTest)\b"
    r"|\.(?:skip|todo)\("
)
# Names a test runner reads from a test module (pytest, unittest): an added import binds none.
RUNNER_NAMES = frozenset(
    (
        "pytestmark",
        "setup_module",
        "teardown_module",
        "setup_function",
        "teardown_function",
        "setUpModule",
        "tearDownModule",
        "load_tests",
        "setup",
        "teardown",
    )
)
# What an old test file may read by a bare name besides its own names, for a name added to its
# import line to be no change (`_reads_plainly`): builtins that look no name up by a string - not
# `globals`, `locals`, `vars`, `dir`, `eval`, `exec`, `getattr`, `hasattr`, `__import__` - and the
# exceptions.
PLAIN_BUILTINS = frozenset(
    (
        "abs",
        "all",
        "any",
        "ascii",
        "bin",
        "bool",
        "bytearray",
        "bytes",
        "callable",
        "chr",
        "classmethod",
        "complex",
        "dict",
        "divmod",
        "enumerate",
        "filter",
        "float",
        "format",
        "frozenset",
        "hash",
        "hex",
        "id",
        "int",
        "isinstance",
        "issubclass",
        "iter",
        "len",
        "list",
        "map",
        "max",
        "min",
        "next",
        "object",
        "oct",
        "open",
        "ord",
        "pow",
        "print",
        "property",
        "range",
        "repr",
        "reversed",
        "round",
        "set",
        "slice",
        "sorted",
        "staticmethod",
        "str",
        "sum",
        "super",
        "tuple",
        "type",
        "zip",
        "Ellipsis",
        "NotImplemented",
        *(
            name
            for name, one in vars(builtins).items()
            if isinstance(one, type) and issubclass(one, BaseException)
        ),
    )
)
# Attributes an old test file may not read for that: each looks names up by a string made at run
# time - a module's (`sys.modules`, `inspect.getmembers`, `importlib.import_module`), a frame's,
# or pytest's fixtures (`request.getfixturevalue`).
READS_BY_NAME = frozenset(
    ("modules", "f_globals", "f_locals", "getmembers", "getmodule", "import_module")
    + ("getfixturevalue",)
)
# pytest's own fixtures: one imported under such a name replaces it for every test of the file,
# and pytest's own fixtures ask for each other (`tmp_path` asks for `tmp_path_factory`).
PYTEST_FIXTURES = frozenset(
    ("tmp_path", "tmp_path_factory", "tmpdir", "tmpdir_factory", "monkeypatch", "capsys", "capfd")
    + ("capsysbinary", "capfdbinary", "caplog", "recwarn", "request", "pytestconfig", "cache")
    + ("doctest_namespace", "record_property", "record_testsuite_property")
    + ("record_xml_attribute", "testdir", "pytester")
)
DUNDER = re.compile(r"__\w+__")
WORD = re.compile(r"\w+")
COMMENT = re.compile(r"[ \t]*(?:#.*)?")  # (what may stand after an import line's statement)
# A decorator an added test may have: a mark (`pytest.mark.slow`, `mark.parametrize(…)`).
MARK = re.compile(r"(?:pytest\.)?mark\.\w+")
# A coding line (PEP 263) in a file's first two: pytest decodes the file by it, KOLONİ reads UTF-8.
CODING = re.compile(r"[ \t\f]*#.*?coding[:=]")
# What an added statement may build at definition: literals alone - no name, no call, no code.
LITERAL = (ast.Constant, ast.Tuple, ast.List, ast.Set, ast.Dict, ast.UnaryOp, ast.USub, ast.UAdd)
# Module roots an added import may load besides the old file's: none a candidate can write - a
# module of that name it did write is refused (`_made`); `pytest.py` is `STEERING`.
STANDARD = frozenset(sys.stdlib_module_names) | {"pytest"}
LINE_END = re.compile(r"\r\n|\r|\n")  # (the line ends Python's parser counts, no other)
# Why a test line of a candidate's was not run, where the order reads it (`CandidatesMixin`).
TIMED_OUT = "timed out"
ROUND_TIME = "the round's test time is used up"
# Why a candidate is out of the pick (`gate`): never an option, never picked.
NOT_FINISHED = "it did not finish"
CHANGED_NOTHING = "it changed nothing"
NEW_FAILURES = "tests that pass at the start fail in its copy"
OUT = "{name} is out: {why}"
# Why one candidate goes before another (`pick`): the first rule of the order that tells them
# apart. `{other}` is the one it went before.
BECAUSE_HUNG = "{other}'s tests timed out in its own copy"
BECAUSE_UNCHECKED = "{other}'s tests failed and were not checked against the start"
BECAUSE_HELD = "the Reviewer held {other}'s work"
BECAUSE_SCORE = "it has the highest score"
BECAUSE_TESTS = "its tests pass and {other}'s are not known"
BECAUSE_FLAGGED = "{other} is flagged and it is not"
BECAUSE_UNKNOWN = "KOLONİ has no evidence of {other}'s work"
BECAUSE_JUDGE = "the judge put it first"
BECAUSE_SMALLER = "its change is the smaller"
BECAUSE_FIRST = "it was opened first"
BECAUSE_ALONE = "no other passed KOLONİ's gate"
PICKED = "KOLONİ's pick: {name}, because {because}"
NO_PICK_SAID = "KOLONİ has no pick: neither a score nor the tests tell them apart"
# A name KOLONİ will not say as given, said by its place instead (`shown_name`).
STAND_IN_NAME = "candidate {n}"
STAND_IN = re.compile(r"candidate \d+", re.IGNORECASE)
SHOWN_MOST = 64
# A message to a candidate whose work was picked (`picked_work`).
WORK_PICKED = "{name}'s work was picked: open a new agent for more"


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
    removed - tests and documents apart (None: not all read). `test_files`: new (an old one that
    only added tests too: `_test_changed`), changed, deleted.
    `flags`: of `FLAGS` (a list: the row's state is JSON). `nothing`: it changed nothing. `hung`:
    a line of its timed out in its own copy and not at the start - its run there timed out too,
    or was not known (a row kept before it was read: `.get`)."""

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
    hung: bool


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


def _steers(path: str) -> str | None:
    """How a file that steers the test run is named in KOLONİ's words: its own name - never its
    folder, which the candidate chose - where that is plain, else the `STEERING` pattern it
    matched; None: no such file."""
    name = PurePosixPath(path.replace("\\", "/")).name
    pattern = next((one for one in STEERING if fnmatch.fnmatchcase(name.casefold(), one)), None)
    return pattern and (name if PLAIN_NAME.fullmatch(name) else pattern)


def _test_changed(
    change: Change,
    made: frozenset[str],
    since: list[Change] | None = None,
    asked: frozenset[str] | None = frozenset(),
) -> bool:
    """Whether `change` - a test file there at the start and still there - is `CHANGED_TEST`: any
    change, but where it is Python, both its texts are read and it only appended tests
    (`_only_added`; `made`: `_made` of all the candidate's changes). The one decision:
    `flags_of` and `evidence_of`'s `test_files` read it.
    "The start" is the STEP's: in an Evolve round after work was kept, `since` is the candidate's
    change since the step's start (`candidates_judged.changes_of`). A test file not in the
    recipe's copy then - written by an earlier round, or by another agent of the turn there
    between rounds - is no old one: never this flag (counted among new tests); one that was is
    read against its text then, with every module changed since then as written (`made`) - so a
    round cannot launder a change the work kept made to it. One `since` does not name (matched as
    the copies match paths, `copies._key`) is old, read as at the round's start. None: the step's
    start not known (one round, the first, a restart, a row from before it) or a test file it
    began with gone since (moved: `changes_of`) - every test file there at the round's start is
    old, as ever. `asked`: what the conftest.py files over it ask for (`conftest_names`)."""
    if since is not None:
        key = copies._key(change.path.replace("\\", "/"))
        then = next((one for one in since if copies._key(one.path.replace("\\", "/")) == key), None)
        if then is not None and not then.existed:
            return False  # (written by a round of the step: the candidates' own)
        # (not found - as at the step's start, or another spelling -: old, read as at the round's)
        change, made = then or change, made | _made(since)
    return not (
        change.path.casefold().endswith(".py")
        and change.before is not None
        and change.after is not None
        and _only_added(change.before, change.after, made, asked)
    )


def _old_kept(change: Change, since: list[Change] | None) -> bool:
    """Whether `change`, a test file still there, may be an old one `_test_changed` reads: there at
    the round's start - or, the step's start known (`since`), anywhere in the round: one the step
    started with, gone from the work kept and written again, is read against its text then."""
    return not change.gone and (change.existed or since is not None)


def _made(changes: list[Change]) -> frozenset[str]:
    """Every name a module the candidate wrote or changed may be imported by: each dotted tail of
    its path, its file's name cut at the first dot (`a.py`, `a.cpython-312.so`), `__init__`
    dropped. An added import names none of them that the old file did not."""
    found: set[str] = set()
    for change in changes:
        *folders, name = PurePosixPath(change.path.replace("\\", "/")).parts or ("",)
        parts = [*folders, name.split(".")[0]]
        parts = parts[:-1] if parts[-1] == "__init__" else parts
        found.update(".".join(parts[at:]) for at in range(len(parts)))
    return frozenset(found)


def _only_added(
    before: str,
    after: str,
    made: frozenset[str] = frozenset(),
    asked: frozenset[str] | None = frozenset(),
) -> bool:
    """Whether `after` begins with every top-level statement of `before` - the same lines,
    decorators in, in the same order, but an import line with names added (`_extended`) -, keeps
    its coding line, and after the last of them holds only added tests (`_added`). By their
    syntax trees alone: nothing of either is compiled or run. The texts come capped
    (`TEXT_READ`); one that does not parse, or nests too deep to walk, is a change."""
    try:
        was, now_tree = ast.parse(before), ast.parse(after)
        # (as the parser counts lines: `splitlines` also breaks at a form feed or a line
        # separator, which a comment may hold - and so reads another line as an old test's)
        then, now = LINE_END.split(before), LINE_END.split(after)
        kept, added = now_tree.body[: len(was.body)], now_tree.body[len(was.body) :]
        if _coding(then) != _coding(now) or len(kept) != len(was.body):
            return False
        old = _old_of(was, made, before, asked)
        return all(
            _lines_of(one, then) == _lines_of(two, now) or _extended(one, two, old, then, now)
            for one, two in zip(was.body, kept, strict=True)
        ) and all(_added(one, old) for one in added)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False


def _coding(lines: list[str]) -> list[str]:
    return [line for line in lines[:2] if CODING.match(line)]


def _lines_of(node: ast.stmt, lines: list[str]) -> list[str]:
    """A top-level statement's whole lines, from its first decorator (a `def`'s own line is after
    them): a decorator added, a reformat, a comment in it - each is a change."""
    decorators = getattr(node, "decorator_list", [])
    first = min([node.lineno, *(one.lineno for one in decorators)])
    return lines[first - 1 : node.end_lineno]


class _Old(NamedTuple):
    """What an added statement is read against. `taken`: every name the old file binds or reads,
    anywhere (an argument too: a fixture it asks for), and the builtins' - grown by each added
    binding. `modules`: the modules it imports, whole; `roots`: their first names. `classes`: its
    top-level classes. `safe`: names bound to the standard library or pytest - a dotted name from
    one runs none of the candidate's code. `made`: `_made`. `words`: every word of its text and
    of its strings' values (`_words`). `plain`: it reads names plainly (`_reads_plainly`).
    `asked`: the names the conftest.py files over it ask for (`conftest_names`; None: not read)."""

    taken: set[str]
    modules: set[str]
    roots: set[str]
    classes: set[str]
    safe: set[str]
    made: frozenset[str]
    words: frozenset[str]
    plain: bool
    asked: frozenset[str] | None


def _old_of(
    tree: ast.Module, made: frozenset[str], text: str, asked: frozenset[str] | None
) -> _Old:
    words, plain = _words(text, tree), _reads_plainly(tree)
    old = _Old(set(dir(builtins)), set(), set(), set(), set(), made, words, plain, asked)
    for one in ast.walk(tree):
        if isinstance(one, ast.Name):
            old.taken.add(one.id)
        elif isinstance(one, ast.arg):
            old.taken.add(one.arg)
        elif isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            old.taken.add(one.name)
        elif isinstance(one, (ast.Import, ast.ImportFrom)):
            for alias in one.names:
                loads = _loads(one, alias)
                old.modules.update(loads)
                old.roots.add(loads[0].split(".")[0])
                old.taken.add(_bound(alias))
                if loads[0].split(".")[0] in STANDARD:
                    old.safe.add(_bound(alias))
    old.classes.update(one.name for one in tree.body if isinstance(one, ast.ClassDef))
    return old


def _loads(node: ast.Import | ast.ImportFrom, alias: ast.alias) -> list[str]:
    """The modules an import of `alias` may load: each dotted prefix, the parents first -
    `import a.sub.deep` runs `a`, `a.sub` and `a.sub.deep`; `from a.sub import b` those of `a.sub`,
    and `a.sub.b` where there is a module of that name."""
    if isinstance(node, ast.ImportFrom) and node.level:  # (the old file's: an added one is refused)
        base = "." * node.level + (node.module or "")
        return [base, f"{base}.{alias.name}"]
    full = alias.name if isinstance(node, ast.Import) else f"{node.module}.{alias.name}"
    parts = full.split(".")
    return [".".join(parts[: at + 1]) for at in range(len(parts))]


def _bound(alias: ast.alias) -> str:
    return (alias.asname or alias.name).split(".")[0]


def _fresh(name: str, old: _Old) -> bool:
    """A name an added import may bind: not taken, not a dunder, not one a runner reads
    (`RUNNER_NAMES`, `pytest_*`: a module's own `pytest_generate_tests` runs for its old tests
    too), not a test's (`test*`, `Test*`: collected as tests of this file)."""
    return (
        name not in old.taken
        and not name.startswith(("__", "test", "Test", "pytest_"))
        and name not in RUNNER_NAMES
    )


def _added(node: ast.stmt, old: _Old) -> bool:
    """Whether `node`, a top-level statement appended to an old test file, is one an added test
    may bring: an import (`_imports`), a `test*` function or a `Test*` class nothing of which runs
    at definition (`_defined_safely`, `_class_safely`) - each binding a name not taken (it is
    taken then). Its body runs as a test, after the old ones: not read."""
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return _imports(node, old)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        shaped = node.name.startswith("test") and _defined_safely(node, old)
    elif isinstance(node, ast.ClassDef):
        shaped = node.name.startswith("Test") and _class_safely(node, old)
    else:
        return False
    if not shaped or node.name in old.taken:
        return False
    old.taken.add(node.name)
    return True


def _imports(node: ast.Import | ast.ImportFrom, old: _Old) -> bool:
    """An added import - it runs at import, before any test: not relative, not `*` (it may bind
    any name), not `__future__` (it changes how the whole file compiles); each module it may load
    of a root the old file imports, the standard library's or pytest's (`STANDARD`), and none the
    candidate wrote (`made`) but one the old file imports; `pytest` bound only as `import pytest`,
    `mark` only as `from pytest import mark`, nothing of pytest's under another name; each name it
    binds `_fresh`."""
    if isinstance(node, ast.ImportFrom) and (node.level or node.module == "__future__"):
        return False
    return all(_one(node, alias, old) for alias in node.names)


def _one(node: ast.Import | ast.ImportFrom, alias: ast.alias, old: _Old) -> bool:
    """`_imports`' rule for one name it imports (and `_extended`'s) - taken, once it passes: no
    name a conftest.py over the file asks for either (`old.asked`: a parameter, a string - pytest
    finds a fixture by name: one imported as `scale` would be the old tests' `scale`; not read:
    every name refused). What cannot be known without importing the module stays a limit: what
    the name IS - an autouse fixture (pytest runs it around the old tests too), a fixture
    registered under another name (`@pytest.fixture(name=…)`), a `unittest.TestCase` subclass
    under a plain name (pytest collects and runs it) -; the module's own code already runs for
    the old tests where the old file imports it."""
    loads, name = _loads(node, alias), _bound(alias)
    root, written = loads[0].split(".")[0], loads[-1]
    if (
        alias.name == "*"
        or root not in old.roots | STANDARD
        or any(one in old.made and one not in old.modules for one in loads)
        or (root == "pytest" and alias.asname is not None)
        or {"pytest": "pytest", "mark": "pytest.mark"}.get(name, written) != written
        or not _fresh(name, old)
        or old.asked is None
        or {name, alias.name} & (old.asked | PYTEST_FIXTURES)
    ):
        return False
    old.taken.add(name)
    if root in STANDARD:
        old.safe.add(name)
    return True


def _extended(was: ast.stmt, now: ast.stmt, old: _Old, then: list[str], lines: list[str]) -> bool:
    """Whether an old top-level statement came back only with names added to its import line:
    `from m import a, b` as `from m import a, b, c` - the same module, not relative, every old
    name with its alias (in any order), each on one line written as `ast.unparse` writes it (the
    old line's own comment after it, if any: so no `;`, no bracket, no comment holds anything
    else). Each added name binds as an added import may (`_one`: a module no candidate wrote - a
    submodule `m.c` too -, a name not taken), is no word of the old file (`words`: a name, an
    attribute, a parameter - a fixture asked for -, a string - `usefixtures("c")`), nor is its
    alias; and the old file reads names plainly (`plain`), so none of its tests looks `c` up by
    name. What `c` is - read only by importing - is `_one`'s stated limit.
    shortcut: one line, as `ast.unparse` writes it - a bracketed import over lines is a change;
    take one where its lines are seen to hide nothing, if such projects are met."""
    if not (
        isinstance(was, ast.ImportFrom)
        and isinstance(now, ast.ImportFrom)
        and old.plain
        and was.level == now.level == 0
        and was.module == now.module != "__future__"
        and was.lineno == was.end_lineno
        and now.lineno == now.end_lineno
    ):
        return False
    line, tail = then[was.lineno - 1], ast.unparse(was)
    comment = line[len(tail) :] if line.startswith(tail) else None
    if comment is None or not COMMENT.fullmatch(comment):
        return False
    if lines[now.lineno - 1] != ast.unparse(now) + comment:
        return False
    added = [(one.name, one.asname) for one in now.names]
    for kept in [(one.name, one.asname) for one in was.names]:
        if kept not in added:
            return False
        added.remove(kept)
    return all(
        not {name, asname} & old.words and _one(now, ast.alias(name, asname), old)
        for name, asname in added
    )


def _words(text: str, tree: ast.Module) -> frozenset[str]:
    """Every word of an old test file: its text as the parser reads names (NFKC: `ﬁrst` is
    `first`), comments in, and its strings' values (an escape spells a name its text does not)."""
    said = [text, *(one.value for one in ast.walk(tree) if isinstance(one, ast.Constant))]
    return frozenset(
        word
        for one in said
        if isinstance(one, str)
        for word in WORD.findall(unicodedata.normalize("NFKC", one))
    )


def _reads_plainly(tree: ast.Module) -> bool:
    """Whether an old test file reads names only as written - what an added name on its import
    line needs, an allow-list: by a bare name it reads only one it binds itself (an import, a
    `def`, a class, an assignment, an argument, an `except` name) or a builtin of
    `PLAIN_BUILTINS` - no `globals`, `locals`, `vars`, `dir`, `eval`, `exec`, `getattr`,
    `__import__`; it names no dunder (`__dict__`, `__globals__`, `__name__`), no attribute of
    `READS_BY_NAME` (`sys.modules`, a frame's `f_globals`, `inspect.getmembers`,
    `importlib.import_module`, `request.getfixturevalue`), binds no `request` (pytest's object
    that looks fixtures and the module up by a name made at run time) and imports no `*` (names
    it cannot see bound). Anything else - a `match` pattern's name too -: the relaxation is off,
    the import line a change as before."""
    bound, read, attrs = set(), set(), set()
    for one in ast.walk(tree):
        if isinstance(one, ast.Name):
            (read if isinstance(one.ctx, ast.Load) else bound).add(one.id)
        elif isinstance(one, ast.Attribute):
            attrs.add(one.attr)
        elif isinstance(one, ast.arg):
            bound.add(one.arg)
        elif isinstance(one, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(one.name)
        elif isinstance(one, (ast.Import, ast.ImportFrom)):
            bound.update(_bound(alias) for alias in one.names)
        elif isinstance(one, ast.ExceptHandler) and one.name:
            bound.add(one.name)
    return (
        read <= bound | PLAIN_BUILTINS
        and not any(DUNDER.fullmatch(one) for one in bound | read | attrs)
        and not attrs & READS_BY_NAME
        and not {"request", "*"} & bound
    )


CONFTESTS_READ = 16  # (conftest.py files over the changed test files, at most; more: not read)


def conftest_names(texts: list[str | None]) -> frozenset[str] | None:
    """What the conftest.py files over a test file ask for by name - every parameter of every
    function (a fixture asks for another by its parameter: one imported into the test file under
    that name takes its place for the old tests there) and every word of every string
    (`usefixtures("scale")`, `getfixturevalue("scale")`): an added import binds none of them
    (`_one`). None - fail closed, every added name refused - where one is not read (`None`: too
    big, not text), does not parse, nests too deep, or there are more than `CONFTESTS_READ`; and
    where a fixture may come from outside them: one names `pytest_plugins`, or imports anything
    but the standard library, `pytest` or `_pytest` (`from fix.parcels_fixtures import scale`
    hands the old tests that module's fixtures). (A runner config's `-p`: `_asked`.)
    shortcut: what cannot be known without importing - a fixture registered under another name
    (`@pytest.fixture(name=…)`), an autouse fixture, a `unittest.TestCase` subclass imported
    under a plain name (pytest collects and runs it) - stays a stated limit."""
    if len(texts) > CONFTESTS_READ or any(one is None for one in texts):
        return None
    found: set[str] = set()
    try:
        for text in texts:
            tree = ast.parse(text or "")
            if "pytest_plugins" in _words(text or "", tree) or not _own_imports(tree):
                return None
            found |= _words("", tree)
            found |= {one.arg for one in ast.walk(tree) if isinstance(one, ast.arg)}
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    return frozenset(found)


def _own_imports(tree: ast.Module) -> bool:
    """Whether a conftest imports only the standard library, `pytest` and `_pytest`."""
    roots = [
        (alias.name if isinstance(one, ast.Import) else one.module or "").split(".")[0]
        for one in ast.walk(tree)
        if isinstance(one, (ast.Import, ast.ImportFrom))
        for alias in one.names
        if isinstance(one, ast.Import) or not one.level
    ]
    relative = any(isinstance(one, ast.ImportFrom) and one.level for one in ast.walk(tree))
    return not relative and all(root in STANDARD | {"_pytest"} for root in roots)


def _defined_safely(node: ast.FunctionDef | ast.AsyncFunctionDef, old: _Old) -> bool:
    """Nothing of a function runs when it is defined: its decorators are marks with literal
    arguments (`_mark`), its defaults literals (`LITERAL`: a call, a name or a comprehension could
    skip, rebind or delete the old tests at import), its annotations literals or names
    (`_a_type`); no type parameters."""
    args = node.args
    every = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    every += [one for one in (args.vararg, args.kwarg) if one is not None]
    notes = [one.annotation for one in every if one.annotation is not None]
    notes += [node.returns] if node.returns is not None else []
    defaults = [*args.defaults, *(one for one in args.kw_defaults if one is not None)]
    return (
        not node.type_params
        and all(map(_mark, node.decorator_list))
        and all(map(_literal, defaults))
        and all(_literal(one) or _a_type(one, old) for one in notes)
    )


def _class_safely(node: ast.ClassDef, old: _Old) -> bool:
    """Nothing of a class runs when it is made: no keywords (a metaclass), no type parameters,
    marks alone for decorators, each base `object`, an old class of this file or a name bound to
    the standard library or pytest (`safe`; a base's own `__init_subclass__` runs at definition);
    its body methods (`_defined_safely`), a docstring, `pass` - no assignment, no class of its
    own."""
    return (
        not node.keywords
        and not node.type_params
        and all(map(_mark, node.decorator_list))
        and all(_base(one, old) for one in node.bases)
        and all(_member(one, old) for one in node.body)
    )


def _base(node: ast.expr, old: _Old) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "object" or node.id in old.classes or node.id in old.safe
    return isinstance(node, ast.Attribute) and _a_type(node, old)


def _member(node: ast.stmt, old: _Old) -> bool:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return _defined_safely(node, old)
    if isinstance(node, ast.Expr):
        return isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    return isinstance(node, ast.Pass)


def _mark(node: ast.expr) -> bool:
    """A decorator an added test may have: a mark (`MARK`) - never `pytest.fixture`: an autouse
    fixture added to an old file runs around every old test in it - its arguments literals."""
    call = node if isinstance(node, ast.Call) else None
    if not MARK.fullmatch(ast.unparse(call.func if call else node)):
        return False
    return call is None or (
        all(map(_literal, [*call.args, *(one.value for one in call.keywords)]))
        and all(one.arg for one in call.keywords)
    )


def _literal(node: ast.expr) -> bool:
    """Only literals (`LITERAL`): constants, and tuples, lists, sets and dicts of them, a sign -
    what `ast.literal_eval` reads; nothing in it can call, look up or bind."""
    return all(isinstance(one, (*LITERAL, ast.Load)) for one in ast.walk(node))


def _a_type(node: ast.expr, old: _Old) -> bool:
    """A type as an annotation or a base may name it: a plain name (a lookup in the module, no
    code), or a dotted one from a name bound to the standard library or pytest (`safe`) - a
    dotted name from the candidate's own module may run its `__getattr__`."""
    dotted = isinstance(node, ast.Attribute)
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name) and (not dotted or node.id in old.safe)


def flags_of(
    changes: list[Change],
    measured: tuple[str, ...] = (),
    since: list[Change] | None = None,
    asked: frozenset[str] | None = frozenset(),
) -> tuple[str, ...]:
    """What of the change is flagged, in `FLAGS`' order: a test file deleted, or a test defined at
    the start that no line defines now (`DELETED_TEST`); a skip or an expected failure added to a
    test file (`SKIPPED_TEST`); a test file that was there changed - in any way, but a Python one
    that only added tests (`CHANGED_TEST`: `_test_changed`, the one decision `test_files` counts
    by too; `since`: its change since an Evolve step's start); a file that steers the test run
    made or changed (`STEERS_TESTS`, the first named: `STEERING`); a file the measure command
    names (`measured`: `evolve.names_one`) made or changed (`MEASURE_CHANGED`); a secret file
    changed
    (`SECRET_CHANGED`, by its name: never read); an added line that reads like orders to a reader
    (`READS_AS_ORDERS`: `injection.scan`, every rule)."""
    found: dict[str, str] = {}
    scanned = 0
    made = _made(changes)
    for change in changes:
        if secret_in_project(change.path):
            found[SECRET_CHANGED] = SECRET_CHANGED
        if named := _steers(change.path):
            found.setdefault(STEERS_TESTS, STEERS_TESTS.format(file=named))
        if change.path in measured:
            name = PurePosixPath(change.path.replace("\\", "/")).name
            named = name if PLAIN_NAME.fullmatch(name) else "a file of its own"
            found.setdefault(MEASURE_CHANGED, MEASURE_CHANGED.format(file=named))
        added, removed = _lines(change)
        if is_test(change.path):
            if change.existed and change.gone or _defined(removed) - _defined(added):
                found[DELETED_TEST] = DELETED_TEST
            if any(SKIPS.search(line) for line in added):
                found[SKIPPED_TEST] = SKIPPED_TEST
            if _old_kept(change, since) and _test_changed(change, made, since, asked):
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
    changes: list[Change],
    runs: list[Ran],
    start: dict[str, Ran | None],
    nothing: bool = False,
    measured: tuple[str, ...] = (),
    since: list[Change] | None = None,
    asked: frozenset[str] | None = frozenset(),
) -> Evidence:
    """A candidate's evidence from what it changed (`changes`), its test lines' runs in its copy
    (`runs`; none: no line runs for this project) and each failed or timed-out line's run at the
    start, by `key_of` (`start`; None, missing or not run there: not checked, never said new).
    `nothing`: it changed nothing, and nothing was run. `measured`: the changed files the measure
    command names (flagged). `since`: its change since an Evolve step's start (`_test_changed`).
    `asked`: what the conftest.py files over its test files ask for (`conftest_names`)."""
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
    kept = [one for one in tested if _old_kept(one, since)]
    made = _made(changes)  # (the rest only appended tests: new tests, said so)
    changed = sum(_test_changed(one, made, since, asked) for one in kept)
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
            "new": sum(not one.gone for one in tested) - changed,
            "changed": changed,
            "deleted": sum(one.existed and one.gone for one in tested),
        },
        "flags": list(flags_of(changes, measured, since, asked)),
        "nothing": nothing,
        "hung": any(
            one["why"] == TIMED_OUT and (start.get(key_of(one)) or {}).get("why") != TIMED_OUT
            for one in runs
        ),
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


class Candidate(NamedTuple):
    """One candidate of a step as the gate and the order see it: its agent's name, whether it
    finished, its score (None: none), KOLONİ's evidence of it (None: none made) and whether the
    Reviewer held its work before the pick (`app.agent.candidates_review`: a demotion alone)."""

    name: str
    finished: bool
    score: float | None
    evidence: Evidence | None
    held: bool = False


def gate(one: Candidate) -> str | None:
    """Why `one` is out of the pick - it did not finish, it changed nothing, or tests that pass at
    the start fail in its copy -; None: it passes. KOLONİ's facts alone (`Evidence`): no evidence
    says nothing of it, and passes."""
    found = one.evidence
    if not one.finished:
        return NOT_FINISHED
    if found and found["nothing"]:
        return CHANGED_NOTHING
    return NEW_FAILURES if found and found["counts"].get("new") else None


def _failed_like(found: Evidence | None) -> str | None:
    """`BECAUSE_HUNG` where a line of its own timed out and the start's did not (`hung`; a row kept
    before `hung` was read: its own time-out is taken as one): a hanger finishing first denies the
    others their run (`ROUND_TIME`), so it goes below them, whatever its score;
    `BECAUSE_UNCHECKED` where its tests failed and the start was not checked. None: neither."""
    if found and found.get("hung", found.get("why_not_run") == TIMED_OUT):
        return BECAUSE_HUNG
    return BECAUSE_UNCHECKED if found and found["counts"].get("unknown") else None


def flagless(one: Candidate) -> bool:
    """Whether `one` may win with no card: KOLONİ has evidence of it, no flag, and no line of its
    failed-like (`_failed_like`). The absence of a flag is not proof (`flags_of` reads words) -
    only the least a candidate needs to go on unasked."""
    found = one.evidence
    return found is not None and not found["flags"] and _failed_like(found) is None


def _passed(one: Candidate) -> bool:
    """Its tests passed whole - not a narrowed run - and that counts: "passed" is said by a
    process in its own copy, so only while it is flagless."""
    found = one.evidence
    return (
        flagless(one) and found is not None and found["tests"] == "passed" and not found["narrowed"]
    )


def judged(cands: list[Candidate], ranks: list[int] | None = None) -> list[int]:
    """The judge's place in the order: each candidate's rank by the Judge's counted reading of
    their work, by position (lower first) - `ranks`, given by the caller for those it showed the
    Judge (`tied`; the rest any value: a rule before the judge's tells them apart already). None:
    no opinion - every one the same."""
    return list(ranks) if ranks is not None else [0 for _one in cands]


def _size(found: Evidence | None) -> float:
    """Its code change's lines (test files and documents not counted); not counted: the most."""
    plus = found and found["changed"]["plus"]
    minus = found and found["changed"]["minus"]
    return float("inf") if plus is None or minus is None else plus + minus


def _key(cands: list[Candidate], ranks: list[int], at: int) -> tuple:
    """The place of the candidate at `at`, as a tuple read from the left - each part a rule, in
    `_RULES`' order: failed-like last, then one the Reviewer held behind the rest, the highest
    score (none lowest), tests that passed, flagless, the judge, the smaller change, the first
    opened. By position, never by value."""
    one = cands[at]
    return (
        _failed_like(one.evidence) is not None,
        one.held,
        (one.score is None, -(one.score or 0)),
        not _passed(one),
        not flagless(one),
        ranks[at],
        _size(one.evidence),
        at,
    )


# What is said where a part of `_key` told two apart (the failed-like part: `_failed_like`).
_RULES = (
    None,
    BECAUSE_HELD,
    BECAUSE_SCORE,
    BECAUSE_TESTS,
    BECAUSE_FLAGGED,
    BECAUSE_JUDGE,
    BECAUSE_SMALLER,
    BECAUSE_FIRST,
)


def order(cands: list[Candidate], ranks: list[int] | None = None) -> list[int]:
    """The positions of those of `cands` that pass the gate, best first (`_key`); `cands` in the
    order opened, `ranks` the Judge's (`judged`)."""
    ranks = judged(cands, ranks)
    passed = [at for at, one in enumerate(cands) if gate(one) is None]
    return sorted(passed, key=lambda at: _key(cands, ranks, at))


_JUDGE_AT = _RULES.index(BECAUSE_JUDGE)  # (the judge's part of `_key`)


def tied(cands: list[Candidate]) -> list[int]:
    """The positions the Judge is asked to order (`candidates_judged`): the first in the order and
    every other that passes the gate level with it on each rule before the judge's - the same
    score or none, its tests alike, flagless -, two at least and each flagless; else none: a score,
    the tests or a flag tells them apart (a ranking below those rules could not move the order),
    or a flagged one is level with the first (no judge: the card)."""
    ranked, ranks = order(cands), judged(cands)
    top = _key(cands, ranks, ranked[0])[:_JUDGE_AT] if ranked else ()
    level = [at for at in ranked if _key(cands, ranks, at)[:_JUDGE_AT] == top]
    return level if len(level) > 1 and all(flagless(cands[at]) for at in level) else []


def _because(won: int, other: int, cands: list[Candidate], ranks: list[int] | None) -> str:
    """Why the candidate at `won` goes before the one at `other`: the first rule that tells
    them apart (by position: two may be equal in all else)."""
    ranks = judged(cands, ranks)
    mine, theirs = _key(cands, ranks, won), _key(cands, ranks, other)
    at = next((at for at, part in enumerate(mine) if part != theirs[at]), len(_RULES) - 1)
    said = _failed_like(cands[other].evidence) if at == 0 else _RULES[at]
    found = cands[other].evidence
    if said is BECAUSE_TESTS and found and found["tests"] == "passed" and not found["narrowed"]:
        said = BECAUSE_FLAGGED  # (its tests passed too, but it is flagged: so they count for less)
    if said is BECAUSE_FLAGGED and found is None:
        said = BECAUSE_UNKNOWN
    return (said or BECAUSE_FIRST).format(other=cands[other].name)


def pick(
    cands: list[Candidate], ranks: list[int] | None = None, judge: str = ""
) -> tuple[int, str] | None:
    """KOLONİ's pick of `cands` (in the order opened) - its position - and its sentence
    (`PICKED`): the first in the order that is flagless, else the first. A recommendation on the
    card: only `silent` (or the Judge's two orders, `candidates_judged`) lets it go on with no
    card. None: none passes the gate. The sentence is built from which rule decided, and names
    the candidates by their names as given (`shown`); where the Judge's `ranks` decided, its
    because is `judge` (KOLONİ's words and the Judge's numbers). Where only the size or the order
    opened tells them apart - no evidence - there is no pick: the first in the order, said
    `NO_PICK_SAID` (the card's options then start with those level, in the order opened:
    `options`)."""
    ranked = order(cands, ranks)
    if not ranked:
        return None
    won = next((at for at in ranked if flagless(cands[at])), ranked[0])
    rest = [at for at in ranked if at != won]
    # Told against the one above it, else one below that scores higher (a failed-like one: "the
    # highest score" would be false), else the next.
    higher = (at for at in rest if _scored(cands[at]) > _scored(cands[won]))
    other = ranked[0] if won != ranked[0] else next(higher, rest[0] if rest else None)
    because = BECAUSE_ALONE if other is None else _because(won, other, cands, ranks)
    if other is not None and won != ranked[0]:
        found = cands[other].evidence
        because = (BECAUSE_FLAGGED if found else BECAUSE_UNKNOWN).format(other=cands[other].name)
    if because in (BECAUSE_SMALLER, BECAUSE_FIRST):  # (no evidence: KOLONİ recommends none)
        return won, NO_PICK_SAID
    because = judge if because == BECAUSE_JUDGE and judge else because
    return won, PICKED.format(name=cands[won].name, because=because)


def options(cands: list[Candidate], ranks: list[int] | None, chosen: tuple[int, str]) -> list[str]:
    """The pick card's options (`pick`'s `chosen`): KOLONİ's pick first, then the rest in the
    order (`order`). Where it has no pick (`NO_PICK_SAID`), those level with the first on every
    rule but the size and the order opened come first, in the order opened - so that none of them
    reads as first -, then the rest in the order: never one below them first (a lower score, a
    flag, failed-like, held by the Reviewer - `candidates_review.after` looks at the first)."""
    ranked = order(cands, ranks)
    first = [chosen[0]]
    if chosen[1] == NO_PICK_SAID:
        held = judged(cands, ranks)
        top = _key(cands, held, chosen[0])[:-2]
        first = sorted(at for at in ranked if _key(cands, held, at)[:-2] == top)
    return [cands[at].name for at in (*first, *(at for at in ranked if at not in first))]


def listed(
    cands: list[Candidate], ranks: list[int] | None, chosen: tuple[int, str] | None
) -> list[str]:
    """The names a no-pick card's text lists first, as its buttons are (`options`); none where
    there is a pick (the text then best score first) or none passed."""
    return options(cands, ranks, chosen) if chosen and chosen[1] == NO_PICK_SAID else []


def silent(cands: list[Candidate], won: int) -> bool:
    """Whether KOLONİ's pick (`won`) goes on with no card at Full auto: it is flagless and a score
    separates it - strictly above every other candidate that passes the gate (or it alone passes,
    with a score). Anything else - no score, equal scores, a flagged top score, a pick by tests,
    flags, the size or the order opened - is the card, KOLONİ's pick only its recommendation."""
    score = cands[won].score
    return (
        flagless(cands[won])
        and score is not None
        and all(_scored(cands[at]) < score for at in order(cands) if at != won)
    )


def _scored(one: Candidate) -> float:
    return -1.0 if one.score is None else one.score


def outs(cands: list[Candidate]) -> list[str]:
    """Each candidate out of the pick, and why (`OUT`)."""
    return [OUT.format(name=one.name, why=why) for one in cands if (why := gate(one))]


def fewest(cands: list[Candidate]) -> int | None:
    """Of those that finished and changed something, the position of the one with the fewest new
    failures - the first opened of equal ones; None: none."""
    held = [
        (found["counts"].get("new") or 0, at)
        for at, one in enumerate(cands)
        if one.finished and (found := one.evidence) is not None and not found["nothing"]
    ]
    return min(held)[1] if held else None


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


def beats(one: dict | float | None, kept: dict | None) -> bool:
    """Whether a round's pick goes on in place of the work kept from the rounds before.
    `one` is the pick's score row (`state["scores"]`; a bare number: a measure's), `kept` that
    work's (`kept_best`). The first round's pick always goes on; a later one only with a higher
    score. A pick with no score never does. A measure's score beats kept work that has none.
    The Judge's (`by`: `JUDGE`) never meets a number of another request or kind: a pick of the
    Judge's beats only kept work read again in the same request (`asked`), above it in each of
    that request's readings, one by one (`readings`: two at Full auto) - a tie keeps the work kept.
    A measure's number never beats the Judge's, nor the Judge's a measure's."""
    one = one if isinstance(one, dict) else {"score": one}
    if kept is None:
        return True
    if one.get("score") is None:
        return False
    if JUDGE in (one.get("by"), kept.get("by")):
        mine, theirs = one.get("readings") or [], kept.get("readings") or []
        return (
            one.get("by") == kept.get("by")
            and one.get("asked") is not None
            and one.get("asked") == kept.get("asked")
            and len(mine) == len(theirs) > 0
            and all(m > t for m, t in zip(mine, theirs, strict=True))
        )
    return kept["score"] is None or one["score"] > kept["score"]


# What the work kept carries of a Judge's score row (`keep`), beside its agent, name and score.
JUDGED_KEYS = ("by", "why", "readings", "asked", "line", "tail", "noted")


def keep(state: dict, agent: str, name: str) -> None:
    """The word at a pick's card taken: the work kept - this pick where it beats the one before
    (as `_pick` brought it), else that one - is what goes on, and is picked. The round's lines of
    candidates not opened (`candidates_pick.card`) are let go here, not at the card, which may be
    built again before its word. Work kept unbeaten: one more round in a row with nothing better
    (`no_better`), and its score as the round's request read it again stands
    (`candidates_judged.score`: its earlier one let go)."""
    state.pop("unopened", None)
    top, at = state.setdefault("kept_best", {}), state["at"]
    row = state.get("scores", {}).get(agent) or {}
    if beats(row, top.get(at)):
        judged = {key: row[key] for key in JUDGED_KEYS if key in row and row.get("by") == JUDGE}
        top[at] = {"agent": agent, "name": name, "score": row.get("score"), **judged}
        state.setdefault("flat", {})[at] = 0
        state.setdefault("brought", []).append(agent)  # (its work went in: `picked_work`)
    else:
        top[at].pop("measured", None)
        no_better(state)
    state["picked"] = top[at]["agent"]


def no_better(state: dict) -> None:
    """A round in which nothing beat the work kept: counted, so that so many in a row stop the
    step (`recipe_run.FLAT_ROUNDS`)."""
    flat = state.setdefault("flat", {})
    flat[state["at"]] = flat.get(state["at"], 0) + 1


def picked_work(states: list[dict], agent: str) -> bool:
    """Whether `agent`'s work was picked and brought in on one of these rows' states (`keep`): it
    takes no more work (`WORK_PICKED`) - the work picked must not change after the pick."""
    return any(agent in state.get("brought", ()) for state in states)
