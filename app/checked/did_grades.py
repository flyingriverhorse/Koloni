"""What KOLONİ's record under a sub-agent's report says of its last test run (`ledger.did`):
failed, or passed in three grades - the whole suite KOLONİ read, on the tests it picked, or plain -
and which run it speaks of, so that no failure is lost behind a pass it cannot read."""

import os
import re

from app.checked.ledger import (
    _PACKAGERS,
    _PICKS,
    _VALUES,
    _WHOLE,
    CUT_OFF,
    FAILED,
    _clears,
    _exit,
    _lexed,
    _place,
    _quoted,
    _Test,
    _test_of,
    cut_off,
    read_test,
    tail,
)
from app.db.models import Command
from app.shell.commands import OutputMask, secret_values

# A passing run said plainly, so that its opener spends no steps running it again (`AGAIN`, to
# the opener alone).
# The grade comes before the command: a long command cut in a brief (`_evidence`) keeps it.
AGAIN = " (checked already - no need to run it again)"
PASSED = "last test run passed, exit 0: {command}" + AGAIN
# ...said only of a command that is a test run (`read_test`) - not one that names one (`echo
# pytest`), nor a lint script (`npm run test:lint`, `tox -e lint`) - and that ran the whole suite
# (`narrows`); one that picked particular tests (`-k`, a name, a file) passed on those alone.
PICKED = "last test run passed, on the tests it picked: {command}"


# The record's own reading (`narrows`, `PICKED`): the words that narrow a run to particular tests -
# not `_picked`'s, which asks whether a pass covers a failed run (there a path picks too). Where
# unsure it says picked: the record's tick is to be hard to earn, its weaker words are harmless.
_MAVEN = frozenset({"-Dtest", "-Dit.test"})  # (maven's pick, before or after its `test`)
_NARROWS = (_PICKS - {"-t", "-p", "--package", "--dir", "-c"}) | _MAVEN
# ...by tool: what more narrows, and what takes a value that narrows nothing (unittest's start
# folder, pytest's plugin, vitest's root, cargo's features, go's tags).
_NARROWS_OF = {
    "pytest": {"-c", "--pyargs"},
    "unittest": {"-p", "--pattern", "-k"},
    "cargo test": {"-p", "--package", "--lib", "--doc", "--bins", "--bin", "--examples"}
    | {"--example", "--test", "--benches", "--bench"},
    "mocha": {"-g", "-f", "--fgrep"},
    "playwright test": {"-g", "--grep-invert"},
    "ctest": {"-R", "-L", "-E", "-LE", "--tests-regex", "--label-regex", "--exclude-regex"},
    "rspec": {"-e", "--example", "--tag", "-t"},
    "phpunit": {"--group", "--testsuite", "--exclude-group"},
    "node --test": {"--test-name-pattern", "--test-skip-pattern", "--test-only"},
    "deno test": {"--filter"},
}
_VALUE_OF = {
    "unittest": {"-s", "-t", "--start-directory", "--top-level-directory"},
    "pytest": {"-p", "--basetemp", "--confcutdir", "--cov-config"},
    "vitest": {"--dir", "--pool", "--root", "--config", "--environment"},
    "cargo test": {"--features", "--target", "--profile", "--manifest-path"},
    "go test": {"-p", "-tags", "-parallel", "-cpu", "-coverprofile", "-covermode", "-coverpkg"},
}
# ...the tools whose every word past the options is a name or a pattern of tests (and `-t` one):
# a bare run is the suite. The rest take paths: there only a file narrows (go: a package but all).
_BY_NAME = frozenset({"cargo test", "jest", "vitest", *(f"{one} test" for one in _PACKAGERS)})
_A_FILE = re.compile(r"\.(?:pyw?|[cm]?[jt]sx?|go|rb|php|rs|java|cs|exs?)(?::\d+)*$", re.IGNORECASE)


def narrows(test: _Test, line: str) -> bool:
    """Whether a test run narrowed to particular tests - `-k`, a node id, a file, a test's name -
    so that its pass says nothing of the whole suite (`PICKED`); `*_ADDOPTS` set before it, and a
    pick of maven's anywhere on its `line` (`mvn -Dtest=X test`: before its subcommand) too.
    shortcut: a directory given to the runner is taken for the suite; read the project's own test
    paths if that is seen to mislead."""
    if test.addopts or any(word.partition("=")[0] in _MAVEN for word in _lexed(line)):
        return True
    names = test.tool in _BY_NAME
    narrows = _NARROWS | _NARROWS_OF.get(test.tool, set()) | ({"-t"} if names else set())
    values = _VALUES | _VALUE_OF.get(test.tool, set())
    words, positional, at = [word for word in test.args if word != "--"], [], 0
    while at < len(words):
        word = words[at]
        picks, takes = (
            _short_flags(word)
            if test.tool == "pytest" and re.match(r"-[A-Za-z]", word)
            else (word.partition("=")[0] in narrows, word.partition("=")[0] in values)
        )
        if picks or ("::" in word and not word.startswith("-")):  # (not `-Werror::Warning`'s)
            return True
        if word.startswith("-"):
            at += 2 if takes and "=" not in word else 1
            continue
        positional.append(word.strip("'\""))
        at += 1
    return _names_some(test.tool, names, positional)


