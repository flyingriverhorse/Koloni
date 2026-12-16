"""A turn's Checked section as a message carries it (`MessageOut.checked`, `.passes`): its rows
(`app.checked.proof.Row`) and the passes of KOLONİ's checks (`app.checked.proof.new_pass`)."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, BeforeValidator

from app.checked.ledger import Reason


def _known(value: object, known: tuple, otherwise: object) -> object:
    """A value kept before 0.1.14 that the fix ladder alone wrote (a reason code, a pass kind):
    `otherwise`, so an old Checked section still reads - its row as its text."""
    return value if value is None or value in known else otherwise


class CheckedCounts(BaseModel):
    passed: int
    failed: int
    skipped: int
    # "tests", or "packages" (go's, without -v)
    unit: str


class CheckedRow(BaseModel):
    """One line of a turn's Checked section (`app.checked.proof.Row`)."""

    # "tests", "rounds", "waiting", "not_checked", "count" and "test_removed" (facts of a whole
    # suite that passed: fewer tests, more skipped, a test file removed), and others.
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
    # The row's code Fix it reads (`Reason`): "on_hold" on a "not_taken" row a look still holds,
    # "kinds" on the closing row or the "not_taken" row of a kind's check that still fails,
    # "undone", "left_alone" on the request's change put back, its tests left alone; None on any
    # other, one kept before codes, or a gone one (the fix ladder's, "removed").
    reason: Annotated[
        Reason | None, BeforeValidator(lambda one: _known(one, get_args(Reason), None))
    ] = None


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
    # "check": the gate's steps; "asked": run_checks' (an old fix ladder's pass reads as "check").
    kind: Annotated[
        Literal["check", "asked"], BeforeValidator(lambda one: _known(one, ("asked",), "check"))
    ]
    # How its tests came out; None: none ran.
    tests: Literal["passed", "failed"] | None
    looks: list[CheckedLook]
    # Why it went back ("tests fail", "1 blocking finding"); None: it did not, or for a test.
    why: str | None
    # "fix": a fix round; "ask": the ask for a test, which spends none; None: not sent back.
    sent: Literal["fix", "ask"] | None
    # The agents that fixed it: those its send-back had the Lead open.
    fixers: list[str]
