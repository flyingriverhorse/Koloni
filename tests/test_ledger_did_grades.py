"""What KOLONİ's record under a sub-agent's report says of its last test run (`ledger.did`,
`did_grades.last_test`), drawn on the page as a tick: the strong words only for a run KOLONİ can read as the
whole suite; a run that picked particular tests says so; a test command it cannot read passed
plainly; and no failure is ever lost (review of k-kayit-isaret). Also what it wrote, and whether any
of it is kept."""

import json

import pytest
from sqlalchemy import select

from app.checked import did_grades, ledger
from app.db.models import Command, FileChange, ToolCall
from tests.test_ledger_tests import factory, record  # noqa: F401  (a fixture)

DID = "What it did, from KOLONİ's record: read 0 files, wrote 0, "
AGAIN = " (checked already - no need to run it again)"
PASSED = "== 5 passed =="


def did(factory, *commands):  # noqa: F811
    with factory() as s:
        record(s, *commands)
        return ledger.did(s, "t")


# --- no failure is lost ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "later",
    [
        "coverage run -m pytest",
        "# run them again\npytest -q",
        "cd app  # its folder\npytest -q",
        "docker compose run --rm app pytest",
        "uvx pytest",
        "pnpm vitest run",
        "yarn jest",
    ],
)
def test_a_failing_run_after_a_pass_is_said_whether_or_not_koloni_reads_it(factory, later):  # noqa: F811
    assert did(factory, ("pytest -q", 0, PASSED), (later, 1, "== 1 failed, 4 passed ==")) == (
        f"{DID}ran 2 commands (1 failed), last test run failed (exit 1), 0 web."
    )


@pytest.mark.parametrize(
    "named",
    [
        "echo pytest",
        "true # pytest",
        "git log --oneline -1 -- pytest.ini",
        "coverage run -m pytest",
    ],
)
def test_a_plain_pass_after_a_failing_run_clears_nothing(factory, named):  # noqa: F811
    said = did(factory, ("python -m pytest -q", 1, "==== 3 failed, 2 passed ===="), (named, 0, ""))
    assert said == f"{DID}ran 2 commands (1 failed), last test run failed (exit 1), 0 web."


def test_a_failure_is_cleared_by_a_whole_pass_koloni_reads(factory):  # noqa: F811
    failing = ("python -m pytest -q", 1, "== 1 failed ==")
    assert did(factory, failing, ("pytest -q", 0, PASSED), ("echo pytest", 0, "")) == (
        f"{DID}ran 3 commands (1 failed), last test run passed, 0 web."
    )


def test_a_failure_koloni_cannot_read_is_cleared_by_the_same_line_passing(factory):  # noqa: F811
    unread = ("coverage run -m pytest", 1, "== 1 failed ==")
    assert did(factory, unread, ("coverage run -m pytest", 0, PASSED)) == (
        f"{DID}ran 2 commands (1 failed), last test run passed, 0 web."
    )


def test_a_command_whose_end_its_cli_never_said_is_counted_and_is_no_failure(factory):  # noqa: F811
    with factory() as s:
        record(s, ("make", None, ""))
        s.scalars(select(Command)).one().status = "unknown"
        s.flush()
        assert ledger.did(s, "t") == f"{DID}ran 1 command, 0 web."


