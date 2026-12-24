"""KOLONİ's side of the speech models' process (`app.voice.worker`): started when something is to
be heard or read, ended after IDLE seconds without either and with KOLONİ, started again after a
crash. Its environment holds no secret (`command_env`)."""

import asyncio
import contextlib
import itertools
import json
import logging
import platform
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Literal, get_args

from app.config import REPO_ROOT
from app.executors.host import SUSPENDED, ProcessCommand, _job_for, command_env
from app.voice import graphics, models
from app.voice.models import Models
from app.voice.worker import frame

log = logging.getLogger(__name__)

IDLE = 300.0
# The longest a frame is waited for: opening a model on a slow disk, the last words written down.
SECONDS = 90.0
# As many ends of the process in a row, with nothing heard between, are no accident.
ENDS = 3
STARTED_AGAIN = "The speech process ended and is started again: say that once more."
# What writes down what is said: "auto", the graphics card where `graphics.automatic` and its part
# is here, else the processor.
Writer = Literal["auto", "card", "processor"]
CRASHED = "the speech process ended while the graphics card was at work"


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
    """The process ended before it answered, or with words in it that were not said yet.
    `closed`: KOLONİ ended it (`Voice._end`)."""

    def __init__(self, closed: bool) -> None:
        self.closed = closed


