"""Talking with KOLONİ: the speech models' process (`app.voice.worker`, `app.voice.engine`) and
what the page asks of it (`app.api.voice`), with a stand-in for the models."""

import asyncio
import io
import logging
import sys
import time
import wave
from array import array
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.main import NoRawStreamReads
from app.voice import engine, graphics, models, worker
from app.voice.ear import PART, Ear, Read
from app.voice.engine import Broken, NotHere, Taken, Voice
from app.voice.models import File, Part
from tests.conftest import scaled
from tests.fake_voice_worker import (
    CRASH,
    FAILS,
    FILES,
    HANGS,
    HELLO,
    WORDS,
    sound,
)
from tests.kept_helpers import OWN

FAKE = [sys.executable, "-m", "tests.fake_voice_worker"]
# ...that gives a model a second in place of `worker.HUNG`.
HURRIED = (
    "from app.voice import worker; from tests.fake_voice_worker import Fake; "
    "worker.HUNG = worker.END_SECONDS = 1.0; worker.main(Fake)"
)


@pytest.fixture
def both_here(monkeypatch, settings):
    """Both parts of the models "downloaded": a file of one byte each. (No graphics card.)"""
    monkeypatch.setattr(models, "PARTS", {})
    for name in ("reading", "listening"):
        put_here(name, settings, monkeypatch)


def put_here(name, settings, monkeypatch) -> None:
    monkeypatch.setitem(models.PARTS, name, Part((), "", (File("m", 1, ""),)))
    folder = settings.runtime_root / "voice" / name
    folder.mkdir(parents=True)
    (folder / "m").write_bytes(b"m")


@pytest.fixture
def card_here(both_here, monkeypatch, settings):
    """The graphics card's part too, on a computer whose card goes without asking."""
    put_here("card", settings, monkeypatch)
    monkeypatch.setattr(graphics, "automatic", lambda: True)


@pytest.fixture
def run(settings):
    """Run a test's steps with a `Voice` whose process is the stand-in; it is ended after."""

    def go(steps):
        async def all_of_it():
            voice = Voice(settings.runtime_root, FAKE)
            try:
                async with asyncio.timeout(scaled(60)):
                    return await steps(voice)
            finally:
                await voice.close()

        return asyncio.run(all_of_it())

    return go


async def hear(voice, listener, value, seconds, **how) -> list[dict]:
    """The sound sent in the pieces a page sends."""
    whole, came = sound(value, seconds), []
    for at in range(0, len(whole), 8000):
        piece = whole[at : at + 8000]
        came.append(
            await voice.hear(listener, piece, how.get("reading", False), how.get("end", False))
        )
    return came


async def said_by(voice, listener, value) -> str:
    """What is said of a second of `value` once it was over."""
    came = await hear(voice, listener, value, 1.0)
    until = time.monotonic() + scaled(20)
    while not (said := [one["text"] for part in came for one in part["said"]]):
        assert time.monotonic() < until, came
        came = await hear(voice, listener, 0, 0.5)
        await asyncio.sleep(0.02)
    return said[0]


@pytest.mark.usefixtures("both_here")
def test_it_listens_and_reads_in_a_process_of_its_own(run):
    async def steps(voice):
        assert not voice.running  # (nothing is opened before it is needed)
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]
        wav = await voice.say("Tamam, açtım.", 3)
        with wave.open(io.BytesIO(wav)) as heard:
            assert (heard.getframerate(), heard.getnchannels(), heard.getsampwidth()) == (
                8000,
                1,
                2,
            )
            rows = memoryview(heard.readframes(9)).cast("h")
        assert list(rows) == [13, 3, 1]
        return voice._process._process

    process = run(steps)
    assert process.returncode is not None  # (KOLONİ ended: so did it)


@pytest.mark.usefixtures("both_here")
def test_the_last_words_are_waited_for_at_the_end(run):
    async def steps(voice):
        listener = await voice.listen()
        await hear(voice, listener, FILES, 1.0)
        return await voice.hear(listener, b"", False, True)

    assert [one["text"] for one in run(steps)["said"]] == [WORDS[FILES][0]]


