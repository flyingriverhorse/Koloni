"""What a command's record says of KOLONİ's judges (`Command.judged`), as the API gives it."""

from typing import Literal

from pydantic import BaseModel


class Judged(BaseModel):
    """What Full auto's judge said of one command - `kind` "risk": "fine" (the command ran), "risky"
    (it got its card; `why` is the judge's sentence, or
    KOLONİ's where the judge was not asked or gave no answer to go by, and `model` is then ""
    where none was asked), "refuse" (not run; its agent was told the judge's sentence - the
    app's setting Refuse and go on) or "unasked" (it ran unlooked-at, as with the judge's switch
    off: every judge model asked was refused by its provider for want of room - `why` names the
    providers; `model` "") or "allowed" (it ran on the user's Allow on "Not done this turn": once,
    the same line and file, in the going-on turn they opened). A push let go on two keys also
    has `quote` and `source` "message": the user's sentence the push question found.
    The check of the user's words, gone in 0.2.0, kept records of `kind` "words" ("" before 0.1.9;
    `verdict` "run", "refuse" or "ask", on `quote` in `source`) and "said" (an "ask" whose card
    quoted the user): such a record still loads, and its card is the plain one.
    `model` is who was asked; `seen` is the user's OK on a command that ran or was not run
    (Decided for you)."""

    kind: Literal["", "risk", "words", "said"] = ""
    verdict: Literal["run", "ask", "refuse", "fine", "risky", "unasked", "allowed"]
    quote: str = ""
    source: Literal["preferences", "rules", "message", ""] = ""
    why: str = ""
    model: str = ""
    seen: bool = False
