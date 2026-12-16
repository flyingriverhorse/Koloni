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
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.checked import ledger, proof
from app.db.models import Conversation, Merge, Message, Run, now, project_of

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
    return [path for path in created if proof.is_test(path)]


# What a whole suite that passed says against the project's last passing run of it: facts for the
# Orchestrator and the user to judge, never a failure (the owner, 16 Dec 2026).
FEWER = "{was} → {ran}: {n} fewer tests ran than at the last passing run"
MORE_SKIPPED = "{n} more skipped than at the last passing run"


def green_drops(was: dict | None, ran: int, skipped: int) -> list[dict]:
    """A whole suite that passed against the project's last passing run (`was`): its drops, each
    {"what": "ran" | "skipped", "was", "now"} - fewer tests that ran, more skipped. [] where it
    holds or none is known yet."""
    if not was:
        return []
    drops = []
    if ran < was["ran"]:
        drops.append({"what": "ran", "was": was["ran"], "now": ran})
    if skipped > was["skipped"]:
        drops.append({"what": "skipped", "was": was["skipped"], "now": skipped})
    return drops


def drop_said(drop: dict) -> str:
    """A drop (`green_drops`) in words: `FEWER` or `MORE_SKIPPED`."""
    if drop["what"] == "ran":
        return FEWER.format(was=drop["was"], ran=drop["now"], n=drop["was"] - drop["now"])
    return MORE_SKIPPED.format(n=drop["now"] - drop["was"])


def drops_now(rows: list, green: dict, since: datetime) -> list[str]:
    """The drops in a count the "count" rows on record (`BeforeMixin._green`'s numbers) of
    passes since `since` (their own time, "at": a note is written at its answer's end, after the
    answer's own commit) still say against the last passing runs now (`green`, by key): each
    suite's highest count that ran above its count now, its lowest skipped below it - in
    `drop_said`'s words. A suite whose count came back, or that is no longer kept, says none."""
    worst: dict[tuple, int] = {}
    for row in rows:
        got = row.get("count") if isinstance(row, dict) and row.get("kind") == "count" else None
        if not isinstance(got, dict) or not isinstance(got.get("was"), int):
            continue
        if not _after(got.get("at"), since):
            continue
        at, pick = (got.get("key"), got.get("what")), max if got.get("what") == "ran" else min
        worst[at] = pick(worst.get(at, got["was"]), got["was"])
    said = []
    for (key, what), was in worst.items():
        now_of = green.get(key)
        at = now_of.get(what) if isinstance(now_of, dict) else None
        if isinstance(at, int) and (was > at if what == "ran" else at > was):
            said.append(drop_said({"what": what, "was": was, "now": at}))
    return said


def _after(at: object, since: datetime) -> bool:
    """Whether a pass's time (`at`, ISO) is at or after `since` (UTC, with or without its zone);
    one that cannot be read: after."""
    try:
        when = datetime.fromisoformat(str(at))
    except ValueError:
        return True
    return _utc(when) >= _utc(since)


def green_said(was: dict | None, ran: int, skipped: int) -> list[str]:
    """`green_drops` in words."""
    return [drop_said(one) for one in green_drops(was, ran, skipped)]


# An old record's drop row (before 16 Dec 2026, when a drop was red) kept by the user's Take in
# anyway on work held for it (`green_taken_in`): its words after (`_keep`) - and why it keeps
# nothing. shortcut: no row is held for a drop any more; this goes with its caller in take_in.
KEPT = "{said} - kept as the count at your word"
NO_DROP = "this turn's Checked says no drop in its tests to keep"
CHANGED = "the count has changed since this row: it no longer says what the count is"
FOLDERS = (
    "this test command is kept under more than one folder: which count the row means is not known"
)
# ...a Take in anyway that took the work in and kept no count: said on its turn's Checked.
NOT_KEPT = "Taken in - the count of tests was not kept: {why}"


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


def _still(row: proof.Row, was: dict, ran: int, skipped: int, note: Message) -> bool:
    """Whether the count `was` is still the one the drop row says it fell from: its words
    (`green_said`) and the time of the count it was measured against (its "against") - a
    count written anew since, even with the same numbers' words, is another; a row from before
    that time was kept, by a count written no later than its note."""
    if row["text"] not in green_said(was, ran, skipped):
        return False
    made = cast(dict, row)
    return made["against"] == was.get("at") if "against" in made else not _since(was, note)


