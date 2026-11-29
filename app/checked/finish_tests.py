"""Whether a test run that ended says its program was not there (89m; read by the end check,
`app.proof`)."""

import re

# What a shell or Python says where the tests' program is not there; and their exit codes.
# (Measured, both exit 1: Windows PowerShell 5.1 "The term 'x' is not recognized as the name of
# a cmdlet, function, script file, or operable program" + CommandNotFoundException; PowerShell 7
# "… is not recognized as a name of a cmdlet, function, script file, or executable program".)
NOT_FOUND = (
    "not recognized as the name of a cmdlet",
    "not recognized as a name of a cmdlet",
    "is not recognized as an internal or external command",
    "command not found",
    "No module named pytest",
)
NOT_FOUND_CODES = (127, 9009)
_NOT_FOUND = re.compile(rf"(?:{'|'.join(map(re.escape, NOT_FOUND))})(?!\w)")  # (a whole word)


def did_not_start(code: int | None, output: str) -> bool:
    """Whether a run that ended says its program was not found: nothing an agent can fix - never
    one whose runner counted tests that ran (review of inspect_failure: a test's own words may
    say "command not found"; `No module named pytest_helpers` is a module of the project's)."""
    from app.checked.test_found import (
        counts,  # (here: test_found imports ledger, which imports this)
    )

    said = " ".join(output.split())  # (PowerShell wraps its words at the console's width)
    if code not in NOT_FOUND_CODES and _NOT_FOUND.search(said) is None:
        return False
    found = counts(output)  # (only then: most runs say none of it)
    return found is None or not found.ran
