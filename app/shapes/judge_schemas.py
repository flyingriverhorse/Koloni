"""What a command's record says of KOLONİ's judges (`Command.judged`), as the API gives it."""

from typing import Literal

from pydantic import BaseModel, Field


class Judged(BaseModel):
    """What KOLONİ's check of the user's words, or Full auto's judge, said of one command.
    At Full auto the judge also checks the user's words: `kind` "words" ("" on a record from
    before 0.1.9). Its `verdict` is "run" (the command ran with no card, on `quote`, a line of the
    user's found in `source`), "refuse" (it was not run and its agent was told that line) or "ask"
    (it was asked; `why` is the check's own sentence where it said so). Full auto's judge is `kind`
    "risk": "fine" (the command ran), "risky" (it got its card; `why` is the judge's sentence, or
    KOLONİ's where the judge was not asked or gave no answer to go by, and `model` is then ""
    where none was asked), "refuse" (not run; its agent was told the judge's sentence - the
    app's setting Refuse and go on) or "unasked" (before 0.1.14: it ran unlooked-at, as with the
    judge's switch off, every judge model asked refused by its provider for want of room - `why`
    names the providers; `model` ""; since, that is "risky", its card) or "allowed" (it ran on
    the user's Allow on "Not done this turn": once, the same line and file, in the going-on turn
    they opened).
    `kind` "said" is a verdict "ask" - the command still got its
    card, one click - whose card quotes the sentence of the user's own message in this turn
    (`quote`, `source` "message") that asked for this push, pull request or merge
    (`judge.asked_for`); `action` says which, as its card's verb, and is absent on any other
    record. `model` is who was asked; `seen` is the user's OK on a command that ran or was not
    run (Decided for you)."""

    kind: Literal["", "risk", "words", "said"] = ""
    verdict: Literal["run", "ask", "refuse", "fine", "risky", "unasked", "allowed"]
    quote: str = ""
    source: Literal["preferences", "rules", "message", ""] = ""
    why: str = ""
    model: str = ""
    seen: bool = False
    action: Literal["push", "pr", "merge"] | None = Field(
        None, exclude_if=lambda value: value is None
    )
