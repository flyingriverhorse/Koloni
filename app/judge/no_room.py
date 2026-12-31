"""Full auto's judge where its provider refuses it for want of room (0.1.13; the owner's word of
10 Dec 2026). The judge is always asked - no reading of a window or of the month's budget skips
it. Only where the provider refuses KOLONİ's OWN judge request for room (`refused_for_room`: the
client's own class of that answer) is the next judge tried (`chain`), and a short memory of the
refusal (`Refusals`) spares the next commands a request that would fail. Where every judge in the
chain was refused so, the line is done as with Full auto's judge off (`RiskJudgeMixin._as_off`).
This is its pure part; the gate is `RiskJudgeMixin._judge_chain`."""

import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from app.llm.limits import classify
from app.llm.model_client import ModelUnavailable

if TYPE_CHECKING:
    from app.teams.team import Entry

# What a refusal for want of room is, as `classify` reads the provider's own answer: its own
# event, an HTTP status, the start of a CLI's own error line - never words further in (a model's).
ROOM = frozenset({"rate_limited", "credits_exhausted"})
# How long a refusal is remembered: to the reset the refusal itself names, never longer than CAP;
# PLAIN where it names none. In memory only: a restart forgets it.
CAP = timedelta(minutes=10)
PLAIN = timedelta(minutes=2)
# The judges tried after the one picked: at most this many, each on another provider, of the Fast
# tier alone (a model the user also gave the Strongest tier never: no dearer model is asked).
MORE = 2
FAST, STRONGEST = "fast", "strongest"
# The most a judge's second try waits for its provider's throttle (`model_client.SHORT_WAIT`).
MOST_WAIT = 10.0
_HTTP = re.compile(r"model server returned (\d{3})")  # (`model_client._describe`'s own words)
# A 429 that is of this request's size: OpenAI's "Request too large for <model> on tokens per min
# (TPM): Limit …, Requested …" (as its users report it; not measured here).
_TOO_LARGE = re.compile(r"model server returned 429: request too large\b")


def refused_for_room(exc: BaseException) -> tuple[bool, datetime | None]:
    """Whether a failure of the judge's own request is its provider's refusal for want of room,
    and the reset it names (None: none). Anything else - a timeout, an error, a refusal of
    another kind - is no such refusal. A model server's answer is a rate limit only by its own
    status, 429 (`classify` also takes a limit's words at the start of any status's message): an
    answer of another status that only words it is none - out of credits is said in words, at
    any status. A CLI's failure is one only by its own class, set where its client raised it
    (`exc.failure`: its limit event, its own error field, the first line of its complaint) - never
    `classify`'s reading of the cut message, whose last lines may be anybody's words."""
    if not isinstance(exc, ModelUnavailable) or exc.retry_in is not None:
        return False, None  # (one to ask again in a moment: a throttle, `brief` - no want of room)
    failure, resets = classify(exc)
    status = _HTTP.match(str(exc).lower())
    # shortcut: only a CLI's measured wording is classed where it raises (Qoder's "You've reached
    # your credit usage limit", a live run of 25 Oct: `model_cli._first_line_room`); refusal wording
    # of Codex's error event, Copilot's result and agy's exit line not measured: a words-only
    # refusal there is the card. Class each site's first line once its wording is measured.
    if not exc.failure and not status:
        return False, None  # (a CLI's own words count only as its client classed them as it raised)
    if failure == "rate_limited" and not exc.failure and status and status[1] != "429":
        return False, None
    return failure in ROOM, resets


def too_large(exc: BaseException) -> bool:
    """Whether the provider refused this very request for its size: a shorter one may fit."""
    return isinstance(exc, ModelUnavailable) and bool(_TOO_LARGE.match(str(exc).lower()))


class Refusals:
    """Which providers refused the judge for want of room, until when - written only by such a
    refusal of KOLONİ's own judge request (`noted`), forgotten at its time or at the first answer
    that provider gives the judge (`answered`)."""

    def __init__(self) -> None:
        self._until: dict[str, datetime] = {}

    def noted(self, provider_id: str, resets: datetime | None, now: datetime) -> None:
        """A refusal for want of room now: remembered to `resets`, at most CAP from now - PLAIN
        where it names no reset (one already past: not at all)."""
        if resets is not None and resets.tzinfo is None:
            resets = resets.replace(tzinfo=UTC)  # (as a database gives it back: UTC)
        self._until[provider_id] = now + PLAIN if resets is None else min(resets, now + CAP)

    def holds(self, provider_id: str, now: datetime) -> bool:
        """Whether a refusal of `provider_id`'s is remembered now."""
        until = self._until.get(provider_id)
        if until is not None and until <= now:
            del self._until[provider_id]
            return False
        return until is not None

    def answered(self, provider_id: str) -> None:
        """The provider answered the judge: no refusal of its is remembered."""
        self._until.pop(provider_id, None)


def chain(
    picked: "tuple[Entry, str]", choices: "list[tuple[Entry, str, str]]"
) -> "list[tuple[Entry, str]]":
    """The judges to try, in order: `picked` (`judge_pick`'s: the user's Judge model, else the
    Fast tier's first), then of `choices` (`judge_choices`: (entry, model, tier), every one open
    to agents now) at most MORE of the Fast tier, each on a provider not tried yet - never a model
    the user gave the Strongest tier too."""
    dear = {(entry.provider_id, model) for entry, model, tier in choices if tier == STRONGEST}
    found, providers = [picked], {picked[0].provider_id}
    for entry, model, tier in choices:
        if len(found) > MORE:
            break
        mine = tier == FAST and (entry.provider_id, model) not in dear
        if mine and entry.provider_id not in providers:
            found.append((entry, model))
            providers.add(entry.provider_id)
    return found


# A command run where Full auto's judge could not look (0.2.1, its record "unasked": no model, no
# room on any judge's provider, the work past its token limit, a late, unreadable or failed answer,
# KOLONİ's own look failing) - its record's `why`; and where every judge was refused for room, why.
UNLOOKED = "KOLONİ's judge could not look ({why}): it ran on the agent's own reading"
NO_ROOM_WHY = "{names}: no room"
# The answer's one line in the chat of such commands (`JudgeRoomMixin._unasked_said`), and Decided
# for you's one row of them (`decisions._unasked`).
UNASKED_SAID = (
    "KOLONİ's judge could not look {span} ({whys}): {count} ran on the agent's own reading."
)


def unlooked_why(record: dict) -> str:
    """Why the judge could not look at an "unasked" command, from its record: `unjudged` - or, a
    record of before it (every judge refused for room), its providers (`names`)."""
    return str(
        record.get("unjudged") or NO_ROOM_WHY.format(names=", ".join(record.get("names") or []))
    )


def unasked_said(times: list[datetime], whys: list[str], count: int) -> str:
    """`UNASKED_SAID` of an answer's commands run where the judge could not look: from the first to
    the last (this machine's clock), why it could not (each once), how many."""
    first, last = (one.astimezone().strftime("%H:%M") for one in (min(times), max(times)))
    span = first if first == last else f"{first}-{last}"
    count_said = "1 command" if count == 1 else f"{count} commands"
    return UNASKED_SAID.format(span=span, whys="; ".join(dict.fromkeys(whys)), count=count_said)
