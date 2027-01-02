"""What is left of a plan, asked again where something is about to go by it (K291, K497): before an
agent is opened on a plan last read a while ago, and when a model is refused for its plan's limit.
No model is called for it."""

import asyncio
import time
from weakref import WeakKeyDictionary

from app.db.models import Provider
from app.llm.limits import AFTER_RESET, AUTO_EVERY, Limits, account, at_limit

# The longest one question is waited for, by all who wait for it together: Codex answers in about a
# second. Past this, what was read before holds, and the answer is kept when it comes.
FRESH_SECONDS = 5.0
_until: WeakKeyDictionary[asyncio.Future, float] = WeakKeyDictionary()


async def fresh(limits: Limits, provider: Provider, now: bool = False) -> bool:
    """A plan read again (`Limits.refresh`) where its last reading is older than AUTO_EVERY, or
    `now`. Whether it was asked and has answered: if not, or if it could not say, what was read
    before holds."""
    if not now and limits.read_ago(account(provider)) < AUTO_EVERY:
        return False
    if (reading := limits.refresh(provider, now)) is None:
        return False
    left = _until.setdefault(reading, time.monotonic() + FRESH_SECONDS) - time.monotonic()
    # (Not cancelled by the wait's end: whoever else waits for it has it still.)
    return bool((await asyncio.wait({reading}, timeout=max(left, 0)))[0])


async def met(limits: Limits, provider: Provider) -> None:
    """A model of it was refused for its plan's limit: read again, so that its reset, the next pick
    and the page go by what is so now - not where that said it in the last minute (several agents at
    once meet one limit)."""
    just = limits.read_ago(account(provider)) < AFTER_RESET
    if not (just and at_limit(limits.last(provider))):
        await fresh(limits, provider, now=True)