@pytest.mark.usefixtures("both_here")
def test_the_newest_page_listens(run):
    async def steps(voice):
        first = await voice.listen()
        second = await voice.listen()
        with pytest.raises(Taken):
            await voice.hear(first, b"", False, False)
        assert (await voice.hear(second, b"", False, False))["state"] == "quiet"

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_a_crash_is_told_and_the_next_word_is_heard(run):
    async def steps(voice):
        listener = await voice.listen()
        until = time.monotonic() + scaled(20)
        while "note" not in (came := (await hear(voice, listener, CRASH, 0.25))[0]):
            assert time.monotonic() < until
        assert came["note"] == engine.STARTED_AGAIN
        await hear(voice, listener, 0, 1.0)  # (they pause, and say it once more)
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]

        with pytest.raises(Broken, match="ended as it read"):
            await voice.say("crash", 0)
        assert await voice.say("Fine again.", 0)

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_a_process_that_keeps_ending_is_not_started_for_ever(run):
    async def steps(voice):
        listener = await voice.listen()
        with pytest.raises(Broken, match="keeps ending"):
            for _ in range(int(scaled(400))):
                await hear(voice, listener, CRASH, 1.5)
                await hear(voice, listener, 0, 1.0)

    run(steps)


async def killed(voice) -> None:
    """The process ends by itself, between two pieces of sound."""
    voice._process._process.kill()
    until = time.monotonic() + scaled(20)
    while voice.running:
        assert time.monotonic() < until
        await asyncio.sleep(0.02)


CLOSES = {
    "chosen": lambda voice: voice.choose("processor"),
    "card removed": lambda voice: voice.remove("card"),
    "reading removed": lambda voice: voice.remove("reading"),
    "idle": lambda voice: voice.stop(),
    "killed": killed,
}


@pytest.mark.usefixtures("card_here")
@pytest.mark.parametrize("closes", CLOSES)
@pytest.mark.parametrize("quiet", [0, 0.5])  # (in mid-sentence, and before it goes)
def test_what_is_said_as_the_process_ends_is_told_lost_and_no_half_of_it_is_said(
    run, closes, quiet
):
    async def steps(voice):
        listener = await voice.listen()
        assert (await hear(voice, listener, FILES, 0.75))[-1]["state"] == "hearing"
        await hear(voice, listener, 0, quiet)
        for _ in range(2):  # (again as the rest of it comes: still no half)
            await CLOSES[closes](voice)
            came = await hear(voice, listener, FILES, 0.75)
            assert not any(one["said"] for one in came)
            told.append([one.get("note") for one in came])
        came = await hear(voice, listener, 0, 2.0)
        assert not any(one["said"] or one.get("note") for one in came)
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]

    told = []
    run(steps)
    assert told[0] == [engine.STARTED_AGAIN, None, None]


@pytest.mark.usefixtures("card_here")
def test_a_choice_made_while_nobody_speaks_tells_nothing_and_loses_nothing(run):
    # (The card's process does not come back from HELLO: the choice is made in mid-answer.)
    script = (
        "import time; from array import array; from app.voice import worker; "
        "from tests.fake_voice_worker import HELLO, Fake; voiced = Fake.listen; "
        "Fake.listen = lambda self: lambda part: (self.wants_card and HELLO in array('h', part) "
        "and time.sleep(600)) or voiced(self)(part); worker.main(Fake)"
    )

    async def steps(voice):
        voice.command = [sys.executable, "-c", script]
        listener = await voice.listen()
        came = await hear(voice, listener, 0, 0.5)
        for _ in range(engine.ENDS):  # (no accident, however often)
            await voice.choose("card")
            came += await hear(voice, listener, 0, 0.5)
        asked = asyncio.create_task(voice.hear(listener, sound(HELLO, 0.25), False, False))
        while not voice._process.busy:
            await asyncio.sleep(0.01)
        await voice.choose("processor")
        came.append(await asked)
        assert came[-1]["state"] == "hearing"  # (that piece was heard by the next process)
        assert not any(one.get("note") for one in came)
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]

    run(steps)


@pytest.mark.parametrize("reading", [False, True])
def test_the_rest_of_a_sentence_is_let_go_till_the_user_pauses_but_not_over_a_reading(reading):
    asked = []
    ear = Ear(lambda part: any(array("h", part)), asked.append, Read(), missed=True)
    ear.feed(sound(FILES, 1.0), reading, pause=1.5)
    assert ear.take()["state"] == ("hearing" if reading else "quiet")
    if reading:
        return
    for said, still in ((sound(0, 1.0), True), (sound(FILES, 0.5), True), (sound(0, 1.6), False)):
        ear.feed(said, False, pause=1.5)
        assert ear.missed is still and ear.take()["state"] == "quiet"
    ear.feed(sound(FILES, 0.5), False, pause=1.5)
    assert ear.take()["state"] == "hearing"


