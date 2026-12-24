"""Where a word begins and ends in what the microphone hears, and what of it is the user's.
Its times and rules are from Kovan (`source/voice/src/brain.rs`, AGPL-3.0-or-later, the same
author).
Times are the sound's own, counted in samples: it comes from the page in pieces."""

import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import cache

from app.voice.words import (
    agrees,
    begins_there,
    cuts_in,
    language_of,
    made_up,
    order_after,
    order_of,
    plain,
    sentence_ends,
    whose,
    without_repeat,
    words_there,
)

RATE = 16_000
PART = 512  # the samples the voice detector takes at a time
WIDE = 2  # bytes a sample
# This long a silence ends a part of what is said; it is written down before that, after HURRY.
# A word to stop alone acts then. Any other words wait for the rest of the user's `pause`
# (`Ear.feed`): what they say within it is one message, its parts in order.
PAUSE, HURRY = int(RATE * 0.65), int(RATE * 0.22)
# ...and for so long where Whisper wrote no end of a sentence: they paused to think. Measured on 24
# recordings (23 Dec 2026): 12 of 12 whole ones ended in one, 7 of 12 cut ones did not.
# shortcut: a cut one may end in a full stop (5 of 12): the Orchestrator settles those (`MAY_GO_ON`)
UNFINISHED = RATE * 4
SHORTEST = int(RATE * 0.16)  # less voice than this is a click or a cough
BEFORE = int(RATE * 0.45)  # kept from before the voice: the first syllable is not cut
# Whisper reads 30 s at most: longer is written down in parts, cut where the voice rests.
LONG, LONGEST = RATE * 22, RATE * 28
# A part with no more voice than this is looked at alone too: it may be a word to stop, or a noise.
ORDER = int(RATE * 1.5)
# After KOLONİ's reading ends, what the microphone hears may still be it.
ECHO = int(RATE * 0.9)
# After so long a reading with no voice heard, its own does not come in here: one that begins then
# is the user's, and the reading stands still for it at once (`holds`) - "Dur" alone took 2.8 s to
# be written down on half the processor (24 Dec 2026), and a short answer was over by then.
UNHEARD = int(RATE * 0.8)
# Words that cut a reading are heard twice, the second time with so much more sound: nearly the same
# sound is misheard the same way twice. (A fast engine writes down every 0.45 s: its own voice from
# the speakers cut the reading in 3 of 4, on the graphics card, 25 Dec 2026.) So it takes two such
# steps as they go on, and words over sooner than a second are too few to tell.
APART = int(RATE * 0.7)
KNOWN = ("tr", "en")
# What a speech can be the echo of: the text read as it begins, the one before, and the next, which
# the page asks for ahead - and those read since. (All of a long answer holds any sentence's words.)
NEAR = 3


@dataclass
class Job:
    """Sound to write down: which speech, how much of it as it was then, and where it goes.
    `language`: that of what KOLONİ reads aloud, or just read; "" where it reads nothing.
    `before`: the sound of the held part `joins`, which it goes on from: they are written down as
    one. `alone`: it may be a word to stop by itself. `at`: the samples heard by then."""

    speech: int
    version: int
    sound: bytes
    language: str
    done: "queue.Queue[Written | Exception]"
    before: bytes = b""
    joins: int = 0
    alone: bool = False
    at: int = 0


@dataclass
class Written:
    """A job's words. `sure`: Whisper took them for Turkish or English by itself. `other`: the same
    sound in the other of the two, where it was not in the language KOLONİ reads. `joins`: the held
    part whose words it has as well; 0: none. `at`: the job's."""

    speech: int
    version: int
    text: str
    sure: bool
    used: int
    took: float
    other: str = ""
    joins: int = 0
    at: int = 0


