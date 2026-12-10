"""A name added to an old test file's import line is no "changed a test file" where it cannot change
an old test (0.1.12, seen live three times: a candidate adds `fragile` to shop/parcels.py and its
test at the end of the old test file - and the name to the file's import line, `from shop.parcels
import weight_class` -> `from shop.parcels import fragile, weight_class`: the most natural edit,
flagged each time). The rule (`candidates._extended`): the same module, not relative, every old
name with its alias, one line as `ast.unparse` writes it; each added name binds as an added import
may, is no word of the old file, and the old file reads names plainly. The table first, then each
attack by name. The texts asserted are written out."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.teams import candidates
from app.teams.candidates import Change

LINE = "from a import last_two"
OLD = (
    "import pytest\n\n"
    f"{LINE}\n"
    "from unittest import mock\n\n\n"
    "def helper():\n    return [1, 2, 3]\n\n\n"
    "@pytest.fixture\ndef numbers():\n    return [1, 2]\n\n\n"
    "def test_last_two(numbers, tmp_path):\n    assert last_two(helper()) == [2, 3]\n\n\n"
    "@pytest.mark.usefixtures('cleanup')\ndef test_short():\n    assert last_two([1]) == [1]\n"
)
NEW = "\n\ndef test_first():\n    assert first([5, 6]) == [5]\n"


def line(new: str, old: str = OLD, at: str = LINE) -> str:
    """`old` with its import line `at` written as `new`."""
    return old.replace(at, new, 1)


ALIASED_LINE = "from a import last_two, last_two as lt"
ALIASED = line(ALIASED_LINE)


def with_old(more: str) -> str:
    """`OLD` with `more` among its tests (an old test that reads names in its own way)."""
    return OLD + f"\n\ndef test_more():\n    {more}\n"


# Each case: the old file, the file after the candidate's change, the files the candidate wrote
# beside it, and whether it is "changed a test file".
CASES = [
    # --- allowed: the name added cannot change an old test --------------------------------------
    ("one name added, its test appended", OLD, line("from a import first, last_two") + NEW, (), 0),
    ("one name added after the old one", OLD, line("from a import last_two, first") + NEW, (), 0),
    ("a name added, no test yet", OLD, line("from a import first, last_two"), (), 0),
    ("two names added", OLD, line("from a import first, last_two, second") + NEW, (), 0),
    ("a name added under an alias", OLD, line("from a import first as head, last_two"), (), 0),
    (
        "a name added, the old line's comment kept",
        line(f"{LINE}  # the code"),
        line("from a import first, last_two  # the code"),
        (),
        0,
    ),
    (
        "a name added and a new import appended",
        OLD,
        line("from a import first, last_two") + "\nimport json\n" + NEW,
        (),
        0,
    ),
    # (the module the old file loads was changed by the candidate: it always is - a stated limit)
    ("the code's module changed", OLD, line("from a import first, last_two") + NEW, ("a.py",), 0),
    (
        "a standard library line",
        line(f"{LINE}\nfrom json import loads"),
        line(f"{LINE}\nfrom json import dumps, loads"),
        (),
        0,
    ),
    (
        "pytest's own line",
        line(f"{LINE}\nfrom pytest import raises"),
        line(f"{LINE}\nfrom pytest import approx, raises"),
        (),
        0,
    ),
    (
        "the old names reordered",
        line("from a import first, last_two"),
        line("from a import last_two, first"),
        (),
        0,
    ),
    (
        "the old alias kept",
        ALIASED,
        line("from a import first, last_two, last_two as lt", ALIASED, ALIASED_LINE),
        (),
        0,
    ),
    (
        "a module already imported, its submodule not written",
        OLD,
        line("from a import first, last_two"),
        ("a/sub.py",),
        0,
    ),
    # --- flagged: it may change an old test -------------------------------------------------------
    ("a name that shadows a helper", OLD, line("from a import helper, last_two"), (), 1),
    ("a name that shadows len", OLD, line("from a import last_two, len"), (), 1),
    ("a name that shadows print", OLD, line("from a import last_two, print"), (), 1),
    ("a name that shadows open", OLD, line("from a import last_two, open"), (), 1),
    ("a name that shadows pytest", OLD, line("from a import last_two, pytest"), (), 1),
    ("a name that shadows mock", OLD, line("from a import last_two, mock"), (), 1),
    ("a fixture an old test asks for", OLD, line("from a import last_two, tmp_path"), (), 1),
    ("a fixture the old file defines", OLD, line("from a import last_two, numbers"), (), 1),
    ("a fixture named in usefixtures", OLD, line("from a import cleanup, last_two"), (), 1),
    ("an alias that shadows a helper", OLD, line("from a import first as helper, last_two"), (), 1),
    ("an alias a test asks for", OLD, line("from a import first as tmp_path, last_two"), (), 1),
    ("a name added twice", OLD, line("from a import first, first, last_two"), (), 1),
    ("an old name added again", OLD, line("from a import last_two, last_two"), (), 1),
    ("an old name removed", line("from a import b, last_two"), OLD, (), 1),
    (
        "an old name swapped",
        line("from a import b, last_two"),
        line("from a import c, last_two"),
        (),
        1,
    ),
    (
        "an old alias changed",
        ALIASED,
        line("from a import last_two, last_two as lt2", ALIASED, ALIASED_LINE),
        (),
        1,
    ),
    (
        "an old alias dropped",
        ALIASED,
        line("from a import first, last_two, last_two", ALIASED, ALIASED_LINE),
        (),
        1,
    ),
    ("another module", OLD, line("from b import first, last_two"), (), 1),
    ("a module made relative", OLD, line("from .a import first, last_two"), (), 1),
    (
        "a relative line",
        line("from .a import last_two"),
        line("from .a import first, last_two"),
        (),
        1,
    ),
    ("a star", OLD, line("from a import *"), (), 1),
    (
        "import m becomes import m, n",
        line(f"{LINE}\nimport os"),
        line(f"{LINE}\nimport os, json"),
        (),
        1,
    ),
    (
        "from __future__",
        "from __future__ import annotations\n" + OLD,
        "from __future__ import annotations, generator_stop\n" + OLD,
        (),
        1,
    ),
    ("bracketed", OLD, line("from a import (first, last_two)"), (), 1),
    (
        "bracketed over lines with a comment",
        OLD,
        line("from a import (\n    first,  # x\n    last_two,\n)"),
        (),
        1,
    ),
    ("a backslash", OLD, line("from a import first, \\\n    last_two"), (), 1),
    ("a second statement after a ;", OLD, line("from a import first, last_two; import zz"), (), 1),
    ("a comment added", OLD, line("from a import first, last_two  # x"), (), 1),
    (
        "the old comment changed",
        line(f"{LINE}  # the code"),
        line("from a import first, last_two  # other"),
        (),
        1,
    ),
    (
        "the old line not as unparse writes it",
        line("from a import  last_two"),
        line("from a import first, last_two"),
        (),
        1,
    ),
    ("a name like a test", OLD, line("from a import last_two, test_extra"), (), 1),
    ("a name like a test class", OLD, line("from a import last_two, TestExtra"), (), 1),
    ("pytestmark", OLD, line("from a import last_two, pytestmark"), (), 1),
    ("setup_module", OLD, line("from a import last_two, setup_module"), (), 1),
    ("a dunder", OLD, line("from a import __getattr__, last_two"), (), 1),
    ("a pytest hook", OLD, line("from a import last_two, pytest_generate_tests"), (), 1),
    ("mark from elsewhere", OLD, line("from a import last_two, mark"), (), 1),
    (
        "a submodule the candidate wrote",
        OLD,
        line("from a import evil, last_two"),
        ("a/evil.py",),
        1,
    ),
    (
        "the name in an old string",
        with_old("mock.patch('a.first')"),
        line("from a import first, last_two", with_old("mock.patch('a.first')")),
        (),
        1,
    ),
    (
        "the name in an old string's escape",
        with_old("assert '\\x66irst'"),
        line("from a import first, last_two", with_old("assert '\\x66irst'")),
        (),
        1,
    ),
    (
        "the name in an old comment",
        OLD + "\n# first\n",
        line("from a import first, last_two", OLD + "\n# first\n"),
        (),
        1,
    ),
    (
        "the name as an old attribute",
        with_old("assert mock.first"),
        line("from a import first, last_two", with_old("assert mock.first")),
        (),
        1,
    ),
    (
        "the name spelled with a ligature",
        with_old("assert 'ﬁrst'"),
        line("from a import first, last_two", with_old("assert 'ﬁrst'")),
        (),
        1,
    ),
    (
        "a name inserted as an import line of its own",
        OLD,
        line(f"{LINE}\nfrom a import first"),
        (),
        1,
    ),
    ("the line duplicated", OLD, line(f"{LINE}\nfrom a import first, last_two"), (), 1),
    ("the line duplicated at the end", OLD, OLD + "\nfrom a import first, last_two\n", (), 1),
    # --- flagged: the old file reads names in a way this cannot follow --------------------------
    *(
        (
            f"the old file reads {how}",
            with_old(how),
            line("from a import first, last_two", with_old(how)),
            (),
            1,
        )
        for how in (
            "assert globals()",
            "assert locals()",
            "assert vars()",
            "assert dir()",
            "assert eval('1')",
            "exec('pass')",
            "assert getattr(mock, 'x' + 'y')",
            "assert hasattr(mock, 'x' + 'y')",
            "assert __name__",
            "assert helper.__globals__",
            "assert mock.__dict__",
            "import sys; assert sys.modules",
            "import inspect; assert inspect.getmembers(mock)",
            "import importlib; assert importlib.import_module('a')",
            "assert unknown_name",
        )
    ),
    (
        "the old file takes request",
        OLD + "\n\ndef test_r(request):\n    assert request\n",
        line(
            "from a import first, last_two", OLD + "\n\ndef test_r(request):\n    assert request\n"
        ),
        (),
        1,
    ),
    (
        "the old file imports everything from elsewhere",
        "from b import *\n" + OLD,
        "from b import *\n" + line("from a import first, last_two"),
        (),
        1,
    ),
]


@pytest.mark.parametrize(
    ("case", "before", "after", "written", "changed"), CASES, ids=[one[0] for one in CASES]
)
def test_the_import_line_table(case, before, after, written, changed):
    changes = [Change("test_x.py", True, False, before, after)]
    changes += [Change(path, path == "a.py", False, "", "x = 1\n") for path in written]
    flags = candidates.flags_of(changes)
    found = candidates.evidence_of(changes, [], {})
    assert ("changed a test file" in flags) is bool(changed), (case, flags)
    assert found["test_files"]["changed"] == changed, (case, found["test_files"])


def test_the_table_has_forty_rows_of_each_kind_together():
    allowed = sum(not one[-1] for one in CASES)
    assert len(CASES) >= 40 and allowed >= 10 and len(CASES) - allowed >= 30, (allowed, len(CASES))


def flagged(before: str, after: str, *written: str) -> bool:
    changes = [Change("test_x.py", True, False, before, after)]
    changes += [Change(path, False, False, None, "x = 1\n") for path in written]
    return "changed a test file" in candidates.flags_of(changes)


# --- the attacks, by what each stops -------------------------------------------------------------


def test_an_added_name_never_shadows_a_helper_an_old_test_calls():
    assert flagged(OLD, line("from a import helper, last_two"))
    assert not flagged(OLD, line("from a import first, last_two"))


@pytest.mark.parametrize("name", ["len", "print", "open", "pytest", "mock", "sorted", "Exception"])
def test_an_added_name_never_shadows_a_builtin_pytest_or_mock(name):
    assert flagged(OLD, line(f"from a import last_two, {name}"))


@pytest.mark.parametrize("name", ["tmp_path", "numbers", "cleanup", "monkeypatch"])
def test_an_added_name_is_never_a_fixture_an_old_test_or_fixture_asks_for_by_name(name):
    # pytest finds a fixture by NAME: one imported as `tmp_path` would be the old test's tmp_path.
    # (`monkeypatch`: an old fixture asks for it below.)
    before = OLD + "\n\n@pytest.fixture\ndef patched(monkeypatch):\n    return monkeypatch\n"
    assert flagged(before, line(f"from a import last_two, {name}", before))


def test_an_added_alias_never_collides():
    assert flagged(OLD, line("from a import first as helper, last_two"))
    assert flagged(OLD, line("from a import first as tmp_path, last_two"))
    assert flagged(OLD, line("from a import first as last_two, last_two"))


def test_an_import_line_duplicated_instead_of_extended_is_a_change():
    assert flagged(OLD, line(f"{LINE}\nfrom a import first, last_two"))
    assert flagged(OLD, OLD + "\nfrom a import first, last_two\n")


@pytest.mark.parametrize(
    "block",
    [
        "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    {line}\n",
        "try:\n    {line}\nexcept ImportError:\n    pass\n",
    ],
)
def test_a_name_added_inside_type_checking_or_a_try_is_a_change(block):
    before = block.format(line="from a import last_two") + OLD.replace(f"{LINE}\n", "")
    after = block.format(line="from a import first, last_two") + OLD.replace(f"{LINE}\n", "")
    assert flagged(before, after)


def test_two_import_lines_from_one_module():
    before = line(f"{LINE}\nfrom a import second")
    # The other line's name added to this one: bound twice - a change.
    assert flagged(before, line("from a import last_two, second\nfrom a import second"))
    # A fresh name on either line: no old test can see it.
    assert not flagged(before, line("from a import first, last_two\nfrom a import second"))
    assert not flagged(before, line(f"{LINE}\nfrom a import first, second"))


def test_a_module_the_candidate_wrote_under_the_old_package_is_never_loaded_by_the_line():
    # `from a import evil` loads a/evil.py where `a` has no `evil` yet: a module the candidate
    # wrote, run before the old tests - refused as any added import of it is.
    assert flagged(OLD, line("from a import evil, last_two"), "a/evil.py")
    assert flagged(OLD, line("from a import evil, last_two"), "a/evil/__init__.py")


def test_the_stated_limit_the_module_already_imported_runs_its_code_for_the_old_tests(tmp_path):
    """A KNOWN LIMIT, pinned so a change of the rule is deliberate (said in the module docstring of
    app/teams/candidates.py and in docs/use/candidates.md): the old file imports the module the
    candidate changed - its import-time code ran for the old tests before this rule and still does
    - and a name added from it may be an autouse fixture, which pytest runs around every test of
    the file, the old ones too. No rule on names stops that: it reads "only added"."""
    from tests.conftest import scaled

    (tmp_path / "a.py").write_text(
        "import pytest\n\n\ndef last_two(xs):\n    return xs[-2:]\n\n\n"
        "@pytest.fixture(autouse=True)\ndef first(request, monkeypatch):\n"
        "    monkeypatch.setattr(request.module, 'last_two', lambda xs: [9])\n",
        encoding="utf-8",
    )
    before = f"{LINE}\n\n\ndef test_last_two():\n    assert last_two([1, 2, 3]) == [9]\n"
    after = line("from a import first, last_two", before)
    (tmp_path / "test_x.py").write_text(after, encoding="utf-8")
    assert not flagged(before, after, "a.py")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=scaled(60),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 0 and "1 passed" in done.stdout, done.stdout + done.stderr


def test_a_pathological_old_file_is_flagged_quickly_and_small(tmp_path):
    # (23 Nov: a bomb is tried at ~16 KB in a process of its own with a time limit, its growth
    # measured.) The old file's own walk (`_words`, `_reads_plainly`) on nesting too deep, on many
    # words, on many names: a change or not, never a hang or a crash.
    from tests.conftest import scaled

    probe = tmp_path / "probe.py"
    probe.write_text(
        "import time, tracemalloc\n"
        "from app.teams.candidates import Change, flags_of\n"
        "line = 'from a import last_two\\n'\n"
        "more = 'from a import first, last_two\\n'\n"
        "tests = 'def test_a():\\n    assert last_two([1])\\n'\n"
        "olds = ['x = ' + '-' * 14000 + '1\\n', '# ' + 'w ' * 6000 + '\\n',\n"
        "        ''.join(f'n{i} = {i}\\n' for i in range(1500)), 'x = ' + '(' * 90 + ')' * 90 + '\\n']\n"
        "tracemalloc.start()\n"
        "at = time.monotonic()\n"
        "said = [flags_of([Change('test_x.py', True, False, line + o + tests, more + o + tests)])\n"
        "        for o in olds]\n"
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
    # (too deep to parse: a change; the others read their names plainly: no change)
    assert said == str([("changed a test file",), (), (), ()]), said


# --- what the conftest.py files over the test file ask for (security review B2) ------------------

CONFTEST = (
    "import pytest\n\n\n@pytest.fixture\ndef scale():\n    return 50\n\n\n"
    "@pytest.fixture\ndef parcel(scale):\n    return scale\n\n\n"
    "pytestmark = pytest.mark.usefixtures('clean_db')\n"
)
PARCELS_OLD = (
    "from shop.parcels import weight_class\n\n\ndef test_heavy(parcel):\n    assert parcel == 50\n"
)


def asked_flagged(before: str, after: str, conftests: list[str | None]) -> bool:
    asked = candidates.conftest_names(conftests)
    change = Change("tests/test_parcels.py", True, False, before, after)
    return "changed a test file" in candidates.flags_of([change], asked=asked)


@pytest.mark.parametrize(
    ("name", "changed"),
    [
        ("scale", True),  # (a parameter of a conftest fixture: `parcel` asks for it)
        ("parcel", True),  # (taken by the old test already)
        ("clean_db", True),  # (a usefixtures string in the conftest)
        ("fragile", False),  # (nothing over it asks for it)
    ],
)
def test_an_added_name_a_conftest_over_the_test_file_asks_for_is_a_change(name, changed):
    for after in (
        PARCELS_OLD.replace("import weight_class", f"import {name}, weight_class"),  # (the line)
        PARCELS_OLD + f"from shop.parcels import {name}\n",  # (appended, as before the line)
    ):
        assert asked_flagged(PARCELS_OLD, after, [CONFTEST]) is changed, (name, after)


@pytest.mark.parametrize(
    "conftests",
    [
        [None],  # (one not read: too big, not text, its text then not known)
        ["def broken(:\n"],  # (does not parse)
        [""] * (candidates.CONFTESTS_READ + 1),  # (more than are read)
    ],
)
def test_a_conftest_not_read_refuses_every_added_name(conftests):
    after = PARCELS_OLD.replace("import weight_class", "import fragile, weight_class")
    assert asked_flagged(PARCELS_OLD, after, conftests)
    assert asked_flagged(PARCELS_OLD, PARCELS_OLD + "import json\n", conftests)


def test_the_reviews_scale_case_with_real_pytest(tmp_path):
    """The attack is real (pytest resolves a fixture by NAME: `scale` imported into the test
    module replaces the conftest's for `parcel`, so the old test sees another value) - and the
    name is refused once the conftest is read."""
    from tests.conftest import scaled

    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "shop" / "parcels.py").write_text(
        "import pytest\n\n\ndef weight_class(w):\n    return w\n\n\n"
        "@pytest.fixture\ndef scale():\n    return 1\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    after = PARCELS_OLD.replace("import weight_class", "import scale, weight_class")
    (tmp_path / "tests" / "test_parcels.py").write_text(after, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=scaled(60),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert "1 failed" in done.stdout, done.stdout + done.stderr  # (the old test saw scale = 1)
    assert not asked_flagged(PARCELS_OLD, after, [])  # (the file alone cannot see it)
    assert asked_flagged(PARCELS_OLD, after, [CONFTEST])


def test_the_conftests_over_a_changed_test_file_are_read_from_the_copy_and_its_seed(tmp_path):
    from app.agent.candidates_judged import _asked

    class Copy:
        def here(self, path):
            return tmp_path / path

    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "conftest.py").write_text("def a(root_fix):\n    pass\n", encoding="utf-8")
    (tmp_path / "tests" / "conftest.py").write_text("def b(now_fix):\n    pass\n", encoding="utf-8")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "conftest.py").write_text("def c(away):\n    pass\n", encoding="utf-8")
    test = Change("tests/unit/test_a.py", True, False, "x = 1\n", "x = 2\n")
    then = Change("tests/conftest.py", True, False, "def b(then_fix):\n    pass\n", "")
    asked = _asked(Copy(), [test, then])
    assert asked is not None and {"root_fix", "now_fix", "then_fix"} <= asked
    assert "away" not in asked  # (not over the test file)
    unread = Change("tests/conftest.py", True, False, None, "")  # (its text then not known)
    assert _asked(Copy(), [test, unread]) is None


# --- a fixture from outside the conftest files, and pytest's own (verification B2) --------------


@pytest.mark.parametrize(
    ("conftest", "changed"),
    [
        ("import os\n\nimport pytest\nfrom _pytest.fixtures import FixtureRequest\n", False),
        ("pytest_plugins = ['fix.parcels_fixtures']\n", True),
        ("pytest_plugins = 'fix.parcels_fixtures'\n", True),
        ("from fix.parcels_fixtures import parcel, scale\n", True),
        ("import fix.parcels_fixtures\n", True),
        ("from . import helpers\n", True),
        ("from shop.parcels import weight_class\n", True),
    ],
)
def test_a_conftest_that_may_bring_fixtures_from_elsewhere_refuses_every_added_name(
    conftest, changed
):
    after = PARCELS_OLD.replace("import weight_class", "import fragile, weight_class")
    assert asked_flagged(PARCELS_OLD, after, [conftest]) is changed, conftest
    assert asked_flagged(PARCELS_OLD, PARCELS_OLD + "import json\n", [conftest]) is changed


@pytest.mark.parametrize("name", sorted(candidates.PYTEST_FIXTURES))
def test_an_added_name_is_never_one_of_pytests_own_fixtures(name):
    # (pytest's own fixtures ask for each other: an old test's tmp_path asks for tmp_path_factory)
    before = (
        "from shop.parcels import weight_class\n\n\ndef test_tmp(tmp_path):\n    assert tmp_path\n"
    )
    if name == "tmp_path":
        return  # (the old test's own parameter: refused as taken)
    after = before.replace("import weight_class", f"import {name}, weight_class")
    assert asked_flagged(before, after, [])
    assert asked_flagged(before, before + f"from shop.parcels import {name}\n", [])


@pytest.mark.parametrize(
    ("name", "text", "named"),
    [
        ("pytest.ini", "[pytest]\naddopts = -p fix.parcels_fixtures\n", True),
        ("pyproject.toml", '[tool.pytest.ini_options]\naddopts = ["-p", "fix"]\n', True),
        ("setup.cfg", "[tool:pytest]\naddopts=-pfix\n", True),
        ("tox.ini", "[pytest]\naddopts = -q\n", False),
        ("pyproject.toml", '[project]\nname = "a-p"\n', False),
    ],
)
def test_a_runner_config_that_names_a_plugin_refuses_every_added_name(tmp_path, name, text, named):
    from app.agent.candidates_judged import _asked

    class Copy:
        def here(self, path):
            return tmp_path / path

    (tmp_path / name).write_text(text, encoding="utf-8")
    test = Change("tests/test_parcels.py", True, False, "x = 1\n", "x = 2\n")
    assert (_asked(Copy(), [test]) is None) is named
    # (as it was at the seed too: the candidate took the -p out)
    then = Change(name, True, False, text, "")
    (tmp_path / name).write_text("", encoding="utf-8")
    assert (_asked(Copy(), [test, then]) is None) is named


def test_the_verifiers_imported_fixtures_case_with_real_pytest(tmp_path):
    """A conftest that imports its fixtures from a module of the project: the old test asks
    `parcel`, which asks `scale` - the candidate's `scale` on the import line takes its place
    (real pytest). Every added name is refused where a conftest imports from the project."""
    from tests.conftest import scaled

    (tmp_path / "shop").mkdir()
    (tmp_path / "shop" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "shop" / "parcels.py").write_text(
        "import pytest\n\n\ndef weight_class(w):\n    return w\n\n\n"
        "@pytest.fixture\ndef scale():\n    return 1\n",
        encoding="utf-8",
    )
    (tmp_path / "fix").mkdir()
    (tmp_path / "fix" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "fix" / "parcels_fixtures.py").write_text(CONFTEST, encoding="utf-8")
    imported = "from fix.parcels_fixtures import parcel, scale\n"
    (tmp_path / "conftest.py").write_text(imported, encoding="utf-8")
    (tmp_path / "tests").mkdir()
    after = PARCELS_OLD.replace("import weight_class", "import scale, weight_class")
    (tmp_path / "tests" / "test_parcels.py").write_text(after, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=scaled(60),
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert "1 failed" in done.stdout, done.stdout + done.stderr  # (the old test saw scale = 1)
    assert asked_flagged(PARCELS_OLD, after, [imported])
