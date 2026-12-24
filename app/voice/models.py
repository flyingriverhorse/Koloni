"""The speech models' files, in the runtime folder's `voice/`: brought from sherpa-onnx's GitHub
releases when the user presses Download, each file checked, and moved into place in one step - a
half-unpacked model does not open. Each part on its own: `reading` (Supertonic 3), `listening`
(Whisper turbo, with the voice detector) and, where KOLONİ has a library for this computer, `card`
(Whisper turbo for the graphics card). Not in a backup: they are downloaded again."""

import asyncio
import contextlib
import hashlib
import logging
import os
import platform
import shutil
import sys
import tarfile
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx2

from app.voice import graphics

log = logging.getLogger(__name__)

FROM = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
CHUNK = 1 << 20
SECONDS = 60.0  # the longest wait for the next bytes


@dataclass(frozen=True)
class File:
    """A file as it must be: its name, size and sha256."""

    name: str
    size: int
    sha256: str


@dataclass(frozen=True)
class Download:
    """One download: a file kept as it is (`file`), or an archive the files of a part are in.
    `path`: under `FROM`, or a whole address."""

    path: str
    size: int
    sha256: str
    file: File | None = None


@dataclass(frozen=True)
class Part:
    """What is downloaded and removed together. `folder`: the archive's own, its files in it."""

    downloads: tuple[Download, ...]
    folder: str
    files: tuple[File, ...]

    @property
    def size(self) -> int:
        """The bytes to download."""
        return sum(one.size for one in self.downloads)

    @property
    def all_files(self) -> tuple[File, ...]:
        """Every file of it once it is here."""
        return (*(one.file for one in self.downloads if one.file), *self.files)


SILERO = File(
    "silero_vad.onnx", 643_854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
)
SUPERTONIC = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
WHISPER = "sherpa-onnx-whisper-turbo"
# Sizes and sums of the files that were measured to work (23 Dec 2026).
PARTS = {
    "reading": Part(
        (
            Download(
                f"tts-models/{SUPERTONIC}.tar.bz2",
                128_774_318,
                "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427",
            ),
        ),
        SUPERTONIC,
        (
            File(
                "duration_predictor.int8.onnx",
                3_700_147,
                "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db",
            ),
            File(
                "text_encoder.int8.onnx",
                36_416_150,
                "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff",
            ),
            File(
                "vector_estimator.int8.onnx",
                78_400_833,
                "20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd",
            ),
            File(
                "vocoder.int8.onnx",
                25_991_073,
                "e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152",
            ),
            File(
                "tts.json",
                8_253,
                "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09",
            ),
            File(
                "unicode_indexer.bin",
                262_144,
                "8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30",
            ),
            File(
                "voice.bin",
                517_168,
                "67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8",
            ),
        ),
    ),
    "listening": Part(
        (
            Download("asr-models/silero_vad.onnx", SILERO.size, SILERO.sha256, SILERO),
            Download(
                f"asr-models/{WHISPER}.tar.bz2",
                563_790_207,
                "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22",
            ),
        ),
        WHISPER,
        (
            File(
                "turbo-encoder.int8.onnx",
                674_716_297,
                "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b",
            ),
            File(
                "turbo-decoder.int8.onnx",
                361_080_764,
                "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547",
            ),
            File(
                "turbo-tokens.txt",
                816_730,
                "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126",
            ),
        ),
    ),
}

# The library for the graphics card (`app/voice/card`), by system and processor, from a release of
# KOLONİ's: the files of one run of voice-card.yml, with the sizes and sums it says. Size 0: not
# released, so not offered. (The tag must not begin with "v": release.yml and the upgrade rehearsal
# take such a tag for a version of KOLONİ.)
LIBRARY_FROM = "https://github.com/flyingriverhorse/Koloni/releases/download/card-1"
LIBRARIES = {
    ("win32", "AMD64"): File(
        graphics.LIBRARY["win32"],
        44_321_792,
        "dcfff20d3aedfaecd2be7a1d5969688d5868a19da01a5b28def6600411c13d14",
    ),
    ("darwin", "arm64"): File(
        graphics.LIBRARY["darwin"],
        7_458_648,
        "4bce0ecd1de1195e091cf19ffbafd6a329f84ca69ef7aefe4de8333963a8153b",
    ),
}
CARD_MODEL = File(
    graphics.MODEL,
    574_041_195,
    "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2",
)
CARD_MODEL_FROM = (
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1"
)


