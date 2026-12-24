"""Writing down on the graphics card: which one is chosen, and that the processor goes on where the
card cannot (`app.voice.graphics`, `engine`, `worker`). No library, no card: stand-ins."""

import asyncio
import ctypes
import sys
import time
from array import array
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.voice import engine, graphics, models, worker
from app.voice.engine import Voice
from tests.conftest import scaled
from tests.fake_voice_worker import CARD_CRASH, CARD_FAILS, HELLO, WORDS, sound
from tests.kept_helpers import OWN
from tests.test_voice_process import (  # noqa: F401
    FAKE,
    both_here,
    card_here,
    hear,
    page,
    run,
    said_by,
)


@pytest.mark.parametrize(
    ("system", "machine", "library"),
    [
        ("win32", "AMD64", "koloni-card.dll"),
        ("win32", "ARM64", None),
        ("darwin", "arm64", "libkoloni-card.dylib"),
        ("darwin", "x86_64", None),  # (an Intel Mac, or a Python for one under Rosetta)
        ("linux", "x86_64", None),
    ],
)
def test_the_part_is_offered_where_there_is_a_library_for_it(monkeypatch, system, machine, library):
    for name, one in models.LIBRARIES.items():
        monkeypatch.setitem(models.LIBRARIES, name, models.File(one.name, 7, "0" * 64))
    part = models.card_part(system, machine)
    assert (part and [one.name for one in part.all_files]) == (
        [library, graphics.MODEL] if library else None
    )
    if part:
        assert part.size == 574_041_195 + 7
        assert all(one.path.startswith("https://") for one in part.downloads)
        # (not released: not offered)
        monkeypatch.setitem(models.LIBRARIES, (system, machine), models.File("x", 0, ""))
        assert models.card_part(system, machine) is None


def test_automatic_takes_an_nvidia_card_and_a_macs_own(monkeypatch):
    for has in (True, False):
        monkeypatch.setattr(graphics, "nvidia", lambda has=has: has)
        assert graphics.automatic("win32") is has
        assert graphics.automatic("darwin")


@pytest.mark.parametrize(
    ("ids", "found"),
    [(["pci\\ven_1002&dev_1", "PCI\\VEN_10DE&DEV_2C05"], True), (["pci\\ven_1002"], False)],
)
def test_an_nvidia_card_is_read_from_windows_registry(monkeypatch, ids, found):
    class Key(SimpleNamespace):
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def enum(_key, at):
        if at > len(ids):
            raise OSError("no more")
        return str(at)

    def value(key, _name):
        if key.at == 0:  # (one that says nothing of itself)
            raise OSError("not found")
        return ids[key.at - 1], 1

    winreg = SimpleNamespace(
        HKEY_LOCAL_MACHINE=0,
        OpenKey=lambda _key, name: Key(at=int(name) if name.isdigit() else -1),
        EnumKey=enum,
        QueryValueEx=value,
    )
    monkeypatch.setitem(sys.modules, "winreg", winreg)
    monkeypatch.setattr(sys, "platform", "win32")
    assert graphics.nvidia.__wrapped__() is found


class Library:
    """A stand-in for KOLONİ's library: what it was given, and what it says."""

    def __init__(self, opens=1234, fails=0) -> None:
        self.asked, self.loaded = [], []

        def koloni_open(model, told, size):
            self.asked.append(model)
            told.value = b"A card" if opens else b"no graphics card it can use"
            return opens

        def koloni_hear(ear, samples, count, language, prompt, found, _f, text, _t):
            self.asked.append((ear, count, samples[0] if count else None, language, prompt))
            found.value, text.value = b"tr", " Dosyayı aç. ".encode()
            return fails and count != 16_000  # (the second of silence goes well)

        self.koloni_open, self.koloni_hear = koloni_open, koloni_hear

    def load(self, path, winmode):
        self.loaded.append((path, winmode))
        return self


@pytest.mark.parametrize("system", ["win32", "darwin"])
def test_the_library_is_loaded_by_its_whole_path_and_asked(tmp_path, system):
    library = Library()
    card = graphics.Card(tmp_path, system, library.load)
    assert library.loaded == [(str(tmp_path / graphics.LIBRARY[system]), 0x900)]
    model = str(tmp_path / graphics.MODEL)
    assert library.asked[0] == (model if system == "win32" else model.encode())
    assert library.asked[1][1:] == (16_000, 0.0, b"tr", b"")
    assert card.name == "A card"
    assert card.hear(array("f", [0.5, 0.25]), "", "KOLONİ") == ("Dosyayı aç.", "tr")
    assert library.asked[2] == (1234, 2, 0.5, b"", "KOLONİ".encode())
    # (what ctypes is told of the two functions: pointers are not cut to 32 bits)
    assert library.koloni_open.restype is library.koloni_hear.argtypes[0] is ctypes.c_void_p


def test_a_card_that_cannot_be_opened_says_why(tmp_path):
    with pytest.raises(OSError, match="no graphics card it can use"):
        graphics.Card(tmp_path, "win32", Library(opens=None).load)


