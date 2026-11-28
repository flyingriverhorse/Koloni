"""inspect_failure (0.1.11): what KOLONİ reads of a failing run for the Orchestrator - each failing
test (pytest, Playwright), where it failed, its assertion as the runner wrote it - and whether it
looks like the environment rather than the code (`app.failures`)."""

import subprocess
import sys

import pytest

from app import failures
from app.failures import Failure
from tests.conftest import scaled

PYTEST = "python -m pytest"
PLAYWRIGHT = "npx playwright test"

# pytest 9.1, default --tb, measured (its rootdir line shortened).
PYTEST_LONG = r"""============================= test session starts =============================
platform win32 -- Python 3.12.12, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\proj
collected 6 items

tests\test_math.py F.FFFE                                                [100%]

=================================== ERRORS ====================================
_________________________ ERROR at setup of test_uses _________________________

    @pytest.fixture
    def broken():
>       raise RuntimeError("fixture broke")
E       RuntimeError: fixture broke

tests\test_math.py:25: RuntimeError
================================== FAILURES ===================================
__________________________________ test_add ___________________________________

    def test_add():
>       assert add(1, 1) == 3
E       assert 2 == 3
E        +  where 2 = add(1, 1)

tests\test_math.py:6: AssertionError
_______________________________ TestK.test_x[2] _______________________________

self = <tests.test_math.TestK object at 0x00000262265F4F80>, n = 2

    @pytest.mark.parametrize("n", [1, 2])
    def test_x(self, n):
>       assert n == 1, "n should be one"
E       AssertionError: n should be one
E       assert 2 == 1

tests\test_math.py:12: AssertionError
__________________________________ test_boom __________________________________

    def test_boom():
>       boom()

tests\test_math.py:16:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

    def boom():
>       raise ValueError("no such thing")
E       ValueError: no such thing

app_code.py:6: ValueError
----------------------------- Captured stdout call -----------------------------
E  printed by the test, not pytest's
x.py:1: neither
________________________________ test_greeting ________________________________

    def test_greeting():
>       assert "hi" == "hello"
E       AssertionError: assert 'hi' == 'hello'
E
E         - hello
E         + hi

tests\test_math.py:20: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_math.py::test_add - assert 2 == 3
FAILED tests/test_math.py::TestK::test_x[2] - AssertionError: n should be one
FAILED tests/test_math.py::test_boom - ValueError: no such thing
FAILED tests/test_math.py::test_greeting - AssertionError: assert 'hi' == 'he...
ERROR tests/test_math.py::test_uses - RuntimeError: fixture broke
==================== 4 failed, 1 passed, 1 error in 0.07s =====================
"""

# pytest -q --tb=no: its summary alone.
PYTEST_QUIET = """F.F.                                                                     [100%]
=========================== short test summary info ===========================
FAILED tests/test_math.py::test_add - assert 2 == 3
FAILED tests/test_math.py::test_greeting
2 failed, 2 passed in 0.05s
"""

# The project's own module missing (measured): its code, never the environment.
PYTEST_COLLECTION = r"""collected 6 items / 1 error

=================================== ERRORS ====================================
_____________________ ERROR collecting tests/test_mod.py ______________________
ImportError while importing test module 'C:\proj\tests\test_mod.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Python312\Lib\importlib\__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests\test_mod.py:1: in <module>
    from app_code.missing import thing
E   ModuleNotFoundError: No module named 'app_code.missing'
=========================== short test summary info ===========================
ERROR tests/test_mod.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
============================== 1 error in 0.28s ===============================
"""

# Playwright's list reporter.
PLAYWRIGHT_LIST = r"""Running 3 tests using 2 workers

  ✓  1 [chromium] › tests/example.spec.ts:3:5 › has title (1.1s)
  ✘  2 [chromium] › tests/example.spec.ts:10:5 › get started link (6.2s)
  ✘  3 [chromium] › tests/login.spec.ts:4:5 › login › shows the name (1.3s)


  1) [chromium] › tests/example.spec.ts:10:5 › get started link ─────────────────────────────

    Error: Timed out 5000ms waiting for expect(locator).toBeVisible()

    Locator: getByRole('heading', { name: 'Installation' })
    Expected: visible
    Received: <element(s) not found>
    Call log:
      - expect.toBeVisible with timeout 5000ms
      - waiting for getByRole('heading', { name: 'Installation' })


      15 |   // Expects page to have a heading with the name of Installation.
    > 16 |   await expect(page.getByRole('heading', { name: 'Installation' })).toBeVisible();
         |                                                                     ^
      17 | });

        at C:\proj\tests\example.spec.ts:16:69

  2) [chromium] › tests/login.spec.ts:4:5 › login › shows the name ─────────────────────────

    Error: expect(locator).toHaveText(expected)

    Locator: locator('#name')
    Expected string: "Ada"
    Received string: "Guest"
    Call log:
      - expect.toHaveText with timeout 5000ms
      -   unexpected value "Guest"

    >  8 |   await expect(page.locator('#name')).toHaveText('Ada');
         |                                       ^

        at /home/u/proj/tests/login.spec.ts:8:39
        at helper (/home/u/proj/tests/util.ts:2:3)

  2 failed
    [chromium] › tests/example.spec.ts:10:5 › get started link ─────────────────────────────
    [chromium] › tests/login.spec.ts:4:5 › login › shows the name ─────────────────────────
  1 passed (8.0s)
"""

