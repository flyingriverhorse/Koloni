"""The process the speech models run in: `python -m app.voice.worker <the models' folder> [card]`
(`card`: the graphics card writes down what is heard, as long as it can).
KOLONİ (`app.voice.engine`) writes to its stdin and reads its stdout, both in frames: one line of
JSON, then as many bytes as its `bytes` says (sound: 16-bit, one channel). Each frame is answered
by one with the same `id`; what went wrong is its `error`. Asked:
  begin missed                a new listening; `missed`: as `Ear`'s
  hear  reading, end + sound  the next piece of it; answered with what came of it (`Ear.take`),
                              the `card` that writes and, where it no longer does, `why`,
                              and whether the ear still has `missed` the beginning;
                              `interrupt`, `pause`, `now`: as `Ear.feed`'s
  say   text, voice           answered with the text read aloud, as WAV
It ends with its stdin, so with KOLONİ. A model is opened the first time it is needed."""

import contextlib
import importlib
import io
import json
import os
import queue
import struct
import sys
import threading
import time
import wave
from array import array
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO, Protocol

from app.voice.ear import RATE, Ear, Job, Read, write_down
from app.voice.graphics import Card
from app.voice.words import language_of

# The longest wait for the words of what was said as the listening ended.
END_SECONDS = 30.0
# ...and for the model to open before that: on a slow disk its first opening takes long. (Together
# less than `engine.SECONDS`.)
OPENS = 50.0
# The longest the model takes for one speech: past it, it hangs (30 s of sound take a second or
# two on an ordinary machine).
HUNG = 30.0
# The reading model's own voices, and those after them, each half and half of two of its own
# (`VOICES` in the page's voice.ts names them so).
OWN_VOICES = 10
MIXES = (
    (0, 1),
    (0, 3),
    (1, 4),
    (2, 3),
    (2, 4),
    (5, 6),
    (5, 8),
    (6, 9),
    (7, 8),
    (7, 9),
    (1, 7),
    (4, 6),
)
NO_WORDS = "the speech model does not answer; it is started again when you next talk"
NO_PACKAGE = "the speech package (sherpa-onnx) is not installed: update KOLONİ"


class Failed(Exception):
    """The models cannot be used; the message is for the user."""


class Hung(Failed):
    """A model does not come back: only a new process helps."""


class Engine(Protocol):
    """The speech models, as `Worker` uses them."""

    card: str  # the graphics card that writes down, once it is open; "": the processor does
    no_card: str  # why the card, asked for, does not
    wants_card: bool  # the card is asked for, and was not given up

    def listen(self) -> Callable[[bytes], bool]:
        """A new voice detector: whether a part of `ear.PART` samples has a voice in it."""
        ...

    def open_ears(self) -> None:
        """Open the model that writes down."""
        ...

    def hear(self, sound: bytes, language: str) -> tuple[str, str]:
        """What `sound` says, and its language; `language` "" is found out."""
        ...

    def say(self, text: str, language: str, voice: int) -> tuple[bytes, int]:
        """`text` read aloud: its sound and its rate. The first call opens the model."""
        ...


def brightened(numpy, sound, last: float):
    """`sound` for the second voice detector, its high tones raised; `last`: the sample before it.
    Each loses a voice that the other hears (measured 24 Dec 2026): as it is, a muffled one in
    mid-sentence (holes of up to 0.45 s, with both 0.19 s); brightened, a quiet one in hiss (none
    of 5.6 s, with both 4.1 s). Loud white hiss is a voice 17 % of the time, other noise never."""
    # shortcut: not clipped to -1..1, as measured; clip it if a loud voice is lost
    return 3 * (sound - 0.9 * numpy.concatenate(([last], sound[:-1])).astype(sound.dtype))


def with_mixes(voices: bytes) -> bytes:
    """The reading model's file of voices with `MIXES` after its own: a head of six numbers (how
    many voices and the two sizes of one, for each of its two parts), then the parts."""
    count, a, b, again, c, d = struct.unpack_from("<6q", voices)
    floats, made = array("f", voices[48:]), array("f")
    for size, start in ((a * b, 0), (c * d, count * a * b)):
        own = [floats[start + size * at :][:size] for at in range(count)]
        for one in own:
            made += one
        for one, other in MIXES:
            made.extend((x + y) / 2 for x, y in zip(own[one], own[other], strict=True))
    head = struct.pack("<6q", count + len(MIXES), a, b, again + len(MIXES), c, d)
    return head + made.tobytes()