@pytest.mark.parametrize("fails_at", ["", "load", "open", "hear"])
def test_the_processor_goes_on_with_the_same_sound(monkeypatch, tmp_path, fails_at):
    numpy = pytest.importorskip("numpy")
    library = Library(opens=None if fails_at == "open" else 1, fails=fails_at == "hear")
    if fails_at == "load":
        monkeypatch.setattr(library, "load", lambda *_a, **_k: ctypes.CDLL(str(tmp_path / "none")))
    given, opened = [], []
    stream = SimpleNamespace(
        set_option=lambda *_: None,
        accept_waveform=lambda _rate, heard: given.append(heard),
        result=SimpleNamespace(text=" Dosyayı kapat. ", lang="<|tr|>"),
    )
    ears = SimpleNamespace(create_stream=lambda: stream, decode_stream=lambda _: None)
    sherpa = SimpleNamespace(
        OfflineRecognizer=SimpleNamespace(from_whisper=lambda *_a, **_k: opened.append(1) or ears)
    )
    monkeypatch.setattr(
        worker.Sherpa, "_package", staticmethod({"numpy": numpy, "sherpa_onnx": sherpa}.get)
    )
    monkeypatch.setattr(worker, "Card", lambda at: graphics.Card(at, "win32", library.load))
    speech = worker.Sherpa(tmp_path, card=True)
    speech.open_ears()
    assert (speech.card == "A card") is (fails_at in ("", "hear"))
    assert len(opened) == (fails_at in ("load", "open"))  # (not opened while the card writes)
    heard = array("h", [16384, 8192]).tobytes()
    said = speech.hear(heard, "tr")
    if not fails_at:
        assert said == ("Dosyayı aç.", "tr") and not opened and speech.no_card == ""
        count, first = library.asked[-1][1:3]
        assert (count, first) == (2 + 9600, 0.5)  # (as loud as for the processor, and as long)
        return
    assert said == ("Dosyayı kapat.", "tr")
    assert len(given[0]) == 2 + 9600 and float(given[0][0]) == 0.5
    assert speech.card == "" and "could not be used" in speech.no_card
    speech.hear(heard, "tr")
    assert len(opened) == 1 and len(given) == 2  # (the card is not tried again)


@pytest.mark.usefixtures("card_here")
def test_the_card_writes_by_itself_and_what_is_chosen_is_kept(run, settings):
    async def steps(voice):
        assert voice.writes() == {
            "choice": "auto",
            "by": "card",
            "card": "",
            "why": "",
            "failed": False,
        }
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]
        assert voice.writes()["card"] == "A card"
        # Chosen while it listens: the next word is written down so.
        await voice.choose("processor")
        assert await said_by(voice, listener, CARD_CRASH) == WORDS[CARD_CRASH][0]
        said = voice.writes()
        assert (said["by"], said["card"], said["why"]) == ("processor", "", "")
        again = Voice(settings.runtime_root, FAKE)  # (KOLONİ is started again)
        assert again.writer == "processor"
        (settings.runtime_root / "voice" / "writer").write_bytes(b"\xff?")
        assert Voice(settings.runtime_root, FAKE).writer == "auto"

    run(steps)


@pytest.mark.usefixtures("card_here")
def test_after_a_crash_with_the_card_the_processor_writes_till_it_is_chosen_again(run):
    async def steps(voice):
        listener = await voice.listen()
        until = time.monotonic() + scaled(20)
        while "note" not in (await hear(voice, listener, CARD_CRASH, 0.25))[0]:
            assert time.monotonic() < until
        await hear(voice, listener, 0, 1.0)  # (the rest of what was lost is not heard)
        # (the same words: the card would end the process again)
        assert await said_by(voice, listener, CARD_CRASH) == WORDS[CARD_CRASH][0]
        said = voice.writes()
        assert (said["by"], said["why"], said["failed"]) == ("processor", engine.CRASHED, True)
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) and voice.writes()["by"] == "processor"
        await voice.choose("auto")
        assert voice.writes()["by"] == "card"

    run(steps)


@pytest.mark.usefixtures("card_here")
@pytest.mark.parametrize("stopped", [False, True])
def test_a_crash_on_the_last_words_is_the_cards_too(run, stopped):
    async def steps(voice):
        listener = await voice.listen()
        await hear(voice, listener, CARD_CRASH, 0.5)
        assert "note" in await voice.hear(listener, b"", False, True)
        if stopped:
            await voice.stop()  # (nothing was asked of it after)
        assert voice.writes()["why"] == engine.CRASHED
        listener = await voice.listen()
        assert await said_by(voice, listener, CARD_CRASH) == WORDS[CARD_CRASH][0]
        assert voice.writes()["by"] == "processor"

    run(steps)


