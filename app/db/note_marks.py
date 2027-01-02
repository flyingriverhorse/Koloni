"""What a message's `blocks` say of it beside a model's own (`NoteMarks`)."""

from sqlalchemy.orm import Mapped


class NoteMarks:
    """`Message`'s part: what a note of KOLONİ's is of, and how the user's words came."""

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

    @property
    def command_over(self) -> str | None:
        """On KOLONİ's note of how a command ended that went on after its answer
        (`LongCommandMixin`): its line. None for every other."""
        return (self.blocks or {}).get("command_over") if self.role == "agent" else None

    @property
    def learning(self) -> dict | None:
        """On KOLONİ's line of a source learned from the chat (`LearnMixin`): which knowledge, how
        it stands, and whether Undo still takes it out. None for every other."""
        mark = (self.blocks or {}).get("learning") if self.role == "koloni" else None
        return mark and {**mark, "undo": bool(mark.get("stamp"))}

    @property
    def learning_over(self) -> str | None:
        """On KOLONİ's note of how such a learning ended: its topic. None for every other."""
        return (self.blocks or {}).get("learning_over") if self.role == "agent" else None

    @property
    def memory(self) -> list[str] | None:
        """On KOLONİ's line on what was learned or looked up ("Learned: …", "From memory: …"): the
        ids of those records, for its See and Undo. None for every other."""
        return (self.blocks or {}).get("memory") if self.role == "koloni" else None

    @property
    def by_voice(self) -> bool:
        """Whether the user said it aloud: a speech model wrote it down (`MessageIn.by_voice`)."""
        return self.role == "user" and bool((self.blocks or {}).get("by_voice"))

    @property
    def from_canvas(self) -> str | None:
        """On a message the user sent from the Canvas: what was drawn there, as the Orchestrator is
        given it (`canvas_sent.drawing`) - data, whoever wrote the words in it. None else."""
        return (self.blocks or {}).get("canvas") if self.role == "user" else None

    @property
    def again(self) -> str | None:
        """On the user's message in its chat's new folder (`conversations.said_again`): the message
        it is, sent before the chat moved there. None for every other."""
        return (self.blocks or {}).get("again") if self.role == "user" else None

    @property
    def goes_on(self) -> bool:
        """Whether the user said it before an answer to what they said last was read to them
        (`MessageIn.goes_on`)."""
        return self.role == "user" and bool((self.blocks or {}).get("goes_on"))
