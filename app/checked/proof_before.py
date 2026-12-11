"""Tests that failed before a turn, and the project's last green state: the part that needs no
model.
Which tests a failing run names, the line that runs those alone again (a flaky test fails in the
full run and passes alone), whether a turn is a bug fix, which of its new files are tests, and the
project's last green state: the counts of a whole suite that passed, against which a drop in tests
or a rise in skipped ones is said. The runner's part: `BeforeMixin`."""

import re
from collections import Counter
from collections.abc import Collection, Iterable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.checked import ledger, proof
from app.db.models import Conversation, Merge, Message, Run, now, project_of

# A bug-fix turn, by the user's words (or a Bugfix recipe of the turn).
BUGFIX = re.compile(
    r"\b(fix|bug|broken|regress\w*|crash\w*|error|hata\w*|düzelt\w*|bozuk|çök\w*)\b", re.IGNORECASE
)
_PYTEST = re.compile(r"^(?:FAILED|ERROR) (\S+?)(?: - .*)?$", re.MULTILINE)
# vitest's " FAIL  src/a.test.ts > adds" and jest's "FAIL src/a.test.js": the file.
_FILE_FAIL = re.compile(r"^\s*FAIL\s+(\S+)", re.MULTILINE)
_FILE_TOOLS = frozenset({"vitest", "jest", "npm test", "pnpm test", "yarn test", "bun test"})
# A test file by its name: test_x.py, x_test.py / .go, x.test.ts, x.spec.js, ...
TEST_FILE = re.compile(
    r"(?:^|/)(?:test_[^/]+\.py|[^/]+_test\.(?:py|go)|[^/]+\.(?:test|spec)\.[cm]?[jt]sx?)$"
)
# The passes a run lists: pytest's "<id> PASSED" (with -v / -rA), jest's "PASS <file>", vitest's
# " ✓ <file>". A run that lists none keeps only its counts.
# (a node id is a word with `::` inside it, kept by `passed_ids`: `\S+::\S+` split a long word
# every way)
_PYTEST_PASSED = re.compile(r"^(\S+) PASSED", re.MULTILINE)
_FILE_PASS = re.compile(r"^\s*(?:PASS|✓)\s+(\S+)", re.MULTILINE)
# shortcut: at most this many passed ids are kept of a green run - a regression past them is said
# by file; keep more if a project that big is seen naming one wrong.
MOST_IDS = 5000
# A test id KOLONİ runs again alone, unasked, from what a run PRINTED: plain
# characters only - letters of any alphabet (`test_düzelt`), digits, `_ - . / \ : [ ]`; none a
# shell reads (`$ ( ) ; % ^ & | < >`, a backtick, a quote - PowerShell's curly ones too - a space).
_PLAIN_ID = re.compile(r"[\w\-./\\:\[\]]{1,500}")
# A lint, format or type check's findings by the file each names where a finding
# starts - `path:3`, `path:3:1`, `path(3,1)` (ruff, flake8, pylint, mypy, tsc), ruff's / ty's
# `--> path:3:1` (with the line above it), a path alone or after "would reformat" / "[warn]" (ruff
# format, black, prettier; eslint's and pyright's file above its lines) and eslint's
# `  3:1  error ...` under it. (Not inside a line: ruff quotes the code, `np.zeros(3,4)`.)
_AT = re.compile(r"^\s*(?:-->\s*)?([^\s:()\"'<>\[\]`]+\.[A-Za-z0-9]{1,8})(?::\d+|\(\d+,\d+\))")
_BARE = re.compile(
    r"^\s*(?:would reformat:?\s+|\[warn\]\s+)?([^\s:]+\.[A-Za-z0-9]{1,8})\s*$", re.IGNORECASE
)
_UNDER = re.compile(r"^\s+\d+:\d+\s")
# ...and every other line that reads like a problem - an error, a warning, a
# failure, a code (`E501`, `TS5023`) - or names a file of the project anywhere (`mypy.ini: [mypy]:
# Unrecognized option`); not a summary line, whose counts move with what was checked.
_PROBLEM = re.compile(r"(?i:\b(?:error|errors|warning|failed|fatal)\b)|\b[A-Z]{1,6}\d{3,5}\b")
_SUMMARY = re.compile(
    r"^(?:found\s+)?\d+\s+(?:source\s+)?"
    r"(?:files?|errors?|problems?|warnings?|fixable)\b|^\[\*\]\s+\d+\s+fixable|^[✖✗]\s+\d+\s+problems?|^success:"
    r"|^all checks passed",
    re.IGNORECASE,
)
_TOKEN = re.compile(r"[^\s:()\"'<>\[\]`,;=]+\.[A-Za-z0-9]{1,8}")
MOST_LINT_CHARS = 100_000  # (of the output's end, its colours off)


