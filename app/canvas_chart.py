"""The charts of a chat's Canvas (`app.canvas`): the file each is of is read as it grows, and what
was read last is kept. So no model is asked for a number, and a chart stands after the working copy
its file lay in is gone.

`look` reads files; it is called off the event loop, but for `last_look`."""

import contextlib
import csv
import io
import json
import logging
import math
import re
import threading
import time
from collections import deque
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app import canvas
from app.db.canvas_models import CanvasReading
from app.db.models import Conversation, Project, now
from app.judge import masking
from app.workspace import project_files, stray_in_koloni
from app.workspace.views import MAX_BYTES, Refused

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

MOST_POINTS = 400  # of a line; the rows between are not drawn
LAST_ROWS = {"bars": 24, "table": 12}
MOST_WORDS = 200  # characters of a cell
MOST_NAMES = 20  # columns named where one asked for is not there
# Seconds unwritten after which a last line with no line break is whole. (A program that does not
# flush leaves half a number standing for a good while.)
AT_REST = 600
# Two agents may write a file of one name at once: the chart stays with the one it read, until
# another's is newer by so much.
STAYS = 60 * 10**9  # nanoseconds
NOT_OPENED = "a secret file, a link, or not a file of the project"
_COMMA = re.compile(r"\s*-?\d+,\d+\s*")  # 0,45
# (Two tabs ask for a chart at once: one reads. No other chart waits.)
_reading: dict[tuple[str, str], threading.Lock] = {}

Places = list[tuple[str | None, Path]]  # the project (None) and the agents' copies, by their owner


def places(runner: "AgentRunner", session: Session, cid: str) -> Places:
    """Where a chart's file may lie: the chat's project, and the working copies of its agents."""
    project = session.get(Project, session.get_one(Conversation, cid).project_id or "")
    if project is None:
        return []
    return [(None, Path(project.root_path)), *runner.copies_in(cid)]


def look(
    session: Session, cid: str, own: str, chart: dict, among: Places, over: str | None = None
) -> dict:
    """What the chart `own` shows now: `rows` ([x, each y], None where there is no number), of how
    many (`total`), how many more were passed over (`passed`), the columns asked for that are not
    there (`missing`), whose copy it was read in (`owner`), when, whether a half-written last line
    was left out (`open`), and `why` the file was not read now. `over`: the agent whose work is
    over, and no file of its copy written any more."""
    of = {key: value for key, value in chart.items() if key != "title"}
    with _reading.setdefault((cid, own), threading.Lock()):
        row = session.get(CanvasReading, (cid, own))
        was = row if row and row.of == of else None
        stamp, why = _newest(of["file"], among, was.stamp if was else None)
        whole = bool(stamp) and (bool(over) and stamp[0] == over or _rests(stamp))
        if stamp and (not was or was.stamp != stamp or was.held["open"] and whole):
            try:
                root = dict(among)[stamp[0]]
                data = project_files.bytes_of(str(root), of["file"], MAX_BYTES)
                held = _held(of, data, whole)
            except Refused as exc:
                why = str(exc)
            else:
                was = row or CanvasReading(conversation_id=cid, thing=own)
                was.of, was.stamp, was.held, was.read_at = of, stamp, held, now()
                same = stamp[0] and data == _projects(of["file"], among)
                was.owner = None if same else stamp[0]
                session.add(was)
                session.commit()
        none = {"rows": [], "total": 0, "passed": 0, "missing": [], "columns": [], "open": False}
        owner, read_at = (was.owner, was.read_at) if was else (None, None)
        return none | (was.held if was else {}) | {"owner": owner, "read_at": read_at, "why": why}


def last_look(runner: "AgentRunner", cid: str, owner: str) -> None:
    """The chat's charts read once more, before this agent's working copy goes. (On the event loop:
    nothing is read where no chart is, or no file is newer.)
    shortcut: one of 5 MB holds every turn up for 0.5 s, of two short columns 1.6 s (measured); hand
    it to a thread, and the copy's removal after it, if that is felt."""
    try:
        with runner._factory() as session:
            row = canvas.standing(session, cid)
            among = places(runner, session, cid) if row else []
            for own, one in row.things.items() if row else ():
                if "chart" in one:
                    look(session, cid, own, one["chart"], among, over=owner)
    except Exception:  # (whatever it met, the copy goes its way)
        log.exception("a chart's last look failed")


def _newest(file: str, among: Places, stamp: list | None) -> tuple[list | None, str | None]:
    """The stamp - whose, when written, how big - of the file written last among the places; None
    where there is none newer than what was read (`stamp`) somewhere else. And why, where none."""
    found, why = [], None
    for owner, root in among:
        with contextlib.suppress(OSError):
            try:
                at = project_files._where(root := Path(root).resolve(), file)
                # (By its real name: KOLONI~1 is .koloni on Windows.)
                if stray_in_koloni(at.resolve().relative_to(root).as_posix()):
                    raise Refused(404, NOT_OPENED)
                status = at.stat()
            except Refused:
                why = NOT_OPENED
                continue
            found.append([owner, status.st_mtime_ns, status.st_size])
    if stamp:
        found = [one for one in found if one[0] == stamp[0] or one[1] > stamp[1]]
    first = max(
        found, key=lambda one: one[1] + STAYS * bool(stamp and one[0] == stamp[0]), default=None
    )
    return first, None if first else why


