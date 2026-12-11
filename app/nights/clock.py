"""The app's own clock: every few seconds each night that runs while its user is away is looked
at.

A look is handed the time (`Clock.look(moment)`): the app's own loop reads it every few seconds
(`Clock.run_forever`), and tests hand it directly (`Clock.tick`, from another thread). Everything
that touches the runner or the event bus happens on the app's event loop, whichever thread asks.
(The day's summary at a set hour, `day_notes`, is gone since 0.1.14.)
"""

import asyncio
import contextlib
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select

from app.agent import announce
from app.db.models import AwayRun, now
from app.nights import away

TICK_SECONDS = 5.0


class Clock:
    """The app's clock: the nights while the user is away."""

    def __init__(self, session_factory, bus, runner):
        self._factory = session_factory
        self.bus = bus
        self.runner = runner
        self._loop: asyncio.AbstractEventLoop | None = None

    # --- the app's loop -----------------------------------------------------------------

    def attach(self, loop: asyncio.AbstractEventLoop | None) -> None:
        """Give the clock the app's event loop (None: the app is not running)."""
        self._loop = loop

    def _on_loop(self, work: Callable):
        """Do `work` on the app's event loop and return what it returns: at once when called
        there, and from any other thread by handing it over and waiting (at most 60 seconds).
        RuntimeError where no loop is attached: the app is not running."""
        if self._loop is None:
            raise RuntimeError("the app is not running: no turn can be started")
        try:
            here = asyncio.get_running_loop()
        except RuntimeError:
            here = None
        if here is self._loop:
            return work()

        async def call():
            return work()

        return asyncio.run_coroutine_threadsafe(call(), self._loop).result(60)

    async def run_forever(self) -> None:
        """Look at the clock every `TICK_SECONDS`, for as long as the app runs: the nights; a look
        that fails waits for the next."""
        while True:
            await asyncio.sleep(TICK_SECONDS)
            # One look that failed (the database busy, say) is not the last look.
            with contextlib.suppress(Exception):
                await self.look(now())

    def _nights(self, moment: datetime) -> None:
        """Look at each night that runs while its user is away: past its time it stops, a job
        that has worked too long is cut, and with no job at work the next one starts
        (`away.go_on`). Where that changed anything, the project's To-do list is announced."""
        with self._factory() as session:
            for project_id in session.scalars(
                select(AwayRun.project_id).where(AwayRun.status == "running")
            ).all():
                if away.go_on(session, project_id, self.runner, moment):
                    announce(self._factory, self.bus, project_id, "backlog.changed")

    async def look(self, moment: datetime) -> None:
        """One look at the nights, on the app's loop."""
        self._tick(moment)

    def tick(self, moment: datetime) -> None:
        """`look` from another thread (a test)."""
        self._on_loop(lambda: self._tick(moment))

    def _tick(self, moment: datetime) -> None:
        """One look at the nights; one that fails is dropped."""
        with contextlib.suppress(Exception):  # (the next look tries again)
            self._nights(moment)
