"""89m's leftover, read by the end check (`app.proof`): whether a run says its program was not
there. (Its Stop-hook scenarios became the end check's: `test_proof_end_scenarios`.)"""

import pytest

from app.checked import proof
from app.checked.finish_tests import did_not_start


def test_what_a_missing_program_says_is_told_from_a_failing_test():
    # (wrapped by PowerShell at its console's width)
    assert did_not_start(
        1,
        "pytest : The term 'pytest' is not recognized as the name of a\n"
        "cmdlet, function, script file, or operable program.",
    )
    # PowerShell 7's wording (K-pwsh, measured)
    assert did_not_start(
        1,
        "pytest: \nLine |\n   2 |  pytest -q\n     |  ~~~~~~\n     | The term "
        "'pytest' is not recognized as a name of a cmdlet, function, script "
        "file, or executable program.\nCheck the spelling of the name",
    )
    assert did_not_start(1, "'npm' is not recognized as an internal or external command,")
    assert did_not_start(127, "") and did_not_start(1, "bash: pytest: command not found")
    assert did_not_start(1, "C:/Python/python.exe: No module named pytest")
    assert not did_not_start(1, "FAILED tests/test_a.py::test_x - assert 1 == 2")
    assert not did_not_start(None, "")


@pytest.mark.parametrize(
    "said",
    [
        "E   AssertionError: assert 'bash: foo: command not found' == ''",
        "E   ModuleNotFoundError: No module named pytest_helpers",
    ],
)
def test_a_run_whose_tests_ran_started_whatever_a_test_says(said):
    # (review of inspect_failure: a test's own words, a module of the project's, are no missing
    # runner - such a run failed, and goes back to be fixed)
    output = f"F.\n{said}\nFAILED t.py::test_x - x\n1 failed, 1 passed in 0.1s\n"
    assert not did_not_start(1, output)
    run = proof.TestRun("python -m pytest -q", ".", True)
    assert proof.tests_row(run, 1, output, "exited", "")["state"] == "failed"
    # (a project's module named like the runner, nothing counted: the code's, not a missing runner)
    assert not did_not_start(1, "E   ModuleNotFoundError: No module named pytest_helpers")
    # (the runner missing still is: its exit code or its words, no test counted)
    assert did_not_start(127, "sh: 1: pytest: not found") and did_not_start(9009, "")