PLAYWRIGHT_NO_BROWSER = r"""  1) [chromium] › tests/example.spec.ts:3:5 › has title ──────────────────────────────

    Error: browserType.launch: Executable doesn't exist at C:\Users\u\AppData\Local\ms-playwright\chromium-1169\chrome-win\chrome.exe
    ╔═════════════════════════════════════════════════════════════════════════╗
    ║ Looks like Playwright Test or Playwright was just installed or updated. ║
    ║ Please run the following command to download new browsers:              ║
    ║                                                                         ║
    ║     npx playwright install                                              ║
    ╚═════════════════════════════════════════════════════════════════════════╝

  1 failed
"""


def test_pytest_by_its_summary_with_each_sections_assertion_and_place():
    assert failures.read(PYTEST, PYTEST_LONG) == [
        Failure(
            "tests/test_math.py::test_add",
            r"tests\test_math.py:6",
            ["assert 2 == 3", "+  where 2 = add(1, 1)"],
        ),
        Failure(
            "tests/test_math.py::TestK::test_x[2]",
            r"tests\test_math.py:12",
            ["AssertionError: n should be one", "assert 2 == 1"],
        ),
        # (where it raised, its captured output not read)
        Failure("tests/test_math.py::test_boom", "app_code.py:6", ["ValueError: no such thing"]),
        Failure(
            "tests/test_math.py::test_greeting",
            r"tests\test_math.py:20",
            ["AssertionError: assert 'hi' == 'hello'", "- hello", "+ hi"],
        ),
        Failure(
            "tests/test_math.py::test_uses",
            r"tests\test_math.py:25",
            ["RuntimeError: fixture broke"],
        ),
    ]
    assert failures.environment(PYTEST_LONG) is None


def test_a_long_run_whose_banner_is_past_the_window_keeps_its_sections():
    deep = "".join(f"    frame {n}\n" for n in range(80))  # (~1 KB of traceback a test)
    sections = "".join(
        f"_____ test_{n} _____\n{deep}E       assert {n} == 0\n\ntests\\t.py:{n + 1}: AssertionError\n"
        for n in range(30)
    )
    summary = "".join(f"FAILED tests/t.py::test_{n} - assert {n} == 0\n" for n in range(30))
    output = (
        f"{'=' * 20} FAILURES {'=' * 20}\n{sections}{'=' * 9} short test summary info {'=' * 9}\n"
    )
    found = failures.read(PYTEST, output + summary + "30 failed\n")
    assert len(output) > failures.READ_CHARS and len(found) == 30
    assert found[-1] == Failure("tests/t.py::test_29", r"tests\t.py:30", ["assert 29 == 0"])
    # (a stray headline in an output with no pytest banner is no test of its own)
    assert failures.read("npm test", ("x" * 30 + "\n") * 700 + "___ odd ___\nE x\n") == []


def test_pytest_quiet_gives_its_summarys_reason_and_no_place():
    assert failures.read("pytest -q --tb=no", PYTEST_QUIET) == [
        Failure("tests/test_math.py::test_add", None, ["assert 2 == 3"]),
        Failure("tests/test_math.py::test_greeting"),
    ]


def test_a_collection_error_of_the_projects_own_module_is_its_code():
    assert failures.read(PYTEST, PYTEST_COLLECTION) == [
        Failure(
            "tests/test_mod.py",
            r"tests\test_mod.py:1",
            ["ModuleNotFoundError: No module named 'app_code.missing'"],
        )
    ]
    assert failures.environment(PYTEST_COLLECTION) is None


def test_playwright_by_its_header_its_first_place_and_expected_received():
    for command in (PLAYWRIGHT, "npm test", "npm run e2e"):  # (a script: by its form)
        assert failures.read(command, PLAYWRIGHT_LIST) == [
            Failure(
                "[chromium] › tests/example.spec.ts:10:5 › get started link",
                r"C:\proj\tests\example.spec.ts:16:69",
                [
                    "Error: Timed out 5000ms waiting for expect(locator).toBeVisible()",
                    "Expected: visible",
                    "Received: <element(s) not found>",
                ],
            ),
            Failure(
                "[chromium] › tests/login.spec.ts:4:5 › login › shows the name",
                "/home/u/proj/tests/login.spec.ts:8:39",
                [
                    "Error: expect(locator).toHaveText(expected)",
                    'Expected string: "Ada"',
                    'Received string: "Guest"',
                ],
            ),
        ], command


