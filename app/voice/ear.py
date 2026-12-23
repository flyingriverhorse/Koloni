"""Where a word begins and ends in what the microphone hears, and what of it is the user's.
Its times and rules are from Kovan (`source/voice/src/brain.rs`, AGPL-3.0-or-later, the same
author).
Times are the sound's own, counted in samples: it comes from the page in pieces."""

import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.voice.words import cuts_in, is_echo, made_up, order_of, without_repeat

RATE = 16_000
PART = 512  # the samples the voice detector takes at a time
WIDE = 2  # bytes a sample
# This long a silence ends what is said; it is written down before that, after HURRY.
PAUSE, HURRY = int(RATE * 0.65), int(RATE * 0.22)
SHORTEST = int(RATE * 0.16)  # less voice than this is a click or a cough
BEFORE = int(RATE * 0.45)  # kept from before the voice: the first syllable is not cut
# Whisper reads 30 s at most: longer is written down in parts, cut where the voice rests.
LONG, LONGEST = RATE * 22, RATE * 28
# After KOLONİ's reading ends, what the microphone hears may still be it.
ECHO = int(RATE * 0.9)
# The browser's echo canceller learns the room first: until then only "dur" and its like, or a
# whole sentence once it is over, cut in.
LEARNS = RATE * 4
KNOWN = ("tr", "en")


@dataclass
class Job:
    """Sound to write down: which speech, how much of it as it was then, and where it goes."""

    speech: int
    version: int
    sound: bytes
    over: bool
    done: "queue.Queue[Written | Exception]"


@dataclass
class Written:
    """A job's words. `sure`: they are Turkish or English - noise and echo read as others."""

    speech: int
    version: int
    text: str
    sure: bool
    used: int
    took: float


@dataclass
class Speech:
    """Something being said, or waiting for its words."""

    number: int
    over: bool  # it began while KOLONİ read aloud, or just after
    sound: bytearray
    version: int = 0
    voiced: int = 0
    quiet_since: int | None = None
    asked: int | None = None
    asked_at: int = 0
    text: tuple[int, str] | None = None
    sure: bool = False
    cut: bool = False  # it cut the reading
    order: str = ""  # the words to stop that cut it
    shorn: bool = False  # KOLONİ's own voice was taken off its start: some may be left
    goes_on: bool = False  # too long for one job: the next one is the rest of it


@dataclass
class Text:
    """A text KOLONİ reads aloud; `made`: when its sound was handed to the page, None before."""

    text: str
    made: float | None = None


@dataclass
class Read:
    """What KOLONİ read aloud lately, to know its own voice by. (Two threads use it.)"""

    texts: list[Text] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, text: str) -> Text:
        """A text whose sound is being made: kept until it is `made`, and a while after."""
        with self.lock:
            self.texts.append(one := Text(text))
        return one

    def said(self) -> str:
        with self.lock:
            return " ".join(one.text for one in self.texts)

    def quiet(self) -> None:
        """Nothing is read now: only what is about to be is kept."""
        since = time.monotonic() - 5
        with self.lock:
            self.texts = [one for one in self.texts if one.made is None or one.made > since]


def write_down(engine, job: Job) -> Written:
    """`job`'s words: in the language heard, or as Turkish where that is neither of the two."""
    began = time.monotonic()
    text, language = engine.hear(job.sound, "")
    sure = language in KNOWN
    if not sure and language and not job.over:
        text, _ = engine.hear(job.sound, "tr")  # (a short word's language is easily mistaken)
    return Written(
        job.speech,
        job.version,
        without_repeat(text),
        sure,
        len(job.sound),
        time.monotonic() - began,
    )