@dataclass
class Speech:
    """Something being said, or waiting for its words."""

    number: int
    over: bool  # KOLONİ read aloud as it began, or just before: it may be its voice
    since: int  # the first of the texts it can be the echo of
    began: int  # the samples heard before it
    sound: bytearray
    version: int = 0
    voiced: int = 0
    quiet_since: int | None = None
    asked: int | None = None
    asked_at: int = 0
    text: tuple[int, str] | None = None
    cut: bool = False  # it cut the reading
    order: str = ""  # the words to stop that cut it
    text_at: int = 0  # the samples heard by the last words written of it
    clear: list[tuple[int, str]] = field(default_factory=list)  # those not as what was read, when
    agreed: bool = False  # ...and the last agreed with those APART before it: it is the user
    shorn: bool = False  # KOLONİ's own voice was taken off its start: some may be left
    aloud: bool = False  # KOLONİ read aloud during it, not only before
    goes_on: bool = False  # too long for one job: the next one is the rest of it
    joins: int = 0  # the held part whose words `text` has as well
    alien: bool = False  # it began after UNHEARD: not KOLONİ's own voice
    holds: bool = False  # ...and is no click: the reading stands still till it is settled


@dataclass
class Text:
    """A text KOLONİ reads aloud; `made`: when its sound was handed to the page, None before."""

    text: str
    number: int
    made: float | None = None


@dataclass
class Read:
    """What KOLONİ read aloud lately, to know its own voice by. (Two threads use it.)"""

    texts: list[Text] = field(default_factory=list)
    count: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, text: str) -> Text:
        """A text whose sound is being made: kept until it is `made`, and a while after."""
        with self.lock:
            self.texts.append(one := Text(text, self.count))
            self.count += 1
        return one

    def said(self, since: int = 0) -> str:
        with self.lock:
            return " ".join(one.text for one in self.texts if one.number >= since)

    def quiet(self) -> None:
        """Nothing is read now: only what is about to be is kept."""
        since = time.monotonic() - 5
        with self.lock:
            self.texts = [one for one in self.texts if one.made is None or one.made > since]


def write_down(engine, job: Job) -> Written:
    """`job`'s words. A short word's language is easily mistaken ("Dur" is heard as Russian), and
    an echo's: what is in neither of the two is heard again as what KOLONİ reads (Turkish where it
    reads nothing), and over a reading in the other of the two as well.
    What goes on from a held part is written down with it: apart, each half's end is guessed, and
    of the user's own sentences with a pause 56 % of the words were wrong - joined 16 % (measured
    23 Dec 2026; Whisper reads a window of 30 s whatever is in it, so that takes no longer)."""
    began = time.monotonic()
    if job.before:
        if job.alone:
            alone = write_down(engine, replace(job, before=b"", joins=0))
            # (what is made up of a noise stays apart: joined, it may go in with the user's words)
            # shortcut: not known of a longer noise; look at every part alone if one gets in
            if order_of(alone.text) or (plain(alone.text) and made_up(alone.text)):
                return alone
        whole = replace(job, sound=job.before + job.sound, before=b"")
        words = write_down(engine, whole)
        return replace(words, used=len(job.sound), took=time.monotonic() - began)
    read, other = job.language or "tr", ""
    in_read = cache(lambda: engine.hear(job.sound, read)[0])
    # (a word to stop over the reading is met with one writing down)
    if job.language and job.alone and order_of(in_read()):
        took = time.monotonic() - began
        used = len(job.sound)
        return Written(job.speech, job.version, in_read(), True, used, took, at=job.at)
    text, language = engine.hear(job.sound, "")
    sure = language in KNOWN
    if not sure and language:
        text = in_read()
    if job.language and language and language != read:
        other = in_read() if sure else engine.hear(job.sound, "en" if read == "tr" else "tr")[0]
    return Written(
        job.speech,
        job.version,
        without_repeat(text),
        sure,
        len(job.sound),
        time.monotonic() - began,
        without_repeat(other),
        job.joins,
        job.at,
    )


