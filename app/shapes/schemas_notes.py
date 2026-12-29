"""What the chat's page draws of KOLONİ's own notes: a sub-agent's question to the Orchestrator,
GitHub's checks it watches, and its measure of a way."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class QuestionNoteOut(BaseModel):
    """What the page draws of KOLONİ's note of a sub-agent's question (`lead_questions._mark`):
    "asked" the question's note, "reminder" and "ended" KOLONİ's later notes of it, "line" its chat
    line where it was never put to the Orchestrator. `row`: its Talk row; `outcome` once it ended -
    on any of its notes -, and `answer_row` the answer's Talk row, once the asker's ask_user
    returned with it."""

    part: Literal["asked", "reminder", "ended", "line"]
    asker_id: str
    text: str
    options: list[str] = []
    row: str | None = None
    outcome: Literal["answered", "unanswered", "in_reply"] | None = None
    answer_row: str | None = None


class LearningOut(BaseModel):
    """KOLONİ's line of a source learned from the chat (learn_source): which knowledge and its
    topic, how it stands, and whether `undo` still takes out what it made."""

    knowledge_id: str
    topic: str
    status: Literal["learning", "learned", "failed", "stopped", "undone"]
    undo: bool


class CiWatchOut(BaseModel):
    """GitHub's checks KOLONİ watches for a chat (watch_ci): `what` ("#12", or a branch's name),
    how many of how many had ended at the last read (None: not read yet), and where it stands -
    "watching", or how it ended."""

    model_config = ConfigDict(from_attributes=True)
    id: str
    conversation_id: str
    run_id: str
    what: str
    status: Literal[
        "watching", "green", "red", "still running", "none", "not read", "stopped", "replaced"
    ]
    done: int | None
    total: int | None
    created_at: datetime


class MeasuredOut(BaseModel):
    """One thing measured of a way: its name, and the last line its command printed on the project
    before this round and on the way's branch - as it is, masked and cut; None: not measured."""

    what: str
    before: str | None = None
    now: str | None = None


class MissOut(BaseModel):
    """One thing looked for that does not hold in a way, as the Orchestrator judged: its number,
    what it is, and why in its own words (model text, never markup)."""

    number: int
    what: str
    why: str | None = None


class TriedOut(BaseModel):
    """One way of the user's /best: what KOLONİ measured of it ([]: nothing is measured), and its
    round of how many there may be. The rest is the Orchestrator's own word, never KOLONİ's measure:
    `why` it took this one in - masked, on one line, cut: model text, never markup -, how many
    things it looked for as it chose, and which of them this way misses ([]: all hold; None: it did
    not say)."""

    values: list[MeasuredOut] = []
    round: int = 1
    rounds: int = 1
    why: str | None = Field(None, exclude_if=lambda value: value is None)
    looked_for: int | None = Field(None, exclude_if=lambda value: value is None)
    misses: list[MissOut] | None = Field(None, exclude_if=lambda value: value is None)
