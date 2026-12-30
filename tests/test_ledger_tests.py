"""What counts as a test run that failed, before a recipe's fix step and at any check's pass
(`ledger.failed_tests`): the test tool is what a part of the line runs - past `cd <dir> &&`,
`VAR=val`, `time`, `timeout`, a runner or a shell's `-c` - never a command that only names it; a
lint script is none; pytest's exit 4 / 5, a run that never started tests and one that runs none
(`-h`, `--version`, `--collect-only`, 0 counted) give no verdict, nor does one whose exit is masked
(`; true`, `|| true`, a pipe). A later pass clears a failure only as the same line in the same
folder, or as a whole run of the same tool there, however it is spelled (`pytest`, `python -m
pytest`) - never a narrower one (a path, `-k`, `::`)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import event

from app.checked import ledger
from app.db.models import (
    Agent,
    Command,
    Conversation,
    FileChange,
    Message,
    Project,
    Run,
    ToolCall,
)
from app.db.session import make_engine, make_session_factory
from app.llm.told_changes import BESIDE
from app.teams import handoff
from tests.conftest import migrated_copy


@pytest.mark.parametrize(
    "command",
    [
        "pytest -q",
        "python -m pytest",
        "py -3 -m pytest tests",
        "py -3.12 -m pytest",
        ".venv/Scripts/python.exe -m pytest",
        "uv run pytest",
        "uv run python -m pytest",
        "poetry run pytest",
        "npx vitest run",
        "npm test",
        "npm run test",
        "time pytest",
        "CI=1 pytest -x",
        "CI=1 PYTHONPATH=. python -m pytest",
        "cd backend && pytest",
        'cd "my app" && npm test',
        "cd web && CI=true npx vitest",
        "tox -e py312",
        "pytest -s tests/test_lint.py",
        # (review of S4: wrapped, chained and other test runs)
        "make test",
        'bash -c "pytest -q"',
        "timeout 600 pytest",
        "uv run --frozen pytest",
        "python -X utf8 -m pytest",
        "./gradlew test",
        "echo x && pytest",
        "python3 -m pytest -q",
        "py -3 -m pytest",
        "cmd /c pytest -q",
        'pwsh -NoProfile -Command "pytest -q"',
        # (review of S1b: the test lines KOLONİ may find and run, each read as one)
        "bundle exec rspec",
        "composer test",
        "mix test",
        "swift test",
        "ctest --test-dir build",
        # (Node's own runner and Deno's - 11 Dec 2026, seen live: a red `node --test` was no run)
        'node --test --test-name-pattern="note search ignores case" tests/integration-check.cjs',
        "node --test",
        "node --experimental-strip-types --test tests/a.test.ts",
        "deno test",
        "deno test --allow-read tests/",
    ],
)
def test_a_test_tool_after_what_may_stand_before_it_is_a_test_run(command):
    assert ledger.read_test(command) is not None


@pytest.mark.parametrize(
    "command",
    [
        "echo pytest",
        "grep -rn pytest .",
        "cat pytest.ini",
        "cd tests && grep -rn pytest .",
        "tox -e lint",
        "nox -s lint",
        "npm run test:lint",
        "yarn test-lint",
        "git log pytest",
        "node script.js",
        "node --version",
        'node -e "console.log(1)"',
        "node test.js",
        "node tests/run.js --test",
        "deno run main.ts",
    ],
)
def test_a_command_that_only_names_a_test_tool_or_lints_is_none(command):
    assert ledger.read_test(command) is None


@pytest.mark.parametrize(
    ("command", "read"),
    [
        ("pytest -q", ("pytest", False)),
        ("python -m pytest -q", ("pytest", False)),
        ("py -3 -m pytest", ("pytest", False)),
        ("npx vitest run", ("vitest", False)),
        ("vitest run", ("vitest", False)),
        ("npm run test", ("npm test", False)),
        ("pytest -q > out.txt 2>&1; true", ("pytest", True)),
        ("pytest -q || true", ("pytest", True)),
        ("pytest -q || exit 0", ("pytest", True)),
        ("pytest -q | tail -1", ("pytest", True)),
        ('bash -c "pytest -q; true"', ("pytest", True)),
        ("cd web && pytest && echo ok", ("pytest", False)),
        ("node --test tests/", ("node --test", False)),
        ("deno test", ("deno test", False)),
    ],
)
def test_a_test_run_is_read_as_its_tool_and_whether_its_exit_is_masked(command, read):
    assert ledger.read_test(command) == read


@pytest.mark.parametrize(
    ("command", "masked"),
    [
        # (live: the `|` in the pattern's quotes was read as a pipe - "no verdict" for a pass)
        (
            'node --test --test-name-pattern="note|tags: canonical|regression: food" '
            "tests/integration-check.cjs",
            False,
        ),
        ('node --test --test-name-pattern="note tags" x.cjs', False),
        ('node --test --test-name-pattern="a|b" x.cjs', False),
        ('pytest -k "a|b" tests', False),
        ("pytest -k 'a|b' | tail -1", True),
        ('npm test -- -t "x || y"', False),
        ("go test ./... -run 'A|B' ; true", True),
        ('pytest -k "a|b" | Select-Object -Last 1', True),  # (PowerShell)
        ('pytest -k "a\\"|b" tests', False),  # (a POSIX shell's escaped quote)
        ('pytest -k "a`"|b" tests', False),  # (PowerShell's)
        ("pytest -k 'it''s|b' tests", False),  # (PowerShell's `''`; to sh, two quotes glued)
        ('pytest -k "a|b tests', True),  # (a quote that does not pair: read as if none)
        # (each shell's own: a `\"` ends PowerShell's quote, a backtick is sh's substitution)
        ('Set-Location "C:\\proj\\"; pytest -q -k "x"', False),
        ('cd "`dirname $0`" && pytest -q -k "a" ; true', True),
    ],
)
def test_an_operator_in_quotes_masks_nothing(command, masked):
    found = ledger.read_test(command)
    assert found is not None and found[1] is masked, found


# Each exits 0 in its shell though the test fails: where the two shells could read a line apart,
# it is read in the way its exit is masked.
@pytest.mark.parametrize(
    "command",
    [
        'pytest \\" ; true \\"',
        'pytest -k \\"x ; true ; echo \\"',
        "pytest don\\'t ; true ; echo \\'",
        "bash -c \"pytest it\\'s ; true ; echo \\'\"",
    ],
)
def test_an_escaped_quote_outside_quotes_hides_no_operator_from_sh(command):
    assert ledger.read_test(command) == ("pytest", True)


@pytest.mark.parametrize(
    "command",
    ['pytest `" ; true `"', 'pytest -k a`" ; true ; echo `"', "pytest it`'s ; true ; echo `'"],
)
def test_an_escaped_quote_outside_quotes_hides_no_operator_from_powershell(command):
    assert ledger.read_test(command) == ("pytest", True)


@pytest.mark.parametrize(
    "command",
    [
        "pytest -k don\\'t_crash ; echo 'ok'",
        "pytest $'\\'' ; true ; echo 'z'",
        'pytest -k "a ; true ; echo " don\'t',  # (an unpaired quote beside quotes that pair)
    ],
)
def test_where_no_reading_pairs_every_operator_counts(command):
    assert ledger.read_test(command) == ("pytest", True)


def test_where_both_readings_pair_either_ones_mask_after_the_test_counts():
    # (PowerShell exits 0 after a failing test; the sh reading's `;` are all before it)
    assert ledger.read_test('echo \\" ; echo a ; echo \\" ; pytest `" ; exit 0 `"') == (
        "pytest",
        True,
    )
    assert ledger.read_test('Set-Location "C:\\proj\\"; pytest -q ; true') == ("pytest", True)


def test_where_both_readings_pair_the_one_that_masks_is_taken():
    # (masked in PowerShell, where `\"` ends the quote; sh's reading has more words)
    assert ledger.read_test('pytest "a\\" ; exit 0 ; echo " b c d e f g "\\""') == ("pytest", True)


def test_a_redirection_after_a_powershell_path_in_quotes_is_still_read():
    assert ledger.written_to('cmd "C:\\out\\" > log.txt; echo "x|y"') == ["log.txt"]


@pytest.fixture
def factory(tmp_path):
    db = tmp_path / "l.db"
    migrated_copy(db)  # (one migration a run: 30 s a test on Windows CI)
    factory = make_session_factory(make_engine(db))
    with factory() as s:
        s.add(Project(id="p", name="p", root_path=str(tmp_path)))
        s.flush()
        s.add(Conversation(id="c", project_id="p"))
        s.flush()
        s.add(Run(id="r", conversation_id="c", status="running"))
        s.flush()
        s.add(Agent(id="t", run_id="r", role_name="Tester", tools=[]))
        s.flush()
        s.add(Message(id="m", conversation_id="c", run_id="r", agent_id="t", role="assistant"))
        s.commit()
    return factory


def record(s, *commands, cwd=".", status="exited"):
    """Commands the Tester ran, in order: (command, exit code, output[, its call's status])."""
    for command, code, output, *said in commands:
        call = None
        if said:
            call = ToolCall(
                run_id="r",
                agent_id="t",
                message_id="m",
                seq=0,
                provider_call_id="p",
                name="run_command",
                arguments="{}",
                status=said[0],
            )
            s.add(call)
            s.flush()
        s.add(
            Command(
                run_id="r",
                agent_id="t",
                tool_call_id=call and call.id,
                command=command,
                cwd=cwd,
                location="host",
                status=status,
                exit_code=code,
                output=output,
                timeout_seconds=60,
            )
        )
        s.flush()
    s.commit()


@pytest.fixture
def ran(factory):
    """Commands one agent ran (`record`); the failed run found."""

    def found(*commands):
        with factory() as s:
            record(s, *commands)
            failed = ledger.failed_tests(s, "t")
            return failed and failed.command

    return found


def test_a_passing_run_of_another_test_command_hides_no_failing_one(ran):
    assert ran(("pytest -q", 1, "2 failed, 3 passed"), ("npm test", 0, "5 passed")) == "pytest -q"


def test_the_same_command_passing_after_it_failed_is_no_failure(ran):
    assert ran(("pytest -q", 1, "2 failed"), ("pytest  -q", 0, "5 passed")) is None


def test_the_same_tool_passing_after_it_failed_is_no_failure_however_it_is_spelled(ran):
    # (Review of S4: `pytest -q` not on PATH, then `python -m pytest -q` passed.)
    assert ran(("pytest -q", 1, "1 failed"), ("python -m pytest -q", 0, "4 passed")) is None
    assert ran(("npx vitest run", 1, "1 failed"), ("vitest run", 0, "4 passed")) is None


@pytest.mark.parametrize(
    ("code", "output"),
    [
        (127, "bash: pytest: command not found"),
        (9009, ""),
        (1, "'pytest' is not recognized as an internal or external command"),
        (1, "/usr/bin/python: No module named pytest"),
        (4, "ERROR: file or directory not found: x"),
    ],
)
def test_a_run_that_never_started_tests_gives_no_verdict(ran, code, output):
    assert ran(("pytest -q", code, output)) is None
    # (...and hides no failure before it)
    assert ran(("pytest -q", 1, "2 failed"), ("pytest -q", code, output)) == "pytest -q"


def test_a_masked_exit_is_no_pass_but_a_failure_it_counts_is_one(ran):
    assert ran(("pytest -q > out.txt 2>&1; true", 0, "")) is None
    assert ran(("pytest -q", 1, "1 failed"), ("pytest -q || true", 0, "")) == "pytest -q"
    assert ran(("pytest -q | tail -1", 0, "1 failed, 2 passed")) == "pytest -q | tail -1"


def test_no_tests_collected_lint_and_a_grep_with_no_match_are_no_failure(ran):
    assert (
        ran(
            ("python -m pytest tests/none", 5, "no tests ran"),
            ("npm run test:lint", 1, ""),
            ("grep -rn pytest .", 1, ""),
        )
        is None
    )


UNITTEST_FAILED = (
    "F\nFAIL: test_x (test_bf037.T.test_x)\nRan 1 test in 0.001s\n\nFAILED (failures=1)\n"
)


def test_a_help_after_a_failing_run_of_its_tool_clears_nothing(ran):
    # (CL-305 B, in the browser: the Tester's unittest failed, then `-h` exited 0 - and was a pass.)
    assert ran(
        ("python -m unittest -q test_bf037", 1, UNITTEST_FAILED),
        ("python -m unittest -h", 0, "usage: python -m unittest [-h] [-v] [-q]"),
    ) == ("python -m unittest -q test_bf037")


@pytest.mark.parametrize(
    ("failing", "none"),
    [
        ("pytest -q", "pytest --collect-only -q"),
        ("pytest -q", "pytest --co"),
        ("pytest -q", "python -m pytest --version"),
        ("pytest -q", "pytest -V"),
        ("pytest -q", "pytest -h"),
        ("pytest -q", "pytest --help"),
        ("pytest -q", "pytest --fixtures"),
        ("pytest -q", "pytest --markers"),
        ("go test ./...", "go test -list ."),
        ("cargo test", "cargo test -- --list"),
        ("npx jest", "npx jest --listTests"),
        ("npx vitest run", "npx vitest list"),
        ("dotnet test", "dotnet test --list-tests"),
    ],
)
def test_a_form_that_runs_no_tests_is_no_verdict(ran, failing, none):
    assert ran((none, 0, "")) is None
    assert ran((failing, 1, "1 failed"), (none, 0, "")) == failing


def test_a_run_that_counts_no_test_is_no_verdict(ran):
    assert ran(("npx jest", 1, "Tests:       0 total")) is None
    assert (
        ran(
            ("npx jest", 1, "Tests:       1 failed, 1 total"),
            ("npx jest", 0, "Tests:       0 total"),
        )
        == "npx jest"
    )


@pytest.mark.parametrize(
    "narrow",
    [
        "pytest -q tests/test_ok.py",
        "pytest -q -k ok",
        "pytest -q tests/test_x.py::test_ok",
        "python -m pytest -m slow",
        "python -m unittest -q test_ok",
        "npx vitest run -t adds",
        "npx jest --testNamePattern=adds",
        "go test -run TestOk ./...",
        "cargo test -p one",
        "dotnet test --filter Name=Ok",
        "./gradlew test --tests Ok",
        "npx playwright test --grep ok",
        "npx jest -o",
    ],
)
def test_a_narrower_pass_clears_no_wider_failure(ran, narrow):
    failing = ledger.read_test(narrow)[0]
    whole = {
        "pytest": "pytest -q",
        "unittest": "python -m unittest",
        "vitest": "npx vitest run",
        "jest": "npx jest",
        "go test": "go test ./...",
        "cargo test": "cargo test",
        "dotnet test": "dotnet test",
        "gradle test": "./gradlew test",
        "playwright test": "npx playwright test",
    }[failing]
    assert ran((whole, 1, "1 failed"), (narrow, 0, "2 passed")) == whole


def test_the_same_line_or_a_whole_run_clears_a_narrower_failure(ran):
    assert (
        ran(
            ("pytest -q tests/test_x.py", 1, "1 failed"),
            ("pytest  -q tests/test_x.py", 0, "1 passed"),
        )
        is None
    )
    assert (
        ran(("pytest -q tests/test_x.py", 1, "1 failed"), ("python -m pytest", 0, "4 passed"))
        is None
    )
    # (Where its output goes picks no test: `2>&1`, `> out.txt` are no path of its.)
    assert ran(("pytest -q", 1, "1 failed"), ("python -m pytest -q 2>&1", 0, "4 passed")) is None
    assert (
        ran(("pytest -q", 1, "1 failed"), ("pytest -q -n 2 > out.txt 2>&1", 0, "4 passed")) is None
    )


NAMED_FAILED = "F\nFAILED tests/test_a.py::test_x - assert 1 == 2\n1 failed, 3 passed\n"
THREE_PASSED = "...\n3 passed in 0.1s\n"


# Review of the R2 fix: a pass that leaves tests out, or reads its options from elsewhere, is a
# narrower one - with `=` as spaced; and a `cd ..` after a `cd` that may have failed (`;`) is no
# folder known.
@pytest.mark.parametrize(
    "narrow",
    [
        "pytest -q --ignore=tests/test_a.py",
        "pytest -q --deselect=tests/test_a.py::test_x",
        "pytest -q --ignore-glob=*test_a*",
        "pytest -q -c other.ini",
        "pytest -q --config-file=other.ini",
        "pytest -q -o addopts=-ktest_ok",
        "pytest -q --override-ini=testpaths=tests/ok",
        "pytest -q --rootdir=sub",
        "PYTEST_ADDOPTS=-ktest_ok pytest -q",
        "$env:PYTEST_ADDOPTS='-k test_ok'; pytest -q",
        "export PYTEST_ADDOPTS=-kok && pytest -q",
        "pytest -q --lf",
        "pytest -q --deselect tests/test_a.py::test_x",
        "pytest -q --ignore tests/test_a.py",
        "pushd sub && pytest -q",
        "cd sub; cd ..; pytest -q",
    ],
)
def test_a_pass_that_leaves_tests_out_clears_nothing(ran, narrow):
    assert ran(("pytest -q", 1, NAMED_FAILED), (narrow, 0, THREE_PASSED)) == "pytest -q", narrow


# ...and one by paths alone clears a failure whose every failing test lies under them, where it
# really ran tests; `-p no:<plugin>` picks none. (`-x` stops at a failure: passing, it ran all.)
@pytest.mark.parametrize(
    "wide",
    [
        "pytest tests",
        "pytest tests/",
        "pytest -p no:cacheprovider",
        "python -m pytest -q tests/",
        "pytest -q ./tests/test_a.py",
        "pytest -q -x",
        "pytest -q -pno:randomly",
    ],
)
def test_a_pass_that_runs_every_failing_test_clears_it(ran, wide):
    assert ran(("pytest -q", 1, NAMED_FAILED), (wide, 0, THREE_PASSED)) is None, wide


@pytest.mark.parametrize(
    ("failed", "passed"),
    [
        (NAMED_FAILED, "...\n"),  # (no count: no tests known to have run)
        ("1 failed, 3 passed\n", THREE_PASSED),  # (it names no failing test)
        ("FAILED tests/test_a.py::test_x\nFAILED src/test_b.py::test_y\n2 failed\n", THREE_PASSED),
    ],
)
def test_a_pass_by_paths_holds_where_a_failing_test_is_not_known_under_them(ran, failed, passed):
    assert ran(("pytest -q", 1, failed), ("pytest -q tests", 0, passed)) == "pytest -q"


def test_a_pass_in_another_folder_clears_nothing(factory):
    with factory() as s:
        record(s, ("pytest -q", 1, "1 failed"))
        record(s, ("pytest -q", 0, "4 passed"), cwd="web")
        record(s, ("cd web && pytest -q", 0, "4 passed"))
        assert ledger.failed_tests(s, "t").command == "pytest -q"
        record(s, ("cd web && pytest -q", 1, "1 failed"))
        record(s, ("pytest -q", 0, "4 passed"), cwd="web")  # (where the `cd` went: the same)
        assert ledger.failed_tests(s, "t").command == "pytest -q"
        record(s, ("pytest", 0, "5 passed"), cwd="")  # (the project's root, said either way)
        assert ledger.failed_tests(s, "t") is None


# (Seen live, 30 Dec 2026: a line that unpacked the work in a temp folder and ran its tests there was
# cut off by its time limit; the tests passed two minutes later, and a failure was on record.)
UNPACKS = """$review = Join-Path ([System.IO.Path]::GetTempPath()) 'koloni-review'
tar -xf "$review.tar" -C $review
Push-Location $review
cargo test --locked
Pop-Location"""
PASSES = r"cargo test --offline --locked --manifest-path C:\t\koloni-review\Cargo.toml"
CUT_OFF = "last test run: no verdict (it timed out)"


def test_a_run_that_only_timed_out_is_cleared_by_any_later_pass_of_its_tool(factory):
    with factory() as s:
        record(s, (PASSES, 0, "test result: ok. 10 passed; 0 failed"))
        record(s, (UNPACKS, None, "Compiling links v0.1.0"), status="timed_out")
        record(s, ("npm test", 0, "5 passed"))  # (another tool's pass says nothing of it)
        cut = ledger.failed_tests(s, "t")
        assert ledger.failed_line(cut) == f"{CUT_OFF}: {UNPACKS[:60]}"
        record(s, (PASSES, 0, "test result: ok. 10 passed; 0 failed"), cwd="web")
        assert ledger.failed_tests(s, "t") is None
        assert "last test run passed, exit 0" in ledger.did(s, "t")


@pytest.mark.parametrize("after", [[], [("coverage run -m pytest", 0, "5 passed")]])
def test_a_run_that_timed_out_with_no_pass_after_it_is_said_the_same_in_both_records(
    factory, after
):
    with factory() as s:
        record(s, ("pytest -q", 0, "4 passed"))
        record(s, ("pytest -q", None, "..."), status="timed_out")
        record(s, *after)  # (a pass KOLONİ cannot read as its tool's)
        assert ledger.failed_line(ledger.failed_tests(s, "t")) == f"{CUT_OFF}: pytest -q"
        assert CUT_OFF in ledger.did(s, "t")


@pytest.mark.parametrize(
    "output",
    [
        "1 failed, 3 passed",
        "tests/test_a.py::test_x FAILED [ 5%]",
        "tests/test_a.py::test_x ERROR [ 5%]",
        "test storage::claims ... FAILED",
    ],
)
def test_a_run_that_showed_a_failure_before_it_timed_out_failed(factory, output):
    with factory() as s:
        record(s, ("pytest -q", None, output), status="timed_out")
        record(s, ("pytest -q tests/test_b.py", 0, "4 passed"))
        failed = ledger.failed_tests(s, "t")
        assert ledger.failed_line(failed) == "last test run failed (timed out): pytest -q"
    with factory() as s:
        record(s, ("pytest", None, output), status="timed_out")
        assert "last test run failed (timed out)" in ledger.did(s, "t")


def test_what_it_did_says_no_pass_of_a_run_that_ran_no_tests(factory):
    with factory() as s:
        record(
            s,
            ("python -m unittest -q test_bf037", 1, UNITTEST_FAILED),
            ("python -m unittest -h", 0, "usage: python -m unittest [-h]"),
        )
        said = ledger.did(s, "t")
        assert "last test run failed (exit 1)" in said and "-h" not in said, said


# Claude Code reports an exit code only of a command that failed ("Exit code 1" read from its
# words); of one that passed, none (its call "succeeded"); of one it ended - its timeout - none,
# its call "failed" (`model_native`, `observe_mixin._observe_command`).
@pytest.mark.parametrize(
    ("code", "output", "said", "failed"),
    [
        (None, "3 passed in 0.12s", "succeeded", False),
        (1, "Exit code 1\n2 failed, 3 passed", "succeeded", True),
        (None, "2 failed, 3 passed", "succeeded", True),
        (None, "Command timed out after 2m 0s", "failed", True),
    ],
)
def test_a_run_with_no_exit_code_reported_fails_only_where_it_or_its_cli_says_so(
    ran, code, output, said, failed
):
    assert (ran(("python -m pytest -q", code, output, said)) == "python -m pytest -q") is failed


def test_a_run_with_no_exit_code_reported_is_said_as_such_never_failed_or_passed(factory):
    with factory() as s:
        record(s, ("pytest -q", None, "3 passed in 0.12s", "succeeded"))
        assert ledger.did(s, "t") == (
            "What it did, from KOLONİ's record: read 0 files, wrote 0, "
            "ran 1 command, last test run: no exit code reported, 0 web."
        )
        assert ledger.of_turn(s, "r") == (
            f'{ledger.HEAD}\n- commands: "pytest -q" (no exit code reported)\n'
            '- last tests: "pytest -q" no exit code reported, "3 passed in 0.12s"'
        )
        record(s, ("pytest -q", None, "1 failed, 2 passed", "succeeded"))
        assert "ran 2 commands (1 failed), last test run failed (no exit code reported)" in (
            ledger.did(s, "t")
        )
        assert ledger.failed_line(ledger.failed_tests(s, "t")) == (
            "last test run failed (no exit code reported): pytest -q"
        )


def test_a_file_with_a_change_of_its_own_and_one_not_known_whose_is_counted_once(factory):
    def change(path, origin, after):
        return FileChange(
            run_id="r",
            agent_id="t",
            path=path,
            kind="create",
            after_content=after,
            after_sha=after.strip(),
            status="applied",
            origin=origin,
        )

    with factory() as s:
        s.add_all(
            [change("a.py", "koloni", "1\n"), change("a.py", BESIDE, "2\n")]
            + [change("b.py", BESIDE, "3\n")]
        )
        s.commit()
        assert ledger.of_turn(s, "r") == (
            f'{ledger.HEAD}\n- files changed: "a.py" (+1 -0)\n'
            '- changed in the project meanwhile, by whom is not known: "b.py"'
        )


def test_what_is_known_to_be_its_own_in_a_file_is_said_apart_from_what_was_only_seen(factory):
    def change(path, origin, before, after):
        return FileChange(
            run_id="r",
            agent_id="t",
            path=path,
            kind="modify",
            before_content=before,
            after_content=after,
            after_sha=after,
            status="applied",
            origin=origin,
        )

    with factory() as s:
        s.add_all(
            [change("a.py", "cli_told", "1\n", "2\n3\n"), change("a.py", "cli", "2\n3\n", "2\n")]
            + [change("b.py", "cli", "", "3\n"), change("c.py", "cli_told", "", "4\n")]
        )
        s.commit()
        assert ledger.of_turn(s, "r") == (
            f'{ledger.HEAD}\n- files changed: "a.py" (+2 -1 its own, and +0 -1 only seen to change, '
            "maybe the user's own save), \"b.py\" (+1 -0; only seen to change, maybe the user's own "
            'save), "c.py" (+1 -0)'
        )


def test_a_change_two_clis_saw_is_nobodys_last_on_its_file_and_hides_no_older_one(factory):
    """The rule of the record (`told_changes.apart`), a turn at a time: the pair names nobody; the
    same text in another turn is that turn's own."""

    def change(run, agent, origin, after, minute):
        return FileChange(
            run_id=run,
            agent_id=agent,
            path="n.md",
            kind="update",
            after_content=after,
            after_sha=after,
            status="applied",
            origin=origin,
            created_at=datetime(2026, 12, 23, 9, minute, tzinfo=UTC),
        )

    with factory() as s:
        s.add(Run(id="r2", conversation_id="c", status="completed"))
        s.flush()
        s.add(Agent(id="u", run_id="r2", role_name="Coder", tools=[]))
        s.flush()
        s.add_all(
            [change("r2", "u", "cli", "s1", 0)]  # (another turn's: its own)
            + [change("r", "t", o, f"s{n}", n) for n in (1, 2, 3, 4) for o in ("cli", BESIDE)]
        )
        s.commit()
        assert [one["agent_id"] for one in handoff.on_file(s, "p", "n.md")] == ["u"]
        assert handoff.last_on(s, "p", ["n.md"])["n.md"]["agent"] == "Coder"
        s.add_all([change("r2", "u", "koloni", f"t{n}", 10 + n) for n in range(9)])
        s.commit()
        s.expunge_all()
        read: list[object] = []
        event.listen(s, "loaded_as_persistent", lambda _s, one: read.append(type(one)))
        shown = handoff.on_file(s, "p", "n.md")
        assert [one["at"].minute for one in shown] == [18, 17, 16]
        assert read.count(FileChange) == handoff.MOST  # (of all there are, only those shown)


def test_a_change_two_clis_saw_is_not_said_to_be_the_work_of_the_one_that_reported_it(
    factory, tmp_path
):
    """`apart` over the whole turn: the row not known whose is another agent's."""

    def change(agent, path, origin):
        return FileChange(
            run_id="r",
            agent_id=agent,
            path=path,
            kind="update",
            after_content="x",
            after_sha="x",
            status="applied",
            origin=origin,
        )

    with factory() as s:
        s.add(Agent(id="o", run_id="r", role_name="Coder", tools=[]))
        s.flush()
        s.add_all([change("t", "a.py", "cli"), change("t", "b.py", "cli")])
        s.add(change("o", "b.py", BESIDE))
        s.commit()
        # (a.py is its own as far as KOLONİ knows: seen while it worked - no "wrote 0" either)
        assert "wrote" not in ledger.did_parts(s, "t")
        both = [ledger.DID_BESIDE.format(files='"b.py"'), ledger.DID_SEEN.format(files='"a.py"')]
        assert ledger.did_beside(s, "t") == "\n".join(both)
        assert ledger.did_beside(s, "o") == ledger.DID_BESIDE.format(files='"b.py"')
        own, beside = sorted(handoff._files(s, str(tmp_path), s.get_one(Agent, "t")))
        assert own.startswith('"a.py"') and "by whom is not known" not in own
        assert beside.startswith('"b.py" (update, in the project: by whom is not known'), beside
        # What it said it wrote is counted, and what was only seen named apart, each one.
        s.add_all([change("t", f"seen{n}.py", "cli") for n in range(5)])
        s.add_all([change("t", "c.py", "cli_told"), change("t", "d.py", "koloni")])
        s.commit()
        assert ledger.did_parts(s, "t")["wrote"] == 'wrote 2 ("c.py", "d.py")'
        assert '"seen4.py". What it was asked for' in (ledger.did_beside(s, "t") or "")


def test_a_masked_run_is_said_to_give_no_verdict(factory):
    with factory() as s:
        record(s, ("pytest -q || true", 0, ""))
        assert "last test run: no verdict (its exit was masked)" in ledger.did(s, "t")


# R2 (review of S4): what a failed run names as failing, and whether the report's "Already
# failing before" lines cover every one of it.
@pytest.mark.parametrize(
    ("output", "names"),
    [
        (
            "FAILED tests/test_repro.py::test_calc_2 - ZeroDivisionError\n1 failed, 3 passed",
            ["tests/test_repro.py::test_calc_2"],
        ),
        (
            "tests/a.py::test_x FAILED\nERROR tests/b.py::test_y[1] - E\n",
            ["tests/a.py::test_x", "tests/b.py::test_y[1]"],
        ),
        (
            " FAIL  src/a.test.ts > sums > adds two\n Test Files  1 failed",
            ["src/a.test.ts > sums > adds two"],
        ),
        ("--- FAIL: TestAdd (0.00s)\nFAIL", ["TestAdd"]),
        ("2 failed, 3 passed", []),
        # (CL-316: pytest's coloured line)
        (
            "\x1b[31mFAILED\x1b[0m test_calc054.py::\x1b[1mtest_x\x1b[0m - assert 1 == 2\n",
            ["test_calc054.py::test_x"],
        ),
    ],
)
def test_the_tests_a_failed_run_names(output, names):
    assert ledger.failing_named(output) == names


def test_a_coloured_run_is_read_as_a_plain_one(ran, factory):
    from tests.test_proof import COLOURED

    # (Its exit masked, a failure it counts is one; and passing, it clears one.)
    assert ran(("pytest -q | tail -3", 0, COLOURED["failed"])) == "pytest -q | tail -3"
    assert ran(("pytest -q", 1, COLOURED["failed"]), ("pytest -q", 0, COLOURED["passed"])) is None
    with factory() as s:
        record(s, ("pytest -q", 0, COLOURED["passed"]))
        assert ledger.of_turn(s, "r").endswith(
            '- last tests: "pytest -q" exit 0, "1 passed in 0.01s"'
        )


@pytest.mark.parametrize(
    ("before", "covered"),
    [
        (["test_calc_2"], True),
        (["tests/test_repro.py::test_calc_2 (a flaky one)"], True),
        (["test_old_flaky in tests/test_legacy.py"], False),
        (["test_calc_20"], False),
        ([], False),
    ],
)
def test_already_failing_before_covers_only_the_tests_it_names(factory, before, covered):
    with factory() as s:
        record(s, ("pytest -q", 1, "FAILED tests/test_repro.py::test_calc_2 - E\n1 failed"))
        assert ledger.covered(ledger.failed_tests(s, "t"), before) is covered
        # (A run that names no failing test is covered by none.)
        record(s, ("pytest -q", 1, "1 failed"))
        assert ledger.covered(ledger.failed_tests(s, "t"), before) is False


class _Run:  # (a failed run's output, as `covered` reads it)
    def __init__(self, output):
        self.output = output


REPRO = "FAILED tests/test_repro.py::test_calc_2 - ZeroDivisionError\n1 failed"
TWO_X = "FAILED tests/a.py::test_x - E\nFAILED tests/b.py::test_x - E\n2 failed"
VITEST = " FAIL  src/a.test.ts > App > renders\n Test Files  1 failed"
JEST = "  ● App › works\n Tests: 1 failed"


# Review of S4 (re-review): a name is matched with its file or suite where the run gives them; a
# bare name only where it is the one failing test of that name.
@pytest.mark.parametrize(
    ("output", "before", "covered"),
    [
        (REPRO, ["tests/other.py::test_calc_2"], False),
        (REPRO, ["test_calc_2 in tests/other.py"], False),
        (REPRO, ["test_calc_2"], True),
        (REPRO, ["tests/test_repro.py::test_calc_2"], True),
        (TWO_X, ["test_x"], False),
        (TWO_X, ["tests/a.py::test_x", "tests/b.py::test_x"], True),
        (VITEST, ["login renders slowly"], False),
        (VITEST, ["renders"], False),
        (VITEST, ["App > renders"], True),
        (VITEST, ["src/a.test.ts > App > renders"], True),
        (JEST, ["it works"], False),
        (JEST, ["App › works"], True),
    ],
)
def test_a_name_is_matched_with_its_file_or_suite(output, before, covered):
    assert ledger.covered(_Run(output), before) is covered


def test_a_test_the_reproduce_step_showed_failing_is_never_already_failing_before():
    # (Review of S4: a Tester's honest "the reproduction test_calc_2 was failing before the fix".)
    said = ["the reproduction test_calc_2 was failing before the fix"]
    assert ledger.covered(_Run(REPRO), said) is True
    assert ledger.covered(_Run(REPRO), said, never={"tests/test_repro.py::test_calc_2"}) is False


@pytest.mark.parametrize(
    "given", ["koloni-proof-aside-1", "KOLONI_proof_aside_x", "cli-x", "Koloni", "cli"]
)
def test_a_models_call_id_never_reads_as_one_of_kolonis_own(given):
    """SQL's LIKE reads `_` as any character and ASCII case alike: an id a model gives that starts
    as KOLONİ's own calls' (`koloni_measure_`, `cli_`) with any character there is renamed."""
    from app.llm.model_client import provider_call_id

    assert provider_call_id(given).startswith("call_")
    assert provider_call_id("toolu_01Ab") == "toolu_01Ab"
    assert "ESCAPE" in str(ledger.calls_named(ledger.MEASURE_CALL))


@pytest.mark.parametrize(
    "given",
    ["koloni-measure-1", "koloniXmeasureX2", "koloni%measure"]
    + ["koloni-proof-aside-1", "koloniXproofXasideX2", "koloni%proof"],
)
def test_a_command_under_an_id_like_kolonis_own_is_still_the_agents_work(factory, given):
    """A call id that reads like one of KOLONİ's own only where `_` is LIKE's any character (or `%`
    its any run) is no such call: its command is on the work - never left out as KOLONİ's
    (`on_the_work`)."""
    from sqlalchemy import select

    with factory() as s:
        for seq, (provider, command) in enumerate(
            [
                (given, "python write.py"),
                (f"{ledger.MEASURE_CALL}1", "python measure.py"),
                (f"{ledger.ASIDE_CALL}1", "python aside.py"),
            ]
        ):
            call = ToolCall(
                run_id="r",
                agent_id="t",
                message_id="m",
                seq=seq,
                provider_call_id=provider,
                name="run_command",
                arguments="{}",
                status="succeeded",
            )
            s.add(call)
            s.flush()
            s.add(
                Command(
                    run_id="r",
                    agent_id="t",
                    tool_call_id=call.id,
                    command=command,
                    location="host",
                    status="exited",
                    exit_code=0,
                    output="",
                    timeout_seconds=60,
                )
            )
        s.commit()
        work = s.scalars(select(Command.command).where(ledger.on_the_work())).all()
    assert work == ["python write.py"]
