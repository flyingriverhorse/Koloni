"""The speech models' process with a stand-in for the models (`Fake`): the sound says which words
it is by its value (`WORDS`), 0 is silence. Run as `app.voice.worker` is."""

import os
import sys
import threading
from array import array
from pathlib import Path

from app.voice import worker
from app.voice.ear import RATE

HELLO, FILES, STOP, SHORT, NOISE, CRASH, FAILS, READ, MORE = range(100, 1000, 100)
HANGS, STOP_NL, STOP_EN, BANG, WAIT = range(1000, 1500, 100)
CARD_CRASH, CARD_FAILS = 1500, 1600  # (of the graphics card alone)
WORDS = {
    HELLO: ("Merhaba, nasılsın?", "tr"),
    FILES: ("Show me the files.", "en"),
    STOP: ("Dur.", "tr"),
    SHORT: ("sim", "pt"),  # (a short "evet", its language mistaken)
    NOISE: ("Thanks for watching!", "en"),
    READ: ("Dosyaları şimdi okuyorum.", "tr"),  # what KOLONİ reads aloud
    MORE: ("and then run the tests.", "en"),
    STOP_NL: ("Dur.", "nl"),  # (its language mistaken)
    STOP_EN: ("Stop.", "en"),
    BANG: ("*BANG*", "en"),
    WAIT: ("Bekle.", "tr"),
    CARD_CRASH: ("Dosyayı aç.", "tr"),
    CARD_FAILS: ("Dosyayı kapat.", "tr"),
}


def sound(value: int, seconds: float) -> bytes:
    """`seconds` of the words `value` stands for (0: silence)."""
    return array("h", [value]).tobytes() * int(RATE * seconds)


class Fake:
    def __init__(self, folder: Path | None = None, card: bool = False) -> None:
        self.card, self.no_card = "A card" if card else "", ""
        self.wants_card = card
        self.heard: list[tuple[float, str]] = []  # seconds, language asked for
        self.hold = threading.Event()  # nothing is written down till it is set
        self.hold.set()

    def listen(self):
        return lambda part: any(array("h", part))

    def open_ears(self) -> None:
        pass

    def hear(self, heard: bytes, language: str) -> tuple[str, str]:
        self.hold.wait(30)
        self.heard.append((len(heard) / 2 / RATE, language))
        values = list(dict.fromkeys(array("h", heard)))
        if CRASH in values or (self.card and CARD_CRASH in values):
            os._exit(3)
        if self.card and CARD_FAILS in values:
            self.card, self.no_card = "", "no room on it"
        if FAILS in values:
            raise worker.Failed("no room for it")
        if HANGS in values:
            threading.Event().wait(120)
        if values and SHORT in values and language == "tr":
            return "evet", "tr"
        said = [WORDS[value] for value in values if value]
        return " ".join(text for text, _ in said), said[-1][1] if said else ""

    def say(self, text: str, language: str, voice: int) -> tuple[bytes, int]:
        if text == "crash":
            os._exit(3)
        print("a library's own words")  # (they are not to reach the frames)
        sys.stdout.flush()
        return array("h", [len(text), voice, language == "tr"]).tobytes(), 8000


if __name__ == "__main__":
    worker.main(Fake)
