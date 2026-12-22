"""What the Models page is told of each model of a provider (`app.api.providers.availability`),
and of the model server on this machine (`app.api.local_server`)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field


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


class LocalServerIn(BaseModel):
    """The model server on this machine, as the Models page sets it: the program
    and its arguments, one by one - never a line for a shell."""

    executable: str = Field(min_length=1, max_length=4096)
    args: list[Annotated[str, Field(max_length=4096)]] = Field(max_length=500)


class LocalServerGpu(BaseModel):
    """The graphics card, as nvidia-smi says it: MiB and %, None where it does not say."""

    memory_used: int | None
    memory_total: int | None
    load: int | None
    share: int | None  # the server's own memory


class LocalServerOut(LocalServerIn):
    """It, how it is now, and what it printed (masked). `models`: the `.gguf` files in the program's
    `models` folder. `model`, `n_ctx` and `gpu` only while it runs, None where unknown."""

    models: list[str]
    state: Literal["stopped", "running", "exited"]
    exit_code: int | None
    model: str | None
    n_ctx: int | None
    gpu: LocalServerGpu | None
    output: str
