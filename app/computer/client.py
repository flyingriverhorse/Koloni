"""KOLONİ's side of the helper process that uses the computer (`worker`): started at the first call,
one call at a time, started anew by the call after one it ended in."""

import asyncio
import base64
import contextlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from app.computer import base
from app.executors.host import command_env

# The helper says it is there at least this often while it waits for the user to pause; one silent
# for longer hangs (a window that does not answer) and is ended.
SILENT = 60.0
LINE_MOST = 2**26  # one line holds a whole picture
ENDED = "KOLONİ's computer helper ended while it did this: look again, then go on from what you see"


def command() -> list[str]:
    """What starts the helper."""
    fake = os.environ.get(base.FAKE)
    return [sys.executable, fake] if fake else [sys.executable, "-m", "app.computer.worker"]


class Computer:
    """The helper and the calls to it. `hears`: what it says between its answers
    (`base.Backend.show`: the user's Stop, that it waits for them). `port`: KOLONİ's own, whose
    page no agent uses (`base.never`)."""

    def __init__(self, hears: Callable[[dict], None], port: int):
        self.hears, self.port = hears, port
        self._process: asyncio.subprocess.Process | None = None
        self._reader: asyncio.Task | None = None
        self._one = asyncio.Lock()
        self._answer: asyncio.Future | None = None
        self._count = 0
        self._heard = 0.0

    async def _start(self) -> asyncio.subprocess.Process:
        # (In no job of KOLONİ's: a program it opens would end with it. It ends by itself as its
        # stdin does, so with KOLONİ too, however that ends.)
        hidden = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            self._process = process = await asyncio.create_subprocess_exec(
                *command(),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=Path(__file__).resolve().parents[2],
                env=command_env(),
                creationflags=hidden,
                limit=LINE_MOST,
            )
        except OSError as exc:
            raise base.ComputerError(
                f"KOLONİ's computer helper could not start: {exc.strerror or exc}"
            ) from None
        self._reader = asyncio.create_task(self._read(process))
        return process

    async def _read(self, process: asyncio.subprocess.Process) -> None:
        assert process.stdout is not None
        with contextlib.suppress(ValueError, OSError):  # (a line that is none of its own ends it)
            while line := await process.stdout.readline():
                said = json.loads(line)
                self._heard = time.monotonic()
                if "event" in said:
                    self.hears(said)
                elif said.get("id") == self._count:
                    self._answered(said)
        if self._process is process:  # (not one a later call has started)
            self._process = None
            self._answered({"error": ENDED})
        await self._end(process)

    def _answered(self, said: dict) -> None:
        if self._answer is not None and not self._answer.done():
            self._answer.set_result(said)

    async def call(self, op: str, **args) -> dict:
        """One call's answer; ComputerError with why it could not be done. Cancelled, the call is
        stopped in the helper, and waited for: its keys are up before anything else is done."""
        async with self._one:
            process = self._process or await self._start()
            self._count += 1
            self._answer = answer = asyncio.get_running_loop().create_future()
            self._heard = time.monotonic()
            try:
                await self._send(
                    process, {"id": self._count, "op": op, "args": args, "port": self.port}
                )
                while not answer.done():
                    await asyncio.wait({answer}, timeout=SILENT / 10)
                    if not answer.done() and time.monotonic() - self._heard > SILENT:
                        await self._end(process)
                        raise base.ComputerError(
                            f"it did not answer for {SILENT:.0f} s and was stopped: the window may "
                            "hang. Look at the windows again before you go on"
                        )
            except asyncio.CancelledError:  # (a Stop: its keys are let go before anything else)
                await self._send(process, {"op": "stop"})
                await asyncio.wait({answer}, timeout=5)
                if not answer.done():
                    await self._end(process)
                raise
            said = answer.result()
        if "error" in said:
            raise base.ComputerError(said["error"], said.get("seen") or "")
        return said["ok"]

    @staticmethod
    async def _send(process: asyncio.subprocess.Process, line: dict) -> None:
        assert process.stdin is not None
        with contextlib.suppress(OSError):  # (it ended: `_read` answers for it)
            process.stdin.write(json.dumps(line).encode() + b"\n")
            await process.stdin.drain()

    @staticmethod
    async def _end(process: asyncio.subprocess.Process) -> None:
        """Its stdin closed, it lets go of its keys and ends by itself; one that does not is
        ended."""
        if process.returncode is not None:
            return
        if process.stdin is not None:
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), 3)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()

    async def close(self) -> None:
        """KOLONİ closes, or nobody uses the computer any more."""
        if self._process is not None:
            await self._end(self._process)
        if self._reader is not None:
            await asyncio.wait({self._reader}, timeout=3)


def picture(said: dict) -> bytes:
    """A look's picture, as its file."""
    return base64.b64decode(said["png"])
