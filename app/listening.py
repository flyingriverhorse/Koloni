"""The event loop KOLONİ serves on under Windows, where one broken connection does not end the
listening."""

import asyncio
import logging
import socket
import sys

if sys.platform == "win32":

    class Accepting(asyncio.IocpProactor):
        """asyncio's own, but for an accept that fails: its loop closes the LISTENING socket on
        any (`BaseProactorEventLoop._start_serving`), and a client that connected and reset is
        one (WinError 64) - the process lived on and nobody could reach it."""

        def accept(self, listener: socket.socket) -> asyncio.Future:
            return asyncio.ensure_future(self._accepted(listener))

        async def _accepted(self, listener: socket.socket) -> tuple[socket.socket, object]:
            """The next connection. One that broke as it was taken is passed over: each failure
            takes one off the queue. An accept that cannot even be asked for is the listener's
            own fault, and is raised: the loop says so and closes it (`closing_server` ends)."""
            while True:
                # shortcut: a passing lack of sockets or memory raises here too and ends KOLONİ
                # (not measured); try again after a pause if that is ever seen.
                asked = super().accept(listener)
                try:
                    return await asked
                except OSError:
                    # shortcut: any error, measured for two: 64 (the client reset) and 995 (the
                    # listener's handle closed: the next one asked for raises); name them if
                    # another is ever seen that takes nothing off the queue.
                    continue

    def _said(loop: asyncio.AbstractEventLoop, context: dict) -> None:
        """What the loop says of an error nobody caught: as asyncio does, but a passed-over accept.
        asyncio's own inner task of it fails too, and each looked like a crash in the log."""
        task, error = context.get("future"), context.get("exception")
        name = getattr(task.get_coro(), "__name__", "") if isinstance(task, asyncio.Task) else ""
        if name == "accept_coro" and isinstance(error, OSError):
            logging.getLogger(__name__).debug("a connection broke as it was accepted: %s", error)
        else:
            loop.default_exception_handler(context)

    def serving_loop() -> asyncio.AbstractEventLoop:
        """A new loop for the server (uvicorn's `loop` option names this function). Every other
        listener opened on it - an agent's tools' door - goes on as the page's does."""
        loop = asyncio.ProactorEventLoop(Accepting())
        loop.set_exception_handler(_said)
        return loop
