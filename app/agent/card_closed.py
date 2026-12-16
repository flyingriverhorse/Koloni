"""A card's waits and its closing as its copy ends (`close`, `kept`): one copy could have two
cards, and the copy's end ended every wait on them (`Closed`). Since K3b-2 no card is waited on -
a turn's work waits on a kept card, decided by the user's click or take_in (`decide_kept`) - so
what is left here closes the older "pending" cards a copy still has as it ends or is kept. A
branch's card merges only the tip it showed (`MOVED`): an older card's yes once merged the newer
card's commits too, unseen (review, 11 Dec 2026)."""

import asyncio
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.merge import _check_is_over
from app.db.models import Merge, now

if TYPE_CHECKING:
    pass

# What became of it, by the status of the agent's card decided since this one was made.
WENT = {
    "applied": "its work went in by another card of {name}'s (merged, or sent as a pull request)",
    "rejected": "the user turned down another card of {name}'s: nothing of it went in",
    # (its copy kept: `_keep_copy`, `kept_on_record`)
    "interrupted": (
        "its work is kept on a card for the user to take in or discard; this card took nothing in"
    ),
}
# A yes or a no on a branch's card whose branch is no longer at the tip the card showed (`moved`).
MOVED = (
    "{branch} moved since this card was shown ({old} → {new}): nothing was merged or discarded - "
    "look again at what it holds now"
)


class Closed(Exception):
    """A card's wait ended by its copy's end, not by a word on it: `became` is the status of the
    agent's card decided since (`WENT`), or None."""

    def __init__(self, became: str | None) -> None:
        super().__init__(became)
        self.became = became


def _discard(merge: Merge) -> None:
    merge.status, merge.decided_at = "discarded", now()
    _check_is_over(merge)


def _became(session: Session, owner: str, since: datetime) -> str | None:
    """The status of `owner`'s card decided last since `since` that says what became of its work."""
    return session.scalar(
        select(Merge.status)
        .where(Merge.agent_id == owner, Merge.status.in_(WENT), Merge.decided_at >= since)
        .order_by(Merge.decided_at.desc())
        .limit(1)
    )


def _waiting(waits: dict[str, asyncio.Future[str]], session: Session, owner: str) -> list[Merge]:
    """`owner`'s cards whose wait still stands."""
    standing = [key for key, wait in waits.items() if not wait.done()]
    if not standing:
        return []
    return list(
        session.scalars(select(Merge).where(Merge.agent_id == owner, Merge.id.in_(standing)))
    )


def close(
    waits: dict[str, asyncio.Future[str]],
    session: Session,
    cards: Sequence[Merge],
    owner: str,
    became: str | None = None,
) -> None:
    """`owner`'s copy ends: its `cards` still pending are "discarded" - not one with a word on it
    whose wait has not woken yet, that is its own (`word`) - and every wait still standing on a card
    of `owner`'s is ended with `Closed`, a card closed by a word on the other (`decide`) too.
    `became`: what became of the copy, else the card decided since (`WENT`)."""
    for merge in cards:
        if not ((wait := waits.get(merge.id)) and wait.done()):
            _discard(merge)
    waiting = _waiting(waits, session, owner)
    if not waiting:
        return
    became = became or _became(session, owner, min(one.created_at for one in waiting))
    for one in waiting:
        waits[one.id].set_exception(Closed(became))


def kept(
    waits: dict[str, asyncio.Future[str]], session: Session, owner: str, merge: Merge | None
) -> list[Merge]:
    """`owner`'s copy kept on a card (`_keep_copy`; `merge`: that card, `kept_on_record`): its other
    cards still pending are closed, and every wait on them and on it ended (`close`) - committed.
    The cards to show again."""
    others = session.scalars(
        select(Merge).where(Merge.agent_id == owner, Merge.status == "pending")
    ).all()
    close(waits, session, others, owner, "interrupted")
    session.commit()
    return [one for one in (merge, *others) if one is not None]