class Ear:
    """One listening: `feed` takes the sound as it comes, `take` says what came of it since.
    `voiced` tells whether a part of PART samples has a voice in it; `ask` has a job written down
    (`write_down`), its words put into the job's `done`."""

    def __init__(
        self, voiced: Callable[[bytes], bool], ask: Callable[[Job], None], read: Read
    ) -> None:
        self._voiced, self._ask, self._read = voiced, ask, read
        self._done: queue.Queue[Written | Exception] = queue.Queue()
        self._rest = b""
        self._before = bytearray()
        self._speech: Speech | None = None
        self._closing: list[Speech] = []  # over, their words not here yet
        self._held: list[tuple[str, bool]] = []  # the parts of a long speech written so far
        self._at = 0  # the samples heard so far
        self._voice_at = 0  # the last of them with a voice in it
        self._reading = False
        self._read_at = -ECHO
        self._heard_reading = 0
        self._interrupt = True
        self._took = 0.0
        self._count = 0
        self._partial = ""
        self._said: list[dict] = []
        self._cut = False

    def feed(self, sound: bytes, reading: bool, interrupt: bool = True) -> None:
        """The next piece of 16 kHz, 16-bit sound; `reading`: KOLONİ reads aloud in the page.
        `interrupt`: any words may cut that; else only those to stop."""
        self._reading, self._interrupt = reading, interrupt
        # (what began over the reading is known by it, however late its words come)
        waits = any(one.over for one in (self._speech, *self._closing) if one)
        if not reading and not self._just_read() and not waits:
            self._read.quiet()
        self._rest += sound
        whole = len(self._rest) // (PART * WIDE) * PART * WIDE
        for at in range(0, whole, PART * WIDE):
            self._listen(self._rest[at : at + PART * WIDE])
            self._decide()
        self._rest = self._rest[whole:]
        self._collect()

    def end(self, seconds: float) -> bool:
        """No more sound comes: what is being said is over, and its words are waited for. Whether
        they all came."""
        if self._speech is not None:
            self._close(self._speech)
        until = time.monotonic() + seconds
        while self._closing and (left := until - time.monotonic()) > 0:
            try:
                self._written(self._done.get(timeout=left))
            except queue.Empty:
                break
        self._let_go()
        return not self._closing

    def take(self) -> dict:
        """What came since the last call: the state, what is being heard, the words said."""
        said, cut, self._said, self._cut = self._said, self._cut, [], False
        state = "hearing" if self._speech else "writing" if self._closing else "quiet"
        return {"state": state, "partial": self._partial, "said": said, "cut": cut}

    def _just_read(self) -> bool:
        return self._reading or self._at - self._read_at < ECHO

    def _listen(self, part: bytes) -> None:
        """One part of the sound, added to what is being said - or kept from before it."""
        voiced = self._voiced(part)
        self._at += PART
        if self._reading:
            self._read_at = self._at
            self._heard_reading += PART
        if voiced:
            self._voice_at = self._at
            if self._speech is None:
                self._count += 1
                self._speech = Speech(
                    self._count, self._just_read(), self._before, asked_at=self._at
                )
                self._before = bytearray()
        speech = self._speech
        if speech is None:
            self._before += part
            del self._before[: max(0, len(self._before) - BEFORE * WIDE)]
            return
        speech.sound += part
        if voiced:
            speech.voiced += PART
            if speech.quiet_since is not None:  # it went on: the words so far are not all
                speech.quiet_since = None
                speech.version += 1
        elif speech.quiet_since is None:
            speech.quiet_since = self._at
            speech.version += 1

    def _write(self, speech: Speech) -> None:
        speech.asked, speech.asked_at = speech.version, self._at
        self._ask(
            Job(
                speech.number,
                speech.version,
                bytes(speech.sound),
                speech.over and not speech.cut,
                self._done,
            )
        )

    def _close(self, speech: Speech) -> None:
        """It is over: said at once where its words are here, else once they are."""
        self._speech = None
        if speech.voiced < SHORTEST:
            self._partial = ""
            return
        if speech.quiet_since is None:
            speech.version += 1  # (what was written of it is not all of it)
        if speech.asked != speech.version:
            self._write(speech)
        elif speech.text is not None and speech.text[0] == speech.version:
            self._finish(speech)
            return
        self._closing.append(speech)

    def _decide(self) -> None:
        """Whether to write it down now, and whether it is over."""
        speech = self._speech
        if speech is None:
            if self._at - self._voice_at >= PAUSE:
                self._let_go()
            return
        length = len(speech.sound) // WIDE
        if length >= LONGEST or (length >= LONG and speech.quiet_since is not None):
            speech.goes_on = True
            self._close(speech)
        elif speech.quiet_since is None:
            self._as_it_goes(speech)
        elif self._at - speech.quiet_since >= PAUSE:
            self._close(speech)
        elif speech.asked != speech.version and self._at - speech.quiet_since >= HURRY:
            if speech.voiced < SHORTEST:
                self._close(speech)
            else:
                self._write(speech)

    def _as_it_goes(self, speech: Speech) -> None:
        """Now and then while it is said: what is heard shows, and a word that cuts in is met."""
        may_cut = speech.over and not speech.cut
        answered = speech.asked is None or speech.text is not None
        every = 0.45 if may_cut else 0.9
        if (
            answered
            and (self._took < 1.1 or may_cut)
            and speech.voiced > RATE * 0.45
            and self._at - speech.asked_at > RATE * every
        ):
            speech.text = None
            self._write(speech)

    def _collect(self) -> None:
        while True:
            try:
                self._written(self._done.get_nowait())
            except queue.Empty:
                return

    def _may_cut(self, text: str, whole: bool) -> bool:
        learnt = self._heard_reading > LEARNS
        return cuts_in(text, self._interrupt and learnt, self._interrupt and whole)

    def _echo(self, text: str) -> bool:
        return is_echo(text, self._read.said())

    def _orders(self, speech: Speech, text: str) -> bool:
        """Whether it is a word to stop alone: the user's, also where the language is not sure or
        the text being read holds that word - but for what may be left of KOLONİ's own voice."""
        return bool(order_of(text)) and not (speech.shorn and self._echo(text))

    def _written(self, words: "Written | Exception") -> None:
        """Words came back: a speech that is over is said, one that goes on shows them."""
        if isinstance(words, Exception):
            raise words
        self._took = words.took
        for speech in self._closing:
            if (speech.number, speech.version) == (words.speech, words.version):
                self._closing.remove(speech)
                speech.text, speech.sure = (words.version, words.text), words.sure
                self._finish(speech)
                return
        speech = self._speech
        if speech is None or speech.number != words.speech:
            return
        waits = speech.over and not speech.cut  # (may be KOLONİ's own voice)
        orders = waits and self._orders(speech, words.text)
        # (a sentence it reads may begin with that word: whose it is shows once the speech is over)
        unknown = orders and self._echo(words.text)
        echo = waits and not orders and self._echo(words.text)
        noise = not orders and (echo or made_up(words.text) or not words.sure)
        cuts = not noise and not unknown and (orders or self._may_cut(words.text, False))
        if waits and self._reading and cuts:
            self._cut = speech.cut = True
            speech.order = words.text if orders else ""
        if (
            not echo
            and not made_up(words.text)
            and not (speech.over and ((self._reading and not speech.cut) or not words.sure))
        ):
            self._partial = words.text
        if waits and self._reading and noise:
            # So far it was KOLONİ's own voice: not part of what is said after it.
            old = min(max(0, words.used - int(RATE * 0.8) * WIDE), len(speech.sound))
            speech.shorn = speech.shorn or old > 0
            del speech.sound[:old]
            speech.voiced = max(0, speech.voiced - old // WIDE)
        speech.text, speech.sure = (words.version, words.text), words.sure

    def _finish(self, speech: Speech) -> None:
        """A speech with its words: said, unless it is noise or KOLONİ's own voice."""
        self._partial = ""
        text = speech.text[1].strip() if speech.text else ""
        if speech.order and (self._echo(text) or not cuts_in(text, False, False)):
            # The rest is KOLONİ's own voice - but "Dur, onu yapma" begins with it, and is a word.
            self._held.append((speech.order, True))
        elif not made_up(text) and self._is_the_users(speech, text):
            self._held.append((text, speech.over))
        if not speech.goes_on:
            self._let_go()

    def _is_the_users(self, speech: Speech, text: str) -> bool:
        if not speech.over:
            return True
        if not speech.cut and self._orders(speech, text):
            self._cut = True
            return True
        if self._echo(text):
            return False
        if speech.cut or not speech.sure:
            return speech.cut
        if self._reading:
            if not self._may_cut(text, True):
                return False
            self._cut = True
        return True

    def _let_go(self) -> None:
        """What was held of a long speech is said, with its last part."""
        if self._held and not self._closing:
            text = " ".join(text for text, _over in self._held)
            over = any(over for _text, over in self._held)
            self._said.append({"text": text, "over": over, "order": order_of(text)})
            self._held = []