class Ear:
    """One listening: `feed` takes the sound as it comes, `take` says what came of it since.
    `voiced` tells whether a part of PART samples has a voice in it; `ask` has a job written down
    (`write_down`), its words put into the job's `done`. `missed`: the beginning of what is being
    said was lost with the process before this one."""

    def __init__(
        self,
        voiced: Callable[[bytes], bool],
        ask: Callable[[Job], None],
        read: Read,
        missed: bool = False,
    ) -> None:
        self._voiced, self._ask, self._read = voiced, ask, read
        self.missed = missed  # nothing is taken till the user pauses: it is half a sentence
        self._paused = 0  # how long they have, while it is so
        self._done: queue.Queue[Written | Exception] = queue.Queue()
        self._rest = b""
        self._before = bytearray()
        self._speech: Speech | None = None
        self._closing: list[Speech] = []  # over, their words not here yet
        self._held: list[dict] = []  # what is written so far of what may still go on
        self._held_at = 0  # where the last of it ended
        self._pause = PAUSE  # so long a silence after it, and it is said
        self._thinks = PAUSE  # ...where it does not end as a sentence
        self._at_once = False  # ...or at once: the user pressed Send
        self._at = 0  # the samples heard so far
        self._reading = False
        self._read_at = -ECHO
        self._unheard = 0  # how long it reads with no voice heard
        self._echoes = False  # its own voice was heard in this listening: `holds` no more
        self._interrupt = True
        self._took = 0.0
        self._count = 0
        self._partial = ""
        self._partial_joins = 0  # the held part whose words it has as well
        self._said: list[dict] = []
        self._cut = False

    def feed(
        self,
        sound: bytes,
        reading: bool,
        interrupt: bool = True,
        pause: float = 0.0,
        now: bool = False,
    ) -> None:
        """The next piece of 16 kHz, 16-bit sound; `reading`: KOLONİ reads aloud in the page.
        `interrupt`: any words may cut that; else only those to stop. `pause`: the seconds of
        silence that end what the user says (PAUSE at least; UNFINISHED within a sentence), 0 for
        parts that need not be whole; `now`: it is over with this piece."""
        self._reading, self._interrupt = reading, interrupt
        self._pause = max(PAUSE, int(RATE * pause))
        self._thinks = max(self._pause, UNFINISHED if pause else 0)
        # (what began over the reading is known by it, however late its words come)
        waits = any(one.over for one in self._open())
        if not reading and not self._just_read() and not waits:
            self._read.quiet()
        self._rest += sound
        whole = len(self._rest) // (PART * WIDE) * PART * WIDE
        for at in range(0, whole, PART * WIDE):
            self._listen(self._rest[at : at + PART * WIDE])
            self._decide()
        self._rest = self._rest[whole:]
        if now:
            self._at_once = True
            if self._speech is not None:
                self._close(self._speech)
        self._collect()
        if now:
            self._let_go()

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
        self._let_go(now=True)
        return not self._closing

    def take(self) -> dict:
        """What came since the last call: the state ("waiting": it is said soon, unless the user
        goes on), what is being heard, the words said; `holds`: the reading stands still, the
        user may have begun to speak over it."""
        said, cut, self._said, self._cut = self._said, self._cut, [], False
        state = "hearing" if self._speech else "writing" if self._closing else "quiet"
        if state == "quiet" and self._held:
            state = "waiting"
        again = self._partial_joins if self._partial else 0
        parts = [one["text"] for one in self._held if not one["unsure"] and one["number"] != again]
        partial = " ".join(filter(None, (*parts, self._partial)))
        holds = not self._echoes and any(one.holds and not one.cut for one in self._open())
        return {"state": state, "partial": partial, "said": said, "cut": cut, "holds": holds}

    def _open(self) -> list[Speech]:
        """What is being said, or waits for its words."""
        return [one for one in (self._speech, *self._closing) if one]

    def _just_read(self) -> bool:
        return self._reading or self._at - self._read_at < ECHO

    def _listen(self, part: bytes) -> None:
        """One part of the sound, added to what is being said - or kept from before it."""
        voiced = self._voiced(part)
        self._at += PART
        if self.missed:
            self._paused = 0 if voiced else self._paused + PART
            # (over a reading all is heard: "Dur" is not to wait for its end)
            self.missed = not self._reading and self._paused < self._pause
            voiced = voiced and not self.missed
        if self._reading:
            self._read_at = self._at
            if self._speech is not None and not self._speech.over:
                self._read_into(self._speech)
        if voiced and self._speech is None:
            self._count += 1
            self._speech = Speech(
                self._count,
                self._just_read(),
                self._read.count - NEAR,
                self._at,
                self._before,
                asked_at=self._at,
                alien=self._reading and self._unheard >= UNHEARD,
            )
            self._before = bytearray()
        if voiced or not self._just_read():
            self._unheard = 0
        elif self._reading and not any(one.holds for one in self._open()):
            self._unheard += PART  # (standing still, it is not heard for that reason)
        speech = self._speech
        if speech is not None and self._reading:
            speech.aloud = True
        if speech is None:
            self._before += part
            del self._before[: max(0, len(self._before) - BEFORE * WIDE)]
            return
        speech.sound += part
        if voiced:
            speech.voiced += PART
            speech.holds = speech.holds or (speech.alien and speech.voiced >= SHORTEST)
            if speech.quiet_since is not None:  # it went on: the words so far are not all
                speech.quiet_since = None
                speech.version += 1
        elif speech.quiet_since is None:
            speech.quiet_since = self._at
            speech.version += 1

    def _read_into(self, speech: Speech) -> None:
        """KOLONİ begins to read while something is said: what came before is the user's own and is
        taken by itself, what comes now may be KOLONİ's voice. A sentence still going on is said
        with its rest; its last syllable is in both."""
        speech.goes_on = speech.quiet_since is None
        if speech.goes_on and speech.voiced < BEFORE:  # (too short to cut: "Dur" stays whole)
            speech.over, speech.goes_on = True, False
            return
        if speech.goes_on:
            self._before = speech.sound[-BEFORE * WIDE :]
        self._close(speech)

    def _goes_on_from(self, speech: Speech) -> dict | None:
        """The held part it is written down with, their sounds one after the other: the last one,
        where both are the user's own voice alone and it is not too long for that. (The silence
        between them is as it was, but for what is over a second of it: `PAUSE` is in the first
        part, `BEFORE` in the next.)"""
        last = self._held[-1] if self._held else None
        if last is None or not last["sound"] or speech.over or speech.aloud:
            return None
        whole = len(last["sound"]) + len(speech.sound)
        return last if whole <= LONGEST * WIDE else None

    def _settled(self, speech: Speech) -> bool:
        """Whether its words are those of the held part before it too, as it is now - or a word to
        stop or a noise, which stand alone."""
        held = self._goes_on_from(speech)
        if speech.joins == (held["number"] if held else 0):
            return True
        text = speech.text[1] if speech.text else ""
        return not speech.goes_on and bool(order_of(text) or (plain(text) and made_up(text)))

    def _write(self, speech: Speech) -> None:
        speech.asked, speech.asked_at = speech.version, self._at
        # (to its end, cut or not: the word that cut it is to be heard so again)
        read = self._read.said(speech.since) if speech.over or speech.aloud else ""
        held = self._goes_on_from(speech)
        rests = speech.quiet_since is not None or speech is not self._speech
        self._ask(
            Job(
                speech.number,
                speech.version,
                bytes(speech.sound),
                language_of(read) if read else "",
                self._done,
                held["sound"] if held else b"",
                held["number"] if held else 0,
                # (over a reading as it goes, too: the whole word waits till that job is done)
                (rests or bool(read)) and not speech.goes_on and speech.voiced <= ORDER,
                self._at,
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
        here = speech.text is not None and speech.text[0] == speech.version
        if speech.asked == speech.version and here:
            if not self._closing and self._settled(speech):
                self._finish(speech, new=False)
                return
            self._write(speech)
        elif speech.asked != speech.version:
            self._write(speech)
        self._closing.append(speech)

    def _decide(self) -> None:
        """Whether to write it down now, and whether it is over."""
        speech = self._speech
        if speech is None:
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

    def _whose(self, speech: Speech, text: str) -> str:
        return whose(text, self._read.said(speech.since)) if speech.over else ""

    def _taken(self, speech: Speech, words: Written) -> str:
        """Its words - or as the other language has them, where those are KOLONİ's own voice or a
        word to stop."""
        if not words.other or order_of(words.text):
            return words.text
        for one in (words.text, words.other):
            if plain(one) and self._whose(speech, one) == "own":
                return one
        # (An answer just after an English reading, in no known language, is Turkish as ever.)
        after = not words.sure and not speech.aloud
        turkish = after and language_of(self._read.said(speech.since)) == "en"
        return words.other if turkish or order_of(words.other) else words.text

    def _hears(self, speech: Speech, text: str, near: str) -> bool:
        """What is heard of it now, over the reading: whether it agrees with what was before - and,
        for `agreed`, with what was APART before too."""
        before = [] if near else speech.clear
        apart = [words for at, words in before if speech.text_at - at >= APART]
        stays = bool(before) and agrees(before[-1][1], text)
        speech.agreed = stays and bool(apart) and agrees(apart[-1], text)
        speech.clear = [] if near else [*before, (speech.text_at, text)]
        return stays

    def _orders(self, speech: Speech, text: str) -> bool:
        """Whether it is a word to stop alone: the user's, also where the text being read holds
        that word - but for what may be left of KOLONİ's own voice."""
        return bool(order_of(text)) and not (speech.shorn and self._whose(speech, text) == "own")

    def _of_the_user(self, speech: Speech, text: str) -> str:
        """`text`, or the words to stop alone where the rest of it is KOLONİ's own voice."""
        return (speech.over and order_after(text, self._read.said(speech.since))) or text

    def _written(self, words: "Written | Exception") -> None:
        """Words came back: a speech that is over is said, one that goes on shows them."""
        if isinstance(words, Exception):
            raise words
        self._took = words.took
        for speech in self._closing:
            if (speech.number, speech.version) == (words.speech, words.version):
                speech.text = (words.version, self._taken(speech, words))
                speech.text_at = words.at
                speech.joins = words.joins
                if speech is not self._closing[0] or not self._settled(speech):
                    self._write(speech)  # (what is before it came since: again, with that)
                    return
                self._closing.remove(speech)
                self._finish(speech)
                return
        speech = self._speech
        if speech is None or speech.number != words.speech:
            return
        if words.joins and speech.over:  # (KOLONİ began to read since: it is looked at alone)
            speech.asked = None
            return
        speech.text_at = words.at
        waits = speech.over and not speech.cut  # (may be KOLONİ's own voice)
        heard = self._taken(speech, words)
        text = self._of_the_user(speech, heard)
        orders = waits and self._orders(speech, text)
        # (a sentence it reads may begin with that word: whose it is shows once the speech is over)
        unknown = orders and begins_there(text, self._read.said(speech.since))
        near = self._whose(speech, heard) if waits and not orders else ""
        echo = near == "own"
        noise = not orders and (echo or made_up(heard))
        stays = False
        if orders:
            cuts = not unknown
        else:  # (what is made up tells nothing of what was heard before it)
            stays = (echo or not noise) and self._hears(speech, heard, near)
            cuts = stays and speech.agreed and cuts_in(text, self._interrupt)
            noise = noise or not (words.sure or stays)
        if waits and self._reading and cuts:
            self._cut = speech.cut = True
            speech.order = text if orders else ""
        if (
            not echo
            and not made_up(heard)
            and not (speech.over and self._reading and not speech.cut)
        ):
            self._partial, self._partial_joins = heard, words.joins
        if waits and self._reading and noise and (not echo or len(heard.split()) >= 3):
            # So far it was KOLONİ's own voice: not part of what is said after it. (A word or two of
            # it may begin a sentence of the user's.)
            old = min(max(0, words.used - int(RATE * 0.8) * WIDE), len(speech.sound))
            speech.shorn = speech.shorn or old > 0
            del speech.sound[:old]
            speech.voiced = max(0, speech.voiced - old // WIDE)
        speech.text, speech.joins = (words.version, heard), words.joins
        if echo:
            self._echoes = True
            self._let_go(now=True)  # (what the user said before does not wait for its end)

    def _finish(self, speech: Speech, new: bool = True) -> None:
        """A speech with its words: said, unless it is noise or KOLONİ's own voice. Whether it is an
        order shows now, not as it goes: "Dur" may become "Durum ne?". `new`: its words came just
        now, else they were met as it went."""
        self._partial = ""
        text = self._of_the_user(speech, speech.text[1].strip() if speech.text else "")
        near = self._whose(speech, text)
        if speech.order and not order_of(text):
            rest_is_own = words_there(text, self._read.said(speech.since)) >= 0.7
            if rest_is_own or made_up(text):
                text = speech.order
        over = speech.aloud  # (at any moment of it: KOLONİ's own voice may be in it)
        order = "" if speech.goes_on else order_of(text)  # (half of it: "Dur" of "Durum ne?")
        unsure = False
        if order:
            if not speech.over or speech.cut or self._orders(speech, text):
                self._cut = self._cut or (over and not speech.cut)
                self._say_held()  # (an order is no part of what was said before it)
                self._said.append({"text": text, "over": over, "order": order, "unsure": False})
        elif not made_up(text) and (kept := self._kept(speech, text, near, new)):
            unsure = kept == "unsure"
            self._hold(speech, text, over, unsure)
        self._echoes = self._echoes or (near == "own" and not order)
        self._let_go(now=not speech.goes_on and (unsure or near == "own"))

    def _hold(self, speech: Speech, text: str, over: bool, unsure: bool) -> None:
        """Its words wait for what the user may still say - in place of the held part's they were
        written down with. What adds no word to those is a noise: they wait no longer for it."""
        joined = bytes(speech.sound)
        if speech.joins:
            if plain(text) == plain(self._held[-1]["text"]):
                return
            joined = self._held.pop()["sound"] + joined
        last = self._held[-1] if self._held else None
        if (over or unsure) and last and not (last["over"] or last["goes_on"]):
            self._say_held()  # (whole, and the user's own: it is not marked with this one)
        full = speech.goes_on or len(joined) >= LONG * WIDE
        self._held.append(
            {
                "text": text,
                "over": over or unsure,
                "unsure": unsure,
                "goes_on": speech.goes_on,
                "number": speech.number,
                # (what may hold KOLONİ's own voice, or is full, is written down with no other)
                "sound": b"" if over or unsure or full else joined,
            }
        )
        self._held_at = self._at if speech.quiet_since is None else speech.quiet_since

    def _kept(self, speech: Speech, text: str, near: str, new: bool) -> str:
        """What becomes of a speech's words: "said"; "unsure", told so, where they may be KOLONİ's
        own voice; "" where they are, or are too few to tell. `near`: as `whose`."""
        if not speech.over:
            return "said"
        if speech.cut or not speech.aloud:
            return "said" if not near else "unsure" if speech.cut or near == "maybe" else ""
        if near == "own" or (self._reading and not cuts_in(text, self._interrupt)):
            return ""
        if new:
            self._hears(speech, text, near)
        if near or not speech.agreed:
            return "unsure"
        self._cut = self._cut or self._reading
        return "said"

    def _let_go(self, now: bool = False) -> None:
        """What is held is said, all its parts as one: `now`, or once the user was quiet for
        `_pause` after it (`_thinks` where its last words do not end a sentence) - till now, or
        till what they are saying now began."""
        if self._closing:
            return
        until = self._speech.began if self._speech is not None else self._at
        whole = not self._held or sentence_ends(self._held[-1]["text"])
        pause = self._pause if whole else self._thinks
        if now or self._at_once or until - self._held_at >= pause:
            self._say_held()
        self._at_once = False

    def _say_held(self) -> None:
        if self._held:
            over, unsure = (any(one[mark] for one in self._held) for mark in ("over", "unsure"))
            text = " ".join(one["text"] for one in self._held)
            order = "" if unsure else order_of(text)
            self._said.append({"text": text, "over": over, "order": order, "unsure": unsure})
            self._held = []
