"""What the canvas is given of a row's steps of candidates (`ChatTeamState`): where the Judge was
due at a pick, the Reviewer's looks before it, and each pick - from the row's record of them
(`candidates_pick`, `candidates_review`); nothing is decided by them."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class JudgeRound(BaseModel):
    """Where the Judge was due at a pick of a step's candidates (`candidates_pick.on_canvas`)."""

    # Whom it read (agent ids): the round's candidates, then the work kept read again beside them.
    read: list[str]
    # Of them, the work kept from a round before; None: none.
    kept: str | None = None
    # Their names as KOLONİ says them (`candidates.shown_name`), by agent.
    names: dict[str, str] = {}
    # False: due but not asked - `line` says why.
    asked: bool = True
    # The model asked ("provider · model"); None: not on record.
    model: str | None = None
    # Each reading's scores by agent, as KOLONİ kept them; empty: none kept.
    readings: list[dict[str, int]] = []
    # KOLONİ's line where its readings did not count, or why it was not asked; None: they counted.
    line: str | None = None


class LookRound(BaseModel):
    """The Reviewer's look before a pick at one candidate (`candidates_review.on_canvas`), as KOLONİ
    kept it on the row - never the Reviewer's findings (model text: the card and Checked quote
    them)."""

    # The candidate looked at (an agent id), and the round it was of ("build 1").
    agent: str
    round: str
    # Its name as KOLONİ says it (`candidates.shown_name`); "" before its card was built.
    name: str = ""
    # The look's agents (the Reviewer; the Security reviewer where it ran), once it ended.
    by: list[str] = []
    # None: not looked at - `why` says why, in KOLONİ's words.
    verdict: Literal["MERGE", "HOLD"] | None = None
    why: str | None = None
    # Where it was shown part of the change: KOLONİ's "in the part it saw (…)"; "": all of it.
    seen: str = ""


class CandidatesPick(BaseModel):
    """A pick of a step's candidates: the one picked (an agent id), whose word it was, and the
    work that went on - the pick, or the work kept from a round before that it did not beat."""

    agent: str
    by: Literal["user", "orchestrator", "koloni", "judge"]
    goes_on: str


class PlanTab(BaseModel):
    """A plan one of the user's candidates wrote with Plan first on (`candidates_plans`), as its
    pick card's tab shows it: model-written text, shown as such."""

    agent: str
    # Its name as KOLONİ says it (`candidates.shown_name`); "" before its card was built.
    name: str = ""
    # written: one of the card's options; out: it changed a file (or that is not known); none:
    # it answered nothing; failed / stopped: it did not finish; refused: its CLI works with tools
    # of its own, which KOLONİ cannot hold to reading - not run.
    state: Literal["written", "out", "none", "failed", "stopped", "refused"]
    # Its text as answered, at most `candidates_plans.MOST` bytes; None: none kept.
    text: str | None = None
    cut: bool = False  # (longer: cut there, and said so wherever it is shown or judged)
    score: int | None = None  # the Judge's, where it read the plans (a mean of two readings)
    recommended: bool = False  # KOLONİ's pick on the card, by the Judge's readings
    picked: bool = False  # the user's pick: its work went on
    # A formatted view would hide part of it (`candidates_plans.hides`): the tab opens as written.
    as_written: bool = False


class CandidatesCanvas(BaseModel):
    """A row's Judge rounds, looks before a pick and picks, in order; empty for a row from before
    (not required in the page's type: `default_factory`). `plans`: the plans its candidates wrote,
    in the order they were opened (kept on the row by agent: `state["plans"]`)."""

    judge_rounds: list[JudgeRound] = Field(default_factory=list)
    look_rounds: list[LookRound] = Field(default_factory=list)
    pick_rounds: list[CandidatesPick] = Field(default_factory=list)
    plans: list[PlanTab] = Field(default_factory=list)

    @field_validator("plans", mode="before")
    @classmethod
    def _by_agent(cls, value: object) -> object:
        """The row keeps them by agent; the page is given them as a list."""
        return (
            [{"agent": a, **one} for a, one in value.items()] if isinstance(value, dict) else value
        )