@pytest.mark.usefixtures("both_here")
def test_what_the_models_say_went_wrong_reaches_the_page(run):
    async def steps(voice):
        listener = await voice.listen()
        with pytest.raises(Broken, match="no room for it"):
            for _ in range(int(scaled(400))):
                await hear(voice, listener, FAILS, 1.0)
                await asyncio.sleep(0.01)
        # The page ended its listening with it; the process is still there for the next one.
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]

    run(steps)


@pytest.mark.usefixtures("both_here")
@pytest.mark.parametrize("at_the_end", [False, True])
def test_a_model_that_never_answers_is_told_and_started_again(run, at_the_end):
    async def steps(voice):
        voice.command = [sys.executable, "-c", HURRIED]
        listener = await voice.listen()
        await hear(voice, listener, HANGS, 1.0)
        hung = voice._process
        with pytest.raises(Broken, match="does not answer"):
            if at_the_end:
                await voice.hear(listener, b"", False, True)
            while True:  # (what is said after it does not wait for ever)
                await hear(voice, listener, HELLO, 0.5)
                await asyncio.sleep(0.05)
        assert hung.ended
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_a_model_slow_to_open_is_no_model_that_hangs(run):
    slow = (
        "import time; from app.voice import worker; from tests.fake_voice_worker import Fake; "
        "worker.HUNG = worker.END_SECONDS = 1.0; Fake.open_ears = lambda _: time.sleep(3); "
        "worker.main(Fake)"
    )

    async def steps(voice):
        voice.command = [sys.executable, "-c", slow]
        listener = await voice.listen()
        came = await hear(voice, listener, HELLO, 1.0)
        assert not came[-1]["open"]
        came = await voice.hear(listener, b"", False, True)
        assert [one["text"] for one in came["said"]] == [WORDS[HELLO][0]]

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_of_two_that_begin_at_once_each_is_told_its_own_name_or_that_another_listens(run):
    async def steps(voice):
        await voice.listen()  # (the process is there)
        first, second = await asyncio.gather(voice.listen(), voice.listen(), return_exceptions=True)
        assert first != second and isinstance(second, str)
        assert (await voice.hear(second, b"", False, False))["state"] == "quiet"

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_the_listening_model_is_removed_while_a_page_listens(run):
    async def steps(voice):
        listener = await voice.listen()

        async def listens() -> str:
            try:
                while True:
                    await voice.hear(listener, sound(0, 0.25), False, False)
            except Broken as exc:
                return str(exc)

        page = asyncio.create_task(listens())
        await asyncio.sleep(0.05)
        await voice.remove("listening")
        assert "is over" in await page
        assert not voice.running and not voice.models.here("listening")

    run(steps)


class Detector:
    """A stand-in: what it was given, and whether it says a voice is there."""

    def __init__(self) -> None:
        self.given, self.kept, self.says = [], 0, False

    def accept_waveform(self, sound) -> None:
        self.given.append(sound)
        self.kept += 1

    def empty(self) -> bool:
        return not self.kept

    def pop(self) -> None:
        self.kept -= 1

    def is_speech_detected(self) -> bool:
        return self.says


def test_two_voice_detectors_hear_the_sound_as_it_is_and_brightened(monkeypatch, tmp_path):
    numpy = pytest.importorskip("numpy")
    made = []
    sherpa = SimpleNamespace(
        VadModelConfig=lambda: SimpleNamespace(silero_vad=SimpleNamespace()),
        VoiceActivityDetector=lambda *_a, **_k: made.append(Detector()) or made[-1],
    )
    packages = {"numpy": numpy, "sherpa_onnx": sherpa}
    monkeypatch.setattr(worker.Sherpa, "_package", staticmethod(packages.get))
    x = [((i * 7919) % 2000 - 1000) for i in range(PART * 8)]
    sound, asked = array("h", x).tobytes(), []
    voiced = worker.Sherpa(tmp_path).listen()
    plain, bright = made
    # Either alone is enough, and both get every part.
    for plain.says, bright.says in ((False, False), (True, False), (False, True), (True, True)):
        assert voiced(bytes(PART * 2)) is (plain.says or bright.says)
    assert len(plain.given) == len(bright.given) == 4 and plain.empty() and bright.empty()
    plain.given.clear()
    bright.given.clear()
    ear = Ear(voiced, asked.append, Read())
    for at in range(0, len(sound), PART * 2):
        ear.feed(sound[at : at + PART * 2], False)
    # (a part goes on from the last sample of the one before it)
    whole = [3 * (now - 0.9 * before) / 32768 for before, now in zip([0, *x], x, strict=False)]
    assert numpy.concatenate(bright.given) == pytest.approx(whole, abs=1e-6)
    assert numpy.concatenate(plain.given) == pytest.approx([one / 32768 for one in x], abs=1e-6)
    ear.end(0)
    assert asked[0].sound == sound  # (kept and written down as it came)