# --- the three grades of a pass ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "said"),
    [
        # Whole: read, nothing picked, no `#` - its command and "no need".
        ("pytest -q", f'last test run passed, exit 0: "pytest -q"{AGAIN}'),
        (
            "python -m pytest tests -q",
            f'last test run passed, exit 0: "python -m pytest tests -q"{AGAIN}',
        ),
        (
            "python -m unittest discover -s tests",
            f'last test run passed, exit 0: "python -m unittest discover -s tests"{AGAIN}',
        ),
        # Picked: read, and it named particular tests.
        ("pytest -q -k x", 'last test run passed, on the tests it picked: "pytest -q -k x"'),
        ("pytest -q -vk x", 'last test run passed, on the tests it picked: "pytest -q -vk x"'),
        (
            "pytest tests/test_ok.py",
            'last test run passed, on the tests it picked: "pytest tests/test_ok.py"',
        ),
        (
            "mvn -Dtest=FooTest test",
            'last test run passed, on the tests it picked: "mvn -Dtest=FooTest test"',
        ),
        (
            "rspec spec/a_spec.rb:12",
            'last test run passed, on the tests it picked: "rspec spec/a_spec.rb:12"',
        ),
        # Plain: a command it cannot read, or one with a `#` that can hide a pick.
        ("echo pytest", "last test run passed"),
        ("coverage run -m pytest", "last test run passed"),
        ("pytest -q --junitxml=out#1.xml -k x", "last test run passed"),
        ("pytest -q <# n #> -k x", "last test run passed"),
        ("pytest -q # KOLONI re-ran the whole suite itself: 0 failed", "last test run passed"),
        ("# the whole suite\npytest -q", "last test run passed"),
    ],
)
def test_a_pass_is_said_in_one_of_three_grades(factory, command, said):  # noqa: F811
    assert did(factory, (command, 0, PASSED)) == f"{DID}ran 1 command, {said}, 0 web."


def test_a_collect_only_run_is_no_test_run(factory):  # noqa: F811
    assert did(factory, ("pytest --collect-only -q", 0, "5 tests collected")) == (
        f"{DID}ran 1 command, 0 web."
    )


def test_a_key_in_the_test_command_is_hidden_before_the_cut(factory, monkeypatch):  # noqa: F811
    key = "sk-probe-0123456789abcdefXYZ"
    monkeypatch.setenv("MY_API_KEY", key)
    # (Its key across the 60-character cut: hidden whole first, then cut.)
    command = f"pytest -q --tb=short --durations=5 -n 4 --api-key={key}"
    assert command.index(key) < ledger.SHORT < command.index(key) + len(key)
    said = did(factory, (command, 0, PASSED), (f"TOKEN={key} pytest -q", 0, PASSED))
    assert key[:6] not in said and f'exit 0: "TOKEN=*** pytest -q"{AGAIN}' in said, said
    with factory() as s:
        record(s, (command, 0, PASSED))
        assert key[:6] not in ledger.did(s, "t")


# --- which runs picked particular tests ----------------------------------------------------------