def failed_ids(command: str, output: str) -> list[str]:
    """The tests a failing run names: pytest's `FAILED <id>` / `ERROR <id>` (its reason cut), a
    vitest's or jest's `FAIL <file>` - the file; [] where its tool names none KOLONİ reads."""
    read = ledger.read_test(command)
    tool = read[0] if read else ""
    text = ledger.tail(output, 20_000)
    found = (
        _PYTEST.findall(text)
        if tool == "pytest"
        else _FILE_FAIL.findall(text)
        if (tool in _FILE_TOOLS)
        else []
    )
    return list(dict.fromkeys(found))


def passed_ids(command: str, output: str) -> list[str] | None:
    """The tests a passing run lists as passed (pytest node ids; vitest's / jest's files), at
    most MOST_IDS; None where its output lists none - nothing more is run to know."""
    read = ledger.read_test(command)
    tool = read[0] if read else ""
    text = ledger.tail(output, max(len(output), 1))
    found = (
        [one for one in _PYTEST_PASSED.findall(text) if "::" in one[1:-1]]
        if (tool == "pytest")
        else _FILE_PASS.findall(text)
        if tool in _FILE_TOOLS
        else []
    )
    return list(dict.fromkeys(found))[:MOST_IDS] or None


def regressions(failing: list[str], green: dict, mine: set[str]) -> list[tuple[str, bool]]:
    """Of a run's failing tests, those that passed at the last green run: by its passed ids where it
    kept them (a test added since is never one); else by file, any not of a file this turn added
    (True: said "by file")."""
    ids = green.get("ids")
    if ids:
        kept = set(ids)
        return [(one, False) for one in failing if one in kept or one.split("::")[0] in kept]
    return [(one, True) for one in failing if one.split("::")[0] not in mine]


def plain_id(one: str) -> bool:
    """Whether a test id (a run printed it) may go on a line KOLONİ runs unasked: plain
    characters, relative - no leading `-` (an option), `/` or `\\`, no drive, no `..` part."""
    if not _PLAIN_ID.fullmatch(one) or one.startswith(("-", "/", "\\")):
        return False
    parts = re.split(r"::|[/\\]", one)
    return not re.match(r"[A-Za-z]:(?!:)", one) and ".." not in parts


def _quoted(one: str) -> str:
    """In single quotes on both platforms: literal to sh and to PowerShell alike (a plain id
    holds no quote: `plain_id`)."""
    return f"'{one}'"


def alone(command: str, ids: list[str]) -> str | None:
    """The line that runs only `ids` of `command` again: pytest's ids after it, npm's test
    script's files after `--`, vitest's / jest's files after it; None: no such line (another
    tool, an exit masked, an id that is no plain one: `plain_id`)."""
    read = ledger.read_test(command)
    if not ids or read is None or read[1] or not all(map(plain_id, ids)):
        return None
    named = " ".join(map(_quoted, ids))
    if read[0] == "pytest" or read[0] in ("vitest", "jest"):
        return f"{command} {named}"
    return f"{command} -- {named}" if read[0] in _FILE_TOOLS else None


