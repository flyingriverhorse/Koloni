"""What the Models page is told of each model of a provider (`app.api.providers.availability`)."""

from typing import Literal

from pydantic import BaseModel


class ModelState(BaseModel):
    name: str
    state: Literal["usable", "unusable", "unknown"]
    why: str | None
    # models.dev says it is being retired: it still runs, and is no longer offered.
    retired: bool = False
    # Of a CLI's own list (`app.llm.own_models`): the model an alias runs today (Claude Code's
    # `resolvedModel`; None where the name is the model), whether the CLI keeps it out of its own
    # picker (Codex's `hidden`, Claude Code's `overflow`), its vendor's description (one printable
    # line, the CLI's words, never KOLONİ's), which list said it and the day it was read.
    resolved: str | None = None
    hidden: bool = False
    note: str | None = None
    source: str | None = None
    read_on: str | None = None