@pytest.mark.parametrize(
    ("made", "kept"),
    [
        # 0.05 s before the first sound and 0.2 s after the last stay (at 1,000 a second).
        ([0.005] * 390 + [0.5, 0, -0.5] + [0.0] * 510, [0.005] * 50 + [0.5, 0, -0.5] + [0.0] * 200),
        ([0.0] * 10 + [0.5] + [0.0] * 20, [0.0] * 10 + [0.5] + [0.0] * 20),
        ([0.0] * 300, [0.0] * 300),
    ],
)
def test_the_quiet_around_what_is_read_is_cut(monkeypatch, tmp_path, made, kept):
    numpy = pytest.importorskip("numpy")
    asked = []

    def generate(_text, how):
        asked.append((how.sid, how.speed))
        return SimpleNamespace(samples=made, sample_rate=1000)

    packages = {"numpy": numpy, "sherpa_onnx": SimpleNamespace(GenerationConfig=SimpleNamespace)}
    monkeypatch.setattr(worker.Sherpa, "_package", staticmethod(packages.get))
    sherpa = worker.Sherpa(tmp_path)
    sherpa._mouth = SimpleNamespace(generate=generate)
    sound, rate = sherpa.say("Done.", "en", 3)
    assert (list(array("h", sound)), rate) == ([int(one * 32767) for one in kept], 1000)
    assert asked == [(3, 1.1)]  # (its natural pace)


@pytest.mark.usefixtures("both_here")
def test_the_process_goes_before_others_on_windows(run, monkeypatch):
    given, start = [], asyncio.create_subprocess_exec

    async def started(*args, **how):
        given.append(how)
        return await start(*args, **how)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", started)
    run(lambda voice: voice.say("Done.", 0))
    how = engine.started_with()
    assert how.items() <= given[0].items()
    # (Windows alone: raised, and still held till it is in its job)
    windows, others = (engine.started_with(one) for one in ("win32", "linux"))
    assert windows["creationflags"] & 0x8000 and "start_new_session" not in windows
    assert others == {"start_new_session": True}
    if sys.platform == "win32":
        assert how["creationflags"] == 0x8004


@pytest.mark.usefixtures("both_here")
def test_it_ends_by_itself_when_nothing_is_asked_of_it(run, monkeypatch):
    monkeypatch.setattr(engine, "IDLE", 0.2)

    async def steps(voice):
        await voice.say("Done.", 0)
        until = time.monotonic() + scaled(20)
        while voice.running or voice._process:
            assert time.monotonic() < until
            await asyncio.sleep(0.02)
        assert await voice.say("Here again.", 0)

    run(steps)


def test_without_its_models_nothing_is_started(run):
    async def steps(voice):
        with pytest.raises(NotHere):
            await voice.listen()
        with pytest.raises(NotHere):
            await voice.say("Done.", 0)
        assert not voice.running

    run(steps)


@pytest.mark.usefixtures("both_here")
def test_a_missing_package_is_said_plainly(run, monkeypatch):
    # (The real process: neither the package nor a model is opened in it.)
    if any(map(engine_has, ("sherpa_onnx", "numpy"))):
        pytest.skip("the speech package is installed here")

    async def steps(voice):
        voice.command = [sys.executable, "-m", "app.voice.worker"]
        with pytest.raises(Broken, match="is not installed"):
            await voice.say("Done.", 0)

    run(steps)


def test_the_first_text_is_read_with_nothing_more_asked(run, both_here):
    # The real process with the real numpy, whose loading is what waited (on Windows); only the
    # model is a stand-in, so that none is opened.
    if not engine_has("numpy"):
        pytest.skip("the speech package is not installed here")
    script = """
from app.voice import worker
class One(worker.Sherpa):
    def say(self, *_):
        return self._floats(bytes(2)).tobytes(), 8000
worker.main(One)"""

    async def steps(voice):
        voice.command = [sys.executable, "-c", script]
        async with asyncio.timeout(scaled(15)):
            assert await voice.say("Done.", 0)

    run(steps)


