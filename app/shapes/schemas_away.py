"""The request and response shapes of ☾ Away: Go away, a job, its branch and what a job asks.
`AwayOut`, in `app.shapes.schemas`, carries the jobs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shapes.schemas_decisions import Decision


class AwayGoIn(BaseModel):
    """The user's Go away (☾ Away): the To-do tasks ticked, the panel's order of the list, the
    places kept out, the limits - none unless named: `until` (HH:MM) and `money` null - and
    `word`, the user's word for tonight, read by each job and by the night's judge."""

    task_ids: list[str] = Field(default=[], max_length=10)
    order: list[str] = Field(default=[], max_length=200)
    until: str | None = None  # HH:MM; null: no time limit
    money: float | None = Field(default=None, ge=0)  # null: no money limit
    kept_out: list[str] = Field(default=[], max_length=20)
    # "Your word for tonight": the user's own, read by each job and by the night's judge.
    word: str | None = Field(default=None, max_length=2000)


class AwayAsk(BaseModel):
    """What a waiting job's turn asks: `kind` the endpoint that answers it with yes or no
    (/api/{kind}/{id}/approve), or None - answered in its chat."""

    kind: Literal["commands", "file-changes", "web-requests", "agents"] | None
    id: str
    text: str


class AwayTried(BaseModel):
    """Something a job tried or changed in a place the user kept out (`AwayOut.tried` and
    `slipped`): `what` says what, and `task_id` is the To-do task of that job, None for none."""

    task_id: str | None
    what: str


class AwayBranchOut(BaseModel):
    """A job's branch as its turn left it (`away_branch.row`): its name, its commit and the
    branch it was made from, its commits and files since, KOLONİ's checks' verdict, origin's
    address (never its password) and what moved outside it meanwhile. `why` is what git said
    where it could not look at the branch; `gone` is true once git deleted it at its Take in or
    Discard."""

    name: str | None
    from_head: str | None = None
    tip: str | None
    into: str | None
    why: str | None = None
    commits: int | None
    files: int | None
    checks: Literal["green", "red", "not complete"] | None
    origin: str | None
    moved: list[str] = []
    gone: bool = False


class AwayJobOut(BaseModel):
    """A job of the card, and once started how it stands: next (not started), working, waits,
    done, failed or stopped (cut by the night's time, money or Stop all). `why` says why it
    waits, failed or stopped."""

    title: str
    line: str | None
    team: str | None
    recipe: str | None
    task_id: str | None = None
    conversation_id: str | None = None
    state: Literal["planned", "next", "working", "waits", "done", "failed", "stopped"] = "planned"
    why: str | None = None
    # The Scout's view, as on its task.
    assessment: str | None = None
    # Its work kept for the user's Take in: the kept copies, and the files in them.
    kept: list[str] = []
    files: list[str] = []
    # The count of tests its Take in also keeps, where a kept copy was held for a drop in its
    # tests (`proof_before.held_count`); None: none.
    keeps_count: int | None = None
    # The files of its work the user took into the project - or discarded, all of it.
    taken: list[str] = []
    discarded: list[str] = []
    # The files another done job of the night changed too: joined line by line at Take in.
    shared: list[str] = []
    # The files its copy changed in a place the user kept out: theirs to look at first.
    kept_out: list[str] = []
    asks: list[AwayAsk] = []
    # What its reviews last said, as far as its agents reported: "Reviewer: no findings".
    checks: list[str] = []
    # What it does right now, while it works: "Coder · editing a.py".
    now: str | None = None
    spent: float | None = None
    # How it works on the project - in a copy, on a branch, pushed in the morning too -
    # and why in a copy where git is there; its branch once its turn ended.
    mode: Literal["copy", "branch", "push"] | None = None
    mode_why: str | None = None
    branch: AwayBranchOut | None = None
    # Of a night that ended (`away_night`): when its turns of the night
    # began and ended (None: not known - one not started, or still open), what was decided for
    # the user in its chat that night, newest first, and what KOLONİ's checks did not do (None:
    # no record says; [] nothing).
    started_at: datetime | None = None
    ended_at: datetime | None = None
    decisions: list[Decision] = []
    not_checked: list[str] | None = None
