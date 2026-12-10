"""A Take in or "Merge into" card closed from elsewhere while its own wait still stands: one copy
can have two cards at once (its agent went on after its first card - `message_agent` - and its
later turn asked again), and the copy's end (`_drop_copy`: the other card decided, the call of
that later turn given up on, a Stop) closes both. Each wait is ended (`Closed`) and its opener
told what became of the work (`_into_project`). Live 10 Dec 2026: a CLI Lead's spawn_agent
waited 25 minutes on a card no longer there, its turn `waiting_approval` with nothing to
answer."""

import asyncio
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.merge import _check_is_over
from app.db.models import Merge, now

# What became of it, by the status of the agent's card decided since this one was made.
WENT = {
    "applied": "its work went in by another card of {name}'s (merged, or sent as a pull request)",
    "rejected": "the user turned down another card of {name}'s: nothing of it went in",
}
# (None decided: Stop, a call given up on, the turn's end - nothing taken. git keeps a branch with
# work not merged; one holding a secret given this turn is deleted, said in the chat: `_said_gone`.)
LEFT = "nothing of it was taken in"
ON_BRANCH = "; its branch {branch} stays with its commits, unless it held a secret given this turn"


class Closed(Exception):
    """A card's wait ended by its copy's end, not by a word on it: `became` is the status of the
    agent's card decided since (`WENT`), or None."""

    def __init__(self, became: str | None) -> None:
        super().__init__(became)
        self.became = became

    def told(self, name: str, branch: str | None) -> str:
        """What the card's opener is told of it."""
        went = WENT.get(self.became or "")
        why = went.format(name=name) if went else LEFT
        kept = ON_BRANCH.format(branch=branch) if branch and not went else ""
        return f"{name}'s card was closed without a word on it: {why}{kept}."


def close(
    waits: dict[str, asyncio.Future[str]], session: Session, cards: Sequence[Merge], owner: str
) -> None:
    """`owner`'s cards still pending as its copy ends (`_drop_copy`) are "discarded", and the wait
    of each that still stands is ended with `Closed`."""
    for merge in cards:
        merge.status, merge.decided_at = "discarded", now()
        _check_is_over(merge)
    waiting = [one for one in cards if (wait := waits.get(one.id)) and not wait.done()]
    if not waiting:
        return
    became = session.scalar(
        select(Merge.status)
        .where(
            Merge.agent_id == owner,
            Merge.status.in_(WENT),
            Merge.decided_at >= min(one.created_at for one in cards),
        )
        .order_by(Merge.decided_at.desc())
        .limit(1)
    )
    for one in waiting:
        waits[one.id].set_exception(Closed(became))