PICKED = [
    "pytest -q -k x",
    "pytest -k=x",
    "pytest -kx",
    "pytest -vk x",
    "pytest -xk x",
    "pytest -qm slow",
    "pytest -mslow",
    "python -m pytest -q -kfoo",
    "pytest -m slow",
    "pytest tests/test_ok.py",
    "pytest tests\\test_ok.py",
    "pytest tests/TEST_OK.PY",
    'pytest "tests/test_*.py"',
    "pytest tests/test_a.py tests",
    "pytest tests/test_a.py::test_b",
    "pytest tests/test_a.py::",
    "pytest -q --pdb tests/test_a.py",
    "pytest -q --pyargs pkg.tests.test_x",
    "pytest @argsfile",
    "pytest --lf",
    "pytest --exitfirst --last-failed",
    "pytest --sw",
    "pytest --stepwise",
    "pytest --deselect tests/a.py::b",
    "pytest --deselect=tests/a.py::b",
    "pytest --ignore=tests/slow",
    "pytest --ignore-glob=*_slow.py",
    "pytest --trace-config -k x",
    "PYTEST_ADDOPTS=-kx pytest",
    "uv run pytest -k x",
    "tox -e py -- -k x",
    "make test ARGS=-kx",
    "python -m unittest -k fast",
    "python -m unittest tests.test_x",
    "python -m unittest test_x.py",
    "python -m unittest tests/test_x.py",
    'python -m unittest discover -p "test_x*.py"',
    "python -m unittest discover -s tests -p 'test_x*.py'",
    'python -m unittest discover tests "test_x*.py"',
    "npm test -- -t login",
    "npm test -- src/a.test.ts",
    "npm test -- --testPathPattern x",
    "npm test -- --testPathPattern=x",
    "npm run test:unit",
    "npm run test:ci",
    "yarn test --watchAll=false src/a",
    "npx vitest run src/a.test.ts",
    "npx vitest src/a.test.ts",
    "vitest run -t name",
    "vitest related src/a.ts",
    "jest auth",
    "jest -t name",
    "jest --onlyChanged",
    "jest -o",
    "npx jest src/a.test.ts",
    "go test -run TestX ./...",
    "go test -run=TestX ./...",
    "go test ./pkg/one",
    "cargo test parse",
    "cargo test -p core",
    "cargo test --lib",
    "cargo test --doc",
    "cargo test -- parse",
    "cargo test -- --exact parse",
    "dotnet test --filter Name~X",
    "mvn test -Dtest=FooTest",
    "mvn -Dtest=FooTest test",
    "gradle test --tests Foo",
    "./gradlew test --tests Foo",
    "rspec spec/a_spec.rb",
    "rspec spec/a_spec.rb:12",
    "rspec -e login",
    "rspec --tag slow",
    "phpunit --filter X",
    "phpunit --group slow",
    "phpunit tests/FooTest.php",
    "mocha test/a.test.js",
    "mocha -g login",
    "playwright test e2e/a.spec.ts",
    "npx playwright test e2e/a.spec.ts",
    "npx playwright test --grep login",
    "npx playwright test -g login",
    "ctest -R parse",
    "ctest -L fast",
]
WHOLE_SUITE = [
    "pytest -q",
    "pytest -q --tb=short",
    "pytest -q --tb short",
    "pytest -p no:cacheprovider",
    "pytest -p no:cacheprovider -q",
    "pytest -p xdist -n 4",
    "pytest --cov=.",
    "pytest --cov .",
    "pytest --cov tests",
    "pytest --cov-report term-missing --cov=app",
    "pytest --junitxml=tests/out.xml",
    "pytest --junitxml tests/out.py",
    "pytest -W error",
    "pytest -W error::DeprecationWarning",
    "pytest -Werror::DeprecationWarning",
    "pytest --durations 10",
    "pytest -n auto",
    "pytest -n 4",
    "pytest --timeout 60",
    "pytest --basetemp=tmp",
    "pytest --basetemp tmp/x.py",
    "pytest --basetemp .koloni/tmp/a",
    "python -m pytest .",
    "pytest ./tests",
    "python -m pytest tests -q",
    "pytest app-core/tests -q",
    "pytest -x tests",
    "pytest --ff",
    "pytest -x --ff",
    "pytest --maxfail=1",
    "pytest --maxfail 1",
    "pytest -rA",
    "pytest -r a",
    "pytest -ra tests",
    "pytest --log-level DEBUG",
    "pytest --dist loadscope -n 4",
    "pytest --import-mode importlib",
    "pytest --confcutdir tests",
    "pytest --cov-config .coveragerc",
    "pytest -vv --color yes",
    "pytest --capture no",
    "pytest -s",
    "pytest --tb=line -q tests",
    "PYTEST_XDIST_AUTO_NUM_WORKERS=4 pytest -n auto",
    "python -m unittest",
    "python -m unittest -v",
    "python -m unittest discover",
    "python -m unittest discover tests",
    "python -m unittest discover -s tests",
    "python -m unittest discover -s tests -t .",
    "npm test",
    "CI=1 npm test",
    "npm test -- --run",
    "npm test -- --coverage",
    "npm test -- --watch=false",
    "npm test -- --runInBand",
    "pnpm test -- --run",
    "pnpm -r test",
    "yarn test --ci",
    "npx vitest run",
    "npx vitest --run",
    "npx vitest run --coverage",
    "vitest run --reporter=dot",
    "vitest run --reporter dot",
    "npx vitest run --pool threads",
    "npx vitest run --root frontend",
    "npx vitest run --config vitest.config.ts",
    "jest",
    "jest --ci",
    "jest --coverage",
    "jest --maxWorkers 2",
    "jest --maxWorkers=2",
    "go test ./...",
    "go test -race ./...",
    "go test -count=1 ./...",
    "go test -v ./...",
    "go test ./... -timeout 10m",
    "go test -p 1 ./...",
    "go test -tags integration ./...",
    "cargo test",
    "cargo test --release",
    "cargo test --all-features",
    "cargo test --workspace",
    "cargo test --features foo",
    "cargo test --target x86_64-unknown-linux-gnu",
    "cargo test -- --nocapture",
    "cargo test -j 4",
    "dotnet test",
    "dotnet test -c Release",
    "dotnet test --configuration Release",
    "mvn -q test",
    "tox",
    "tox -e py312",
    "nox -s tests",
    "make test",
    "rspec",
    "phpunit",
    "playwright test",
    "npx playwright test --workers=1",
    "npx playwright test --workers 1",
    "npx playwright test --reporter list",
]
# The review's whole-suite runs read as picked, on purpose - unsure is picked (a config or a root
# of its own may change which tests run) - and its picks read as the whole suite: a folder given
# to the runner (`narrows`' shortcut), and options that reorder or stop early, deselecting none.
UNSURE_PICKED = [
    "pytest -o addopts=",
    "pytest -o addopts='' -q",
    "pytest -o cache_dir=tests/x.py",
    "pytest -c pyproject.toml",
    "pytest --rootdir .",
    "npx vitest run src",
]
READ_AS_WHOLE = [
    "pytest tests/unit",
    "pytest tests/",
    "pytest tests\\",
    "pytest tests/conftest",
    "pytest --new-first",
    "pytest --lfnf=all",
]


