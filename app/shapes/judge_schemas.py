"""What a command's record says of KOLONİ's judges (`Command.judged`), as the API gives it."""

from typing import Literal

from pydantic import BaseModel, Field


class Judged(BaseModel):
    """What Full auto's judge said of one command - `kind` "risk": "fine" (the command ran),
    "refuse" (not run; `why` is the judge's sentence - its agent was told a general reason, and
    the user can ask for it again in words - or, `not_run`, the code limit or the look that no
    longer held: never the judge's), "unasked" (it ran where the judge could not look -
    no model, no answer to go by, every judge refused for want of room, KOLONİ's own look
    failing: `why` says so; `model` "") or "allowed" (before 0.2.1 alone: it ran on the user's
    Allow on "Not done this turn", gone since - an old record still loads, and its row says nothing
    of it) or "off" (it ran with
    the judge's switch off, where the judge would have looked: `why` says so); "risky" on records
    from before 0.2.1 (a card). `facts`: what KOLONİ found on its own look and told the judge
    ("KOLONİ saw"). A push let go on the push question (0.2.1, one key) also has `quote` and
    `source` "message": the user's sentence the judge
    quoted ("" where its yes quoted none), `why` the judge's own - or, where the judge could not
    look and it went on the Orchestrator's own reading, `unjudged`: why it could not; `pr` where it
    is a pull request (its branch and the one it goes into), `by` the sub-agent that pushed from
    its worktree, `secrets` the files named like secrets it sent (shown to the judge). A push
    refused (`not_pushed`, "refuse"): `why` says why, in KOLONİ's words - the push question's no,
    or a hold of KOLONİ's own.
    The check of the user's words, gone in 0.2.0, kept records of `kind` "words" ("" before 0.1.9;
    `verdict` "run", "refuse" or "ask", on `quote` in `source`) and "said" (an "ask" whose card
    quoted the user): such a record still loads, and its row says nothing of it.
    `model` is who was asked; `seen` is the user's OK on a command that ran or was not run
    (Decided for you)."""

    kind: Literal["", "risk", "words", "said"] = ""
    verdict: Literal["run", "ask", "refuse", "fine", "risky", "unasked", "allowed", "off"]
    quote: str = ""
    source: Literal["preferences", "rules", "message", ""] = ""
    why: str = ""
    model: str = ""
    unjudged: str | None = Field(None, exclude_if=lambda value: value is None)
    not_pushed: bool | None = Field(None, exclude_if=lambda value: value is None)
    pr: dict[str, str] | None = Field(None, exclude_if=lambda value: value is None)
    by: str | None = Field(None, exclude_if=lambda value: value is None)
    secrets: list[str] | None = Field(None, exclude_if=lambda value: value is None)
    facts: list[str] | None = Field(None, exclude_if=lambda value: value is None)
    not_run: bool | None = Field(None, exclude_if=lambda value: value is None)
    seen: bool = False