@pytest.mark.usefixtures("card_here")
@pytest.mark.parametrize("end", [False, True])
def test_a_card_that_never_opens_is_given_up(run, end):
    script = (
        "import time; from app.voice import worker; from tests.fake_voice_worker import Fake; "
        "worker.OPENS = 0.5; "
        "Fake.open_ears = lambda self: self.card and time.sleep(600); worker.main(Fake)"
    )

    async def steps(voice):
        voice.command = [sys.executable, "-c", script]
        listener = await voice.listen()
        until = time.monotonic() + scaled(20)
        with pytest.raises(engine.Broken, match="does not answer"):
            while time.monotonic() < until:
                await voice.hear(listener, b"", False, end)
                await asyncio.sleep(0.05)
        assert voice.writes()["why"] == engine.CRASHED
        assert await said_by(voice, await voice.listen(), HELLO) == WORDS[HELLO][0]

    run(steps)


@pytest.mark.usefixtures("card_here")
def test_a_card_that_ends_the_process_as_it_opens_is_tried_once(run):
    script = (
        "import os; from app.voice import worker; from tests.fake_voice_worker import Fake; "
        "Fake.open_ears = lambda self: self.card and os._exit(3); worker.main(Fake)"
    )

    async def steps(voice):
        voice.command = [sys.executable, "-c", script]
        listener = await voice.listen()
        until = time.monotonic() + scaled(20)
        while voice.writes()["why"] != engine.CRASHED:
            assert time.monotonic() < until
            await hear(voice, listener, 0, 0.25)
        assert await said_by(voice, listener, HELLO) == WORDS[HELLO][0]
        assert voice.writes()["why"] == engine.CRASHED

    run(steps)


@pytest.mark.usefixtures("card_here")
def test_a_card_that_fails_is_told_and_tried_again_by_the_next_process(run):
    async def steps(voice):
        listener = await voice.listen()
        assert await said_by(voice, listener, CARD_FAILS) == WORDS[CARD_FAILS][0]
        said = voice.writes()
        assert (said["by"], said["card"], said["why"]) == ("processor", "", "no room on it")
        await voice.stop()  # (nothing was asked of it for a while)
        listener = await voice.listen()
        assert await said_by(voice, listener, HELLO) and voice.writes()["card"] == "A card"

    run(steps)


@pytest.mark.usefixtures("card_here")
def test_a_crash_as_it_reads_aloud_is_not_the_cards(run):
    async def steps(voice):
        with pytest.raises(engine.Broken):
            await voice.say("crash", 0)
        assert await voice.say("Fine again.", 0)
        assert voice.writes()["by"] == "card"

    run(steps)


@pytest.mark.usefixtures("card_here")
def test_a_part_downloaded_or_removed_counts_from_the_next_listening(run, settings):
    at = settings.runtime_root / "voice" / "card"

    async def steps(voice):
        at.rename(at.with_name("away"))
        listener = await voice.listen()
        await said_by(voice, listener, HELLO)
        assert "not downloaded" in voice.writes()["why"]
        at.with_name("away").rename(at)
        await said_by(voice, await voice.listen(), HELLO)
        assert voice.writes()["card"] == "A card"
        await voice.remove("card")
        assert (voice.writes()["by"], voice.writes()["card"]) == ("processor", "")

    run(steps)


def test_the_page_chooses_and_is_told_why_not(page, monkeypatch, card_here):
    monkeypatch.setattr(graphics, "automatic", lambda: False)
    writer = page.get("/api/voice/models").json()["writer"]
    assert (writer["by"], "no NVIDIA" in writer["why"]) == ("processor", True)
    writer = page.put("/api/voice/writer", json={"choice": "card"}).json()["writer"]
    assert (writer["choice"], writer["by"], writer["why"]) == ("card", "card", "")
    assert page.put("/api/voice/writer", json={"choice": "other"}).status_code == 422
    listener = page.post("/api/voice/listen").json()["listener"]
    page.post(f"/api/voice/hear?listener={listener}", content=sound(HELLO, 1.0))
    assert page.post(f"/api/voice/hear?listener={listener}&end=true").json()["said"]
    assert page.get("/api/voice/models").json()["writer"]["card"] == "A card"
    monkeypatch.setattr(Path, "write_text", lambda *_: (_ for _ in ()).throw(OSError(28, "full")))
    said = page.put("/api/voice/writer", json={"choice": "auto"})
    assert (said.status_code, said.json()["detail"]) == (409, "It could not be kept: full")
    assert page.get("/api/voice/models").json()["writer"]["choice"] == "card"
    page.headers["Origin"] = "http://elsewhere"
    assert page.put("/api/voice/writer", json={"choice": "auto"}).status_code == 403


def test_without_a_library_for_this_computer_the_page_is_told(client, both_here):
    client.headers.update(OWN)
    said = client.get("/api/voice/models").json()
    assert [one["name"] for one in said["parts"]] == ["reading", "listening"]
    assert said["writer"]["by"] == "processor"
    assert "no graphics card library for this computer" in said["writer"]["why"]
    assert client.post("/api/voice/models/card").status_code == 404
    assert client.delete("/api/voice/models/card").status_code == 404