def _short_flags(word: str) -> tuple[bool, bool]:
    """A pytest word of short flags, bundled or glued (`-vk`, `-kx`, `-qm`, `-Werror`): whether it
    narrows (`-k`, `-m`, `-c`, `-o`), and whether the next word is its value (`-p no:x`, `-n 4`)."""
    for at, letter in enumerate(word[1:], 1):
        if letter in "kmco":
            return True, False
        if letter in "nWpr":
            return False, at == len(word) - 1
    return False, False


def _names_some(tool: str, names: bool, positional: list[str]) -> bool:
    """Whether a test run's words past its options name particular tests: a pytest `@file` or a
    `NAME=value` handed on (`make test ARGS=-kx`) for any tool; unittest's module or file, or
    `discover`'s pattern (not its start or top folder); go's package but `./...`; a name-taking
    tool's any word; a path-taking tool's file."""
    if any(word.startswith("@") or "=" in word for word in positional):
        return True
    if tool == "unittest":
        return len(positional) > 2 if positional[:1] == ["discover"] else bool(positional)
    if tool == "go test":
        return any(not word.endswith("...") for word in positional)
    if names:
        return any(word not in _WHOLE for word in positional)
    return any(_A_FILE.search(word) for word in positional)


def _failed(one: Command) -> bool:
    """Whether a test run failed: its output counts a failure (or names one, where it timed out),
    or it exited non-zero where its exit is its test's (`read_test`: not masked)."""
    if one.status == "timed_out":
        return not cut_off(one)
    read = read_test(one.command)
    masked = read is not None and read[1]
    return bool(FAILED.search(tail(one.output))) or (one.exit_code not in (0, None) and not masked)


def _passed(one: Command) -> bool:
    """Whether a test run passed: not failed (`_failed`), an exit reported, and not masked."""
    read = read_test(one.command)
    return not _failed(one) and one.exit_code is not None and not (read is not None and read[1])


def _readable(command: str) -> _Test | None:
    """The test run KOLONİ reads in a command (`_test_of`) - None for one with a `#` or a line
    break in it, whose words it cannot be sure of (`last_test`)."""
    return None if "#" in command or "\n" in command else _test_of(command)


def last_test(last: Command, since: bool) -> str:
    """`did`'s word on the last test run: failed; no verdict, where it only timed out (`cut_off`),
    its exit is masked (`read_test`) or none was reported; or passed, in three grades - whole
    (`PASSED`, its command and "no need to run it again", `AGAIN`: a run KOLONİ reads, that
    picked nothing, no file changed after it), on the tests it picked (`PICKED`), or plain ("last
    test run passed": a test command it cannot read, or a whole run a file changed after). Its
    command is said with its keys hidden.
    shortcut: a command with a comment or more than one line is read as plain - a `#` can hide a
    pick from the line's reader (`_lexed`: `--junitxml=a#b -k x`); read such lines whole if that
    is seen to cost a pass its tick."""
    if cut_off(last):
        return CUT_OFF
    if _failed(last):
        return f"last test run failed ({_exit(last)})"
    if (read := read_test(last.command)) is not None and read[1]:
        return "last test run: no verdict (its exit was masked)"
    if last.exit_code is None:
        return f"last test run: {_exit(last)}"
    if (test := _readable(last.command)) is None:
        return "last test run passed"
    command = _quoted(OutputMask(secret_values(os.environ)).hide(last.command))
    if narrows(test, last.command):
        return PICKED.format(command=command)
    return "last test run passed" if since else PASSED.format(command=command)


def deciding(tests: list[Command]) -> Command:
    """The test run `did` speaks of: the last - but where that is a plain pass (`last_test`: one
    KOLONİ cannot read, `echo pytest`), the latest failure or time-out before it that
    nothing since clears: a pass of the same line in the same folder, or a pass it reads that
    covers it (`_clears`). A plain pass covers nothing."""
    last = tests[-1]
    if not _passed(last) or _readable(last.command) is not None:
        return last
    later, passes = [last], []
    for one in reversed(tests[:-1]):
        test = _readable(one.command)
        if _passed(one):
            later.append(one)
            passes += [(one, test)] if test is not None else []
        if not _failed(one) and not cut_off(one):
            continue
        same = any(
            p.command.split() == one.command.split() and _place(p.cwd) == _place(one.cwd)
            for p in later
        )
        if not same and (test is None or not any(_clears(p, (one, test)) for p in passes)):
            return one
    return last
