"""The decision log (`app.nights.decisions`) as the API gives it. A night's job carries its rows
(`AwayJobOut.decisions`). Read only: nothing here adds, changes or deletes a row of it (the
Orchestrator's note_decision only adds one of its own; the user's OK and Change are
`api.decisions`')."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DecisionLink(BaseModel):
    """What a row is of: the card, the command, the To-do task or the agent opened."""

    kind: Literal["question", "command", "task", "agent", "noted"]
    id: str


class DecisionLine(BaseModel):
    """A line of a row of several: a command run as with the judge off (`kind` "unasked": its id -
    the row's OK is its OK too) - or of a turn's "Not done this turn" (`kind` "not_done": its id
    "command:<id>" / "read:<id>", what it is, why it was not done, whether the user said Allow or
    Leave on it). `command`: the line or the path, as `quote` is shown."""

    id: str
    command: str
    kind: Literal["command", "read"] = "command"
    why: str | None = None
    seen: bool | None = None
    # The user's word on a "not_done" line, told apart: "allowed", "left", or "done" (allowed, and
    # its call made in the going-on turn); None: none yet.
    said: Literal["allowed", "left", "done"] | None = None
    # A refused command's judge where it answered in place of the one chosen (its provider had no
    # room): "<who answered> in place of <the one chosen>"; None else.
    instead_of: str | None = None
    # Why Allow can do nothing for this line (a read too large, or no plain file); None: it can.
    why_not: str | None = None


class Decision(BaseModel):
    """One thing decided for the user. `what` is KOLONİ's own sentence; `quote`, `answer` and `why`
    are agents' and models' words (and, of Check what I said first, the user's own line): every
    secret KOLONİ knows masked, on one line, cut, and after `injection.NOTE` where they read like
    orders."""

    id: str  # "<kind>:<record id>"
    at: datetime
    kind: Literal[
        "answer", "command", "task", "spawn", "noted", "read", "unasked", "not_done", "take_in"
    ]
    who: Literal["orchestrator", "judge", "your_words"]
    what: str
    # The question, the command or the task's title.
    quote: str | None
    # The answer the Orchestrator gave, on an answer's row ("Add" or "Reject" on a task's); None on
    # the others.
    answer: str | None = None
    # An answer's row: the other answers Change can give, each as it is kept; None on the others.
    options: list[str] | None = None
    # The model's reason - of Check what I said first, the line of yours it rested on; None: none.
    why: str | None
    conversation_id: str | None
    chat: str | None = None  # (its chat's title, as `quote` is shown; None for a To-do task's)
    # A rule of yours (`who` "your_words"): where its line is - your preferences, the project's
    # rules or your message; None on the others, and on a record from before 0.1.9 that says not.
    source: Literal["preferences", "rules", "message"] | None = None
    link: DecisionLink
    # "change": today's Change still works (an answer while its agent works; a To-do choice).
    # "change_and_redo": an answer whose agent has finished, its work still there to go on with -
    # the user's answer in its place and a new turn of its chat (`app.nights.redo`).
    undo: Literal["change", "change_and_redo", "none"]
    undo_reason: str | None  # (where it is "none": why, in plain words)
    # What Change and redo would add to, where it says more than "a new turn": the branch of a job
    # you pushed ("adds to the branch koloni/… that you pushed" - or "that KOLONİ pushed as the job
    # ended"). None: nothing more.
    undo_note: str | None = None
    # Whether the user said OK to it: a card's answer, a sub-agent opened or not, a command run or
    # not run on their words or refused by the judge, a To-do choice; None for one with no OK (a
    # command the judge asked about on its card).
    seen: bool | None
    # A turn's commands run as with Full auto's judge off, every judge refused for want of room
    # (`kind` "unasked": one row a turn, `what` says when, which providers and how many): each
    # line. None on the others.
    lines: list[DecisionLine] | None = None
    # How many lines more than `lines` holds (a "not_done" row shows `not_done.MOST_LINES`).
    more_lines: int | None = None
    # A "not_done" row's lines not said on yet, shown or not: their ids (its "Leave all N"), and
    # those Allow can do something for (its "Allow all N and go on").
    open_ids: list[str] | None = None
    allow_ids: list[str] | None = None


class DecisionLog(BaseModel):
    """The decisions made for the user in a period: the newest `rows`, and how many the judge
    found fine."""

    rows: list[Decision]  # newest first: the newest `decisions.MOST`
    # The judge's "fine" in the period: a count, not rows (a night can have hundreds).
    judge_fine: int
    more: bool = False  # there were more rows than `rows` holds
