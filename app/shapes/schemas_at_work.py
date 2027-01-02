"""What the user says to a turn and its agents while they work: a message (`MessageIn`, with
what is asked of its spoken answer), a word to one agent (`TellIn`) and "Go on" (`GoOnIn`)."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

from app.shapes.schemas import MessageOut, PermissionMode, RunOut

INT = {"type": "integer"}
# The longest message that is taken as a question's answer: what its card takes (`AnswerIn`).
ANSWER_MOST = 4000


class SpokenIn(BaseModel):
    """What a message asks of the Orchestrator's answer when the user listens to it: the
    line to say aloud, in the user's own `style` where they gave one. Unknown fields are
    refused."""

    model_config = ConfigDict(extra="forbid")
    # How the user wants it said, in their own words.
    style: str = Field("", max_length=300)


class BestWish(BaseModel):
    """The user's wish for the best way (`/best`): the Orchestrator picks the role
    and the models, and how many unless `most` - the user's own number, never changed by it.
    Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")
    most: int | None = Field(None, ge=2, le=5, strict=True)


# Pixels of the Canvas, no further than it goes (`canvas.FARTHEST`); no NaN, no infinity.
Pixels = Annotated[float, Field(ge=-1_000_000, le=1_000_000, allow_inf_nan=False)]


class DrawnBox(BaseModel):
    """A thing of the chat's Canvas that is sent with a message: which one, and where it stands as
    the page draws it. What it says is on the server's record. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(max_length=40)
    at: tuple[Pixels, Pixels]
    size: tuple[Annotated[Pixels, Field(ge=0)], Annotated[Pixels, Field(ge=0)]]


class MessageIn(BaseModel):
    """A message the user sends to a chat: its `content` (empty only with attachments) and,
    optionally, a spoken answer, the topic it goes on in, attachments, whether to send it
    into the turn at work (`now`), and the user's wish for the best way (`best`)."""

    content: str
    # Asked for: the lead ends its answer with a line to say aloud, taken off into `spoken`.
    spoken: SpokenIn | None = None
    # Which piece of work the message goes on with: a topic of this conversation by its
    # id, or a new one. With neither, the topic the user was last in.
    topic_id: str | None = None
    new_topic: bool = False
    # The user's word to start it though KOLONİ is over this month's budget.
    over_budget: bool = False
    # The files added to it, by id: this conversation's, not sent before.
    attachments: list[str] = Field(default=[], max_length=10)  # attachments.MAX_FILES
    # Send now: into the turn at work, its Orchestrator reads it in it - the
    # user's own word, from the app's own page; where that turn takes none, queued, with why.
    now: bool = False
    # The level the page's box showed as Send was pressed: a chat above it takes nothing (409).
    shown_level: PermissionMode | None = None
    # The app's own page only (it fans out agent runs): the turn's Orchestrator opens ways.
    best: BestWish | None = None
    # Where the page wrote `content` around the user's words (Fix it): those words alone, "" for
    # none - the request the fix rounds read (`Message.typed`); from no page, read as none.
    typed: str | None = Field(None, max_length=20_000)
    # What of the user's words was pasted, dropped or put in by the page, as the page marked it:
    # [start, end] code-point offsets into `typed` where it is sent, else into `content`. Read by
    # hand (`push_ask.ranges`): a value it cannot take makes the whole message pasted, never a 422
    # that loses the message; with none, the message is not marked - also all pasted for a push.
    pasted: Annotated[
        Any, WithJsonSchema({"type": "array", "items": {"type": "array", "items": INT}})
    ] = None
    # The user said it aloud and a speech model wrote it down (Talk): marked on the message, and
    # said to the Orchestrator.
    by_voice: bool = False
    # ...before anything of an answer to what they said last was read to them: this answer is
    # to cover both.
    goes_on: bool = False
    # Sent from the Canvas ("Do this"): what was drawn, which KOLONİ writes the message from;
    # `content` is then only what the user typed beside it, "" for nothing (`app.canvas_sent`).
    drawing: list[DrawnBox] | None = Field(None, max_length=200)  # canvas.MOST_THINGS


class PostMessageOut(BaseModel):
    """What posting a message gives back: the stored `message` and the `run` it started or joined -
    `message` None where the words answered the Orchestrator's question of that run -, and
    `queued_why`, the reason a message sent now was queued instead (None if it was not)."""

    message: MessageOut | None
    run: RunOut
    # Why a message sent now waits in the queue instead (`AtWorkMixin.takes_word`).
    queued_why: str | None = None


class TellIn(BaseModel):
    """The user's own word to an agent while it works: `words`, or with `to_lead` to the
    Orchestrator about that agent. Unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")
    words: str = Field(min_length=1, max_length=4000)
    # To the Orchestrator instead, about the agent - one whose CLI hears nothing while it
    # works (an agy that only reads).
    to_lead: bool = False


class GoOnModel(BaseModel):
    """A model that can take up work a plan's limit cut short; `model` None: the CLI's default."""

    provider_id: str
    provider: str
    model: str | None


class GoOnOut(BaseModel):
    """What can take up the chat's newest answer, which its Orchestrator's plan cut short: the model
    it has (`same`; still full, it is waited for), and others with room that cost nothing by what
    they write - the `first` of the user's "Strongest", or where none is ranked a CLI's default -,
    and `more`."""

    same: bool
    first: GoOnModel | None
    more: list[GoOnModel]


class StepsAfterOut(BaseModel):
    """What goes on by itself once the user puts a waiting card's work in
    (`PlanWaitMixin.steps_after`): "rest", what is left of the Orchestrator's list of steps;
    "if_left", what it finds left, as it made no list; None: nothing does. And how many other cards
    of that work have to be put in too."""

    goes_on: Literal["rest", "if_left"] | None
    others: int


class GoOnIn(BaseModel):
    """The user's "Go on": on that model, or with none named on the one the chat has."""

    model_config = ConfigDict(extra="forbid")
    provider_id: str | None = None
    model: str | None = None
    # The level the page's box showed (`MessageIn.shown_level`).
    shown_level: PermissionMode | None = None


class RunSpentOut(BaseModel):
    """What a turn cost so far at the user's prices - its agents and KOLONİ's own requests for it
    (`GET /api/runs/{id}/spent`). `spent` is None where nothing of it is priced (a CLI's, a
    model with no price); `at_least` is true where a part of it is not priced."""

    spent: float | None
    currency: str | None
    at_least: bool
