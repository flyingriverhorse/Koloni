"""What the API says of the ways candidates tried a job, under the sentence kept of them."""

from pydantic import BaseModel


class MemoryWay(BaseModel):
    """One way candidates tried a job, as KOLONİ measured it (`chat_candidates._ways`): under the
    sentence the Orchestrator kept of them, and none of it in the model's words."""

    round: int  # (of an Evolve; else 1)
    name: str
    place: int | None  # in KOLONİ's order; null without a score
    score: float | None  # what the project's measure command printed for it
    tied: bool  # another of its round has the same score
    why: str | None  # why it has no score
    change: str | None  # what it changed; null where it did not finish or changed nothing
    branch: str | None


class KnowledgeLearner(BaseModel):
    """The model a new source learns with ("<provider> · <model>"), and whether it is paid per
    token."""

    name: str | None
    per_token: bool


class KnowledgePageOut(BaseModel):
    """A page a knowledge's last learning read: its place in `learned.pages`, and its title - the
    first line of the text kept of it (None: no text kept)."""

    at: int
    title: str | None


class KnowledgePageText(BaseModel):
    """What KOLONİ kept of one of those pages: whose it is, and its text (None: none kept)."""

    source: str
    text: str | None