@pytest.mark.parametrize(
    ("line", "what"),
    [
        ("bash: line 1: pytest: command not found", "the test program or its runner"),
        ("'pytest' is not recognized as an internal or external command,", "the test program"),
        ("/usr/bin/python3: No module named pytest", "the test program or its runner"),
        ("E       OSError: [Errno 98] Address already in use", "a port the tests need"),
        (
            "E       OSError: [WinError 10048] Only one usage of each socket address "
            "(protocol/network address/port) is normally permitted",
            "a port the tests need",
        ),
        ("Error: listen EADDRINUSE: address already in use :::3000", "a port the tests need"),
        (
            r"Error: browserType.launch: Executable doesn't exist at C:\pw\chrome.exe",
            "Playwright's browsers",
        ),
        ("    ║     npx playwright install          ║", "Playwright's browsers"),
    ],
)
def test_each_cue_of_the_environment_says_what_and_its_line(line, what):
    said = failures.environment(f"F\n{line}\n1 failed\n")
    assert said is not None and said.startswith(
        f"Looks like the environment rather than the code - {what}"
    )
    assert said.endswith(": " + " ".join(line.split())), said  # (its spaces run together)


@pytest.mark.parametrize(
    "output",
    [
        "E   ModuleNotFoundError: No module named 'app.missing'",  # (the project's own code)
        "E   ModuleNotFoundError: No module named pytest_helpers",
        "E   assert 'address' == 'port'",
        "Error: Test timeout of 30000ms exceeded.",  # (a test's own time: as likely the code)
    ],
)
def test_the_code_is_never_said_to_be_the_environment(output):
    assert failures.environment(output) is None


def test_the_browser_missing_is_said_with_its_failure():
    block = failures.said([(PLAYWRIGHT, PLAYWRIGHT_NO_BROWSER)])
    assert block.splitlines()[:3] == [
        failures.HEAD,
        "Looks like the environment rather than the code - Playwright's browsers are not "
        r"installed: Error: browserType.launch: Executable doesn't exist at C:\Users\u\AppData"
        r"\Local\ms-playwright\chromium-1169\chrome-win\chrome.exe",
        "- [chromium] › tests/example.spec.ts:3:5 › has title: "
        r"Error: browserType.launch: Executable doesn't exist at C:\Users\u\AppData\Local"
        r"\ms-playwright\chromium-1169\chrome-win\chrome.exe",
    ]


def test_nothing_readable_says_nothing():
    vitest = " FAIL  src/a.test.ts > adds\nAssertionError: expected 2 to be 3\n 1 failed\n"
    assert failures.read("npx vitest run", vitest) == []
    # (another runner's line: its output is not read as pytest's, whatever it prints)
    assert failures.read("go test ./...", PYTEST_LONG) == []
    assert failures.said([("python check.py", "boom\nexit 1\n")]) == ""
    assert failures.said([]) == ""


def test_a_block_is_one_line_a_test_capped_with_how_many_more():
    many = "".join(f"FAILED tests/t.py::test_{n} - assert {n} == 0\n" for n in range(15))
    block = failures.said([(PYTEST, many + "15 failed\n")])
    lines = block.splitlines()
    assert lines[0] == failures.HEAD and lines[1] == "- tests/t.py::test_0: assert 0 == 0"
    assert lines[11] == "- +5 more" and lines[-1] == failures.TAIL_HEAD
    # (by characters too: a long assertion cut on its line, the rest counted)
    long = "".join(f"FAILED tests/t.py::test_{n} - {'x' * 900}\n" for n in range(8))
    block = failures.said([(PYTEST, long)])
    items = [one for one in block.splitlines() if one.startswith("- ")]
    assert all(len(one) <= failures.MOST_ITEM + 2 for one in items)
    assert items[-1] == f"- +{8 - (len(items) - 1)} more" and len(block) <= failures.MOST_CHARS + 60
    tab = failures.said([(PYTEST, "FAILED t.py::t - a\tb\n")])
    assert "- t.py::t: a\\tb\n" in tab  # (an unprintable character as its escape)


def test_a_long_hostile_output_is_read_in_little_time():
    # (The bomb rule: ≤ 16 KB at a time of lines that almost match each pattern, in a child process
    # with a time limit.)
    code = (
        "import time; from app import failures\n"
        "outputs = [\n"
        "    'FAILED ' + 'x - ' * 4000,\n"
        "    '1) ' + ' › a:1' * 2600,\n"
        "    '=' * 4000 + ' FAILURES ' + '=' * 4000 + '\\n' + '_' * 8000,\n"
        "    '= FAILURES =\\n___ t ___\\n' + 'a.py:1' * 2600,\n"
        "    'E ' + 'Error:' * 2600,\n"
        "    '1) [p] › a:1:1 › t\\n' * 800,\n"
        "    'Expected' + ' ' * 16000,\n"
        "    'address already ' * 1000,\n"
        "]\n"
        "t = time.monotonic()\n"
        "for one in outputs:\n"
        "    failures.said([('pytest', one), ('npx playwright test', one)])\n"
        "print(time.monotonic() - t)"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=scaled(60)
    )
    assert done.returncode == 0 and float(done.stdout) < 2, (done.stdout, done.stderr)
