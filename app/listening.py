"""The event loop KOLONİ serves on under Windows, where one broken connection does not end the
listening."""

import asyncio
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

    def serving_loop() -> asyncio.AbstractEventLoop:
        """A new loop for the server (uvicorn's `loop` option names this function). Every other
        listener opened on it - an agent's tools' door - goes on as the page's does."""
        return asyncio.ProactorEventLoop(Accepting())