def lint_findings(
    output: str, root: Path, cwd: str, mine: Collection[str] = ()
) -> tuple[frozenset[str], Counter[str]] | None:
    """A failed lint, format or type check's (`ci_commands.checks_files`) files and findings,
    counted.
    The files are project-relative, named where a finding starts; the findings are each line that
    names a file there, or reads like a problem anywhere (`_PROBLEM`, a project file in it), its
    folder's path taken off (one copy's output reads as another's). None where they cannot be told
    apart: none named, a name there that is no file of the project (gone, outside it, a word that
    only looks like one), or a file of `mine` (the turn's) anywhere in it."""
    folder = (root / cwd).resolve()
    text = ledger.tail(output, MOST_LINT_CHARS)
    for prefix in {str(folder), folder.as_posix()}:
        text = text.replace(prefix + "\\", "").replace(prefix + "/", "")
    if _names_any(text.replace("\\", "/").casefold(), mine, cwd):
        return None
    files: set[str] = set()
    found: Counter[str] = Counter()
    header, last = None, ""
    for line in text.splitlines():
        said = line.strip().replace("\\", "/")
        bare = _BARE.match(line)
        named = bare[1] if bare else at[1] if (at := _AT.match(line)) else None
        if named:
            rel = _project_file(named, folder, root)
            if rel is None:
                return None
            files.add(rel)
            header = rel if bare else header
            found[f"{last} {said}" if said.startswith("-->") else said] += 1
        elif header and _UNDER.match(line):
            found[f"{header} {said}"] += 1
        elif (
            said
            and not _SUMMARY.match(said)
            and (
                _PROBLEM.search(said)
                or any(_project_file(one, folder, root) for one in _TOKEN.findall(said))
            )
        ):
            found[said] += 1
        last = said or last
    return (frozenset(files), found) if files else None


def _names_any(text: str, mine: Collection[str], cwd: str) -> bool:
    """Whether `text` (casefolded, `/`) names any of `mine` (project-relative): as it is, or from
    the run's folder `cwd`."""
    at = "" if cwd in ("", ".") else cwd.casefold().strip("/") + "/"
    forms = {
        form for one in mine for form in (one.casefold(), one.casefold().removeprefix(at)) if form
    }
    return any(re.search(rf"(?<![\w.-]){re.escape(form)}(?!\w)", text) for form in forms)


def _project_file(said: str, folder: Path, root: Path) -> str | None:
    """`said` (a name a tool printed, from `folder`) as a path from `root` where it is a file there;
    None otherwise."""
    try:
        path = (folder / said.replace("\\", "/")).resolve()
        return path.relative_to(root.resolve()).as_posix() if path.is_file() else None
    except (OSError, ValueError):
        return None


def reproduces(output: str, wrote: dict[str, str]) -> bool:
    """Whether a failing run's output names a failing TEST of a test file the agent wrote.
    `wrote` maps its project-relative path to its text. By the file the id names (pytest's `x::t`,
    vitest's `file > name`; from a sub-folder, the end of the path), or, where the tool names no
    file (jest's `suite › name`, go's `--- FAIL: TestX`), by its name in that file. A collection or
    syntax error names no failing test: no reproduction.
    shortcut: a failing name `ledger.failing_named` does not read - a jest test outside a `describe`
    (`● adds two`), mocha's, node:test's - is none: such a run never reproduces (the step is held);
    read those forms there if a Bugfix on such a project is seen held."""
    for one in ledger.failing_named(ledger.tail(output)):
        if "::" in one or " > " in one:
            head = re.split(r"::| > ", one)[0].strip().replace("\\", "/").removeprefix("./")
            if any(path == head or path.endswith(f"/{head}") for path in wrote):
                return True
        elif (bare := ledger._bare(one)) and any(bare in text for text in wrote.values()):
            return True
    return False


def new_tests(created: Iterable[str]) -> list[str]:
    """The test files among a turn's new files (`proof.new_tests` takes its place once in: shortcut,
    a test written into an existing file is not counted here)."""
    return [path for path in created if TEST_FILE.search(path.replace("\\", "/"))]


