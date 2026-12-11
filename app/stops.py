"""Work run to its end however many Stops (cancels) come meanwhile: an agent's work that must not
be cut short half-way (`app.agent`), and the clean-up of a CLI started for one ask (`app.llm`)."""

import asyncio
from collections.abc import Awaitable, Iterable


async def _through_stops(task: asyncio.Future) -> bool:
    """Wait for `task` to end, however many Stops cancel the waiter meanwhile - never raising
    what it raised. The result is whether a Stop came: the waiter's cancel is taken back, for
    its caller to end as stopped."""
    stopped = False
    while not task.done():
        try:
            await asyncio.wait({task})
        except asyncio.CancelledError:
            stopped = True
            if (me := asyncio.current_task()) is not None:
                me.uncancel()
    return stopped


async def _through_all_stops(tasks: Iterable[asyncio.Future]) -> None:
    """`_through_stops` for each of `tasks`, one after another."""
    for task in tasks:
        await _through_stops(task)


async def to_its_end[T](work: Awaitable[T]) -> T:
    """`work` awaited to its end: a Stop that comes meanwhile does not cut it short, and lands
    at the next wait after it - as it did when the work held the event loop."""
    job = asyncio.ensure_future(work)
    if await _through_stops(job) and (me := asyncio.current_task()) is not None:
        me.cancel()
    return job.result()