def _plan(
    rows: list[proof.Row], green: dict, note: Message
) -> tuple[list[tuple[int, str, int, int]], str | None]:
    """What a keep of the note's drop does - each drop row (a "tests" row failed, its code
    "removed"): its place, the count's key, the run's ran and skipped - or why it keeps nothing:
    no drop, a command kept under more than one folder (its row names none), a row no longer
    `_still` (all or nothing)."""
    plan = []
    for at, row in enumerate(rows):
        if row["kind"] != "tests" or row["state"] != "failed" or row.get("reason") != "removed":
            continue
        command = row["command"]
        counts = next(
            (one["counts"] for one in rows if one["command"] == command and one["counts"]), None
        )
        keys = [key for key in green if command and key.endswith(f" {command}")]
        if counts is None or len(keys) != 1:
            return [], FOLDERS if len(keys) > 1 else NO_DROP
        ran, skipped = counts["passed"] + counts["failed"], counts["skipped"]
        if not _still(row, green[keys[0]], ran, skipped, note):
            return [], CHANGED
        plan.append((at, keys[0], ran, skipped))
    return plan, None if plan else NO_DROP


def _keep(session: Session, note: Message, word: dict) -> str | None:
    """The note's drop kept as the count (`_plan`), the user's `word` on record with it
    (`taken_in`: who, where, and the count before the click) and said on each row (`KEPT`, a
    note now: no answer left on it). None where it was kept; else why not. Not committed."""
    project = _project(session, note.run_id)
    rows: list[proof.Row] = list((note.blocks or {}).get("rows") or [])
    if project is None:
        return NO_DROP
    was_of = dict(project.tests_green or {})  # (the count before the click, read once)
    plan, why = _plan(rows, was_of, note)
    if why:
        return why
    green = dict(was_of)
    for at, key, ran, skipped in plan:
        green[key] = {
            "ran": ran,
            "skipped": skipped,
            "at": now().isoformat(),
            "ids": None,
            "taken_in": {**word, "from": [was_of[key]["ran"], was_of[key]["skipped"]]},
        }
        rows[at] = {**rows[at], "state": "note", "text": KEPT.format(said=rows[at]["text"])}
    project.tests_green = green
    _rows(note, rows)
    return None


def _rows(note: Message, rows: list[proof.Row]) -> None:
    """The note's rows written anew, and its text."""
    note.blocks = {**(note.blocks or {}), "rows": rows}
    note.content = proof.checked_text(rows)


def _since(was: dict, note: Message) -> bool:
    """Whether the count `was` was written after the note was (its `at`; none read: after)."""
    try:
        at = datetime.fromisoformat(str(was.get("at")))
    except ValueError:
        return True
    return _utc(at) > _utc(note.created_at)


def _utc(at: datetime) -> datetime:
    """`at` with UTC's zone where it has none (the database keeps UTC with no zone)."""
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def _held(rows: list[proof.Row], merge: Merge) -> bool:
    """Whether the rows hold `merge`'s work for a drop in tests (its "not_taken" row, its code
    "removed" - no test of it fails: `proof.counts_only`)."""
    return any(
        one["kind"] == "not_taken"
        and one.get("merge_id") == merge.id
        and one.get("reason") == "removed"
        for one in rows
    )


def green_taken_in(session: Session, merge: Merge) -> Message | None:
    """The user's Take in anyway, the whole card taken in, on work held for a drop in tests:
    `_keep`, the card on record - or, where it keeps nothing (the count changed since), a note row
    that says so (`NOT_KEPT`). The note it changed; None where the card was held for no drop.
    Not committed."""
    note = _note(session, merge.run_id)
    rows: list[proof.Row] = list((note.blocks or {}).get("rows") or []) if note else []
    if note is None or not _held(rows, merge):
        return None
    why = _keep(session, note, {"by": "user", "merge": merge.id})
    if why:
        _rows(note, [*rows, proof.row("not_taken", "note", NOT_KEPT.format(why=why))])
    return note
