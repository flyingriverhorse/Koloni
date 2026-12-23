"""What the page and KOLONİ say to each other of the speech models on this computer
(`app.voice`): their files, what is heard, and what is read aloud."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class VoicePartOut(BaseModel):
    """A part of the speech models: "reading" (reads aloud) or "listening" (writes down)."""

    name: Literal["reading", "listening"]
    state: Literal["none", "downloading", "unpacking", "failed", "here"]
    # Of its download, in bytes: what came so far, and all of it; then what it takes on the disk.
    got: int
    size: int
    disk: int
    # Why its last download failed.
    error: str | None


class VoiceModelsOut(BaseModel):
    """The speech models. `package`: whether what runs them is installed with KOLONİ."""

    package: bool
    parts: list[VoicePartOut]


class ListeningOut(BaseModel):
    """A listening just begun: its name, which each piece of sound carries."""

    listener: str


class SpeechOut(BaseModel):
    """Something the user said, once it was over."""

    text: str
    # KOLONİ read aloud at some moment of it, or it is `unsure`: it may hold KOLONİ's own voice.
    over: bool
    # A word said alone that is for KOLONİ itself, not a message (`words.order_of`): stop the
    # reading and the answer, the reading alone, or end the conversation.
    order: Literal["", "stop", "hush", "end"]
    # It cut the reading, but all of it is as what was read: the user's, or KOLONİ's own voice.
    unsure: bool


class HeardOut(BaseModel):
    """What came of the sound since the last piece of it."""

    # "waiting": what was said is over in a moment, unless the user goes on.
    state: Literal["quiet", "hearing", "writing", "waiting"]
    # The model that writes down is open: until then what is said waits for it.
    open: bool
    # What is being said, as far as it is written down, and not said as a whole yet.
    partial: str
    said: list[SpeechOut]
    # The user cut in: the reading stops.
    cut: bool
    # The user may have begun to cut in: the reading stands still till that is known.
    holds: bool
    # Something the user is told, and the listening goes on.
    note: str | None = None


class VoiceSayIn(BaseModel):
    """A text to be read aloud, in one of the ten voices."""

    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=4000)
    voice: int = Field(0, ge=0, le=9)
    rate: float = Field(1.0, ge=0.5, le=2.0)