def _added(was: str, now: str) -> list[str] | None:
    """The lines of `now` that are not `was`'s, where all of `was` is in it, in order (one walk:
    linear); None where a line of `was` was taken out or changed."""
    old, added, at = was.splitlines(), [], 0
    for line in now.splitlines():
        if at < len(old) and line == old[at]:
            at += 1
        else:
            added.append(line)
    return added if at == len(old) else None


def kept_lines(was: str, now: str) -> bool:
    """Whether `now` keeps every line of `was`, in order, with lines added only (a record of another
    turn's that took lines out of a test file: `BeforeMixin._tests_cut_since`)."""
    return _added(was, now) is not None


def green_said(was: dict | None, ran: int, skipped: int) -> list[str]:
    """What a whole suite that passed says against the project's last green run: fewer tests that
    ran, more skipped. [] where it holds or none is known yet."""
    if not was:
        return []
    said = []
    if ran < was["ran"]:
        said.append(f"Tests went from {was['ran']} to {ran} ({was['ran'] - ran} removed)")
    if skipped > was["skipped"]:
        said.append(f"Skipped rose from {was['skipped']} to {skipped}")
    return said


# A drop row the user kept: its words after (`_keep`) - and why a click keeps nothing.
KEPT = "{said} - kept as the count at your word"
NO_DROP = "this turn's Checked says no drop in its tests to keep"
CHANGED = "the count has changed since this row: it no longer says what the count is"
FOLDERS = (
    "this test command is kept under more than one folder: which count the row means is not known"
)


def _note(session: Session, run_id: str) -> Message | None:
    """The turn's Checked note: its newest."""
    return session.scalars(
        select(Message)
        .where(Message.run_id == run_id, Message.role == "checked")
        .order_by(Message.created_at.desc())
    ).first()


def _project(session: Session, run_id: str):
    """The project of a turn's chat; None: none."""
    run = session.get_one(Run, run_id)
    return project_of(session, session.get_one(Conversation, run.conversation_id))


def _keep(session: Session, note: Message, word: dict) -> str | None:
    """Each command whose drop the note says (a "tests" row failed, its code "removed") green from
    now on at the counts of its run the note shows, the user's `word` on record with it
    (`taken_in`: who, where, and the count before the click) and said on the row (`KEPT`, a note
    now: no answer left on it). All or nothing: None where it was kept; else why not - no drop, a
    row the count has moved past since (its words are no longer `green_said`'s against the count
    now: never an older count over a newer one), a command kept under more than one folder (its
    row names none). Not committed."""
    project = _project(session, note.run_id)
    rows: list[proof.Row] = list((note.blocks or {}).get("rows") or [])
    drops = [
        at
        for at, one in enumerate(rows)
        if one["kind"] == "tests" and one["state"] == "failed" and one.get("reason") == "removed"
    ]
    if project is None or not drops:
        return NO_DROP
    was_of = dict(project.tests_green or {})  # (the count before the click, read once)
    green = dict(was_of)
    for at in drops:
        row, command = rows[at], rows[at]["command"]
        counts = next(
            (one["counts"] for one in rows if one["command"] == command and one["counts"]), None
        )
        keys = [key for key in was_of if command and key.endswith(f" {command}")]
        if counts is None or len(keys) != 1:
            return FOLDERS if len(keys) > 1 else NO_DROP
        was, ran = was_of[keys[0]], counts["passed"] + counts["failed"]
        # (a count written after this row - a later run put the test back, say - is never
        # matched by its numbers alone)
        if row["text"] not in green_said(was, ran, counts["skipped"]) or _since(was, note):
            return CHANGED
        green[keys[0]] = {
            "ran": ran,
            "skipped": counts["skipped"],
            "at": now().isoformat(),
            "ids": None,
            "taken_in": {**word, "from": [was["ran"], was["skipped"]]},
        }
        rows[at] = {**row, "state": "note", "text": KEPT.format(said=row["text"])}
    project.tests_green = green
    note.blocks = {**(note.blocks or {}), "rows": rows}
    note.content = proof.checked_text(rows)
    return None


