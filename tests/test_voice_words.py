"""What is heard: the decisions on words (`app.voice.words`), and where a word begins and ends
(`app.voice.ear`), with a stand-in for the models."""

import queue

import pytest

from app.voice.ear import RATE, Ear, Read, write_down
from app.voice.words import cuts_in, is_echo, language_of, made_up, plain, without_repeat
from tests.fake_voice_worker import (
    FAILS,
    FILES,
    HELLO,
    MORE,
    NOISE,
    READ,
    SHORT,
    STOP,
    WORDS,
    Fake,
    sound,
)


def test_plain_lowers_turkish_as_turkish_does():
    assert plain("Dosyayı AÇ, İptal!") == ["dosyayı", "aç", "iptal"]


@pytest.mark.parametrize(
    ("text", "made"),
    [
        ("Altyazı M.K.", True),
        ("Thank you.", True),
        ("...", True),
        ("Altyazı dosyasını projeye ekler misin", False),
        ("thank you, now run the tests", False),
    ],
)
def test_what_whisper_makes_up_of_silence_is_known(text, made):
    assert made_up(text) is made


@pytest.mark.parametrize(
    ("text", "once"),
    [
        ("Dosyayı göster. Dosyayı göster.", "Dosyayı göster."),
        ("Show me the files. Show me the", "Show me the files."),
        ("Show me the files. Then run the tests.", "Show me the files. Then run the tests."),
        ("No. No.", "No. No."),
    ],
)
def test_a_repeat_is_dropped(text, once):
    assert without_repeat(text) == once


def test_what_cuts_in_and_what_is_an_echo():
    assert cuts_in("dur", False) and not cuts_in("peki dur", False) and cuts_in("peki dur", True)
    assert not cuts_in("şey", True) and cuts_in("tamam", True)
    assert is_echo("three files changed", "I changed three files today")
    assert not is_echo("push it now", "I changed three files today")


def test_the_language_to_read_in():
    assert language_of("Testler geçti.") == "tr"
    assert language_of("bu tamam") == "tr"
    assert language_of("The tests passed.") == "en"
    assert language_of("3 / 4") == "en"


class Heard:
    """An `Ear` with the stand-in: jobs are written down as they come, or held."""

    def __init__(self) -> None:
        self.engine, self.read, self.jobs = Fake(), Read(), queue.Queue()
        self.held = False
        self.ear = Ear(self.engine.listen(), self._ask, self.read)

    def _ask(self, job) -> None:
        if self.held:
            self.jobs.put(job)
        else:
            self._do(job)

    def _do(self, job) -> None:
        try:
            job.done.put(write_down(self.engine, job))
        except Exception as exc:
            job.done.put(exc)

    def hears(self, value: int, seconds: float, reading: bool = False) -> list[dict]:
        """`seconds` of `value` in the pieces a page sends; what each piece was answered."""
        whole = sound(value, seconds)
        piece = RATE // 2  # a quarter of a second
        came = []
        for at in range(0, len(whole), piece):
            self.ear.feed(whole[at : at + piece], reading)
            came.append(self.ear.take())
        return came


def said(came: list[dict]) -> list[str]:
    return [one["text"] for part in came for one in part["said"]]


def test_a_sentence_is_shown_as_it_is_said_and_said_once_after_a_pause():
    heard = Heard()
    came = heard.hears(HELLO, 2.0)
    assert came[-1] == {"state": "hearing", "partial": WORDS[HELLO][0], "said": [], "cut": False}
    came = heard.hears(0, 1.0)
    assert said(came) == [WORDS[HELLO][0]]
    assert came[-1] == {"state": "quiet", "partial": "", "said": [], "cut": False}


def test_a_short_rest_does_not_end_it():
    heard = Heard()
    came = heard.hears(FILES, 1.0) + heard.hears(0, 0.4) + heard.hears(MORE, 1.0)
    assert said(came) == []
    assert said(heard.hears(0, 1.0)) == [f"{WORDS[FILES][0]} {WORDS[MORE][0]}"]


def test_a_click_silence_and_made_up_words_say_nothing():
    heard = Heard()
    came = heard.hears(HELLO, 0.1) + heard.hears(0, 3.0) + heard.hears(NOISE, 1.0)
    came += heard.hears(0, 1.0)
    assert said(came) == []
    assert came[-1]["state"] == "quiet"


def test_another_language_is_written_down_again_as_turkish():
    heard = Heard()
    heard.hears(SHORT, 0.4)
    assert said(heard.hears(0, 1.0)) == ["evet"]
    assert heard.engine.heard[-1][1] == "tr"


def test_words_that_come_late_are_waited_for():
    heard = Heard()
    heard.held = True
    came = heard.hears(HELLO, 1.0) + heard.hears(0, 2.0)
    assert said(came) == [] and came[-1]["state"] == "writing"
    while not heard.jobs.empty():
        heard._do(heard.jobs.get())
    assert said(heard.hears(0, 0.25)) == [WORDS[HELLO][0]]


def test_a_long_speech_is_written_in_parts_and_said_whole():
    heard = Heard()
    came = heard.hears(FILES, 20) + heard.hears(MORE, 20) + heard.hears(0, 1)
    (whole,) = said(came)
    assert whole.startswith(WORDS[FILES][0]) and whole.endswith(WORDS[MORE][0])
    assert max(seconds for seconds, _ in heard.engine.heard) < 30


def test_the_end_says_what_was_being_said():
    heard = Heard()
    heard.hears(HELLO, 1.0)
    heard.ear.end(1)
    assert heard.ear.take()["said"] == [{"text": WORDS[HELLO][0], "over": False}]


def test_its_own_voice_is_not_the_users():
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    came = heard.hears(READ, 6.0, reading=True) + heard.hears(0, 1.0, reading=True)
    # ...nor just after the reading ended.
    came += heard.hears(READ, 0.5) + heard.hears(0, 1.0)
    assert said(came) == [] and not any(part["cut"] for part in came)


def test_stop_cuts_the_reading_at_once_and_a_sentence_once_the_echo_is_learnt():
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    assert any(part["cut"] for part in heard.hears(STOP, 1.5, reading=True))
    assert said(heard.hears(0, 1.0)) == ["Dur."]

    heard = Heard()
    heard.read.add(WORDS[READ][0])
    assert not any(part["cut"] for part in heard.hears(FILES, 1.5, reading=True))
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    heard.hears(0, 5.0, reading=True)
    came = heard.hears(FILES, 1.5, reading=True)
    assert any(part["cut"] for part in came)
    came += heard.hears(0, 1.0)
    assert [one for part in came for one in part["said"]] == [
        {"text": WORDS[FILES][0], "over": True}
    ]


def test_a_model_that_fails_is_told():
    heard = Heard()
    with pytest.raises(Exception, match="no room"):
        heard.hears(FAILS, 1.0)
        heard.hears(0, 1.0)
