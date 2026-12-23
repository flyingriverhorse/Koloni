"""Talking with KOLONİ: the speech models on this computer (`app.voice`) - their download, what
the page's microphone hears, and reading aloud. No sound is kept, and no word that was heard is
logged."""

from collections.abc import Generator
from contextlib import contextmanager
from importlib.util import find_spec
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from app.api.deps import require_own_origin
from app.shapes.schemas_voice import (
    HeardOut,
    ListeningOut,
    VoiceModelsOut,
    VoiceSayIn,
    VoiceWriterIn,
)
from app.voice import models as files
from app.voice.ear import RATE, WIDE
from app.voice.engine import Broken, NotHere, Taken, Voice

router = APIRouter(prefix="/api/voice", tags=["voice"])

PartName = Literal["reading", "listening", "card"]
# The longest piece of sound taken at once: ten seconds.
MOST_SOUND = 10 * RATE * WIDE


def _models(voice: Voice) -> dict:
    """The speech models as the page shows them."""
    installed = all(find_spec(name) is not None for name in ("sherpa_onnx", "numpy"))
    return {"package": installed, "parts": voice.models.status(), "writer": voice.writes()}


def _part(part: PartName) -> PartName:
    """A part there is for this computer."""
    if part not in files.PARTS:
        raise HTTPException(404, "KOLONİ has no graphics card library for this computer.")
    return part


@contextmanager
def _said_why() -> Generator[None]:
    """What the speech models cannot do, as an answer: 409 where a part is not downloaded or
    another page listens, 503 where their process fails."""
    try:
        yield
    except NotHere:
        raise HTTPException(409, "The voice models are not downloaded.") from None
    except Taken:
        raise HTTPException(409, "Another page of KOLONİ listens now.") from None
    except Broken as exc:
        raise HTTPException(503, f"The voice failed: {exc}.") from None


@router.get("/models", response_model=VoiceModelsOut)
async def models(request: Request):
    """The speech models on this computer: which parts are here, and how far a download is."""
    return _models(request.app.state.voice)


@router.post(
    "/models/{part}", response_model=VoiceModelsOut, dependencies=[Depends(require_own_origin)]
)
async def download_model(request: Request, part: PartName = Depends(_part)):
    """Start to download a part of the speech models: from the app's own page alone, and from no
    address but those KOLONİ knows."""
    voice = request.app.state.voice
    voice.models.download(part)
    return _models(voice)


@router.delete(
    "/models/{part}", response_model=VoiceModelsOut, dependencies=[Depends(require_own_origin)]
)
async def remove_model(request: Request, part: PartName = Depends(_part)):
    """Stop a part's download, or take the part off the disk. 409 where a file of it is held."""
    voice = request.app.state.voice
    try:
        await voice.remove(part)
    except OSError as exc:
        raise HTTPException(409, f"It could not be removed: {exc.strerror or exc}") from None
    return _models(voice)


@router.put("/writer", response_model=VoiceModelsOut, dependencies=[Depends(require_own_origin)])
async def choose_writer(body: VoiceWriterIn, request: Request):
    """Choose what writes down what the user says, for every page of this KOLONİ. A graphics card
    that failed is tried again. 409 where the choice cannot be kept."""
    voice = request.app.state.voice
    try:
        await voice.choose(body.choice)
    except OSError as exc:
        raise HTTPException(409, f"It could not be kept: {exc.strerror or exc}") from None
    return _models(voice)


@router.post("/listen", response_model=ListeningOut, dependencies=[Depends(require_own_origin)])
async def listen(request: Request):
    """Begin to listen: one page at a time, the newest."""
    with _said_why():
        return {"listener": await request.app.state.voice.listen()}


@router.post("/hear", response_model=HeardOut, dependencies=[Depends(require_own_origin)])
async def hear(
    request: Request,
    listener: str = Query(max_length=32),
    reading: bool = False,
    end: bool = False,
    interrupt: bool = True,
    pause: float = Query(0.0, ge=0, le=5),
    now: bool = False,
):
    """The next piece of what the microphone hears (16 kHz, 16-bit, one channel), and what came of
    it since the last. `reading`: the page reads aloud as it listens; `end`: nothing more comes -
    the last words are waited for; `interrupt` false: only words to stop cut the reading.
    `pause`: the seconds of silence that end what is said, 0 for the shortest; `now`: it is over.
    The sound is held in memory till it is written down."""
    sound = bytearray()
    async for chunk in request.stream():
        sound += chunk
        if len(sound) > MOST_SOUND:
            raise HTTPException(413, "a piece of sound is ten seconds at most")
    if len(sound) % WIDE:
        raise HTTPException(422, "the sound is not 16-bit")
    with _said_why():
        return await request.app.state.voice.hear(
            listener, bytes(sound), reading, end, interrupt=interrupt, pause=pause, now=now
        )


@router.post(
    "/say",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {}}}},
    dependencies=[Depends(require_own_origin)],
)
async def say(body: VoiceSayIn, request: Request):
    """Read a text aloud, in Turkish or English as it is written, as WAV."""
    with _said_why():
        wav = await request.app.state.voice.say(body.text, body.voice)
    return Response(wav, media_type="audio/wav")
