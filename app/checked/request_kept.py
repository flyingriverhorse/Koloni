"""What the fix ladder keeps of the user's request, read by code - never by a model.
`tests_left_alone`: whether the user's message asks that the tests not be changed (then a red end
check starts no fix round: the user decides). `quotes_request`: whether a stronger model's report
quotes the request anywhere in it (a `test-wrong` stands only then). `undone`: the files a fix round
put back as they were before the turn - the request's own change undone (no pass, whatever the
tests say)."""

import re
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from app.checked import ledger
from app.checked.proof import PROOF_CALL
from app.db.models import Command, FileChange
from app.workspace import in_scratch

# --- "do not touch the tests" -------------------------------------------------------------------

# The tests as an object: "the tests", "any test files", "my test suite" - never "the test
# command", "the test data" (another thing than the tests themselves).
_TESTS = (
    r"(?:(?:the|any|my|our|existing|current|old|unit|failing|these|those|all|of|them)\s+)*"
    r"(?:tests?|specs?)(?:\s+(?:files?|suites?|cases?|expectations?))?"
    r"(?![\w'-]|\s+(?:commands?|runners?|config\w*|setup|data|helpers?|fixtures?|names?|framework"
    r"|coverage|scripts?|database|server|environment|output|results?|reports?)\b)"
)
_LEFT = re.compile(
    "|".join(
        (
            # "do not touch the tests", "don't change any tests", "never edit my test files"
            r"\b(?:do\s+not|don't|dont|never)\s+(?:touch|change|modify|edit|update|fix|alter"
            r"|rewrite|adjust)\s+" + _TESTS,
            r"\bleave\s+" + _TESTS + r"\s+(?:alone|as\s+(?:they\s+are|it\s+is|is)|unchanged"
            r"|untouched|be\b|to\s+me)",
            r"\bkeep\s+" + _TESTS + r"\s+(?:as\s+(?:they\s+are|it\s+is|is)|unchanged|untouched)",
            r"\bwithout\s+(?:touching|changing|modifying|editing|updating)\s+" + _TESTS,
            r"\bi(?:'ll|\s+will|'m\s+going\s+to|\s+am\s+going\s+to)\s+(?:update|fix|change|adjust"
            r"|bring|handle|rewrite)\s+" + _TESTS,
            r"\b" + _TESTS + r"\s+(?:stay|stays|remain|remains|are\s+to\s+stay)\s+(?:as\s+they"
            r"\s+are|as\s+is|unchanged|untouched)",
            r"\bno\s+(?:changes?|edits?)\s+to\s+" + _TESTS,
        )
    ),
    re.IGNORECASE,
)
# ...unless the user leaves a way to change them: "unless needed", "only if", "except", "outside".
_BUT = re.compile(
    r"\s*,?\s*(?:unless|only|except|if\s+(?:needed|necessary|you\s+must|required)|outside"
    r"|other\s+than|apart\s+from|but\s+(?:you\s+may|feel\s+free))\b",
    re.IGNORECASE,
)
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'"})


def tests_left_alone(text: str) -> bool:
    """Whether a user's message asks that the tests not be changed ("do not touch the tests",
    "leave the tests alone", "I will update the tests myself"): a small set of plain phrasings, any
    of them not followed by a way out ("unless needed", "only if"). Conservative: what it misses
    the ladder still guards (the request carried, a round that undoes it no pass); what it takes
    wrongly only asks the user."""
    plain = text.translate(_APOSTROPHES)
    return any(not _BUT.match(plain, said.end()) for said in _LEFT.finditer(plain))


# --- a quote of the request -------------------------------------------------------------------

