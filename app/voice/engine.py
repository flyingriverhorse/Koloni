"""KOLONİ's side of the speech models' process (`app.voice.worker`): started when something is to
be heard or read, ended after IDLE seconds without either and with KOLONİ, started again after a
crash. Its environment holds no secret (`command_env`)."""

import asyncio
import contextlib
import itertools
import json
import logging
import secrets
import subprocess
import sys
from pathlib import Path

from app.config import REPO_ROOT
from app.executors.host import SUSPENDED, ProcessCommand, _job_for, command_env
from app.voice.models import Models
from app.voice.worker import frame

log = logging.getLogger(__name__)

IDLE = 300.0
# The longest a frame is waited for: opening a model on a slow disk, the last words written down.
SECONDS = 90.0
# As many ends of the process in a row, with nothing heard between, are no accident.
ENDS = 3
STARTED_AGAIN = "The speech process ended and is started again: say that once more."


# Windows gives it the processor before agents' tests and builds, which run beside a talk: with the
# processor full, writing down took 1.0 s in place of 1.9 (at worst 1.1 for 2.8) and reading aloud
# 0.25 s for 0.45, 15 runs each (23 Dec 2026). Elsewhere raising it takes rights KOLONİ has not.
_ABOVE_NORMAL = 0x8000  # (ABOVE_NORMAL_PRIORITY_CLASS)


def started_with(platform: str = sys.platform) -> dict:
    """What it is started with by the system it is on: let run by `_job_for`, first in line."""
    if platform != "win32":
        return {"start_new_session": True}
    return {"creationflags": SUSPENDED.get("creationflags", 0) | _ABOVE_NORMAL}


class NotHere(Exception):
    """The part of the models it needs is not downloaded."""


class Taken(Exception):
    """Another page listens now."""


class Broken(Exception):
    """The speech process cannot do it; the message is for the user."""


class _Ended(Exception):
    """The process ended before it answered."""


class _Process:
    """One start of the process: frames asked of it by their id, and its answers."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process, self._command = process, ProcessCommand(process, _job_for(process))
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future[tuple[dict, bytes]]] = {}
        self.ended = False
        self.heard_by: str | None = None  # the listener it was told to begin for
        self._reader = asyncio.create_task(self._read(), name="voice-process")

    @property
    def busy(self) -> bool:
        """Whether an answer of it is waited for."""
        return bool(self._waiting)

    async def _read(self) -> None:
        out = self._process.stdout
        assert out is not None
        try:
            while line := await out.readline():
                head = json.loads(line)
                body = await out.readexactly(head.pop("bytes"))
                waits = self._waiting.pop(head.pop("id"), None)
                if waits is not None and not waits.done():
                    waits.set_result((head, body))
        except (ValueError, KeyError, asyncio.IncompleteReadError) as exc:
            log.warning("the speech process: %s", type(exc).__name__)
        finally:
            self.ended = True
            for waits in self._waiting.values():
                if not waits.done():
                    waits.set_exception(_Ended())
            self._waiting.clear()

    async def ask(self, head: dict, body: bytes = b"") -> tuple[dict, bytes]:
        """Its answer. Raises `_Ended`, and `Broken` with what it says went wrong."""
        if self.ended:
            raise _Ended
        pipe = self._process.stdin
        assert pipe is not None
        one = next(self._ids)
        waits = self._waiting[one] = asyncio.get_running_loop().create_future()
        try:
            pipe.write(frame({**head, "id": one}, body))
            await pipe.drain()
            answer, sound = await asyncio.wait_for(waits, SECONDS)
        except TimeoutError:
            await self.end()
            raise Broken(f"the speech process did not answer in {SECONDS:.0f} s") from None
        except (OSError, RuntimeError):  # (RuntimeError: its pipe is closed)
            raise _Ended from None
        finally:
            self._waiting.pop(one, None)
            if waits.done() and not waits.cancelled():
                waits.exception()  # (looked at: also where nobody waits any more)
        if error := answer.get("error"):
            if answer.get("hung"):
                await self.end()  # (the next listening starts another)
            raise Broken(error)
        return answer, sound

    async def end(self) -> None:
        """End it and what it started; it has let go of the models' files then."""
        await self._command.ended(10)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(asyncio.shield(self._reader), 10)


