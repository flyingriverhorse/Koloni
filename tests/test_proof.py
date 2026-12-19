"""The facts several readers share (`app.checked.proof`): the kind of each changed file, whether a
change needs tests, whether a path is a test file, whether a command line may change files. (KOLONİ's
own checks went in 0.2.1; the counts of a test run are `test_test_found`'s.)"""

import pytest

from app.checked import proof


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("app.py", "code"),
        ("src/main.ts", "code"),
        ("lib/x.js", "code"),
        ("LICENSE", "code"),
        ("docs/conf.py", "code"),
        ("bin/run", "code"),
        ("requirements.txt", "config"),
        ("requirements-dev.txt", "config"),
        ("constraints-ci.txt", "config"),
        ("pyproject.toml", "config"),
        ("setup.py", "config"),
        ("setup.cfg", "config"),
        ("tox.ini", "config"),
        ("pytest.ini", "config"),
        ("tests/conftest.py", "config"),
        ("package.json", "config"),
        ("package-lock.json", "config"),
        ("pnpm-lock.yaml", "config"),
        ("yarn.lock", "config"),
        ("tsconfig.app.json", "config"),
        ("vite.config.ts", "config"),
        ("vitest.config.mts", "config"),
        ("Makefile", "config"),
        ("Dockerfile", "config"),
        ("docker-compose.dev.yml", "config"),
        (".env", "config"),
        (".env.local", "config"),
        (".github/workflows/ci.yml", "config"),
        ("sub/.github/workflows/x.txt", "config"),
        ("conf/app.yaml", "config"),
        ("a.json", "config"),
        ("README.md", "docs"),
        ("notes.txt", "docs"),
        ("guide.rst", "docs"),
        ("a.adoc", "docs"),
        ("report.docx", "docs"),
        ("deck.pptx", "slides"),
        ("talk.odp", "slides"),
        ("flow.drawio", "diagram"),
        ("a.drawio.xml", "diagram"),
        ("seq.mmd", "diagram"),
        ("x.puml", "diagram"),
        ("logo.svg", "diagram"),
        ("data.csv", "data"),
        ("analysis.ipynb", "data"),
        ("sheet.xlsx", "data"),
        ("App.tsx", "ui"),
        ("index.html", "ui"),
        ("style.css", "ui"),
        ("C.vue", "ui"),
        ("Windows\\Path.MD", "docs"),
    ],
)
def test_kind_of(path, kind):
    assert proof.kind_of(path) == kind


def test_needs_tests():
    assert proof.needs_tests(["README.md"]) is False
    assert proof.needs_tests(["README.md", "deck.pptx", "data.csv", "flow.drawio"]) is False
    assert proof.needs_tests(["README.md", "app.py"]) is True
    assert proof.needs_tests([]) is False
    assert proof.needs_tests(["requirements.txt"]) is True
    assert proof.needs_tests(["index.html"]) is True


# CL-316 (BULGU C): pytest's real output with `--color=yes` (and `FORCE_COLOR`, as Playwright starts
# KOLONİ) - a code stands before each number - and the same runs without colour.
COLOURED = {
    "passed": (
        "\x1b[32m.\x1b[0m\x1b[32m" + " " * 72 + "[100%]\x1b[0m\n\x1b[32m\x1b[32m\x1b[1m1 "
        "passed\x1b[0m\x1b[32m in 0.01s\x1b[0m\x1b[0m\n"
    ),
    "skipped": (
        "\x1b[33ms\x1b[0m\x1b[33m" + " " * 72 + "[100%]\x1b[0m\n\x1b[33m\x1b[33m\x1b[1m1 "
        "skipped\x1b[0m\x1b[33m in 0.01s\x1b[0m\x1b[0m\n"
    ),
    "failed": (
        "\x1b[31mF\x1b[0m\x1b[31m" + " " * 72 + "[100%]\x1b[0m\n\x1b[1m\x1b[31mE       assert "
        "1 == 2\x1b[0m\n\x1b[1m\x1b[31mtest_calc054.py\x1b[0m:5: AssertionError\n\x1b[36m\x1b[1m"
        "=========================== short test summary info ===========================\x1b"
        "[0m\n\x1b[31mFAILED\x1b[0m test_calc054.py::\x1b[1mtest_x\x1b[0m - assert 1 == 2\n\x1b"
        "[31m\x1b[31m\x1b[1m1 failed\x1b[0m\x1b[31m in 0.05s\x1b[0m\x1b[0m\n"
    ),
}
PLAIN = {
    "passed": "." + " " * 72 + "[100%]\n1 passed in 0.01s\n",
    "skipped": "s" + " " * 72 + "[100%]\n1 skipped in 0.01s\n",
    "failed": (
        "F" + " " * 72 + "[100%]\nE       assert 1 == 2\ntest_calc054.py:5: AssertionError\n"
        "=========================== short test summary info ===========================\n"
        "FAILED test_calc054.py::test_x - assert 1 == 2\n1 failed in 0.05s\n"
    ),
}


