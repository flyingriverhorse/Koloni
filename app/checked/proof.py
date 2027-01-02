"""Facts about a turn's files and commands that several readers share, with no model: the kind
of each file a turn changed (`kind_of`), whether a change needs tests (`needs_tests`), whether a
path is a test file (`is_test`), whether a command line may change files (`may_write`), the status
of a branch turn's work merged at its end (`MERGED`), and the call id an old chat's KOLONİ test run
is on record under (`PROOF_CALL`). (KOLONİ's own checks and their Checked section went in 0.2.1.)"""

import fnmatch
import re
from pathlib import PurePosixPath

from app.checked import ledger
from app.memory.code_map import tested
from app.shell.commands import only_reads, only_searches

# KOLONİ's own test run of a chat before 0.2.1 (run_checks', and an end check's before 0.2.0): its
# call's id starts so. Nothing writes one now; it is kept out of the history an old chat sends.
PROOF_CALL = "koloni_proof_"
# The list KOLONİ wrote from an approved plan (`LeadToolsMixin._plan_listed`), under its id: the
# model is told of it in its instructions, never as a call of its own.
LISTED_CALL = "koloni_listed_"
UNSAID_CALLS = (PROOF_CALL, LISTED_CALL)
# How the id of a tell_user message begins (no hex digit first): the model has it in its call.
TOLD_USER = "told"
# ...and of one that asks the user something (its `question`): q is no hex digit either.
ASKED_USER = TOLD_USER + "q"

# By the file's name, casefolded (a name wins over an extension).
KIND_BY_NAME: dict[str, str] = {
    **dict.fromkeys(
        (
            "requirements*.txt",
            "constraints*.txt",
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "tox.ini",
            "pytest.ini",
            "conftest.py",
            "package.json",
            "package-lock.json",
            "pnpm-lock.yaml",
            "yarn.lock",
            "tsconfig*.json",
            "vite.config.*",
            "vitest.config.*",
            "makefile",
            "dockerfile",
            "docker-compose*.yml",
            ".env*",
        ),
        "config",
    ),
    "*.drawio.xml": "diagram",
}
KIND_BY_EXT: dict[str, str] = {
    **dict.fromkeys((".md", ".markdown", ".rst", ".adoc", ".txt", ".docx", ".odt"), "docs"),
    **dict.fromkeys((".pptx", ".odp", ".key"), "slides"),
    **dict.fromkeys(
        (".drawio", ".dio", ".mmd", ".mermaid", ".puml", ".plantuml", ".svg"), "diagram"
    ),
    **dict.fromkeys((".csv", ".tsv", ".ipynb", ".parquet", ".xlsx", ".xls"), "data"),
    **dict.fromkeys(
        (".html", ".htm", ".css", ".scss", ".sass", ".less", ".vue", ".svelte", ".tsx", ".jsx"),
        "ui",
    ),
    **dict.fromkeys((".toml", ".yaml", ".yml", ".json", ".ini", ".cfg", ".lock"), "config"),
}
# What changes nothing a test reads: only such a turn runs no test.
NO_TESTS = frozenset({"docs", "slides", "diagram", "data"})
# A branch turn's work once merged at its end (`_drop_copy`): still the turn's, made when it was
# made - not at the merge.
MERGED = "merged"


def kind_of(path: str) -> str:
    """ "code", "config", "docs", "slides", "diagram", "data" or "ui"; what no table names: code."""
    posix = path.replace("\\", "/").casefold()
    if "/.github/workflows/" in f"/{posix}":
        return "config"
    name = posix.rsplit("/", 1)[-1]
    named = next(
        (kind for pattern, kind in KIND_BY_NAME.items() if fnmatch.fnmatchcase(name, pattern)), None
    )
    return named or KIND_BY_EXT.get(PurePosixPath(name).suffix, "code")


# Test files `code_map.tested` does not know by name or folder: JUnit's `*Test.java`, xUnit's
# `*Tests.cs`, RSpec's `*_spec.rb`.
_MORE_TESTS = re.compile(r"(?:^|/)(?:[^/]+Tests?\.(?:java|cs)|[^/]+_spec\.rb)$")


def is_test(path: str) -> bool:
    """Whether a path is a test file - the one rule (the waiting work's facts, a push's removed
    tests and a way's facts read it): by its name or folder (`code_map.tested`: `test_x.py`,
    `x.test.ts`, anything under a `tests/`, `test/`, `__tests__/` or `e2e/` folder), or
    `_MORE_TESTS`'."""
    path = path.replace("\\", "/")
    return tested(path) is not None or bool(_MORE_TESTS.search(path))


def may_write(line: str, nested: bool = False) -> bool:
    """Whether a command line may change files: a part of it (`ledger._split`) is neither a mere
    read (`only_reads`), a lone search (`only_searches`: `rg KEY .`) nor a test run
    (`ledger.read_test`), so `black . && pytest -q` may. So may a line that redirects into a file
    (`cat a > b`, `git show HEAD:f > f`; not `2>&1`, `/dev/null`), a test run with an option that
    writes (`jest -u`, `--junitxml=a.py`: `ledger.test_writes`), a command substitution
    (`pytest -q $(sed -i …)`) and a line handed to a shell that may (`bash -c "pytest -q > a.py"`;
    its quotes do not hide a `>` from cmd: `nested`).
    shortcut: an agent's own line that only sends (`gh pr create`, `git push`) may too -
    `only_reads` is what runs unasked, no home for it, and a push runs a hook."""
    if ledger.written_to(line) or "$(" in line or "`" in line:
        return True
    for words, _op in ledger._split(line):
        if not words:
            continue
        handed = ledger._handed_on(ledger._past_leads(words))
        part = " ".join(words)
        if handed is not None:
            if may_write(handed, True):
                return True
        elif ledger.read_test(part) is not None:
            if ledger.test_writes(part):
                return True
        elif not only_reads(part) and not only_searches(part, nested):
            return True
    return False