def _rests(stamp: list) -> bool:
    return time.time() - stamp[1] / 10**9 > AT_REST


def _projects(file: str, among: Places) -> bytes | None:
    """What the project's own file holds: an agent's copy of it, unchanged, is no file of its."""
    with contextlib.suppress(Refused):
        return project_files.bytes_of(str(among[0][1]), file, MAX_BYTES)
    return None


def _held(of: dict, data: bytes, whole: bool) -> dict:
    """What of a file is drawn. A last line with no line break is half written, unless `whole`."""
    utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")  # (Windows PowerShell's `>`)
    text = data.decode("utf-16" if utf16 else "utf-8-sig", "replace")
    is_open = not whole and not text.endswith("\n")
    if is_open:
        text = text[: text.rfind("\n") + 1]
    names: dict[str, None] = {}
    passed: list[int] = []
    try:
        rows, total = _kept(of, _rows(of["file"], text, names, passed), names)
    except csv.Error:
        raise Refused(415, "it is no table KOLONİ can read") from None
    asked = dict.fromkeys([*([of["x"]] if "x" in of else []), *of["y"]])
    missing = [name for name in asked if name not in names] if total else []
    there = [_shown(name) for name in [*names][:MOST_NAMES]] if missing else []
    return {
        "rows": rows,
        "total": total,
        "passed": len(passed),
        "missing": missing,
        "columns": there,
        "open": is_open,
    }


def _rows(file: str, text: str, names: dict[str, None], passed: list[int]) -> Iterator[dict]:
    """The file's rows by column; `names` gets its columns. A line that is no row is passed over;
    `passed` gets one whose cells are more than the columns: which number is whose is not known."""
    if file.lower().endswith(".jsonl"):
        for line in io.StringIO(text):
            with contextlib.suppress(ValueError, RecursionError):
                if isinstance(row := json.loads(line), dict):
                    names.update(dict.fromkeys(row))
                    yield row
        return
    first = text.split("\n", 1)[0]
    # (";": what a spreadsheet writes where the comma is the decimal sign.)
    mark = "\t" if file.lower().endswith(".tsv") else max(",;\t", key=first.count)
    lines = csv.reader(io.StringIO(text, newline=""), delimiter=mark, skipinitialspace=True)
    columns = [name.strip() for name in next(lines, [])]
    names.update(dict.fromkeys(columns))
    for cells in lines:
        if any(cells[len(columns) :]):  # (0,45 under one column; an empty one is a last comma)
            passed.append(lines.line_num)
        elif any(cells):
            if mark == ";":
                cells = [
                    cell.replace(",", ".") if _COMMA.fullmatch(cell) else cell for cell in cells
                ]
            yield dict(zip(columns, cells, strict=False))


def _kept(of: dict, rows: Iterator[dict], names: dict[str, None]) -> tuple[list[list], int]:
    """As many of the rows as the chart draws, each [x, every y], and how many there are. A line
    keeps every n-th and the last: the same ones as the file grows, never one between two."""
    form, x, total, step = of["as"], of.get("x"), 0, 1
    read = _word if form == "table" else _number
    one: tuple[int, str | None, list] = (0, None, [])  # its number in the file, x, every y
    kept, newest = deque(maxlen=LAST_ROWS.get(form)), {}
    for total, row in enumerate(rows, 1):
        one = (total, _word(row.get(x)), [read(row.get(name)) for name in of["y"]])
        if form == "numbers":
            newest |= {at: one for at, value in enumerate(one[2]) if value is not None}
        elif form != "line" or (total - 1) % step == 0:
            kept.append(one)
        if form == "line" and len(kept) == MOST_POINTS:
            kept, step = deque([*kept][::2]), step * 2
    if form == "numbers":
        # (Each column's last number, which may stand in an older row than another's.)
        kept = [
            found for _, found in sorted({found[0]: found for found in newest.values()}.items())
        ]
    elif form == "line" and kept and kept[-1] is not one:
        kept.append(one)
    # (A row's own number where the chart has no x, or the file no such column.)
    along = [word if x in names else number for number, word, _ in kept]
    numbers = [_number(each) for each in along]
    if form in ("line", "numbers") and numbers.count(None) == along.count(None):
        along = numbers
    drawn = ([at, *found[2]] for at, found in zip(along, kept, strict=True))
    return [[_shown(one) for one in row] for row in drawn], total


def _number(value: object) -> float | None:
    """A cell's number; None where it has none: a gap, never 0."""
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        return None
    if isinstance(value, str) and "_" in value:  # (1_000 is a number to Python alone)
        return None
    with contextlib.suppress(ValueError, OverflowError):
        if math.isfinite(number := float(value)):
            return number
    return None


def _word(value: object) -> str | None:
    return None if value is None else str(value).strip() or None


def _shown(value: str | float | None) -> str | float | None:
    """A cell as it is kept and drawn: words with no secret in them (looked for before the cut)."""
    return masking.masked(value)[:MOST_WORDS] if isinstance(value, str) else value
