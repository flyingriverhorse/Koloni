"""What the chat's page draws of KOLONİ's own notes: a sub-agent's question to the Orchestrator,
GitHub's checks it watches, and its measure of a way; and what agents write to each other, KOLONİ's
part of it apart. An agent's skills and the plan it left are here too, out of `AgentOut`'s file,
and what the board says of a chat beside its agents."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# "went_on": the Orchestrator's own question, unanswered in Settings' minutes - it went on.
# "on_card": no words either, but the user decided on a card of the work it asked about.
QuestionStatus = Literal[
    "pending", "answered", "cancelled", "interrupted", "superseded", "went_on", "on_card"
]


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


class PlanWaitOut(BaseModel):
    """What of a chat waits for its Orchestrator's plan and starts by itself `at` a minute past its
    reset: the answer `run_id` its limit cut short (`cut`), else reports for it."""

    run_id: str
    plan: str
    at: datetime
    cut: bool


class BoardAsked(BaseModel):
    """A question an Orchestrator wrote in a message: its words on one line, cut short."""

    message_id: str
    words: str


class BoardLimit(BaseModel):
    """The plan whose limit holds a chat's work up, and when that goes on by itself; None: it waits
    for the user's word."""

    plan: str
    at: datetime | None


class BoardWho(BaseModel):
    conversation_id: str
    agent_name: str


class BoardConflict(BaseModel):
    """A file an agent of one conversation holds and agents of another wait for."""

    path: str
    holder: BoardWho
    waiting: list[BoardWho]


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


class AddedOut(BaseModel):
    """What KOLONİ wrote for the reader before and after an agent's words in a message's text."""

    before: str
    after: str


class FindingOut(BaseModel):
    """One line of a report's Findings section, for the role that should take it."""

    what: str
    kind: Literal["code", "ui", "security", "docs", "test", "data", "other"]
    role: str | None  # an existing role's name, as it spells it; None: none was named or known
    blocking: bool = True  # False: a suggestion, which sends no work back
    became: Literal["mended", "left"] | None = None  # the Orchestrator's word (mark_findings)
    by: str | None = None  # who mended it, by name
    by_id: str | None = None  # which agent; None: the Orchestrator, or not on record
    why: str | None = None  # why it is left


class ChannelMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    from_agent_id: str
    to_agent_id: str
    kind: Literal["task", "report", "message", "reply", "note", "findings"]
    content: str
    # KOLONİ's record of what the sub-agent did, on a report it appended it to (`MessageOut`'s).
    record: str | None = None
    # What of `content` is KOLONİ's, not the agent's; None: not on record.
    koloni_added: AddedOut | None = None
    findings: list[FindingOut] | None = None  # what this look found; null: it said nothing of it
    created_at: datetime


class AgentSkills(BaseModel):
    given: list[str]
    left_out: dict[str, str]


class LeftFull(BaseModel):
    """The plan an agent left at its limit, and when it is back (None: not known)."""

    provider: str
    resets_at: datetime | None