class Voice:
    """The speech models: their files (`models`), and what is heard and read with them. On the
    event loop. `command`: a test's stand-in for the process."""

    def __init__(self, runtime_root: Path, command: list[str] | None = None) -> None:
        self.models = Models(runtime_root / "voice")
        self.command = command or [sys.executable, "-m", "app.voice.worker"]
        self._process: _Process | None = None
        self._lock = asyncio.Lock()  # (one is started or ended at a time)
        self._listener: str | None = None
        self._ends = 0
        self._idle: asyncio.TimerHandle | None = None
        self._stopping: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        """Whether the process is at work."""
        return self._process is not None and not self._process.ended

    async def _running(self) -> _Process:
        async with self._lock:
            if self._process is None or self._process.ended:
                if self._process is not None:
                    await self._process.end()  # (it ended by itself: nothing of it is left)
                env = {**command_env(), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
                try:
                    process = await asyncio.create_subprocess_exec(
                        *self.command,
                        str(self.models.folder),
                        cwd=REPO_ROOT,
                        env=env,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        # (Never kept: a library may print what it heard.)
                        stderr=subprocess.DEVNULL,
                        limit=1 << 20,
                        **started_with(),
                    )
                except OSError as exc:
                    why = f"the speech process could not start: {exc.strerror or exc}"
                    raise Broken(why) from None
                self._process = _Process(process)
            return self._process

    async def _ask(self, process: _Process, head: dict, body: bytes = b"") -> tuple[dict, bytes]:
        try:
            return await process.ask(head, body)
        finally:
            self._rest()

    def _rest(self) -> None:
        """It is ended IDLE seconds from now, unless it is asked for something by then."""
        if self._idle is not None:
            self._idle.cancel()
        self._idle = asyncio.get_running_loop().call_later(IDLE, self._idled)

    def _idled(self) -> None:
        if self._process is not None and self._process.busy:
            self._rest()
        else:
            self._stopping = asyncio.create_task(self.stop(), name="voice-idle")

    async def stop(self) -> None:
        """End the process; the next thing to hear or read starts it again."""
        async with self._lock:
            await self._end()

    async def _end(self) -> None:
        process, self._process = self._process, None
        if self._idle is not None:
            self._idle.cancel()
            self._idle = None
        if process is not None:
            await process.end()

    async def remove(self, part: str) -> None:
        """Stop a part's download, or take the part off the disk: the process, which holds its
        files open, is ended, and none is started till they are gone. Without `listening` no page
        listens on. Raises OSError where a file is held all the same."""
        async with self._lock:
            if self.models.here(part):
                if part == "listening":
                    self._listener = None
                await self._end()
            await self.models.remove(part)

    async def close(self) -> None:
        """KOLONİ ends: so do the process and the downloads."""
        await self.models.close()
        await self.stop()

    async def listen(self) -> str:
        """A new listening, in place of any before it: its name, for `hear`. Raises `Taken` where
        another began meanwhile."""
        if not self.models.here("listening"):
            raise NotHere("listening")
        listener = secrets.token_hex(8)
        self._listener, self._ends = listener, 0
        with contextlib.suppress(_Ended):  # (`hear` starts it again, and says so)
            await self._begun(listener)
        return listener

    def _still(self, listener: str) -> None:
        """Raises where this listening is over: another began, or its model was removed (or
        KOLONİ started again) since."""
        if self._listener is None:
            raise Broken("this listening is over: press the button again")
        if listener != self._listener:
            raise Taken

    async def _begun(self, listener: str) -> _Process:
        """The process, told to begin for this listener."""
        process = await self._running()
        self._still(listener)  # (over, maybe, as it waited for the process)
        if process.heard_by != listener:
            await self._ask(process, {"do": "begin"})
            process.heard_by = listener
        return process

    async def hear(
        self, listener: str, sound: bytes, reading: bool, end: bool, **how: bool | float
    ) -> dict:
        """The listener's next piece of sound, and what came of it since the last
        (`Ear.take`; `how`: the rest of `Ear.feed`). Raises `Taken` where another listens now."""
        self._still(listener)
        try:
            process = await self._begun(listener)
            asked = {"do": "hear", "reading": reading, "end": end, **how}
            answer, _ = await self._ask(process, asked, sound)
        except _Ended:
            self._still(listener)
            self._ends += 1
            if self._ends >= ENDS:
                raise Broken("the speech process keeps ending") from None
            answer = {"state": "quiet", "partial": "", "said": [], "cut": False}
            return {**answer, "holds": False, "open": False, "note": STARTED_AGAIN}
        if answer["said"]:
            self._ends = 0
        return answer

    async def say(self, text: str, voice: int, rate: float) -> bytes:
        """`text` read aloud, as WAV."""
        if not self.models.here("reading"):
            raise NotHere("reading")
        asked = {"do": "say", "text": text, "voice": voice, "rate": rate}
        for again in (False, True):
            try:
                return (await self._ask(await self._running(), asked))[1]
            except _Ended:
                if again:
                    raise Broken("the speech process ended as it read") from None
        raise AssertionError("unreachable")
