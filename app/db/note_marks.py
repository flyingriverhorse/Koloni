"""What the page draws of a note of KOLONİ's, read from its `Message.blocks` (`NoteMarks`)."""

from sqlalchemy.orm import Mapped


class NoteMarks:
    """`Message`'s part: what a note of KOLONİ's is of."""

    role: Mapped[str]
    blocks: Mapped[dict | None]

    @property
    def question(self) -> dict | None:
        """KOLONİ's note or line of a sub-agent's question to the Orchestrator - its part, the
        question, its Talk row and how it ended (`lead_questions._mark`) -, for the page alone:
        an agent's or KOLONİ's line's blocks are never sent to a model. None for every other."""
        return (self.blocks or {}).get("question") if self.role in ("agent", "koloni") else None

    @property
    def ci_watch(self) -> str | None:
        """On KOLONİ's note of how GitHub's checks it watched ended (`CiWatchMixin`): what was
        watched ("#12"). None for every other."""
        return (self.blocks or {}).get("ci_watch") if self.role == "agent" else None