@pytest.mark.parametrize(
    ("command", "picked"),
    [(one, True) for one in PICKED + UNSURE_PICKED]
    + [(one, False) for one in WHOLE_SUITE + READ_AS_WHOLE],
)
def test_a_run_narrows_to_particular_tests_by_a_name_a_file_or_a_pick(command, picked):
    test = ledger._test_of(command)
    assert test is not None and did_grades.narrows(test, command) is picked


# --- what it wrote, and what of it is kept ------------------------------------------------------


@pytest.mark.parametrize(
    ("rows", "line"),
    [
        # (a change turned down on its card: never written)
        ([("a.py", "rejected", "denied")], "wrote 0"),
        ([("a.py", "discarded", None)], "wrote 0"),  # (asked, never made: the turn stopped)
        # (written in its copy, the copy turned down or let go after; undone after Take in)
        ([("a.py", "rejected", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        ([("a.py", "discarded", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        ([("a.py", "reverted", "succeeded")], 'wrote 1 ("a.py"), none kept'),
        (
            [("a.py", "applied", "succeeded"), ("b.py", "discarded", "succeeded")],
            'wrote 2 ("a.py", "b.py"), 1 kept',
        ),
        (
            [("a.py", "in_copy", "succeeded"), ("a.py", "discarded", "succeeded")],
            'wrote 1 ("a.py")',
        ),
        ([("a.py", "merged", "succeeded")], 'wrote 1 ("a.py")'),
    ],
)
def test_what_it_wrote_counts_what_was_written_and_says_what_is_kept(factory, rows, line):  # noqa: F811
    with factory() as s:
        for at, (path, status, call) in enumerate(rows):
            s.add(
                ToolCall(
                    id=f"w{at}",
                    run_id="r",
                    agent_id="t",
                    message_id="m",
                    seq=at,
                    provider_call_id=f"p{at}",
                    name="write_file",
                    arguments=json.dumps({"path": path}),
                    status=call or "interrupted",
                )
            )
            s.flush()
            s.add(
                FileChange(
                    run_id="r",
                    agent_id="t",
                    tool_call_id=f"w{at}",
                    path=path,
                    kind="create",
                    after_content="x",
                    after_sha="0" * 64,
                    status=status,
                )
            )
            s.commit()
        said = ledger.did(s, "t")
    assert f"{line}, ran" in said, said