class Sherpa:
    """The real ones, from `folder` (`app.voice.models`)."""

    def __init__(self, folder: Path, card: bool = False) -> None:
        self._folder = folder
        self._ears = self._mouth = None
        self._mixed = False  # the reading model was opened with `MIXES`
        self.wants_card = card
        self._card: Card | None = None
        self.card = self.no_card = ""
        # shortcut: half of the logical processors stands for the physical ones (more is slower);
        # count them if a machine without two threads a core is found slow.
        self._threads = min(8, max(2, (os.cpu_count() or 4) // 2))
        # Before stdin is read: on Windows numpy, first loaded in the voice's thread while the main
        # one waits on stdin, does not come back until something more is written there. What is
        # missing is told when it is asked for.
        for name in ("numpy", "sherpa_onnx"):
            with contextlib.suppress(Exception):
                importlib.import_module(name)

    @staticmethod
    def _package(name: str):
        # (By name: neither is there when KOLONİ's own checks and tests run.)
        try:
            return importlib.import_module(name)
        except ImportError as exc:
            raise Failed(f"{NO_PACKAGE} ({exc})") from None

    def _floats(self, sound: bytes):
        numpy = self._package("numpy")
        return numpy.frombuffer(sound, dtype="<i2").astype(numpy.float32) / 32768

    def listen(self) -> Callable[[bytes], bool]:
        sherpa = self._package("sherpa_onnx")
        config = sherpa.VadModelConfig()
        config.silero_vad.model = str(self._folder / "listening" / "silero_vad.onnx")
        config.silero_vad.threshold = 0.5
        config.silero_vad.min_silence_duration = 0.15
        config.silero_vad.min_speech_duration = 0.12
        config.silero_vad.window_size = 512
        config.silero_vad.max_speech_duration = 60.0
        config.sample_rate = RATE
        config.num_threads = 1
        plain, bright = (
            sherpa.VoiceActivityDetector(config, buffer_size_in_seconds=70) for _ in range(2)
        )
        numpy, last = self._package("numpy"), 0.0

        def voiced(part: bytes) -> bool:
            nonlocal last
            heard = self._floats(part)
            plain.accept_waveform(heard)
            bright.accept_waveform(brightened(numpy, heard, last))
            last = float(heard[-1])
            for detector in (plain, bright):
                while not detector.empty():
                    detector.pop()  # (the ear keeps the sound itself)
            return plain.is_speech_detected() or bright.is_speech_detected()

        return voiced

    def _lost_card(self, exc: Exception) -> None:
        """The processor writes from now on."""
        # shortcut: the library has no call to close it, so the model stays in the card's memory
        # till this process ends; add one if that is missed there
        self.wants_card, self._card, self.card = False, None, ""
        self.no_card = f"the graphics card could not be used ({exc})"

    def open_ears(self) -> None:
        if self.wants_card and self._card is None:
            try:
                self._card = Card(self._folder / "card")
                self.card = self._card.name
            except Exception as exc:
                self._lost_card(exc)
        if self._card is not None or self._ears is not None:
            return
        at = self._folder / "listening"
        self._ears = self._package("sherpa_onnx").OfflineRecognizer.from_whisper(
            str(at / "turbo-encoder.int8.onnx"),
            str(at / "turbo-decoder.int8.onnx"),
            str(at / "turbo-tokens.txt"),
            language="",
            num_threads=self._threads,
        )

    def hear(self, sound: bytes, language: str) -> tuple[str, str]:
        self.open_ears()
        numpy = self._package("numpy")
        heard = self._floats(sound)
        # A quiet voice is heard too: its loudest is brought to the same place.
        loudest = max(0.01, float(abs(heard).max())) if len(heard) else 1.0
        heard = numpy.concatenate(
            [heard * min(12.0, 0.5 / loudest), numpy.zeros(RATE * 6 // 10, numpy.float32)]
        )
        if self._card is not None:
            try:
                # (Told no names to expect: KOLONİ's own mended no word, and in silence it then
                # wrote "İzlediğiniz için teşekkür ederim". Measured 24 Dec 2026.)
                return self._card.hear(heard, language)
            except Exception as exc:
                self._lost_card(exc)
                # shortcut: within HUNG, as this speech; count it apart if a slow disk needs longer
                self.open_ears()
        assert self._ears is not None
        stream = self._ears.create_stream()
        if language:
            stream.set_option("language", language)
        stream.set_option("max_tokens_per_second", "9")
        stream.accept_waveform(RATE, heard)
        self._ears.decode_stream(stream)
        return stream.result.text.strip(), stream.result.lang.strip("<|>")

    def _voices(self, at: Path) -> str:
        """The file of voices to open: its own and `MIXES`, made here; else its own alone."""
        made = at / "voices-mixed.bin"
        try:
            new = made.with_suffix(".new")
            new.write_bytes(with_mixes((at / "voice.bin").read_bytes()))
            new.replace(made)
        except OSError:
            return str(at / "voice.bin")
        self._mixed = True
        return str(made)

    def _open_mouth(self):
        if self._mouth is not None:
            return self._mouth
        sherpa = self._package("sherpa_onnx")
        at = self._folder / "reading"
        config = sherpa.OfflineTtsConfig()
        config.model.supertonic = sherpa.OfflineTtsSupertonicModelConfig(
            *(
                str(at / name)
                for name in (
                    "duration_predictor.int8.onnx",
                    "text_encoder.int8.onnx",
                    "vector_estimator.int8.onnx",
                    "vocoder.int8.onnx",
                    "tts.json",
                    "unicode_indexer.bin",
                )
            ),
            self._voices(at),
        )
        config.model.num_threads = min(4, self._threads)
        if not config.validate():
            raise Failed("the reading voice's files cannot be read: remove and download it again")
        self._mouth = sherpa.OfflineTts(config)
        return self._mouth

    def say(self, text: str, language: str, voice: int) -> tuple[bytes, int]:
        mouth = self._open_mouth()
        numpy = self._package("numpy")
        how = self._package("sherpa_onnx").GenerationConfig()
        if voice >= OWN_VOICES and not self._mixed:
            voice = MIXES[voice - OWN_VOICES][0]
        # Its natural pace, always: made faster it swallows words (at 1.4 times 37 % of the Turkish
        # ones were wrong, 24 Dec 2026). The page plays it at the user's rate.
        how.sid, how.speed, how.num_steps = voice, 1.1, 5
        how.extra = {"lang": language}
        made = mouth.generate(text, how)
        samples, rate = numpy.asarray(made.samples, dtype=numpy.float32), made.sample_rate
        # (0.4 s of quiet before each sentence and 0.5 s after it: a hole between any two)
        loud = numpy.flatnonzero(abs(samples) > 0.01)
        if len(loud):
            samples = samples[max(0, loud[0] - rate // 20) : loud[-1] + 1 + rate // 5]
        return (samples.clip(-1, 1) * 32767).astype("<i2").tobytes(), rate


def read_frame(source: BinaryIO) -> tuple[dict, bytes] | None:
    """The next frame, None at the end - also in the middle of one."""
    line = source.readline()
    if not line.endswith(b"\n"):
        return None
    head = json.loads(line)
    size = head.get("bytes", 0)
    body = source.read(size) if size else b""
    return (head, body) if len(body) == size else None


def frame(head: dict, body: bytes = b"") -> bytes:
    """A frame of `head`, and `body` after it."""
    return json.dumps({**head, "bytes": len(body)}).encode() + b"\n" + body


def wav(sound: bytes, rate: int) -> bytes:
    """`sound` (16-bit, one channel) as a WAV file."""
    made = io.BytesIO()
    with wave.open(made, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(sound)
    return made.getvalue()


def _why(exc: Exception) -> str:
    return str(exc) if isinstance(exc, Failed) else f"the speech model failed ({exc})"


class Worker:
    """Answers frames: what is heard is written down, and text read aloud, each in a thread of its
    own (the models let go of the interpreter as they work): the sound keeps coming in, and
    reading never waits for listening."""

    def __init__(self, engine: Engine, out: BinaryIO) -> None:
        self._engine, self._out = engine, out
        self._writing = threading.Lock()
        self._jobs: queue.Queue[Job] = queue.Queue()
        self._texts: queue.Queue[dict] = queue.Queue()
        self._read = Read()
        self._ear: Ear | None = None
        self._opened = threading.Event()  # the model that writes down is open, or cannot be
        self._opening: str | None = None  # why the model that writes down could not be opened
        self._opens_since = 0.0  # when it was first asked for
        self._began: float | None = None  # when it began on the speech it writes down now

    def _answer(self, asked: dict, head: dict, body: bytes = b"") -> None:
        with self._writing:
            self._out.write(frame({**head, "id": asked["id"]}, body))
            self._out.flush()

    def _write_down(self) -> None:
        """The thread that writes down what is heard; of one speech, only its newest state."""
        try:
            self._engine.open_ears()
        except Exception as exc:
            self._opening = _why(exc)
            return
        finally:
            self._opened.set()
        job = self._jobs.get()
        while True:
            after = None
            while after is None:
                try:
                    newer = self._jobs.get_nowait()
                except queue.Empty:
                    break
                if newer.speech == job.speech and newer.done is job.done:
                    job = newer
                else:
                    after = newer
            self._began = time.monotonic()
            try:
                job.done.put(write_down(self._engine, job))
            except Exception as exc:
                job.done.put(exc)
            self._began = None
            job = after or self._jobs.get()

    def _say(self) -> None:
        """The thread that reads aloud."""
        while True:
            asked = self._texts.get()
            text = asked["text"]
            read = self._read.add(text)
            try:
                sound, rate = self._engine.say(text, language_of(text), asked["voice"])
                read.made = time.monotonic()
                self._answer(asked, {}, wav(sound, rate))
            except Exception as exc:
                read.made = 0.0  # (never heard)
                self._answer(asked, {"error": _why(exc)})

    def _hear(self, asked: dict, sound: bytes) -> dict:
        if self._ear is None:
            raise Failed("nothing listens")
        opened = self._opened.wait(OPENS if asked["end"] else 0)
        long = asked["end"] or time.monotonic() - self._opens_since > OPENS
        if not opened and long and self._engine.wants_card:
            raise Hung(NO_WORDS)  # (a graphics driver may never come back)
        if asked["end"] and not opened:
            raise Failed("the speech model is still opening: try again in a moment")
        if self._opening is not None:
            raise Failed(self._opening)
        if (began := self._began) is not None and time.monotonic() - began > HUNG:
            raise Hung(NO_WORDS)
        self._ear.feed(
            sound,
            asked["reading"],
            asked.get("interrupt", True),
            asked.get("pause", 0.0),
            asked.get("now", False),
        )
        if asked["end"] and not self._ear.end(END_SECONDS):
            raise Hung(NO_WORDS)
        writes = {"card": self._engine.card, "why": self._engine.no_card}
        opened = self._opened.is_set()
        return {**self._ear.take(), "open": opened, **writes, "missed": self._ear.missed}

    def run(self, source: BinaryIO) -> None:
        """Answers till `source` ends."""
        threading.Thread(target=self._say, daemon=True).start()
        ears: threading.Thread | None = None
        while (asked := read_frame(source)) is not None:
            head, body = asked
            try:
                match head["do"]:
                    case "begin":
                        self._ear = Ear(
                            self._engine.listen(), self._jobs.put, self._read, head["missed"]
                        )
                        if ears is None:
                            ears = threading.Thread(target=self._write_down, daemon=True)
                            self._opens_since = time.monotonic()
                            ears.start()
                        self._answer(head, {})
                    case "hear":
                        self._answer(head, self._hear(head, body))
                    case "say":
                        self._texts.put(head)
            except Exception as exc:
                self._answer(head, {"error": _why(exc), "hung": isinstance(exc, Hung)})


def main(made: Callable[[Path, bool], Engine] = Sherpa) -> None:
    """The process: frames alone go to its stdout - what a library prints there goes to stderr,
    which KOLONİ does not read. They are read from a copy of its stdin: on Windows a library that
    is loaded in another thread looks at stdin itself and waits there till the next frame comes
    (measured with numpy; a graphics driver loads several)."""
    out, source = os.fdopen(os.dup(1), "wb"), os.fdopen(os.dup(0), "rb")
    os.dup2(2, 1)
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    Worker(made(Path(sys.argv[1]).resolve(), "card" in sys.argv[2:]), out).run(source)
    os._exit(0)  # (a model at work in a thread does not hold the end up)


if __name__ == "__main__":
    main()
