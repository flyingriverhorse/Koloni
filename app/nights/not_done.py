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

from app.agent.words import KOLONIS
from app.db.judge_models import JudgedRead
from app.db.models import Command, Run, now
from app.judge import masking, outside_read
from app.teams.team import quoted

# The going-on turn's message: KOLONİ's, never the user's.
TOLD = (
    KOLONIS + ": the user allows these now, once each: {lines}. Do them if the work still needs "
    "them, then finish."
)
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
    """A word on the list not taken, with its HTTP status: 404 no such line, 409 decided."""

    def __init__(self, status: int, why: str):
        super().__init__(why)
        self.status = status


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


def _commands(session: Session, run_id: str) -> list[Line]:
    """The turn's commands the judge itself refused (it looked: never one KOLONİ refused)."""
    found = []
    for row in session.scalars(
        select(Command).where(Command.run_id == run_id).order_by(Command.created_at)
    ):
        judged = row.judged or {}
        if judged.get("kind") != "risk" or judged.get("verdict") != "refuse":
            continue
        if not judged.get("looked"):
            continue
        key = ("command", row.command.strip(), row.cwd or "")
        found.append(
            Line(
                f"command:{row.id}",
                "command",
                masking.masked(row.command),
                judged.get("why") or "",
                bool(judged.get("seen")),
                key,
                row.created_at,
            )
        )
    return found


def _reads(session: Session, run_id: str) -> list[Line]:
    """The turn's reads outside that were not read."""
    return [
        Line(
            f"read:{row.id}",
            "read",
            masking.masked(row.path),
            READ_WHY.get(row.unread or "", READ_WHY["judged"]),
            row.seen_at is not None,
            ("read", row.action, row.path),
            row.created_at,
        )
        for row in session.scalars(
            select(JudgedRead)
            .where(JudgedRead.run_id == run_id, JudgedRead.unread.is_not(None))
            .order_by(JudgedRead.created_at)
        )
    ]


def lines(session: Session, run_id: str) -> list[Line]:
    """The turn's list, commands first, each in the order it came."""
    return [*_commands(session, run_id), *_reads(session, run_id)]


def decide(session: Session, run_id: str, allow: list[str], leave: list[str]) -> list[Line]:
    """The user's Allow (`allow`) and Leave (`leave`) on lines of turn `run_id`'s list, each
    marked seen; the lines allowed. `Refused`: 404 a line not of this list, 409 one decided
    already. Not committed."""
    found = {line.id: line for line in lines(session, run_id)}
    asked = [*allow, *leave]
    if not asked or any(one not in found for one in asked):
        raise Refused(404, "no such line of this turn's list")
    if any(found[one].seen for one in asked):
        raise Refused(409, "said already")
    for one in asked:
        kind, record = one.split(":", 1)
        if kind == "command":
            row = session.get_one(Command, record)
            row.judged = {**(row.judged or {}), "seen": True, "allowed": one in allow}
        else:
            session.get_one(JudgedRead, record).seen_at = now()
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
