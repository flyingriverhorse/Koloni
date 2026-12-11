"""A turn's Checked section as a message carries it (`MessageOut.checked`, `.passes`): its rows
(`app.checked.proof.Row`) and the passes of KOLONİ's checks (`app.checked.proof.new_pass`)."""

from typing import Literal

from pydantic import BaseModel

from app.checked.ledger import Reason


class CheckedCounts(BaseModel):
    passed: int
    failed: int
    skipped: int
    # "tests", or "packages" (go's, without -v)
    unit: str


class CheckedRow(BaseModel):
    """One line of a turn's Checked section (`app.checked.proof.Row`)."""

    # "tests", "rounds", "waiting", "not_checked", and others.
    kind: str
    state: Literal["passed", "failed", "running", "not_run", "timed_out", "note"]
    text: str
    # The command it ran, or would have; None: none.
    command: str | None
    # When a running row's run started; None: not running.
    started_at: str | None
    # What its runner's summary counted ({"passed", "failed", "skipped", "unit"}); None: no
    # count known, never made up.
    counts: CheckedCounts | None = None
    # A "ci_offer" row's offer by its name - Run these sends it back: exactly these lines.
    offer: str | None = None
    # A "not_taken" row's kept copy - Take in anyway takes it in - and the question Fix it
    # sends the user's answer to.
    merge_id: str | None = None
    question: str | None = None
    # Why a stronger model's rounds were no pass, on a "stronger" or "rounds" row Fix it
    # reads (`Reason`) - or "on_hold" on a "not_taken" row a look still holds, "kinds" on the
    # closing row or the "not_taken" row of a kind's check that still fails, "undone", "left_alone"
    # on the request's change put back, its tests left alone; None on any other, or one kept before.
    reason: Reason | None = None


class CheckedLook(BaseModel):
    """One look of a pass: KOLONİ's agent, its role and the verdict KOLONİ acted on (None: it did
    not look) - and its report's own word where that differs (a MERGE with a blocking finding; "no
    verdict line", a hold)."""

    agent_id: str
    role: str
    verdict: str | None
    said: str | None = None


class CheckedPass(BaseModel):
    """One pass of KOLONİ's checks of a turn (`app.checked.proof.new_pass`), as it happened:
    the canvas draws its loop from these, never from the order agents were opened in."""

    n: int
    # "check": the gate's steps; "stronger": a stronger tier's round.
    kind: Literal["check", "stronger", "asked"]
    # How its tests came out; None: none ran.
    tests: Literal["passed", "failed"] | None
    looks: list[CheckedLook]
    # Why it went back ("tests fail", "1 blocking finding"); None: it did not, or for a test.
    why: str | None
    # "fix": a fix round; "ask": the ask for a test, which spends none; None: not sent back.
    sent: Literal["fix", "ask"] | None
    # The agents that fixed it: those its send-back had the Lead open, or a stronger tier's.
    fixers: list[str]
    # A stronger tier's diagnosis - its own kind, no look - and the tier.
    diagnosis: str | None = None
    tier: str | None = None