def card_part(system: str, machine: str) -> Part | None:
    """What the graphics card needs on this system; None where there is no library for it."""
    library = LIBRARIES.get((system, machine))
    if library is None or not library.size:
        return None
    downloads = tuple(
        Download(f"{place}/{one.name}", one.size, one.sha256, one)
        for place, one in ((LIBRARY_FROM, library), (CARD_MODEL_FROM, CARD_MODEL))
    )
    return Part(downloads, "", ())


if _card := card_part(sys.platform, platform.machine()):
    PARTS["card"] = _card


class Bad(Exception):
    """A download is not what it should be; the message says how."""


class _Stopped(Exception):
    """The user stopped it."""


@dataclass
class _Going:
    """A download at work, or how the last one failed."""

    state: str = "downloading"  # "unpacking", "failed"
    got: int = 0
    error: str | None = None
    ends: bool = False


def unpack(archive: Path, part: Part, into: Path, stopped: Callable[[], bool]) -> None:
    """The files of `part` from its archive, each written only under its own name in `into` and
    checked whole; nothing else in the archive is written. Raises `Bad` where one is missing or is
    not what it should be."""
    wanted = {f"{part.folder}/{one.name}": one for one in part.files}
    room = 2 * sum(one.size for one in part.files) + CHUNK  # (its tests' sounds, its README)
    with tarfile.open(archive, "r|bz2") as tar:
        for member in tar:
            room -= member.size
            if room < 0:
                raise Bad("the archive holds more than it should")
            one = wanted.get(member.name.removeprefix("./"))
            if one is None:
                continue
            source = tar.extractfile(member) if member.isreg() else None
            if source is None or member.size != one.size:
                raise Bad(f"{one.name} is not the file it should be")
            digest = hashlib.sha256()
            with open(into / one.name, "xb") as out:
                while chunk := source.read(CHUNK):
                    if stopped():
                        raise _Stopped
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != one.sha256:
                raise Bad(f"{one.name} is not the file it should be")
            del wanted[f"{part.folder}/{one.name}"]
    if wanted:
        raise Bad(f"the archive has no {next(iter(wanted.values())).name}")


def _why(exc: Exception) -> str:
    """How a download failed, for the page."""
    match exc:
        case tarfile.TarError() | EOFError():
            return "the archive cannot be read"
        case Bad() | OSError():
            return str(exc)
        case MemoryError():
            return "there is not enough memory to unpack it"
    return f"its address could not be reached ({type(exc).__name__})"


async def _moved(source: Path, to: Path) -> None:
    """`os.replace` of a folder, tried again for some seconds where Windows refuses it: a virus
    scanner still holds a file just written."""
    for tried in range(20):
        try:
            return os.replace(source, to)
        except PermissionError:
            if tried == 19:
                raise
        await asyncio.sleep(0.25)


async def _gone(folder: Path) -> None:
    """Take a folder off the disk, tried again as `_moved` is; what still stays goes at the next
    start (`Models`)."""
    for _ in range(8):
        await asyncio.to_thread(shutil.rmtree, folder, True)
        if not folder.exists():
            return
        await asyncio.sleep(0.25)


