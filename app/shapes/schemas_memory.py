"""What the API says of a knowledge's pages and the model it learns with."""

from pydantic import BaseModel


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