# A span in quotation marks: straight, typographic, or single ones that are no apostrophe (none
# between two letters: "the test's value" quotes nothing).
_QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|(?<!\w)[\'‘]([^\'‘’\n]+)[\'’](?!\w)')
# ...and a line that gives the request as it is: a `>` quote, or "Request:" / "Your request says:".
_GIVEN = re.compile(
    r"^\s*(?:>\s*)+(.+)$|^\W*(?:your\s+|the\s+user's\s+)?request(?:\s+says)?\s*:\s*(.+)$",
    re.IGNORECASE,
)
# The fewest words a quote holds: two of the request's ("bulk discount") are said of the code too.
QUOTE_WORDS = 3


def _words(text: str) -> str:
    """A text's words, casefolded, one space apart and around (for a whole-word search)."""
    return f" {' '.join(re.findall(r'\w+', text.casefold()))} "


def _plain_lines(report: str) -> list[str]:
    """A report's lines that are its own words: not in a fenced block, nor a diff's line."""
    lines, fenced = [], False
    for line in report.splitlines():
        bare = line.lstrip()
        if bare.startswith("```"):
            fenced = not fenced
        elif not (
            fenced or bare.startswith(("+", "@@")) or (bare.startswith("-") and bare[1:2] != " ")
        ):
            lines.append(line)
    return lines


def quotes_request(report: str, request: str, shown: str = "") -> bool:
    """Whether a report quotes the user's request: on any line of its own words (not a fence, not
    a diff), a span in quotation marks, a `>` line or a "Request:" line, of `QUOTE_WORDS` words or
    more that run so in the request - whatever the case, spacing and punctuation - and not in
    `shown` (the tests' output, the code the model was given: a test's words are no request's)."""
    asked, seen = _words(request), _words(shown)
    for line in _plain_lines(report):
        spans = [next(filter(None, one.groups()), "") for one in _QUOTED.finditer(line)]
        if given := _GIVEN.match(line):
            spans.append(given.group(1) or given.group(2))
        for span in map(_words, spans):
            if len(span.split()) >= QUOTE_WORDS and span in asked and span not in seen:
                return True
    return False


# --- a round that undid the request -----------------------------------------------------------


def checked_since(session: Session, run_id: str) -> datetime | None:
    """When KOLONİ's end check first ran a command in the turn (its own calls); None: never."""
    return session.scalar(
        select(func.min(Command.created_at)).where(
            Command.run_id == run_id, Command.tool_call_id.in_(ledger.calls_named(PROOF_CALL))
        )
    )


def undone(
    session: Session, run_id: str, now_of: Callable[[str], str | None]
) -> dict[str, list[FileChange]]:
    """The files the turn's change had changed by the time KOLONİ's end check first ran that are,
    now, as they were before the turn (`now_of(path)`: the file's text where the work is; None:
    not there) - each with the applied records made since, the round's, to take back (none: a
    command did it, on no record). A file a round only touched, or one the turn changed back
    before the check, is none.
    shortcut: byte for byte - a round that puts the old value back but keeps a comment it changed
    is not seen; compare what the turn's diff changed, line by line, if that is met."""
    since = checked_since(session, run_id)
    if since is None:
        return {}
    by_path: dict[str, list[FileChange]] = {}
    for one in session.scalars(
        select(FileChange)
        .where(FileChange.run_id == run_id, FileChange.status.in_((*ledger.KEPT, "reverted")))
        .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
    ):
        if not in_scratch(one.path) and not one.after_from:  # (an attached file: bytes, not text)
            by_path.setdefault(one.path, []).append(one)
    found: dict[str, list[FileChange]] = {}
    for path, made in by_path.items():
        before = [one for one in made if one.created_at < since and one.status != "reverted"]
        later = [one for one in made if one.created_at >= since]
        was = None if made[0].kind == "create" else made[0].before_content
        if not before or not later or _after(before[-1]) == was:
            continue
        if now_of(path) == was:
            found[path] = [one for one in later if one.status == "applied"]
    return found


def _after(change: FileChange) -> str | None:
    """What a change left of its file: None where it deleted it."""
    return None if change.kind == "delete" else change.after_content