class _Process:
    """One start of the process: frames asked of it by their id, and its answers."""

    def __init__(self, process: asyncio.subprocess.Process, card: bool) -> None:
        self._process, self._command = process, ProcessCommand(process, _job_for(process))
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future[tuple[dict, bytes]]] = {}
        self.ended = self.closed = False  # (`closed`: as `_Ended`'s)
        self.card, self.listens = card, False  # it writes down with the card, once it `listens`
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
                    waits.set_exception(_Ended(self.closed))
            self._waiting.clear()

    async def ask(self, head: dict, body: bytes = b"") -> tuple[dict, bytes]:
        """Its answer. Raises `_Ended`, and `Broken` with what it says went wrong."""
        if self.ended:
            raise _Ended(self.closed)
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
            raise _Ended(self.closed) from None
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
        # The process that holds what the listener is saying, not said as a whole yet; and whether
        # the beginning of it was lost with a process (`Ear.missed`).
        self._unsaid: _Process | None = None
        self._missed = False
        self._ends = 0
        self._idle: asyncio.TimerHandle | None = None
        self._stopping: asyncio.Task | None = None
        # Beside the models: it is this computer's choice, for every browser, and in no backup.
        self._kept = self.models.folder / "writer"
        self.writer = self._read_writer()
        self._card = ""  # the name of the card that writes, once it is open
        self._why = ""  # why the card, wanted, does not write
        self._crashed = False  # ...till the user chooses again, or KOLONİ is started again

    def _read_writer(self) -> Writer:
        kept = ""
        with contextlib.suppress(OSError, ValueError):
            kept = self._kept.read_text("ascii")
        return next((one for one in get_args(Writer) if one == kept), "auto")

    async def choose(self, writer: Writer) -> None:
        """What writes down from now on. The process ends: the next thing to hear starts it so."""
        # shortcut: what is being said at that moment is lost, and `hear` says so (STARTED_AGAIN);
        # wait for its end if that bothers anyone
        async with self._lock:
            self.models.folder.mkdir(parents=True, exist_ok=True)
            # (whole or not at all; one left over is written over)
            part = self._kept.with_name(".writer")
            part.write_text(writer, "ascii")
            await models._moved(part, self._kept)
            self.writer = writer
            await self._end()
            self._forget_card()

    def _forget_card(self) -> None:
        self._card = self._why = ""
        self._crashed = False

    def _no_card(self) -> str:
        """Why the graphics card cannot be used at all, or is not by itself; "": it can."""
        if "card" not in models.PARTS:
            here = f"{platform.system()} {platform.machine()}"
            return (
                f"KOLONİ has no graphics card library for this computer's Python ({here}); it has "
                "one for Windows x64 and for Macs with Apple silicon (arm64)"
            )
        if self.writer == "auto" and not graphics.automatic():
            return "no NVIDIA graphics card was found here"
        return "" if self.models.here("card") else "what the graphics card needs is not downloaded"

    def _wants_card(self) -> bool:
        return self.writer != "processor" and not self._crashed and not self._no_card()

    def _note_crash(self) -> None:
        """Where the process ended by itself (or hung) with the card at work: the processor from
        now on. Asked before the process is let go."""
        # shortcut: a crash of the reading voice during a talk counts as the card's too; have the
        # process say what it was at if that is seen
        old = self._process
        if old is not None and old.ended and old.card and old.listens and not self._why:
            self._card, self._why, self._crashed = "", CRASHED, True

    def writes(self) -> dict:
        """What writes down, for the page: as chosen, and as it is."""
        self._note_crash()
        why = "" if self.writer == "processor" else self._why or self._no_card()
        card = self.writer != "processor" and not why
        return {
            "choice": self.writer,
            "by": "card" if card else "processor",
            "card": self._card,
            "why": why,
            "failed": bool(self._why),
        }

    @property
    def running(self) -> bool:
        """Whether the process is at work."""
        return self._process is not None and not self._process.ended

    async def _running(self) -> _Process:
        async with self._lock:
            if self._process is None or self._process.ended:
                if (old := self._process) is not None:
                    await old.end()  # (it ended by itself: nothing of it is left)
                    self._note_crash()
                if card := self._wants_card():
                    self._card = self._why = ""
                env = {**command_env(), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
                try:
                    process = await asyncio.create_subprocess_exec(
                        *self.command,
                        str(self.models.folder),
                        *(["card"] if card else []),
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
                self._process = _Process(process, card)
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
        self._note_crash()
        process, self._process = self._process, None
        if self._idle is not None:
            self._idle.cancel()
            self._idle = None
        if process is not None:
            process.closed = True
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
                if part == "card":
                    self._forget_card()
            await self.models.remove(part)

    async def close(self) -> None:
        """KOLONİ ends: so do the process and the downloads."""
        self._listener = None  # (`hear` starts no other)
        await self.models.close()
        await self.stop()

    async def listen(self) -> str:
        """A new listening, in place of any before it: its name, for `hear`. Raises `Taken` where
        another began meanwhile."""
        if not self.models.here("listening"):
            raise NotHere("listening")
        listener = secrets.token_hex(8)
        self._listener, self._ends = listener, 0
        self._unsaid, self._missed = None, False
        # (the card's part was downloaded since it started, say)
        if self._process is not None and self._process.card != self._wants_card():
            await self.stop()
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
        """The process, told to begin for this listener. Raises `_Ended` where the one before it
        ended with words of theirs, whoever ended it."""
        process = await self._running()
        self._still(listener)  # (over, maybe, as it waited for the process)
        if process.heard_by != listener:
            if self._unsaid is not None:
                raise _Ended(self._unsaid.closed)
            process.listens = True
            await self._ask(process, {"do": "begin", "missed": self._missed})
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
            card, why = answer.pop("card"), answer.pop("why")
            if process.card and process is self._process:
                self._card, self._why = card, why
            missed = answer.pop("missed")
            if listener == self._listener:
                self._missed = missed
                self._unsaid = process if answer["state"] != "quiet" else None
        except _Ended as exc:
            self._still(listener)
            if exc.closed and self._unsaid is None:  # (nobody spoke: this piece again, to the next)
                return await self.hear(listener, sound, reading, end, **how)
            self._missed, self._unsaid = self._missed or self._unsaid is not None, None
            self._ends += not exc.closed
            if self._ends >= ENDS:
                raise Broken("the speech process keeps ending") from None
            answer = {"state": "quiet", "partial": "", "said": [], "cut": False}
            return {**answer, "holds": False, "open": False, "note": STARTED_AGAIN}
        if answer["said"]:
            self._ends = 0
        return answer

    async def say(self, text: str, voice: int) -> bytes:
        """`text` read aloud, as WAV."""
        if not self.models.here("reading"):
            raise NotHere("reading")
        asked = {"do": "say", "text": text, "voice": voice}
        for again in (False, True):
            try:
                return (await self._ask(await self._running(), asked))[1]
            except _Ended:
                if again:
                    raise Broken("the speech process ended as it read") from None
        raise AssertionError("unreachable")