def engine_has(name: str) -> bool:
    from importlib.util import find_spec

    return find_spec(name) is not None


# What the page asks.


@pytest.fixture
def page(client, both_here):
    client.app.state.voice.command = FAKE
    client.headers.update(OWN)
    return client


def test_the_page_listens_and_has_a_text_read(page):
    status = page.get("/api/voice/models").json()
    assert [(one["name"], one["state"]) for one in status["parts"]] == [
        ("reading", "here"),
        ("listening", "here"),
    ]
    listener = page.post("/api/voice/listen").json()["listener"]
    page.post(f"/api/voice/hear?listener={listener}", content=sound(HELLO, 1.0))
    came = page.post(f"/api/voice/hear?listener={listener}&end=true", content=b"")
    assert came.json()["said"] == [
        {"text": WORDS[HELLO][0], "over": False, "order": "", "unsure": False}
    ]
    assert came.json()["note"] is None

    said = page.post("/api/voice/say", json={"text": "Done.", "voice": 21})
    assert said.headers["content-type"] == "audio/wav" and said.content[:4] == b"RIFF"
    assert page.post("/api/voice/say", json={"text": "Done.", "voice": 22}).status_code == 422
    assert page.post("/api/voice/say", json={"text": "a" * 4001}).status_code == 422

    assert page.post("/api/voice/listen").status_code == 200
    old = page.post(f"/api/voice/hear?listener={listener}", content=b"")
    assert old.status_code == 409 and "Another page" in old.json()["detail"]


def test_a_piece_of_sound_has_a_size(page):
    listener = page.post("/api/voice/listen").json()["listener"]
    at = f"/api/voice/hear?listener={listener}"
    assert page.post(at, content=sound(0, 10.1)).status_code == 413
    assert page.post(at, content=b"odd").status_code == 422


def test_only_the_apps_own_page_uses_the_voice(client, both_here):
    for method, path in [
        ("POST", "models/reading"),
        ("DELETE", "models/reading"),
        ("POST", "listen"),
        ("POST", "hear?listener=x"),
        ("POST", "say"),
    ]:
        assert client.request(method, f"/api/voice/{path}").status_code in (403, 422), path
        there = client.request(
            method,
            f"/api/voice/{path}",
            headers={"Origin": "http://elsewhere"},
            json={"text": "Done."} if path == "say" else None,
        )
        assert there.status_code == 403, path
    assert not client.app.state.voice.running


def test_without_the_models_the_page_is_told(client):
    client.headers.update(OWN)
    assert all(one["state"] == "none" for one in client.get("/api/voice/models").json()["parts"])
    for answer in (
        client.post("/api/voice/listen"),
        client.post("/api/voice/say", json={"text": "Done."}),
    ):
        assert answer.status_code == 409 and "not downloaded" in answer.json()["detail"]
    assert client.post("/api/voice/models/other").status_code == 422


def test_a_part_is_removed(page):
    page.post("/api/voice/say", json={"text": "Done."})
    left = page.delete("/api/voice/models/reading").json()["parts"]
    assert [one["state"] for one in left] == ["none", "here"]
    voice = page.app.state.voice
    assert not voice.running and not (voice.models.folder / "reading").exists()


def test_a_listening_page_does_not_fill_the_access_log():
    def shown(method: str, path: str, status: int) -> bool:
        told = ("127.0.0.1:1", method, path, "1.1", status)
        record = logging.LogRecord("uvicorn.access", 20, "", 0, "", told, None)
        return NoRawStreamReads().filter(record)

    assert not shown("POST", "/api/voice/hear?listener=a&reading=true", 200)
    assert shown("POST", "/api/voice/hear?listener=a", 503)
    assert shown("POST", "/api/voice/listen", 200)
    assert not shown("GET", "/api/agents/a/raw?after=1", 200)


def test_the_speech_process_gets_no_secret(run, both_here, monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-not-for-it")
    monkeypatch.setenv("KOLONI_PAGE_KEY", "page-not-for-it")
    told = tmp_path / "env.txt"
    script = tmp_path / "says_env.py"
    script.write_text(
        f"import os, pathlib\npathlib.Path({str(told)!r}).write_text(repr(dict(os.environ)))\n",
        "utf-8",
    )

    async def steps(voice):
        voice.command = [sys.executable, str(script)]
        with pytest.raises(Broken):
            await voice.say("Done.", 0)

    run(steps)
    assert "not-for-it" not in Path(told).read_text()
