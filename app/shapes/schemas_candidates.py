"""What the canvas is given of a row's steps of candidates (`ChatTeamState`): where the Judge was
due at a pick, and each pick - from the row's record of them (`candidates_pick`); nothing is
decided by them."""

from typing import Literal

from pydantic import BaseModel, Field


class JudgeRound(BaseModel):
    """Where the Judge was due at a pick of a step's candidates (`candidates_pick.on_canvas`)."""

    # Whom it read (agent ids): the round's candidates.
    read: list[str]
    # Of them, the work kept from a round before (rows kept before 0.2.0); None: none.
    kept: str | None = None
    # Their names as KOLONİ says them (`candidates.shown_name`), by agent.
    names: dict[str, str] = {}
    # False: due but not asked - `line` says why.
    asked: bool = True
    # The model asked ("provider · model"); None: not on record.
    model: str | None = None
    # Its reading's scores by agent (two readings on rows kept before 0.2.0); empty: none kept.
    readings: list[dict[str, int]] = []
    # KOLONİ's line where its readings did not count, or why it was not asked; None: they counted.
    line: str | None = None


class CandidatesPick(BaseModel):
    """A pick of a step's candidates: the one picked (an agent id), whose word it was, and the
    work that went on - the pick, or the work kept from a round before that it did not beat."""

    agent: str
    by: Literal["user", "orchestrator", "koloni", "judge"]
    goes_on: str
    # Why, in KOLONİ's words ("because it has the highest score"); "": a pick from before 0.2.0.
    said: str = ""


class CandidatesCanvas(BaseModel):
    """A row's Judge rounds and picks, in order; empty for a row from before
    (not required in the page's type: `default_factory`)."""

    judge_rounds: list[JudgeRound] = Field(default_factory=list)
    pick_rounds: list[CandidatesPick] = Field(default_factory=list)
