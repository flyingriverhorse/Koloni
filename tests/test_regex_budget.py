"""SonarCloud's regex findings (PR #23), measured: each pattern that tried a run of spaces or a long
word every way is read in time on what a model may write - a command line, a test run's output, a
reviewer's report - and still reads what it read."""

import os
import re
import time
from pathlib import Path

import pytest

from app.agent import review_mixin
from app.checked import ledger, proof_before, request_kept
from app.checked.test_found import counts
from app.shell import commands

# (Before: 443 ms for `$(date` and 25 spaces, doubling per 2; the others 0.1-2 s. Linear now: phpunit's
# 20 KB line reads in 0.4-2.4 ms here, but a loaded CI runner went past 50 ms twice - a pause, not
# the regex: 250 ms on CI still fails every slow pattern this file pins.)
BUDGET_MS = 250 if os.environ.get("CI") else 50
LONG = 20_000
LEFT_ALONE = Path(__file__).parent / "data" / "tests_left_alone_cases.json"


def took(run) -> float:
    began = time.perf_counter()
    run()
    return 1000 * (time.perf_counter() - began)


@pytest.mark.parametrize(
    ("name", "run"),
    [
        ("_DATE_NAME", lambda: commands._DATE_NAME.search("$(date" + " " * 40 + "x")),
        ("_CASE_BRANCH", lambda: commands._CASE_BRANCH.search("in " + " " * LONG + "x")),
        ("_TEST_FILE", lambda: ledger._TEST_FILE.findall("a." * LONG)),
        ("_PYTEST_PASSED", lambda: proof_before._PYTEST_PASSED.findall(":" * LONG)),
        ("VERDICT", lambda: review_mixin.VERDICT.match(" " * LONG + "x")),
        ("verdict_of", lambda: review_mixin.verdict_of("#- " * 5000 + "1. Verdict  " * 500 + "x")),
        # (a user's message, a model's report: 16 KB at most - "the " a word took 1.3 s before
        # the words before "tests" were bounded)
        ("_LEFT", lambda: request_kept._LEFT.search("the " * 4000 + "x")),
        # (review 9 Dec: 4.2 s - `\s*,?\s*` after a match and 16 KB of spaces; 0.8 s - a line
        # of 16 KB of “ openers)
        ("_BUT", lambda: request_kept.tests_left_alone("do not touch the tests" + " " * 16_000)),
        ("left alone, Turkish", lambda: request_kept.tests_left_alone("testlere dokunma " * 900)),
        ("phpunit", lambda: counts("Tests: 5, Assertions: 7, " + "a" * LONG, "vendor/bin/phpunit")),
    ],
)
def test_each_regex_reads_an_adversarial_input_in_time(name, run):
    assert took(run) < BUDGET_MS, name


def test_the_fixed_regexes_still_read_what_they_read():
    assert commands._DATE_NAME.search("cp a.log $(date +%F).log")
    assert commands._DATE_NAME.search("cp a $(date  +%s  ).bak")
    assert commands._CASE_BRANCH.search("case $x in (a|b) echo y;; esac")
    assert ledger._TEST_FILE.findall("FAILED tests/test_a.py::t - x; see src/b.test.ts") == [
        "tests/test_a.py",
        "src/b.test.ts",
    ]
    assert proof_before.passed_ids(
        "python -m pytest -v", "tests/test_a.py::test_x PASSED\n::odd PASSED\nplain PASSED\n"
    ) == ["tests/test_a.py::test_x"]
    assert review_mixin.verdict_of("  1. **Verdict: MERGE**") == "MERGE"
    assert re.findall(r"\b(\w+): (\d+)", "Tests: 5, Failures: 1") == [
        ("Tests", "5"),
        ("Failures", "1"),
    ]
