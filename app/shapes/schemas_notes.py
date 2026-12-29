"""What the chat's page draws of KOLONİ's own notes: a sub-agent's question to the Orchestrator,
GitHub's checks it watches, and its measure of a candidate."""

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


class TriedOut(BaseModel):
    """One way of the user's /candidates or /evolve, as KOLONİ measured it: the score its measure
    command printed (None: none), and its round of how many there may be. `before`: the project's
    score before them, where it was measured; `why`: of the one taken in, the Orchestrator's reason
    in its own words - masked, on one line, cut: model text, never markup."""

    score: float | None = None
    round: int = 1
    rounds: int = 1
    before: float | None = Field(None, exclude_if=lambda value: value is None)
    why: str | None = Field(None, exclude_if=lambda value: value is None)