def _since(was: dict, note: Message) -> bool:
    """Whether the count `was` was written after the note was (its `at`; none read: after)."""
    try:
        at = datetime.fromisoformat(str(was.get("at")))
    except ValueError:
        return True
    made = note.created_at
    return _utc(at) > _utc(made)


def _utc(at: datetime) -> datetime:
    """`at` with UTC's zone where it has none (the database keeps UTC with no zone)."""
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def green_taken_in(session: Session, merge: Merge) -> Message | None:
    """The user's Take in anyway, the whole card taken in, on work held for fewer tests or more
    skipped (its turn's "not_taken" row of this merge, its code "removed" - no test of it fails:
    `proof.counts_only`): `_keep`, the card on record. The note where it was kept; None else (a
    row the count has moved past keeps nothing). Not committed."""
    note = _note(session, merge.run_id)
    rows = ((note.blocks or {}).get("rows") or []) if note else []
    held = any(
        one["kind"] == "not_taken"
        and one.get("merge_id") == merge.id
        and one.get("reason") == "removed"
        for one in rows
    )
    return (
        note
        if note and held and _keep(session, note, {"by": "user", "merge": merge.id}) is None
        else None
    )


def green_kept(session: Session, run_id: str) -> tuple[Message | None, str]:
    """The user's "Keep N as the count" on a turn whose work is in the project (no "not_taken"
    row: work held in a copy goes by Take in anyway): `_keep`, the turn on record. The note - also
    where it was kept before (the same click twice) - or None and why not. Not committed."""
    note = _note(session, run_id)
    rows = ((note.blocks or {}).get("rows") or []) if note else []
    if not note or any(one["kind"] == "not_taken" for one in rows):
        return None, NO_DROP
    project = _project(session, run_id)
    # (the same click again: its word on record, the row said so already)
    kept = (project.tests_green or {}).values() if project else []
    if any((one.get("taken_in") or {}).get("run") == run_id for one in kept):
        return note, ""
    why = _keep(session, note, {"by": "user", "run": run_id})
    return (note, "") if why is None else (None, why)


def green_undone(
    session: Session, run_ids: list[str], reverted: list[str], skipped: list[str]
) -> None:
    """Undo turn of turns whose drop the user kept (`taken_in` of one of `run_ids`, or of a card
    of theirs): the count goes back to what it was before that click (`taken_in.from`) - only
    where it is still that click's (a later run, or click, wrote it anew: left as it is), and
    only where the undo `reverted` a test file and `skipped` none (the tests that went are back;
    a test a command took away, on no record, comes back with nothing). Not committed."""
    project = _project(session, run_ids[0]) if run_ids else None
    if project is None or not any(map(proof.is_test, reverted)) or any(map(proof.is_test, skipped)):
        return
    merges = set(session.scalars(select(Merge.id).where(Merge.run_id.in_(run_ids))))
    green = dict(project.tests_green or {})
    for key, one in green.items():
        word = one.get("taken_in") or {}
        if word.get("run") in run_ids or word.get("merge") in merges:
            ran, skipped = word["from"]
            green[key] = {"ran": ran, "skipped": skipped, "at": now().isoformat(), "ids": None}
    project.tests_green = green


def held_count(session: Session, merge: Merge) -> int | None:
    """The count of tests a Take in of `merge` also keeps: where its turn's "not_taken" row of it
    is the drop's (its code "removed"), the count of the run whose drop that note says; None
    else (taken in, it keeps nothing: `green_taken_in`)."""
    note = _note(session, merge.run_id)
    rows = ((note.blocks or {}).get("rows") or []) if note else []
    if not any(
        one["kind"] == "not_taken"
        and one.get("merge_id") == merge.id
        and one.get("reason") == "removed"
        for one in rows
    ):
        return None
    drop = next(
        (
            one
            for one in rows
            if one["kind"] == "tests"
            and one["state"] == "failed"
            and one.get("reason") == "removed"
        ),
        None,
    )
    counts = drop and next(
        (one["counts"] for one in rows if one["command"] == drop["command"] and one["counts"]), None
    )
    return counts["passed"] + counts["failed"] if counts else None
