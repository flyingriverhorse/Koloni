"""The turn's "Not done this turn" list (0.1.13): what Full auto's judge refused in a chat the user
watched (Refuse and go on: a `Command` whose record is the judge's own "refuse") and the reads
outside the project that were not read (`JudgedRead.unread`). Nothing in it is ever done by
itself. The user's Leave marks a line seen; their Allow marks it seen too and gives the chat ONE
going-on turn on KOLONİ's message (`told`, as ☾ Away's morning does: `parked.told`), in which the
agent may make that exact call once more and it passes - a one-use allowance of that turn
(`NotDoneMixin`), never a run of the line from the page. Every word here is KOLONİ's; a line, a
path is data, quoted."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.not_done_mixin import NONE_PREFIX
from app.agent.words import KOLONIS
from app.db.judge_models import JudgedRead
from app.db.models import Command, Run, now
from app.judge import masking, outside_read, risk_judge
from app.teams.team import quoted

# The going-on turn's message: KOLONİ's, never the user's.
TOLD = (
    KOLONIS + ": the user allows these now, once each: {lines}. Do them if the work still needs "
    "them, then finish."
)
# Why a read's line has no Allow (`Line.why_not`).
TOO_LARGE = "too large, or no plain file, to allow from here"
# The most lines a turn's list shows; the rest are counted (`Decision.more_lines`).
MOST_LINES = 50
# Why a read was not read, as the user is shown it (`OutsideMixin.NOT_READ_WHY`'s keys).
READ_WHY = {
    "key": "a line in it looks like a key or a login",
    "odd": "not read here: not text, larger than 256 KB, or not a plain file",
    "too_broad": "too wide a place to read whole",
    "app_data": "a search in your programs' data",
    "many": "past the turn's 20 reads outside the project",
    "judged": "KOLONİ's judge did not let it through",
}


class Refused(ValueError):
    """A word on the list not taken, with its HTTP status: 404 no such line, 409 decided - and,
    where the page's list was not the list now, the lines open now (`open`)."""

    def __init__(self, status: int, why: str, open_ids: list[str] | None = None):
        super().__init__(why)
        self.status, self.open = status, open_ids


@dataclass(frozen=True)
class Line:
    """A line of the list: "command:<id>" or "read:<id>", what it would do (masked), why it was
    not done (the judge's sentence, masked as kept; a read's reason), whether the user said a
    word on it, and the allowance its Allow gives (`NotDoneMixin._allowed_once`'s key)."""

    id: str
    kind: Literal["command", "read"]
    what: str
    why: str
    seen: bool
    key: tuple
    at: datetime  # (when it was refused, or not read: the row's time is its newest)
    # The user's word on it, told apart: "allowed", "left", and "done" - allowed, and its call made
    # in the going-on turn. None: none yet.
    said: str | None = None
    instead_of: str | None = None  # (a refused command's judge, answering in another's place)
    # Why its Allow can do nothing - a read whose file was too large or no plain file (its key
    # can never match: `not_done_mixin.identity`); None: Allow can.
    why_not: str | None = None


def _commands(session: Session, run_id: str) -> list[Line]:
    """The turn's commands the judge itself refused (it looked: never one KOLONİ refused)."""
    found = []
    for row in session.scalars(
        select(Command).where(Command.run_id == run_id).order_by(Command.created_at)
    ):
        judged = row.judged or {}
        if judged.get("kind") != "risk" or judged.get("verdict") != "refuse":
            continue
        if not judged.get("looked") and judged.get("why") != risk_judge.CAPPED_WHY:
            continue
        # (the line, its folder and the file it ran: an Allow is of that file, not of new code)
        key = (
            "command",
            row.command.strip(),
            row.cwd or "",
            judged.get("file") or "",
            judged.get("root") or "",
        )
        found.append(
            Line(
                f"command:{row.id}",
                "command",
                masking.masked(row.command),
                judged.get("why") or "",
                bool(judged.get("seen")),
                key,
                row.created_at,
                _said(judged),
                _instead(judged),
            )
        )
    return found


def _instead(judged: dict) -> str | None:
    """Who answered in place of the judge chosen, said (`Line.instead_of`); None: the chosen."""
    if not judged.get("instead_of"):
        return None
    return f"{judged.get('model')} in place of {judged['instead_of']}"


def _said(judged: dict) -> str | None:
    """A refused command's word from the user, told apart (`Line.said`)."""
    if not judged.get("seen"):
        return None
    if not judged.get("allowed"):
        return "left"
    return "done" if judged.get("done") else "allowed"


def _reads(session: Session, run_id: str) -> list[Line]:
    """The turn's reads outside that were not read."""
    return [
        Line(
            f"read:{row.id}",
            "read",
            masking.masked(row.path),
            READ_WHY.get(row.unread or "", READ_WHY["judged"]),
            row.seen_at is not None,
            ("read", row.action, row.path, row.target or ""),
            row.created_at,
            row.said,
            None,
            TOO_LARGE if (row.target or "").startswith(NONE_PREFIX) else None,
        )
        for row in session.scalars(
            select(JudgedRead)
            .where(JudgedRead.run_id == run_id, JudgedRead.unread.is_not(None))
            .order_by(JudgedRead.created_at)
        )
    ]


def lines(session: Session, run_id: str) -> list[Line]:
    """The turn's list: those not said on yet first, commands before reads, each as it came."""
    found = [*_commands(session, run_id), *_reads(session, run_id)]
    return sorted(found, key=lambda line: line.seen)  # (stable: the order within kept)


def decide(session: Session, run_id: str, allow: list[str], leave: list[str]) -> list[Line]:
    """The user's Allow (`allow`) and Leave (`leave`) on lines of turn `run_id`'s list - exactly
    the lines the page named ("Allow all N": the N it held, shown or not), each marked seen; the
    lines allowed. `Refused`: 404 none named, or a line not of this list; 409 one said on already,
    or one allowed that Allow can do nothing for (`Line.why_not`) - with the lines open now, nothing
    said. Not committed."""
    found = {line.id: line for line in lines(session, run_id)}
    asked = [*allow, *leave]
    if not asked or any(one not in found for one in asked):
        raise Refused(404, "no such line of this turn's list")
    if any(found[one].seen for one in asked) or any(found[one].why_not for one in allow):
        open_now = [one for one, line in found.items() if not line.seen]
        raise Refused(409, "the list changed: said already, or no Allow", open_now)
    for one in asked:
        kind, record = one.split(":", 1)
        if kind == "command":
            row = session.get_one(Command, record)
            row.judged = {**(row.judged or {}), "seen": True, "allowed": one in allow}
        else:
            read = session.get_one(JudgedRead, record)
            read.seen_at, read.said = now(), ("allowed" if one in allow else "left")
    return [found[one] for one in allow]


def told(allowed: list[Line]) -> str:
    """The going-on turn's message: each line allowed, quoted as data."""
    said = []
    for line in allowed:
        if line.kind == "command":
            cwd = line.key[2]
            said.append(
                f"run {quoted(line.what)}" + (f" in {quoted(cwd)}" if cwd not in ("", ".") else "")
            )
        else:
            said.append(f"{outside_read.DOES.get(line.key[1], 'read')} {quoted(line.what)}")
    return TOLD.format(lines="; ".join(said))


def chat_of(session: Session, run_id: str) -> Run:
    """The turn, or `Refused` 404."""
    run = session.get(Run, run_id)
    if run is None:
        raise Refused(404, "no such turn")
    return run
