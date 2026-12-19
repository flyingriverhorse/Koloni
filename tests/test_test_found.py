"""What needs no model of a test run on record: a runner's counts read from its summary (`counts`,
which KOLONİ's record of what an agent ran reads)."""

import pytest

from app.checked import test_found
from app.checked.test_found import Counts


@pytest.mark.parametrize(
    ("output", "counts"),
    [
        # pytest
        ("..F.s\n===== 1 failed, 3 passed, 1 skipped in 0.42s =====\n", Counts(3, 1, 1)),
        ("....\n4 passed in 0.10s\n", Counts(4, 0, 0)),
        # jest
        ("Tests:       1 failed, 2 skipped, 11 passed, 14 total\nTime: 2.1 s\n", Counts(11, 1, 2)),
        # vitest
        (
            " Test Files  1 failed | 3 passed (4)\n      Tests  1 failed | 11 passed | 2 skipped (14)\n",
            Counts(11, 1, 2),
        ),
        # go test -v, and go test with packages only
        (
            "=== RUN   TestA\n--- PASS: TestA (0.00s)\n--- FAIL: TestB (0.00s)\nFAIL\n"
            "FAIL\texample.com/x\t0.01s\n",
            Counts(1, 1, 0),
        ),
        (
            "ok  \texample.com/a\t0.012s\nok  \texample.com/b\t(cached)\n",
            Counts(2, 0, 0, "packages"),
        ),
        # cargo, two test binaries
        (
            "test result: ok. 12 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out\n"
            "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out\n",
            Counts(15, 2, 1),
        ),
        # dotnet
        (
            "Failed!  - Failed:     1, Passed:    11, Skipped:     2, Total:    14, Duration: 1 s\n",
            Counts(11, 1, 2),
        ),
        # maven (its last results line)
        (
            "Tests run: 3, Failures: 0, Errors: 0, Skipped: 0\n[INFO] Results:\n"
            "[ERROR] Tests run: 14, Failures: 1, Errors: 1, Skipped: 2\n",
            Counts(10, 2, 2),
        ),
        # gradle
        ("14 tests completed, 1 failed, 2 skipped\n\nFAILURE: Build failed\n", Counts(11, 1, 2)),
        # rspec
        ("Finished in 0.5 seconds\n14 examples, 1 failure, 2 pending\n", Counts(11, 1, 2)),
        # phpunit
        ("OK (12 tests, 30 assertions)\n", Counts(12, 0, 0)),
        ("Tests: 14, Assertions: 30, Failures: 1, Errors: 1, Skipped: 2.\n", Counts(10, 2, 2)),
        # node --test: its TAP summary, and its spec reporter's
        (
            "not ok 1 - a\n1..3\n# tests 3\n# suites 0\n# pass 1\n# fail 2\n# cancelled 0\n"
            "# skipped 0\n# todo 0\n# duration_ms 41\n",
            Counts(1, 2, 0),
        ),
        (
            "\u2716 note search ignores case (1ms)\n\u2139 tests 3\n\u2139 suites 0\n\u2139 pass 0\n"
            "\u2139 fail 3\n\u2139 cancelled 0\n\u2139 skipped 1\n\u2139 todo 0\n",
            Counts(0, 3, 1),
        ),
    ],
)
def test_counts_of_each_known_runner(output, counts):
    assert test_found.counts(output) == counts


@pytest.mark.parametrize(
    ("output", "counts"),
    [
        # (CL-316: coloured - pytest's with `--color=yes`, vitest's as a terminal shows it; a skip
        # alone is no count, as without colour)
        (
            "\x1b[32m\x1b[32m\x1b[1m1 passed\x1b[0m\x1b[32m in 0.01s\x1b[0m\x1b[0m\n",
            Counts(1, 0, 0),
        ),
        ("\x1b[33m\x1b[33m\x1b[1m1 skipped\x1b[0m\x1b[33m in 0.01s\x1b[0m\x1b[0m\n", None),
        (
            "\x1b[31m\x1b[31m\x1b[1m1 failed\x1b[0m\x1b[31m in 0.05s\x1b[0m\x1b[0m\n",
            Counts(0, 1, 0),
        ),
        (
            "\x1b[2m Test Files \x1b[22m \x1b[1m\x1b[32m1 passed\x1b[39m\x1b[22m\x1b[90m (1)\x1b[39m\n"
            "\x1b[2m      Tests \x1b[22m \x1b[1m\x1b[32m2 passed\x1b[39m\x1b[22m\x1b[90m (2)\x1b[39m\n",
            Counts(2, 0, 0),
        ),
    ],
)
def test_counts_of_a_coloured_run(output, counts):
    assert (
        test_found.counts(output, "npx vitest run" if "Test Files" in output else "pytest -q")
        == counts
    )


def test_an_unknown_runner_has_no_counts():
    assert test_found.counts("all good\nBUILD SUCCESSFUL in 3s\n") is None
    assert test_found.counts("") is None


GO_V = (
    "".join(f"=== RUN   TestCase{i:03d}\n--- PASS: TestCase{i:03d} (0.00s)\n" for i in range(300))
    + "PASS\nok  \texample.com/x\t0.5s\n"
)
CARGO = (
    "test result: ok. 200 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n"
    + "running 1 test\ntest x ... ok\n" * 300
    + "test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n"
)


@pytest.mark.parametrize(
    ("output", "command", "counted"),
    [
        (GO_V, "", Counts(300, 0, 0)),  # (its whole output: not only its tail)
        (CARGO, "", Counts(201, 0, 0)),
        (
            "Test summary: total: 5, failed: 0, succeeded: 5, skipped: 0, duration: 1.2s\n",
            "",
            Counts(5, 0, 0),
        ),  # (dotnet 9)
        ("Tests: 5, Assertions: 7, Warnings: 1, Failures: 1.\n", "", Counts(4, 1, 0)),  # (phpunit)
        (
            "Tests run: 3, Failures: 0, Errors: 0, Skipped: 0\n.....\n=== 1 failed, 4 passed in 0.2s ===\n",
            "python -m pytest -q",
            Counts(4, 1, 0),
        ),  # (pytest's own wins where pytest ran)
        ("Ran 6 tests in 0.1s\n\nFAILED (failures=1, errors=1, skipped=1)\n", "", Counts(3, 2, 1)),
        ("....\n" + "-" * 70 + "\nRan 4 tests in 0.001s\n\nOK\n", "", Counts(4, 0, 0)),
    ],
)
def test_counts_read_as_each_runner_prints_them(output, command, counted):
    assert test_found.counts(output, command) == counted


@pytest.mark.parametrize(
    "output",
    [
        "FAIL\texample.com/x [build failed]\nFAIL\n",
        "FAIL\texample.com/x [setup failed]\n",
        "ok  \texample.com/x\t0.002s [no tests to run]\n",
        "Tests:       2 skipped, 2 total\n",
        "Test Suites: 1 failed, 1 total\nTests:       0 total\n",
        "3 examples, 0 failures, 3 pending\n",
        "=== 2 xfailed in 0.1s ===\n",
        "> Task :test\n\nBUILD SUCCESSFUL in 3s\n",
        "# tests 0\n# suites 0\n# pass 0\n# fail 0\n",
    ],
)
def test_a_run_that_ran_no_test_is_not_counted_as_one(output):
    counted = test_found.counts(output)
    assert counted is None or not counted.ran, counted