@pytest.mark.parametrize(
    "line",
    [
        "cat gen.py > calc.py",
        "> f",
        "git show HEAD:f > f",
        "grep -v x a > b",
        "rg x > f",
        "head -3 a > f",
        "type a > b",
        "Get-Content a > b",
        "npm test -- -u",
        "npx jest -u",
        "npx vitest run -u",
        "pytest --snapshot-update",
        "python -m pytest -q --junitxml=calc.py",
        "pytest -q $(sed -i s/a/b/ a.py)",
        'bash -c "pytest -q > a.py"',
        # (CL-336: go's golden files, inline-snapshot's that write, an update asked in the
        # environment, go's test binary at a path, options carried in PYTEST_ADDOPTS)
        "go test ./... -update",
        "pytest --inline-snapshot=fix",
        "pytest --inline-snapshot=create",
        "pytest --inline-snapshot=review,update",
        "INSTA_UPDATE=always cargo test",
        "UPDATE_SNAPSHOTS=1 npx playwright test",
        "SNAPSHOT_UPDATE=true pytest -q",
        "go test -o x ./...",
        "PYTEST_ADDOPTS=--junitxml=a.py pytest -q",
        'PYTEST_ADDOPTS="-q --junitxml=a.py" python -m pytest',
        # (CL-340: a coverage report that is a file - htmlcov/, coverage.xml - however it is said)
        "pytest --cov=app --cov-report=html",
        "pytest --cov=app --cov-report html",
        "pytest --cov-report=xml:out/cov.xml",
        "pytest --cov-report json",
    ],
)
def test_a_redirect_or_a_test_runs_writing_option_may_write(line):
    # (CL-329 G: the end check opened for none of these - `ledger._split` drops a redirection,
    # and a test run was taken as reading only)
    assert proof.may_write(line)


@pytest.mark.parametrize(
    "line",
    [
        "pytest -q",
        "pytest -q 2>&1 | tail -1",
        "git status > /dev/null",
        "python -m pytest -q > NUL",
        'bash -c "pytest -q"',
        "rg KEY .",
        "python -u -m pytest -q",
        "pytest --cov-report=term",
        "pytest --cov=app --cov-report term-missing",
        "pytest --cov-report=term-missing:skip-covered",
        "CI=1 pytest -q",
        "PYTHONPATH=. pytest",
        "PYTEST_ADDOPTS=-q pytest",
        "go test -run x ./...",
        "INSTA_UPDATE=no cargo test",
        "pytest --inline-snapshot=disable",
        "pytest -o x=1 -q",
    ],
)
def test_a_stream_nowhere_or_a_plain_test_run_writes_nothing(line):
    assert not proof.may_write(line)


@pytest.mark.parametrize(
    ("path", "test"),
    [
        ("tests/test_a.py", True),
        ("src/a.test.ts", True),
        ("e2e/login.spec.ts", True),
        ("src/FooTest.java", True),
        ("spec/models/user_spec.rb", True),
        ("Calc.Tests.cs", True),
        ("app/main.py", False),
        ("README.md", False),
    ],
)
def test_is_test(path, test):
    assert proof.is_test(path) is test


def test_a_line_that_may_write_is_judged_by_each_of_its_parts():
    # (Review of D: `black . && pytest -q` names a test run, yet black rewrites the files.)
    for line in [
        "black . && pytest -q",
        "sed -i s/a/b/ a.py && python -m pytest",
        "ruff format . ; pytest",
        "python main.py",
        "mkdir build",
    ]:
        assert proof.may_write(line), line
    for line in ["git status && pytest -q", "ls", "python -m pytest -q", "cat a.py | grep x"]:
        assert not proof.may_write(line), line
