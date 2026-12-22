"""The decision log (`app.nights.decisions`) as the API gives it. Read only: nothing here adds,
changes or deletes a row of it (the Orchestrator's note_decision only adds one of its own; the
user's OK and Change are `api.decisions`')."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DecisionLink(BaseModel):
    """What a row is of: the card, the command, the To-do task or the agent opened."""

    kind: Literal["question", "command", "task", "agent", "noted"]
    id: str


class DecisionLine(BaseModel):
    """A line of a row of several: a command run as with the judge off (`kind` "unasked": its id -
    the row's OK is its OK too). `command`: the line, as `quote` is shown."""

    id: str
    command: str


class Decision(BaseModel):
    """One thing decided for the user. `what` is KOLONİ's own sentence; `quote`, `answer` and `why`
    are agents' and models' words: every
    secret KOLONİ knows masked, on one line, cut, and after `injection.NOTE` where they read like
    orders."""

    id: str  # "<kind>:<record id>"
    at: datetime
    kind: Literal["answer", "command", "task", "spawn", "noted", "read", "unasked", "take_in"]
    # "agent": a sub-agent's own step, run where KOLONİ's judge could not look (`what` names it).
    who: Literal["orchestrator", "judge", "your_words", "agent"]
    what: str
    # The question, the command or the task's title.
    quote: str | None
    # The answer the Orchestrator gave, on an answer's row ("Add" or "Reject" on a task's); None on
    # the others.
    answer: str | None = None
    # An answer's row: the other answers Change can give, each as it is kept; None on the others.
    options: list[str] | None = None
    # The model's reason; None: none.
    why: str | None
    conversation_id: str | None
    chat: str | None = None  # (its chat's title, as `quote` is shown; None for a To-do task's)
    # A push let go on your word (`who` "your_words"): "message", where its sentence is; None on the
    # others.
    source: Literal["preferences", "rules", "message"] | None = None
    link: DecisionLink
    # "change": today's Change still works (an answer while its agent works; a To-do choice).
    # "change_and_redo": an answer whose agent has finished, its work still there to go on with -
    # the user's answer in its place and a new turn of its chat (`app.nights.redo`).
    # "revert": a file step whose change stands: that change's own Revert can take
    # it back - not where the file changed since, or another agent holds it (409, with why).
    undo: Literal["change", "change_and_redo", "revert", "none"]
    undo_reason: str | None  # (where it is "none": why, in plain words)
    # Whether the user said OK to it: a card's answer, a sub-agent opened or not, a command run or
    # not run on their words or refused by the judge, a To-do choice; None for one with no OK (a
    # command the judge asked about on its card).
    seen: bool | None
    # A turn's commands run as with Full auto's judge off, every judge refused for want of room
    # (`kind` "unasked": one row a turn, `what` says when, which providers and how many): each
    # line. None on the others.
    lines: list[DecisionLine] | None = None


class DecisionLog(BaseModel):
    """The decisions made for the user in a period: the newest `rows`, and how many the judge
    found fine."""

    rows: list[Decision]  # newest first: the newest `decisions.MOST`
    # The judge's "fine" in the period: a count, not rows (a night can have hundreds).
    judge_fine: int
    more: bool = False  # there were more rows than `rows` holds