class Models:
    """The models in `folder`, and the downloads at work. On the event loop."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._tasks: dict[str, asyncio.Task] = {}
        self._going: dict[str, _Going] = {}
        # What a KOLONİ that did not end well left of a download, or of a removal.
        for left in folder.glob(".*") if folder.is_dir() else ():
            shutil.rmtree(left, ignore_errors=True)

    def here(self, name: str) -> bool:
        """Whether a part is here, whole."""
        try:
            return all(
                (self.folder / name / one.name).stat().st_size == one.size
                for one in PARTS[name].all_files
            )
        except OSError:
            return False

    def status(self) -> list[dict]:
        """Each part as the page shows it."""
        said = []
        for name, part in PARTS.items():
            going = self._going.get(name) or _Going("none")
            said.append(
                {
                    "name": name,
                    "state": "here" if self.here(name) else going.state,
                    "got": going.got,
                    "size": part.size,
                    "disk": sum(one.size for one in part.all_files),
                    "error": going.error,
                }
            )
        return said

    def download(self, name: str) -> None:
        """Start to bring a part; nothing where it is here or on its way."""
        if self.here(name) or name in self._tasks:
            return
        self._going[name] = _Going()
        self._tasks[name] = asyncio.create_task(self._bring(name), name=f"voice-{name}")

    async def stop(self, name: str) -> None:
        """Stop a part's download and take what came of it off the disk."""
        task = self._tasks.get(name)
        if task is not None:
            if not self._going[name].ends:  # (then it only takes away what is left)
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._going.pop(name, None)

    async def remove(self, name: str) -> None:
        """Stop its download, or take a part off the disk. Raises OSError where a file of it is
        held open: nothing of it is lost then."""
        await self.stop(name)
        gone = self.folder / f".{uuid.uuid4().hex}"
        with contextlib.suppress(FileNotFoundError):
            await _moved(self.folder / name, gone)
        await _gone(gone)

    async def close(self) -> None:
        """KOLONİ ends: no download goes on."""
        for name in list(self._tasks):
            await self.stop(name)

    async def _bring(self, name: str) -> None:
        part, going = PARTS[name], self._going[name]
        temporary = self.folder / f".{uuid.uuid4().hex}"
        made = temporary / "made"
        stopped = threading.Event()
        try:
            made.mkdir(parents=True)
            for one in part.downloads:
                at = made / one.file.name if one.file else temporary / "archive"
                await self._fetch(one, at, going)
                if one.file is None:
                    going.state = "unpacking"
                    work = asyncio.create_task(
                        asyncio.to_thread(unpack, at, part, made, stopped.is_set)
                    )
                    try:
                        await asyncio.shield(work)
                    except asyncio.CancelledError:
                        stopped.set()  # (its files are taken away once it has let go of them)
                        await asyncio.gather(work, return_exceptions=True)
                        raise
            await _gone(self.folder / name)
            await _moved(made, self.folder / name)
            going.ends = True
        except (Bad, tarfile.TarError, EOFError, httpx2.HTTPError, OSError, MemoryError) as exc:
            log.warning("the voice models' download failed: %r", exc)
            going.error, going.ends = _why(exc), True
        finally:
            # (`failed` once another try can begin: nothing of this one is left)
            try:
                await _gone(temporary)
            finally:
                self._tasks.pop(name, None)
        if going.error is None:
            self._going.pop(name, None)
        else:
            going.state = "failed"

    async def _fetch(self, one: Download, at: Path, going: _Going) -> None:
        """One download to the file `at`, of the size and sum it should have."""
        digest, got = hashlib.sha256(), 0
        address = one.path if "://" in one.path else f"{FROM}/{one.path}"
        async with (
            httpx2.AsyncClient(
                timeout=httpx2.Timeout(SECONDS, connect=10.0), follow_redirects=True
            ) as http,
            http.stream("GET", address) as answer,
        ):
            if answer.status_code != 200:
                raise Bad(f"{answer.url.host} answered {answer.status_code}")
            # (a new file on this disk; opened in a thread, a cancel would leave it held)
            with open(at, "xb") as out:  # NOSONAR
                async for chunk in answer.aiter_raw():
                    got += len(chunk)
                    if got > one.size:
                        break
                    # (some 70 us for 64 KB: a hop to a thread takes four times that)
                    digest.update(chunk)
                    out.write(chunk)
                    going.got += len(chunk)
        if got != one.size or digest.hexdigest() != one.sha256:
            raise Bad("the download is not the file it should be")
