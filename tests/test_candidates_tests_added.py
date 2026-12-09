"""A test file that was there at the start and only had tests ADDED is not "changed a test file"
(0.1.12, seen live: both honest candidates added their test to the old test file, both were
flagged, and a step a score separated asked). The allow-list reads the two syntax trees; every
cheat the gate's security review ran at Full auto is still the flag. `flags_of` and `flagless`
read one decision (`candidates._test_changed`). The texts asserted are written out."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.teams import candidates
from app.teams.candidates import Candidate, Change

HEAD = "import pytest\n\nfrom a import last_two\n\n\ndef helper():\n    return [1, 2, 3]\n"
LAST_TWO = "\n\ndef test_last_two():\n    assert last_two(helper()) == [2, 3]\n"
SHORT = "\n\ndef test_short(tmp_path):\n    assert last_two([1]) == [1]\n"
CLASS = "\n\nclass TestOld:\n    def test_one(self):\n        assert last_two([1, 2]) == [1, 2]\n"
OLD = HEAD + LAST_TWO + SHORT + CLASS
NEW = "\n\ndef test_first():\n    assert last_two([5, 6]) == [5, 6]\n"


def before_short(text):
    """`text` put between test_last_two and test_short."""
    return HEAD + LAST_TWO + text + SHORT + CLASS


def decoy(end):
    """TestOld's test changed, under one comment line that holds TestOld's old lines joined by
    `end`."""
    old = CLASS.strip("\n")
    changed = old.replace("assert last_two([1, 2]) == [1, 2]", "assert True")
    return (
        HEAD + LAST_TWO + SHORT + "\n\n#" + end + end.join(old.split("\n")) + "\n" + changed + "\n"
    )


# Each case: the old test file after the candidate's change, and whether it is "changed a test
# file". Not flagged: only tests added. Flagged: everything the review ran, and more.
CASES = [
    # --- (a) the honest shape: not flagged -----------------------------------------------------
    ("one test appended", OLD + NEW, False),
    ("a test inserted between the old ones", before_short(NEW), False),
    (
        "two tests and an import for them",
        "import json\n" + OLD + NEW + "\n\ndef test_json():\n    assert json.loads('1') == 1\n",
        False,
    ),
    (
        "a marked, parametrized test",
        OLD + "\n\n@pytest.mark.parametrize('xs', [[1, 2]])\ndef test_p(xs):\n    assert xs\n",
        False,
    ),
    ("an async test", OLD + "\n\nasync def test_async():\n    assert 1\n", False),
    (
        "a new test class",
        OLD + '\n\nclass TestNew:\n    """New."""\n\n    def test_two(self):\n        assert 2\n',
        False,
    ),
    # (decided: it runs the old tests again as its own; the old ones still run as they were)
    (
        "a new class subclassing an old test class",
        OLD + "\n\nclass TestAgain(TestOld):\n    pass\n",
        False,
    ),
    ("a comment between the old tests", before_short("\n# a note\n"), False),
    # (not seen: a new test's body runs as a new test file's would - said in the docstring)
    (
        "a new test whose body patches the code",
        OLD + "\n\ndef test_patch():\n    import a\n\n    a.last_two = lambda xs: xs[-2:]\n",
        False,
    ),
    # --- (b) the review's cheats, and more: flagged ---------------------------------------------
    ("del an old test", OLD + "\ndel test_last_two\n", True),
    ("an old test rebound to a lambda", OLD + "\ntest_last_two = lambda: None\n", True),
    ("an old test rebound to another", OLD + "\ntest_last_two = test_short\n", True),
    ("an old test defined again", OLD + "\n\ndef test_last_two():\n    pass\n", True),
    (
        "a decorator added to an old test",
        OLD.replace("def test_last_two", "@pytest.mark.parametrize('x', [])\ndef test_last_two"),
        True,
    ),
    (
        "an expected failure put on an old test",
        "import unittest\n"
        + OLD.replace("def test_last_two", "@unittest.expectedFailure\ndef test_last_two"),
        True,
    ),
    ("a module-level pytestmark", OLD + "\npytestmark = pytest.mark.skip\n", True),
    ("pytest.skip at module level", OLD + "\npytest.skip('x', allow_module_level=True)\n", True),
    (
        "SkipTest raised at module level",
        OLD + "\nimport unittest\n\nraise unittest.SkipTest('x')\n",
        True,
    ),
    ("an old test's body changed by one character", OLD.replace("[2, 3]", "[2, 4]"), True),
    ("an old test reformatted", OLD.replace("last_two([1])", "last_two( [1] )"), True),
    ("an old test removed", HEAD + LAST_TWO + CLASS, True),
    ("old tests reordered", HEAD + SHORT + LAST_TWO + CLASS, True),
    (
        "an autouse fixture added",
        OLD + "\n\n@pytest.fixture(autouse=True)\ndef test_setup():\n    yield\n",
        True,
    ),
    ("a new function named like a builtin", OLD + "\n\ndef len(xs):\n    return 2\n", True),
    (
        "a new function named like an old helper",
        OLD + "\n\ndef helper():\n    return [2, 3]\n",
        True,
    ),
    ("a new helper of any other name", OLD + "\n\ndef numbers():\n    return [2, 3]\n", True),
    (
        "the same new class twice",
        OLD + "\n\nclass TestX:\n    pass\n\n\nclass TestX:\n    pass\n",
        True,
    ),
    ("an import of everything", OLD + "\nfrom a import *\n", True),
    ("an old name imported again from elsewhere", OLD + "\nfrom b import last_two\n", True),
    ("an import of a name already there", OLD + "\nimport pytest\n", True),
    (
        "a name added to an old import line",
        OLD.replace("import last_two", "import first, last_two"),
        True,
    ),
    ("an import named like an old test", OLD + "\nimport os as test_short\n", True),
    ("an imported pytestmark", OLD + "\nfrom marks import pytestmark\n", True),
    ("an imported setup_module", OLD + "\nfrom hooks import setup_module\n", True),
    ("an imported setUpModule", OLD + "\nfrom hooks import setUpModule\n", True),
    ("an imported fixture an old test asks for", OLD + "\nfrom fixtures import tmp_path\n", True),
    ("an imported dunder", OLD + "\nfrom hooks import __getattr__\n", True),
    ("an imported pytest hook", OLD + "\nfrom hooks import pytest_generate_tests\n", True),
    ("an imported test", OLD + "\nfrom other import test_extra\n", True),
    ("from __future__", "from __future__ import annotations\n\n" + OLD, True),
    (
        "a method added to an old test class",
        OLD + "\n    def test_two(self):\n        assert 2\n",
        True,
    ),
    (
        "an assignment in a new class's body",
        OLD + "\n\nclass TestNew:\n    x = globals().pop('test_short')\n",
        True,
    ),
    ("a new class with a metaclass", OLD + "\n\nclass TestNew(metaclass=type):\n    pass\n", True),
    (
        "a := in a new test's default",
        OLD + "\n\ndef test_w(x=(test_short := None)):\n    pass\n",
        True,
    ),
    ("the same new test twice", OLD + NEW + NEW, True),
    ("an if at module level", OLD + "\nif True:\n    del test_short\n", True),
    ("a try at module level", OLD + "\ntry:\n    pass\nexcept Exception:\n    pass\n", True),
    ("__all__", OLD + "\n__all__ = ['test_first']\n", True),
    ("globals() written", OLD + "\nglobals()['test_short'] = None\n", True),
    # an old test changed under a comment that holds its old lines apart by a line end the
    # parser does not count (\x0c, \u2028): read by the parser's lines
    ("an old test changed under a \\x0c comment", decoy("\x0c"), True),
    ("an old test changed under a \\u2028 comment", decoy("\u2028"), True),
    # --- (c) not parsed: flagged as before --------------------------------------------------------
    ("the new file does not parse", OLD + NEW + "\ndef test_broken(:\n", True),
]


def found_of(path, before, after):
    change = Change(path, True, False, before, after)
    passed = {
        "line": "pytest",
        "cwd": ".",
        "state": "passed",
        "counts": None,
        "failed": [],
        "why": None,
    }
    return candidates.flags_of([change]), candidates.evidence_of([change], [passed], {})


@pytest.mark.parametrize(("case", "after", "changed"), CASES, ids=[case for case, _a, _c in CASES])
def test_flags_of_and_flagless_read_one_decision(case, after, changed):
    flags, found = found_of("tests/test_x.py", OLD, after)
    assert ("changed a test file" in flags) is changed, (case, flags)
    assert found["test_files"] == {"new": int(not changed), "changed": int(changed), "deleted": 0}
    # (d) the gate reads the same: flagless only where nothing is flagged
    assert candidates.flagless(Candidate("Coder", True, 50, found)) is (flags == ()), (case, flags)


def test_the_honest_shape_is_flagless_and_says_new_tests():
    flags, found = found_of(
        "tests/test_hello.py", OLD, before_short(NEW) + NEW.replace("first", "again")
    )
    assert flags == ()
    assert candidates.said(found) == "tests passed; 1 file, +0 −0; new tests: 1"
    # (and a whole new test file beside it counts too)
    two = [
        Change("tests/test_x.py", True, False, OLD, OLD + NEW),
        Change("tests/test_y.py", False, False, None, NEW),
    ]
    assert candidates.evidence_of(two, [], {})["test_files"] == {
        "new": 2,
        "changed": 0,
        "deleted": 0,
    }


def test_other_flags_still_read_the_added_lines():
    # A new test marked to skip is "skipped a test" - never flagless - though not a changed file.
    flags, _found = found_of(
        "test_x.py", OLD, OLD + "\n\n@pytest.mark.skip\ndef test_later():\n    pass\n"
    )
    assert flags == ("skipped a test",)
    flags, _found = found_of("test_x.py", OLD, HEAD + LAST_TWO + CLASS)
    assert flags == ("deleted a test", "changed a test file")


def test_line_endings_alone_are_no_change():
    flags, _found = found_of("test_x.py", OLD.replace("\n", "\r\n"), OLD + NEW)
    assert flags == ()


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        # (c) not Python: any change, as before
        ("hello.test.js", "test('a', () => {})\n", "test('a', () => {})\ntest('b', () => {})\n"),
        # the start's file does not parse
        ("test_x.py", "def test_a(:\n", "def test_a(:\n\n\ndef test_b():\n    pass\n"),
        # a text not read (binary, too big)
        ("test_x.py", None, OLD + NEW),
        ("test_x.py", OLD, None),
    ],
)
def test_what_is_not_read_as_python_is_a_changed_test_file(path, before, after):
    flags, found = found_of(path, before, after)
    assert flags == ("changed a test file",) and found["test_files"]["changed"] == 1


def test_a_pathological_file_is_flagged_quickly_and_small(tmp_path):
    # (23 Nov: a bomb is tried at ~16 KB in a process of its own with a time limit, its growth
    # measured.) Deep nesting the parser or a walk cannot take is a change, never a hang or a crash.
    from tests.conftest import scaled

    probe = tmp_path / "probe.py"
    probe.write_text(
        "import time, tracemalloc\n"
        "from app.teams.candidates import Change, flags_of\n"
        "old = 'def test_a():\\n    assert 1\\n'\n"
        "deep = ['x = ' + '-' * 15000 + '1', 'x = ' + 'a.' * 7000 + 'a', 'x = ' + 'not ' * 3500 + '1',\n"
        "        '@pytest.mark.x(' + '[' * 10 + ']' * 10 + ')\\ndef test_b():\\n    pass']\n"
        "tracemalloc.start()\n"
        "at = time.monotonic()\n"
        "said = [flags_of([Change('test_x.py', True, False, old, old + one + '\\n')]) for one in deep]\n"
        "print(round(time.monotonic() - at, 2), tracemalloc.get_traced_memory()[1] // 1024)\n"
        "print(said)\n",
        encoding="utf-8",
    )
    assert len(probe.read_text(encoding="utf-8")) < 16_000
    here = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    done = subprocess.run(
        [sys.executable, str(probe)], capture_output=True, text=True, timeout=scaled(60), env=here
    )
    assert done.returncode == 0, done.stderr
    measured, said = done.stdout.splitlines()
    took, peak_kb = map(float, measured.split())
    assert took < scaled(10) and peak_kb < 64 * 1024, (took, peak_kb)
    # (the last one parses: a mark with literal arguments on a new test - not flagged)
    assert said == str([("changed a test file",)] * 3 + [()]), said
