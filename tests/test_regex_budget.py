"""SonarCloud's regex findings (PR #23), measured: each pattern that tried a run of spaces or a long
word every way is read in time on what a model may write - a command line, a test run's output, a
reviewer's report - and still reads what it read."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app.agent import review_mixin, stronger_mixin
from app.checked import ledger, proof_before, request_kept
from app.checked.test_found import counts
from app.shell import commands
from tests.conftest import scaled

BUDGET_MS = 50  # (before: 443 ms for `$(date` and 25 spaces, doubling per 2; the others 0.1-2 s)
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
        ("DIAGNOSIS", lambda: stronger_mixin.DIAGNOSIS.match(" " * LONG + "x")),
        ("QUESTION", lambda: stronger_mixin.QUESTION.match(" " * LONG + "x")),
        ("VERDICT", lambda: review_mixin.VERDICT.match(" " * LONG + "x")),
        # (a user's message, a model's report: 16 KB at most - "the " a word took 1.3 s before
        # the words before "tests" were bounded)
        ("_LEFT", lambda: request_kept._LEFT.search("the " * 4000 + "x")),
        ("_QUOTED", lambda: request_kept._QUOTED.findall(" '" + "a" * 16_000)),
        ("_GIVEN", lambda: request_kept._GIVEN.match(" " * 16_000 + "x")),
        ("quotes", lambda: request_kept.quotes_request('"a b c" ' * 1000, "x " * 2000)),
        # (review 9 Dec: 4.2 s - `\s*,?\s*` after a match and 16 KB of spaces; 0.8 s - a line
        # of 16 KB of “ openers)
        ("_BUT", lambda: request_kept.tests_left_alone("do not touch the tests" + " " * 16_000)),
        ("_QUOTED “", lambda: request_kept.quotes_request("“" * 16_000, "a b c")),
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
    assert stronger_mixin.diagnosis_of("  - **Diagnosis: test-wrong - why")[0] == "test-wrong"
    assert review_mixin.verdict_of("  1. **Final Verdict: MERGE**") == "MERGE"
    assert re.findall(r"\b(\w+): (\d+)", "Tests: 5, Failures: 1") == [
        ("Tests", "5"),
        ("Failures", "1"),
    ]


def test_a_merge_said_blocked_reads_a_long_line_in_time():
    # (CL-340's `_MERGE_NOT` alternative, 16 KB at most, in a child process: a pattern that
    # backtracks holds up that process, never this test run)
    import os
    import subprocess
    import sys
    from pathlib import Path

    from tests.conftest import scaled

    code = (
        "import time\n"
        "from app.agent import review_mixin as r\n"
        "began = time.perf_counter()\n"
        "for bad in (' ' * 16_000 + 'x', ' (' * 8_000 + 'x', ' -' * 8_000 + ' x',\n"
        "            ' [' * 8_000 + 'x', ' /' * 8_000 + 'x', '; ' * 8_000 + 'x'):\n"
        "    r._MERGE_NOT.match(bad)\n"
        "print(1000 * (time.perf_counter() - began))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).resolve().parents[1],
    )
    assert done.returncode == 0, done.stderr
    # (before: 6.3 s - the spaces after MERGE split every way, 1.6 s for 8 000 of them)
    limit = BUDGET_MS * 4 if os.environ.get("CI") else BUDGET_MS
    assert float(done.stdout) < limit, done.stdout


# `request_kept._GIVEN` as it was before only two counts of its `>`s were tried (Sonar's S8786).
GIVEN_BEFORE = (
    r"^\s*+(?:>\s*+)+(.+)$|^\W*+(?:your\s+|the\s+user's\s+)?request(?:\s+says)?\s*+:\s*+(.+)$"
)
GIVEN_LINES = [
    "> Raise the bulk discount from 5 to 15 percent.",
    "> > nested quote",
    ">>> three deep",
    "  >  spaced quote  ",
    ">",
    ">>",
    "> >",
    "> ",
    ">> \t",
    ">>\n",
    "> \n",
    ">\n>",
    ">\nfoo",
    "> a\nb",
    "> a\n",
    "\n> a",
    "Request: Raise the bulk discount from 5 to 15 percent.",
    "Request: 5 to 15",
    "Request:\nfoo",
    "Request:",
    "Your request says: “Raise the bulk discount from 5 to 15 percent.”",
    "the user's request says : do it",
    "**Request:** keep it",
    "> Request: both",
    "REQUEST SAYS: upper",
    "requests: not one",
    "Diagnosis: test-wrong - the request says “Raise the bulk discount”",
    "Question: ok?",
    "“Raise the bulk discount from 5 to 15 percent.”",
    "",
    "> Testlere dokunma, onları ben güncelleyeceğim.",
    "Request: Testleri değiştirme.",
    "> Do not touch the tests, I will bring them up to date myself.",
    "Your request says: leave the tests alone",
]


def test_given_reads_what_it_read_before():
    before = re.compile(GIVEN_BEFORE, re.IGNORECASE)
    said = [case["text"] for case in json.loads(LEFT_ALONE.read_text(encoding="utf-8"))]
    lines = GIVEN_LINES + [f"{lead}{one}" for one in said for lead in ("> ", ">> ", "Request: ")]
    assert len(lines) >= 200
    for line in lines:
        new, old = request_kept._GIVEN.match(line), before.match(line)
        assert (new and (new.span(), new.groups())) == (old and (old.span(), old.groups())), line


def test_given_reads_16_kb_of_quote_marks_in_time():
    # (In a child process: a pattern that backtracks holds up that process, not this test run.)
    code = (
        "import time\n"
        "from app.checked.request_kept import _GIVEN\n"
        "began = time.perf_counter()\n"
        "for bad in ('>' * 15_996 + 'a\\nb', '> ' * 7_998 + 'a\\nb', '>' * 8_000 + '\\n' * 8_000,\n"
        "            ' ' * 16_000 + 'x', 'request' + ' ' * 16_000 + ':\\n'):\n"
        "    _GIVEN.match(bad)\n"
        "print(1000 * (time.perf_counter() - began))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=scaled(60),
        cwd=Path(__file__).resolve().parents[1],
    )
    assert done.returncode == 0, done.stderr
    # (before: 1.0 s - 0.6 s of it the `>`s and `a\nb`, each count of them tried; now 2 ms)
    limit = BUDGET_MS * 4 if os.environ.get("CI") else BUDGET_MS
    assert float(done.stdout) < limit, done.stdout
