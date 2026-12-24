"""What is heard: the decisions on words (`app.voice.words`), and where a word begins and ends
(`app.voice.ear`), with a stand-in for the models."""

import queue

import pytest

from app.voice import ear
from app.voice.ear import RATE, Ear, Read, write_down
from app.voice.words import (
    agrees,
    cuts_in,
    language_of,
    made_up,
    order_after,
    order_of,
    plain,
    whose,
    without_repeat,
)
from tests.fake_voice_worker import (
    BANG,
    FAILS,
    FILES,
    HELLO,
    MORE,
    NOISE,
    READ,
    SHORT,
    STOP,
    STOP_EN,
    STOP_NL,
    WAIT,
    WORDS,
    Fake,
    sound,
)


def is_echo(heard: str, spoken: str) -> bool:
    return whose(heard, spoken) == "own"


def test_plain_lowers_turkish_as_turkish_does():
    assert plain("Dosyayı AÇ, İptal!") == ["dosyayı", "aç", "iptal"]


@pytest.mark.parametrize(
    ("text", "made"),
    [
        ("Altyazı M.K.", True),
        ("Thank you.", True),
        ("...", True),
        ("*BANG*", True),
        ("[Müzik] (coughs) ♪ la la ♪", True),
        ("*BANG* Run the tests", False),
        ("Bu, bu, bu, bu, bu", True),
        ("Hayır, hayır, hayır!", False),
        ("Dur, dur, dur!", False),
        ("Altyazı dosyasını projeye ekler misin", False),
        ("thank you, now run the tests", False),
    ],
)
def test_what_whisper_makes_up_of_silence_is_known(text, made):
    assert made_up(text) is made


@pytest.mark.parametrize(
    ("text", "made"),
    [
        (
            "Bu dizinin betimlemesi TRT tarafından Sesli Betimleme Derneğine yaptırılmıştır.",
            True,
        ),
        ("Bu dizinin betimlemesi için teşekkür ederim.", True),
        ("Bu dizinin betimlemesi", True),
        ("betimleme yaz", False),
        ("Bu dizinin betimlemesini yaz.", False),  # (a folder's)
        ("Teşekkür ederim, TRT dizisini aç.", False),
    ],
)
def test_the_line_on_a_described_series_is_known(text, made):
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
    assert not cuts_in("3-4-3-3", True)  # (numbers are not words)
    assert is_echo("three files today", "I changed three files today")
    assert not is_echo("today three files changed", "I changed three files today")  # (its words)
    assert not is_echo("push it now", "I changed three files today")
    assert is_echo("bu", "Bu tamam") and not is_echo("bu", "Bulut tamam")
    assert not is_echo("3", "Üç yol var") and is_echo("3", "1, 2 ya da 3")
    assert is_echo("Dosyaları", "Üç dosya") and is_echo("Dosyada", "Dosyayı açtım")


def test_a_word_to_stop_after_its_own_voice_is_heard():
    assert order_after("Testler geçti. Dur, dur!", ALOUD) == "dur dur"
    assert order_after("start it again. Stop.", "Press Stop, then start it again now.") == "stop"
    # (what it reads goes on so, the rest is not its own, or there is no word to stop)
    assert order_after("Then press stop", "Then press Stop, and start it again.") == ""
    assert order_after("Şunu hemen durdur", ALOUD) == order_after("Testler geçti", ALOUD) == ""


@pytest.mark.parametrize(
    ("read", "said"),
    [
        (
            "I changed the store so that it waits for the event, and I added a test for it. All the "
            "tests in that folder pass now. The same pattern is used in the settings page.",
            ["Show me the test", "What is the event for?", "Run the tests in the store folder"],
        ),
        (
            "Depoyu olayı bekleyecek şekilde değiştirdim ve bunun için bir test ekledim. O "
            "klasördeki bütün testler şimdi geçiyor. Aynı düzen ayarlar sayfasında da var.",
            ["Şimdi bütün testleri çalıştır", "Testleri değiştir", "Hangi klasörü değiştirdin?"],
        ),
    ],
)
def test_what_follows_up_on_the_reading_is_no_echo_of_it(read, said):
    assert [text for text in said if is_echo(text, read)] == []


ALOUD = (
    "Testler geçti, üç dosya değişti. Şimdi rehberi güncelliyorum, sonra da değişiklik notunu "
    "yazıyorum."
)
# What Whisper made of it from the speakers (measured, with no or a weak echo canceller).
OWN = (
    "Testler geçti, 3 dosyayı...",
    "Testler geçti 3 dosyada.",
    "Testler geçti. 3-4-3-3-3-3-3-3",
)


@pytest.mark.parametrize(
    ("text", "order"),
    [
        ("Dur.", "stop"),
        ("DURDUR!", "stop"),
        ("Dur, dur!", "stop"),
        ("İptal.", "stop"),
        ("Iptal", "stop"),
        ("Yeter.", "stop"),
        ("Bekle.", "hush"),
        ("WAIT!", "hush"),
        ("Sus", "hush"),
        ("Sesi kapat.", "end"),
        ("STOP LISTENING", "end"),
        ("Stop the server.", ""),
        ("...", ""),
    ],
)
def test_a_word_said_alone_may_be_an_order(text, order):
    assert order_of(text) == order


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
        self.interrupt = True
        self.pause = 0.0
        self.now = False  # Send is pressed, with the next piece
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

    def writes(self) -> None:
        """What was held is written down now."""
        while not self.jobs.empty():
            self._do(self.jobs.get())

    def hears(self, value: int, seconds: float, reading: bool = False) -> list[dict]:
        """`seconds` of `value` in the pieces a page sends; what each piece was answered."""
        whole = sound(value, seconds)
        piece = RATE // 2  # a quarter of a second
        came = []
        for at in range(0, len(whole), piece):
            now, self.now = self.now, False
            self.ear.feed(whole[at : at + piece], reading, self.interrupt, self.pause, now)
            came.append(self.ear.take())
        return came


def said(came: list[dict]) -> list[str]:
    return [one["text"] for part in came for one in part["said"]]


def test_a_sentence_is_shown_as_it_is_said_and_said_once_after_a_pause():
    heard = Heard()
    came = heard.hears(HELLO, 2.0)
    nothing = {"said": [], "cut": False, "holds": False}
    assert came[-1] == {"state": "hearing", "partial": WORDS[HELLO][0], **nothing}
    came = heard.hears(0, 1.0)
    assert said(came) == [WORDS[HELLO][0]]
    assert came[-1] == {"state": "quiet", "partial": "", **nothing}


def test_a_short_rest_does_not_end_it():
    heard = Heard()
    came = heard.hears(FILES, 1.0) + heard.hears(0, 0.4) + heard.hears(MORE, 1.0)
    assert said(came) == []
    assert said(heard.hears(0, 1.0)) == [f"{WORDS[FILES][0]} {WORDS[MORE][0]}"]


def test_a_pause_within_the_users_own_is_one_message_its_halves_in_order_written_down_together():
    heard = Heard()
    heard.pause = 1.5
    came = heard.hears(FILES, 1.0) + heard.hears(0, 1.2)
    assert said(came) == []
    assert (came[-1]["state"], came[-1]["partial"]) == ("waiting", WORDS[FILES][0])
    writes = len(heard.engine.heard)
    came = heard.hears(MORE, 0.5)
    assert came[-1]["partial"].startswith(WORDS[FILES][0])
    came += heard.hears(0, 1.25)
    # (the second alone, as it may be a word to stop, then both halves and the silence between)
    alone, whole = (seconds for seconds, _ in heard.engine.heard[writes:])
    assert said(came) == [] and alone < 1.3 and 2.9 < whole < 3.1
    both = f"{WORDS[FILES][0]} {WORDS[MORE][0]}"
    assert came[-1]["partial"] == both
    came = heard.hears(0, 0.5)
    assert said(came) == [both]
    assert (came[-1]["state"], came[-1]["partial"]) == ("quiet", "")


def test_the_words_of_both_halves_written_together_take_the_place_of_the_firsts(monkeypatch):
    # (as the user's own, 23 Dec 2026: "kaydet Ama geniş gibi", each half written down apart)
    monkeypatch.setitem(WORDS, MORE, ("ama geniş gibi", "tr"))
    heard = Heard()
    heard.pause = 1.5
    hear = heard.engine.hear

    def joined(sound, language):
        text, spoken = hear(sound, language)
        both = text == f"{WORDS[FILES][0]} ama geniş gibi"
        return ("Değişiklikleri kaydet ama henüz gönderme.", "tr") if both else (text, spoken)

    monkeypatch.setattr(heard.engine, "hear", joined)
    came = heard.hears(FILES, 1.0) + heard.hears(0, 1.0) + heard.hears(MORE, 1.0)
    came += heard.hears(0, 1.0)
    assert came[-1]["partial"] == "Değişiklikleri kaydet ama henüz gönderme."  # (once)
    assert said(came) == []
    assert said(heard.hears(0, 1.0)) == ["Değişiklikleri kaydet ama henüz gönderme."]
    # Its sound is gone with it: what is said next is written down alone.
    writes = len(heard.engine.heard)
    assert said(heard.hears(FILES, 1.0) + heard.hears(0, 2.0)) == [WORDS[FILES][0]]
    assert max(seconds for seconds, _ in heard.engine.heard[writes:]) < 2


@pytest.mark.parametrize("ends", ["wait", "send", "end"])
def test_halves_whose_words_come_late_are_written_down_together_all_the_same(ends):
    heard = Heard()
    heard.pause, heard.held = 2.5, True
    heard.hears(FILES, 1.0) + heard.hears(0, 1.0) + heard.hears(MORE, 1.0) + heard.hears(0, 1.0)
    heard.held = False
    heard.writes()
    both = [f"{WORDS[FILES][0]} {WORDS[MORE][0]}"]
    if ends == "end":
        assert heard.ear.end(1) and said([heard.ear.take()]) == both
    else:
        heard.now = ends == "send"
        assert said(heard.hears(0, 0.25 if ends == "send" else 2.0)) == both
    assert heard.engine.heard[-1][0] > 3


def test_halves_too_long_for_one_writing_are_said_whole_and_in_order():
    heard = Heard()
    heard.pause = 1.5
    came = []
    for value, seconds in ((HELLO, 15), (FILES, 12), (MORE, 12)):
        came += heard.hears(value, seconds) + heard.hears(0, 1.0)
    came += heard.hears(0, 1.0)
    assert said(came) == [" ".join(WORDS[one][0] for one in (HELLO, FILES, MORE))]
    assert max(seconds for seconds, _ in heard.engine.heard) < 29


def test_a_word_to_stop_alone_after_held_words_is_met_as_quickly_also_where_those_come_late():
    for late in (False, True):
        heard = Heard()
        heard.pause, heard.held = 2.5, late
        came = heard.hears(FILES, 1.0) + heard.hears(0, 1.0) + heard.hears(STOP, 0.4)
        came += heard.hears(0, 0.75)
        if late:
            assert said(came) == []
            heard.held = False
            heard.writes()
            came = heard.hears(0, 0.25)
        assert [(one["text"], one["order"]) for part in came for one in part["said"]] == [
            (WORDS[FILES][0], ""),
            ("Dur.", "stop"),
        ]


def test_a_noise_after_held_words_does_not_hold_them(monkeypatch):
    monkeypatch.setitem(WORDS, NOISE, ("", ""))  # (joined, Whisper writes the words before it)
    heard = Heard()
    heard.pause = 2.5
    came = heard.hears(FILES, 1.0)
    for _ in range(3):
        came += heard.hears(0, 0.8) + heard.hears(NOISE, 0.2)
    assert said(came + heard.hears(0, 1.0)) == [WORDS[FILES][0]]


def test_what_whisper_makes_up_of_a_noise_is_not_joined_to_held_words():
    heard = Heard()
    heard.pause = 2.5
    came = heard.hears(FILES, 1.0) + heard.hears(0, 1.0) + heard.hears(NOISE, 0.25)
    assert said(came + heard.hears(0, 2.0)) == [WORDS[FILES][0]]


def test_a_word_to_stop_after_a_long_held_part_is_met():
    heard = Heard()
    heard.pause = 2.5
    came = heard.hears(FILES, 21.0) + heard.hears(0, 1.0) + heard.hears(STOP, 0.4)
    came += heard.hears(0, 0.75)
    assert [(one["text"], one["order"]) for part in came for one in part["said"]] == [
        (WORDS[FILES][0], ""),
        ("Dur.", "stop"),
    ]


def test_what_is_heard_over_a_reading_is_never_written_down_with_the_users_own():
    heard = Heard()
    heard.pause = 2.5
    heard.hears(FILES, 1.0) + heard.hears(0, 0.9)
    heard.read.add(ALOUD)
    heard.hears(MORE, 1.5, reading=True) + heard.hears(0, 1.0, reading=True)
    assert max(seconds for seconds, _ in heard.engine.heard) < 3
    came = heard.hears(0, 3.0) + heard.hears(HELLO, 1.0) + heard.hears(0, 3.0)
    assert said(came)[-1] == WORDS[HELLO][0]


def test_a_reading_that_begins_in_the_second_half_is_not_taken_for_the_users_words():
    heard = Heard()
    heard.pause = 2.5
    heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    heard.hears(READ, 0.25)  # (too short to be known; its first words come joined, and late)
    heard.held = True
    heard.read.add(WORDS[READ][0])
    came = heard.hears(READ, 0.5, reading=True)
    heard.held = False
    heard.writes()
    came += heard.hears(READ, 2.0, reading=True) + heard.hears(0, 3.0, reading=True)
    assert said(came) == [WORDS[FILES][0]] and not any(part["cut"] for part in came)


@pytest.mark.parametrize(
    ("pause", "before", "after"), [(0.8, 0.5, 1), (1.5, 1.25, 1.75), (2.5, 2.25, 2.75)]
)
def test_what_is_said_goes_after_the_pause_the_user_chose(pause, before, after):
    heard = Heard()
    heard.pause = pause
    heard.hears(HELLO, 1.0)
    assert said(heard.hears(0, before)) == []
    assert said(heard.hears(0, after - before)) == [WORDS[HELLO][0]]


@pytest.mark.parametrize(
    ("words", "pause", "goes"),
    [
        ("Show me the files.", 1.5, 1.5),
        ("Hangi dosya?", 1.5, 1.5),
        ("Şimdi senden internete girip", 1.5, 4),  # (as the user's own was cut, 23 Dec 2026)
        ("Show me the files,", 1.5, 4),
        ("Bence bu...", 1.5, 4),
        ("Bence bu…", 1.5, 4),
        ("Bence bu", 5.0, 5),  # (never under their own)
        ("Bence bu", 0.0, 0.65),  # (dictated: its parts need not be whole)
    ],
)
def test_words_that_end_no_sentence_wait_longer(monkeypatch, words, pause, goes):
    monkeypatch.setitem(WORDS, FILES, (words, "tr"))
    heard = Heard()
    heard.pause = pause
    heard.hears(FILES, 1.0)
    waited = goes - goes % 0.25 - 0.25
    came = heard.hears(0, waited)
    assert said(came) == [] and (waited < 1 or came[-1]["state"] == "waiting")
    assert said(heard.hears(0, 0.5)) == [words]


def test_an_unfinished_part_goes_with_its_rest_and_what_ends_a_wait_ends_that_one(monkeypatch):
    half = "Şimdi senden internete girip"
    monkeypatch.setitem(WORDS, FILES, (half, "tr"))
    heard = Heard()
    heard.pause = 1.5
    came = heard.hears(FILES, 1.0) + heard.hears(0, 3.5) + heard.hears(MORE, 1.0)
    assert said(came) == []
    assert said(heard.hears(0, 1.75)) == [f"{half} {WORDS[MORE][0]}"]
    # Send, a word to stop and the end of the talk do not wait for it.
    heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    heard.now = True
    assert said(heard.hears(0, 0.25)) == [half]
    heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    assert said(heard.hears(STOP, 0.4) + heard.hears(0, 0.75)) == [half, "Dur."]
    heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    assert heard.ear.end(1) and said([heard.ear.take()]) == [half]


def test_words_written_late_wait_no_longer_and_a_cough_does_not_hold_them():
    heard = Heard()
    heard.pause, heard.held = 1.5, True
    heard.hears(HELLO, 1.0) + heard.hears(0, 2.0)
    heard.writes()
    assert said(heard.hears(0, 0.25)) == [WORDS[HELLO][0]]
    heard.held = False
    heard.hears(HELLO, 1.0) + heard.hears(0, 1.25) + heard.hears(NOISE, 0.1)
    assert said(heard.hears(0, 0.75)) == [WORDS[HELLO][0]]


@pytest.mark.parametrize("quiet", [0, 0.25, 1.0])  # (still talking, just quiet, in the wait)
def test_send_pressed_sends_what_was_said_at_once_and_once(quiet):
    heard = Heard()
    heard.pause = 2.5
    heard.hears(HELLO, 1.0) + heard.hears(0, quiet)
    heard.now = True
    assert said(heard.hears(0, 0.25)) == [WORDS[HELLO][0]]
    heard.now = True
    assert said(heard.hears(0, 3.0)) == []
    # Its words late: as soon as they are here.
    heard.held = True
    heard.hears(FILES, 1.0)
    heard.now = True
    assert said(heard.hears(0, 0.5)) == []
    heard.writes()
    assert said(heard.hears(0, 0.25)) == [WORDS[FILES][0]]


@pytest.mark.parametrize("pause", [0.0, 2.5])
def test_a_word_to_stop_and_a_voice_that_cuts_in_are_as_quick_however_long_the_pause(pause):
    heard = Heard()
    heard.pause = pause
    heard.read.add(ALOUD)
    heard.hears(0, 1.0, reading=True)
    came = heard.hears(STOP, 0.4, reading=True) + heard.hears(0, 0.75, reading=True)
    assert [one["order"] for part in came for one in part["said"]] == ["stop"]
    assert any(one["cut"] for one in came)
    # ...and with nothing read, what was said just before it is let go first.
    came = heard.hears(0, 2.0) + heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    came += heard.hears(STOP, 0.4) + heard.hears(0, 0.75)
    assert [(one["text"], one["order"]) for part in came for one in part["said"]] == [
        (WORDS[FILES][0], ""),
        ("Dur.", "stop"),
    ]
    # Other words, in the middle of the reading: it is cut within a second and a half of them.
    heard = Heard()
    heard.pause = pause
    heard.read.add(ALOUD)
    heard.hears(0, 1.0, reading=True)
    assert any(one["cut"] for one in heard.hears(FILES, 1.5, reading=True))
    # ...and few of them once they are over.
    heard = Heard()
    heard.pause = pause
    heard.read.add(ALOUD)
    heard.hears(0, 1.0, reading=True)
    came = heard.hears(FILES, 1.0, reading=True) + heard.hears(0, 0.75, reading=True)
    assert any(one["cut"] for one in came)


def reads(before: float = 1.0) -> Heard:
    """KOLONİ reads ALOUD, and for `before` seconds nothing of it was heard."""
    heard = Heard()
    heard.read.add(ALOUD)
    heard.hears(0, before, reading=True)
    return heard


@pytest.mark.parametrize("seconds", [0.4, 0.5, 1.0])
def test_a_voice_over_a_reading_that_is_not_heard_holds_it_at_once_and_dur_stops_it(seconds):
    heard = reads()
    heard.held = True  # (Whisper is slow)
    came = heard.hears(STOP, seconds, reading=True)
    assert came[0]["holds"] and not came[0]["cut"]
    came = heard.hears(0, 1.0, reading=True)
    assert all(one["holds"] for one in came)
    heard.writes()
    (came,) = heard.hears(0, 0.25, reading=True)
    assert (came["said"][0]["order"], came["cut"], came["holds"]) == ("stop", True, False)
    # The first writing down met it, in the language that is read - also one begun as it was said.
    assert {language for _, language in heard.engine.heard} == {"tr"}


@pytest.mark.parametrize("value", [NOISE, BANG])
def test_a_cough_over_a_reading_holds_it_till_it_is_known_and_no_longer(value):
    heard = reads()
    came = heard.hears(value, 0.25, reading=True)
    assert came[-1]["holds"]
    came = heard.hears(0, 1.0, reading=True)
    assert not came[-1]["holds"] and not any(one["cut"] or one["said"] for one in came)
    # A click holds nothing, and the next voice after a while of reading does again.
    assert not any(one["holds"] for one in heard.hears(value, 0.1, reading=True))
    heard.hears(0, 1.75, reading=True)
    assert heard.hears(value, 0.25, reading=True)[-1]["holds"]


def test_words_that_may_not_cut_hold_the_reading_no_longer_than_they_are_said():
    heard = reads()
    heard.interrupt = False
    assert heard.hears(FILES, 1.0, reading=True)[-1]["holds"]
    came = heard.hears(0, 1.0, reading=True)
    assert not came[-1]["holds"] and not any(one["cut"] or one["said"] for one in came)


def test_words_that_cut_the_reading_hold_it_till_then():
    heard = reads()
    came = heard.hears(FILES, 2.0, reading=True)
    at = next(at for at, one in enumerate(came) if one["cut"])
    assert all(one["holds"] for one in came[:at]) and not came[at]["holds"]


def test_a_reading_whose_voice_is_heard_once_is_held_no_more_in_that_listening():
    heard = reads()
    heard.hears(READ, 1.5, reading=True)
    heard.read.add(WORDS[READ][0])
    heard.hears(READ, 1.5, reading=True)
    came = heard.hears(0, 3.0, reading=True) + heard.hears(FILES, 0.5, reading=True)
    assert not any(one["holds"] for one in came[2:])


def test_the_reading_is_held_only_after_a_while_with_no_voice_heard():
    # It has just begun; or it began under a voice that was there.
    assert not any(one["holds"] for one in reads(0.5).hears(FILES, 0.5, reading=True))
    heard = Heard()
    heard.hears(FILES, 1.0)
    heard.read.add(ALOUD)
    assert not any(one["holds"] for one in heard.hears(FILES, 2.0, reading=True))
    # Two texts with a rest between them are one reading; two with a long one are not.
    for rest, holds in ((0.25, True), (1.5, False)):
        heard = reads(0.5)
        heard.hears(0, rest) + heard.hears(0, 0.5, reading=True)
        assert heard.hears(FILES, 0.25, reading=True)[-1]["holds"] is holds


def test_what_was_said_before_a_reading_began_in_the_wait_stays_the_users_own():
    heard = Heard()
    heard.pause = 2.5
    came = heard.hears(FILES, 1.0) + heard.hears(0, 1.0)
    heard.read.add(ALOUD)
    came += heard.hears(MORE, 1.5, reading=True) + heard.hears(0, 3.0)
    out = [(one["text"], one["over"]) for part in came for one in part["said"]]
    assert out == [(WORDS[FILES][0], False), (WORDS[MORE][0], True)]


def test_the_users_words_and_what_may_be_the_readings_after_them_are_two(monkeypatch):
    monkeypatch.setitem(WORDS, READ, ("dosyalar burada", "tr"))
    heard = Heard()
    heard.pause = 2.5
    came = heard.hears(HELLO, 1.0) + heard.hears(0, 1.0)
    heard.read.add("Dosyalar burada duruyor, hepsini tek tek okudum.")
    came += heard.hears(READ, 1.0, reading=True) + heard.hears(0, 3.0)
    out = [one for part in came for one in part["said"]]
    assert (out[0]["text"], out[0]["over"], out[0]["unsure"]) == (WORDS[HELLO][0], False, False)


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
    heard.writes()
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
    assert heard.ear.take()["said"] == [
        {"text": WORDS[HELLO][0], "over": False, "order": "", "unsure": False}
    ]


def test_its_own_voice_is_not_the_users():
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    came = heard.hears(READ, 6.0, reading=True) + heard.hears(0, 1.0, reading=True)
    # ...nor just after the reading ended.
    came += heard.hears(READ, 0.5) + heard.hears(0, 1.0)
    assert said(came) == [] and not any(part["cut"] for part in came)


@pytest.mark.parametrize("before", [0, 5.0])
@pytest.mark.parametrize("text", OWN)
def test_its_own_voice_misheard_cuts_nothing(monkeypatch, text, before):
    monkeypatch.setitem(WORDS, READ, (text, "tr"))
    heard = Heard()
    heard.read.add(ALOUD)
    came = heard.hears(0, before, reading=True) + heard.hears(READ, 2.8, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)


def test_its_own_voice_written_down_long_after_the_reading_is_known():
    heard = Heard()
    heard.held = True
    heard.read.add(WORDS[READ][0]).made = 0.0  # (its sound was made long ago)
    came = heard.hears(READ, 2.0, reading=True) + heard.hears(0, 4.0)
    heard.writes()  # (what it said as it went, and then the whole of it)
    came += heard.hears(0, 0.5)
    assert said(came) == [] and came[-1]["state"] == "quiet"
    heard.hears(0, 0.25)
    assert heard.read.said() == ""


@pytest.mark.parametrize(
    ("whole", "message", "order"),
    [
        (ALOUD, "Dur. Dur.", "stop"),
        ("Altyazı M.K.", "Dur. Dur.", "stop"),  # (Whisper made the whole of it up)
        ("Testler geçti. Dur.", "dur", "stop"),
        ("Dur, onu yapma, günlüğe bak.", "Dur, onu yapma, günlüğe bak.", ""),
        # (heard halfway, the word was the beginning of another)
        ("Durum ne?", "Durum ne?", ""),
        ("Durdurma, devam et.", "Durdurma, devam et.", ""),
        ("Beklemeden devam et lütfen.", "Beklemeden devam et lütfen.", ""),
    ],
)
def test_a_speech_that_cut_with_a_word_to_stop_says_only_that(monkeypatch, whole, message, order):
    heard = Heard()
    heard.held = True
    heard.read.add(ALOUD).made = 0.0
    came = heard.hears(READ, 3.0, reading=True)
    monkeypatch.setitem(WORDS, READ, ("Dur. Dur.", "tr"))
    heard.writes()
    came = heard.hears(READ, 0.25, reading=True)
    assert any(part["cut"] for part in came) and said(came) == []
    came = heard.hears(READ, 0.5) + heard.hears(0, 3.0)
    monkeypatch.setitem(WORDS, READ, (whole, "tr"))
    heard.writes()
    came += heard.hears(0, 0.5)
    assert [one for part in came for one in part["said"]] == [
        {"text": message, "over": True, "order": order, "unsure": False}
    ]


LOGIN = (
    "Giriş sayfasındaki hatayı düzelttim. Artık yanlış parola girince uyarı çıkıyor.",
    "Artık yalnızca bir şey yapmak istedim.",
    "Artık yanlış parola yapmak için bir şey yok.",
    "Yince uyarı çıkıyor.",
    "İnce uyarı çıkıyor.",
)
AGENTS = (
    "İki ajan çalışıyor: biri testleri yazıyor, öteki belgeleri düzenliyor. Bitince haber vereceğim.",
    "Bir tane çalışıyor, bir tane çalışıyor, bir tane çalışıyor.",
    "Biri test edilir.",
    "Şimdi haber vereceğim.",
    "Şimdi haber vereceğim.",
)
PROJECT = (
    "Değişiklikleri projeye aldım ama henüz göndermedim. Göndermemi ister misin?",
    "Göndermemi isterdim.",
    "Mr. Mason.",
    "ister misin?",
)
NOTES = (ALOUD, "Sonra da değişiklik notunu yazın.", "Kutunu yazıyorum.", "Kutunu yazıyorum.")
SETTINGS = (
    "The tests pass, and I left the settings file as it was.",
    "file as it was.",
    "It was",
    "It was",
)
SUMMARY = (
    "İkisi düzeltildi, biri için kararını bekliyorum.",
    "İzlediğiniz için teşekkür ederim.",
    "Biri için kararını bekle.",
    "bekliyorum.",
)


def over_the_reading(monkeypatch, read: str, *texts: str) -> tuple[bool, list[dict]]:
    """What came of a speech over `read`, heard as `texts` one after the other, the last of them
    once it was over: whether it cut the reading, and what is said."""
    heard = Heard()
    heard.held = True
    heard.read.add(read)
    came = heard.hears(0, 5.0, reading=True)
    for text in texts[:-1]:
        came += heard.hears(READ, 1.0, reading=True)
        monkeypatch.setitem(WORDS, READ, (text, "tr"))
        heard.writes()
    came += heard.hears(READ, 0.5, reading=True) + heard.hears(0, 1.0, reading=True)
    monkeypatch.setitem(WORDS, READ, (texts[-1], "tr"))
    heard.writes()
    came += heard.hears(0, 0.5, reading=True)
    return any(part["cut"] for part in came), [one for part in came for one in part["said"]]


@pytest.mark.parametrize("case", [LOGIN, AGENTS, PROJECT, NOTES, SETTINGS, SUMMARY])
def test_its_own_voice_as_whisper_misheard_it_cuts_and_says_nothing(monkeypatch, case):
    # (what Whisper turbo wrote of KOLONİ's own voice at a 5 % and a 20 % echo, nobody speaking)
    assert over_the_reading(monkeypatch, *case) == (False, [])


@pytest.mark.parametrize(
    "texts",
    [
        ("Testler hangi dost?", "Testler hangi dosyada onu?", "Testler hangi dosyada onu söyle."),
        ("Durum ne? Durum ne?", "Durum ne?", "durum ne?"),
        ("Durdu. Durdu.", "Durdurma devamı.", "Durdurma devam et.", "Durdurma devam et."),
        ("Hangi", "Hangi dosyaları?", "Hangi dosyaları değiştirdin?"),
        ("Dur onu yap.", "Dur onu yapma, önce", "Dur onu yapma, önce günlüğe bak."),
    ],
)
def test_the_users_words_stay_and_grow_so_they_cut_and_are_said(monkeypatch, texts):
    cut, came = over_the_reading(monkeypatch, ALOUD, *texts)
    assert cut and [(one["text"], one["order"], one["unsure"]) for one in came] == [
        (texts[-1], "", False)
    ]


def test_a_sentence_that_begins_with_a_stop_word_is_never_cut_down_to_it(monkeypatch):
    read = "Testleri çalıştırıyorum, sonra da üç dosyayı değiştireceğim."
    cut, came = over_the_reading(monkeypatch, read, "Dur.", "Dur, testleri çalıştırma.")
    assert cut and [(one["text"], one["order"], one["unsure"]) for one in came] == [
        ("Dur, testleri çalıştırma.", "", True)  # (as near to what was read as an echo is)
    ]


@pytest.mark.parametrize(
    ("read", "language", "as_heard", "words", "order"),
    [
        (ALOUD, "tr", "Тур.", "Dur.", "stop"),
        (ALOUD, "tr", "Durumne.", "Durum ne?", ""),
        ("The tests pass, and I left the file as it was.", "en", "Стоп.", "Stop.", "stop"),
    ],
)
def test_words_taken_for_another_language_over_a_reading_are_heard_again_in_its_own(
    monkeypatch, read, language, as_heard, words, order
):
    heard = Heard()
    heard.read.add(read)
    again = {language: (words, language)}
    monkeypatch.setattr(heard.engine, "hear", lambda _, asked: again.get(asked, (as_heard, "ru")))
    came = heard.hears(0, 5.0, reading=True) + heard.hears(HELLO, 1.5, reading=True)
    assert any(part["cut"] for part in came)
    came += heard.hears(0, 1.0)
    (one,) = [one for part in came for one in part["said"]]
    assert (one["text"], one["order"], one["unsure"]) == (words, order, False)


@pytest.mark.parametrize(
    ("read", "as_heard", "again", "said"),
    [  # (measured, 23 Dec 2026: the word to stop over an English reading, and its own voice)
        ("I left the file as it was.", ("Тур.", "ru"), {"en": "Touch.", "tr": "Dur."}, "Dur."),
        ("I left the file as it was.", ("Tour.", "tr"), {"en": "Stop."}, "Stop."),
        ("Bitince haber vereceğim.", ("Avery very Jim.", "en"), {"tr": "Haber vereceğim."}, ""),
        (
            "Bitince haber vereceğim.",
            ("Show me the log.", "en"),
            {"tr": "Şov mi"},
            "Show me the log.",
        ),
    ],
)
def test_what_is_not_in_the_readings_language_is_taken_both_ways(
    monkeypatch, read, as_heard, again, said
):
    heard = Heard()
    heard.read.add(read)
    monkeypatch.setattr(
        heard.engine, "hear", lambda _, asked: (again[asked], asked) if asked else as_heard
    )
    came = heard.hears(0, 1.0, reading=True) + heard.hears(HELLO, 1.5, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    came_out = [one for part in came for one in part["said"]]
    assert [one["text"] for one in came_out if not one["unsure"]] == ([said] if said else [])
    assert any(part["cut"] for part in came) == bool(said) and len(came_out) == bool(said)


def test_what_was_heard_once_or_never_the_same_is_not_sent(monkeypatch):
    cut, came = over_the_reading(monkeypatch, ALOUD, "Mr. Mason.", "Bana bir kahve getirir misin")
    assert not cut and [one["unsure"] for one in came] == [True]
    assert agrees("Hangi dost", "Hangi dosyaları") and not agrees("Mr. Mason.", "Bir kahve")


@pytest.mark.parametrize(
    ("read", "partial"),
    [
        ("Durum şöyle: testler geçti.", "Dur."),
        (
            "Değişiklik kendi dalında duruyor ve hiçbir şey gönderilmedi.",
            "Değişiklik kendi dalında dur",
        ),
    ],
)
def test_a_word_of_its_own_heard_halfway_is_no_order(monkeypatch, read, partial):
    monkeypatch.setitem(WORDS, READ, (partial, "tr"))
    heard = Heard()
    heard.read.add(read)
    came = heard.hears(READ, 1.0, reading=True)
    monkeypatch.setitem(WORDS, READ, (read, "tr"))
    came += heard.hears(READ, 1.0, reading=True) + heard.hears(0, 1.0, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)


def test_an_order_is_never_joined_to_what_is_said_after_it(monkeypatch):
    heard = Heard()
    heard.held = True
    heard.read.add(ALOUD)
    came = heard.hears(0, 1.0, reading=True) + heard.hears(STOP, 0.5, reading=True)
    came += heard.hears(0, 0.8) + heard.hears(FILES, 1.0) + heard.hears(0, 0.8)
    heard.writes()  # (the words of both come late, together)
    came += heard.hears(0, 0.5)
    came = [one for part in came for one in part["said"]]
    assert [(one["text"], one["order"]) for one in came] == [
        ("Dur.", "stop"),
        (WORDS[FILES][0], ""),
    ]


@pytest.mark.parametrize("read", [WORDS[READ][0], "I left the file as it was."])
def test_an_answer_just_after_the_reading_is_the_users(read):
    heard = Heard()
    heard.read.add(read)
    came = heard.hears(0, 1.0, reading=True) + heard.hears(0, 0.25)
    came += heard.hears(SHORT, 0.4) + heard.hears(0, 1.0)
    (one,) = [one for part in came for one in part["said"]]
    assert (one["text"], one["over"], one["unsure"]) == ("evet", False, False)


def test_its_echo_just_after_the_reading_is_not():
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    came = heard.hears(0, 1.0, reading=True) + heard.hears(0, 0.25) + heard.hears(READ, 0.6)
    assert said(came + heard.hears(0, 1.0)) == []


def test_only_what_was_read_near_it_is_its_echo():
    heard = Heard()
    for text in (WORDS[FILES][0], "One.", "Two.", "Three."):
        heard.read.add(text)
    came = heard.hears(FILES, 1.0, reading=True) + heard.hears(0, 1.0, reading=True)
    assert said(came) == [WORDS[FILES][0]]


def test_a_speech_that_cut_and_sounds_as_its_own_voice_after_all_is_told_so(monkeypatch):
    heard = Heard()
    heard.read.add(ALOUD).made = 0.0
    heard.hears(0, 5.0, reading=True)
    assert any(part["cut"] for part in heard.hears(HELLO, 1.5, reading=True))
    monkeypatch.setitem(WORDS, HELLO, (ALOUD, "tr"))
    came = heard.hears(HELLO, 1.0) + heard.hears(0, 3.0)
    (one,) = [one for part in came for one in part["said"]]
    assert one == {"text": ALOUD, "over": True, "order": "", "unsure": True}


def test_a_sentence_with_words_of_the_reading_cuts_from_its_start_on(monkeypatch):
    text = "Testler hangi dosyada, onu söyle"
    monkeypatch.setitem(WORDS, HELLO, (text, "tr"))
    heard = Heard()
    heard.read.add(ALOUD)
    came = heard.hears(HELLO, 2.0, reading=True)
    assert any(part["cut"] for part in came) and said(heard.hears(0, 1.0)) == [text]


def test_stop_cuts_the_reading_at_once_and_any_words_once_heard_twice():
    heard = Heard()
    heard.read.add(WORDS[READ][0])
    assert any(part["cut"] for part in heard.hears(STOP, 1.5, reading=True))
    assert said(heard.hears(0, 1.0)) == ["Dur."]

    heard = Heard()
    heard.read.add(WORDS[READ][0])
    assert not any(part["cut"] for part in heard.hears(FILES, 0.75, reading=True))
    came = heard.hears(FILES, 0.75, reading=True)
    assert any(part["cut"] for part in came)
    came += heard.hears(0, 1.0)
    assert [one for part in came for one in part["said"]] == [
        {"text": WORDS[FILES][0], "over": True, "order": "", "unsure": False}
    ]


def test_words_misheard_alike_of_nearly_the_same_sound_cut_nothing(monkeypatch):
    # (An engine that answers at once, as the graphics card does. All of it is fed in no time: what
    # counts is the sound between two writings, not the clock on the wall.)
    monkeypatch.setitem(WORDS, HELLO, ("TÜBER KEYSE", "tr"))
    heard = Heard()
    heard.read.add(ALOUD)
    came = heard.hears(0, 1.0, reading=True) + heard.hears(HELLO, 1.0, reading=True)
    assert len({one for one, _ in heard.engine.heard}) == 2 and not any(
        part["cut"] for part in came
    )
    assert any(part["cut"] for part in heard.hears(HELLO, 0.5, reading=True))
    # A bit of it that is over sooner: not cut either, and told so.
    heard = Heard()
    heard.read.add(ALOUD)
    came = heard.hears(0, 1.0, reading=True) + heard.hears(HELLO, 0.6, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert len({one for one, _ in heard.engine.heard}) == 2 and not any(
        part["cut"] for part in came
    )
    assert [one["unsure"] for part in came for one in part["said"]] == [True]


def test_where_the_user_does_not_interrupt_only_a_word_to_stop_cuts():
    heard = Heard()
    heard.read.add(ALOUD)
    heard.interrupt = False
    came = heard.hears(0, 5.0, reading=True) + heard.hears(FILES, 1.5, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)
    came = heard.hears(STOP, 0.6, reading=True) + heard.hears(0, 1.0, reading=True)
    assert said(came) == ["Dur."] and any(part["cut"] for part in came)
    # ...and what is said once it reads no more is heard as ever.
    assert said(heard.hears(0, 2.0) + heard.hears(FILES, 1.0) + heard.hears(0, 1.0)) == [
        WORDS[FILES][0]
    ]


@pytest.mark.parametrize(
    ("value", "read", "order"),
    [
        (STOP_NL, WORDS[READ][0], "stop"),  # (its language not sure)
        (STOP_EN, "Press Stop to end the server, then start it again.", "stop"),
        (WAIT, "Bekle, dosyaları açıyorum.", "hush"),
    ],
)
def test_a_word_to_stop_alone_is_never_lost_as_it_reads(value, read, order):
    heard = Heard()
    heard.read.add(read)
    came = heard.hears(0, 1.0, reading=True) + heard.hears(value, 0.4, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert any(part["cut"] for part in came)
    (one,) = [one for part in came for one in part["said"]]
    assert (one["text"], one["order"]) == (WORDS[value][0], order)


def test_a_stop_word_left_of_its_own_voice_cuts_nothing():
    # (what it read ends with the word: once the rest is taken off, only that is heard)
    heard = Heard()
    heard.read.add(f"{WORDS[READ][0]} {WORDS[STOP_EN][0]}")
    came = heard.hears(READ, 2.0, reading=True) + heard.hears(STOP_EN, 1.5, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)


def test_its_own_sentence_that_begins_with_a_stop_word_cuts_nothing():
    heard = Heard()
    heard.read.add(f"{WORDS[STOP_EN][0]} {WORDS[MORE][0]}")
    came = heard.hears(STOP_EN, 0.75, reading=True) + heard.hears(MORE, 1.5, reading=True)
    came += heard.hears(0, 1.0, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)


def test_its_own_voice_is_known_however_long_its_sound_took_to_make(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(ear.time, "monotonic", lambda: clock[0])
    heard = Heard()
    read = heard.read.add(WORDS[READ][0])
    clock[0] += 20  # (a long text on a slow machine, the page listening meanwhile)
    heard.hears(0, 0.5)
    read.made = clock[0]
    clock[0] += 4
    came = heard.hears(0, 0.5) + heard.hears(0, 4.5, reading=True)
    came += heard.hears(READ, 2.0, reading=True) + heard.hears(0, 1.2, reading=True)
    assert said(came) == [] and not any(part["cut"] for part in came)
    clock[0] += 6
    heard.hears(0, 1.5)
    assert heard.read.said() == ""


def test_a_sound_that_is_no_speech_says_nothing():
    heard = Heard()
    assert said(heard.hears(BANG, 1.0) + heard.hears(0, 1.0)) == []


def test_a_model_that_fails_is_told():
    heard = Heard()
    with pytest.raises(Exception, match="no room"):
        heard.hears(FAILS, 1.0)
        heard.hears(0, 1.0)


def test_its_last_words_are_to_agree_not_only_those_before(monkeypatch):
    # (its own voice, twice misheard alike as the reading ended, then as something else)
    heard = Heard()
    heard.read.add(ALOUD)
    monkeypatch.setitem(WORDS, READ, ("Thank you very much.", "tr"))
    came = heard.hears(0, 1.0, reading=True) + heard.hears(READ, 0.5, reading=True)
    came += heard.hears(READ, 1.0)
    monkeypatch.setitem(WORDS, READ, ("Avery very Jim.", "tr"))
    came += heard.hears(0, 1.0)
    (one,) = [one for part in came for one in part["said"]]
    assert (one["text"], one["unsure"]) == ("Avery very Jim.", True)


PUSH = "Push this branch to origin."


@pytest.mark.parametrize(
    ("spoken", "rest", "own"),
    [
        (1.0, 0.3, True),  # (over, but for the pause that ends it: what the user said is theirs)
        (0.4, 0.3, True),
        (1.5, 0.0, False),  # (KOLONİ's voice comes over the user's last word)
        (0.3, 0.0, False),
    ],
)
def test_what_is_read_into_the_users_words_is_never_their_own(monkeypatch, spoken, rest, own):
    monkeypatch.setitem(WORDS, HELLO, ("Okay, good.", "en"))
    monkeypatch.setitem(WORDS, READ, (PUSH, "en"))
    heard = Heard()
    heard.read.add(PUSH)
    came = heard.hears(HELLO, spoken) + heard.hears(0, rest)
    came += heard.hears(READ, 2.0, reading=True) + heard.hears(0, 1.5)
    out = [(one["text"], one["over"]) for part in came for one in part["said"]]
    assert not any("Push" in text for text, over in out if not over)
    if own:
        assert out == [("Okay, good.", False)]


def test_a_reading_that_starts_on_the_users_last_word_leaves_their_words_alone(monkeypatch):
    for value, words in ((HELLO, "Okay,"), (MORE, "good."), (READ, PUSH)):
        monkeypatch.setitem(WORDS, value, (words, "en"))
    heard = Heard()
    heard.read.add(PUSH)
    came = heard.hears(HELLO, 1.0) + heard.hears(MORE, 0.5)
    came += heard.hears(READ, 2.0, reading=True) + heard.hears(0, 1.5)
    assert [(one["text"], one["over"]) for part in came for one in part["said"]] == [
        ("Okay, good.", False)
    ]


def test_what_the_user_said_does_not_wait_for_the_end_of_the_reading(monkeypatch):
    monkeypatch.setitem(WORDS, READ, (PUSH, "en"))
    heard = Heard()
    heard.read.add(PUSH)
    came = heard.hears(HELLO, 1.0) + heard.hears(0, 0.3) + heard.hears(READ, 1.5, reading=True)
    assert said(came) == [WORDS[HELLO][0]]


def test_a_push_asked_for_with_nothing_read_is_the_users_own_word(monkeypatch):
    monkeypatch.setitem(WORDS, HELLO, ("Push et.", "tr"))
    heard = Heard()
    heard.read.add("Shall I push this branch to origin?")
    came = heard.hears(0, 2.0, reading=True) + heard.hears(0, 1.5) + heard.hears(HELLO, 1.0)
    came += heard.hears(0, 1.0) + heard.hears(READ, 2.0, reading=True)  # (its answer)
    (one,) = [one for part in came for one in part["said"] if "Push et" in one["text"]]
    assert (one["text"], one["over"], one["unsure"]) == ("Push et.", False, False)


def test_a_reading_that_ends_before_the_words_do_or_overlaps_one_part_of_them_marks_all():
    for before, after in ((1.0, 1.5), (1.0, 25.0)):  # (the longer one is written in parts)
        heard = Heard()
        heard.read.add(WORDS[READ][0])
        came = heard.hears(FILES, before, reading=True) + heard.hears(FILES, after)
        came += heard.hears(0, 1.0)
        out = [one for part in came for one in part["said"]]
        assert out and all(one["over"] for one in out), out


def test_a_stop_as_the_reading_begins_stops():
    for spoken, rest in ((0.3, 0.0), (0.4, 0.3)):
        heard = Heard()
        heard.read.add(PUSH)
        came = heard.hears(STOP, spoken) + heard.hears(0, rest)
        came += heard.hears(STOP if not rest else 0, 0.2, reading=True)
        came += heard.hears(0, 1.0, reading=True)
        assert [one["order"] for part in came for one in part["said"]] == ["stop"]


@pytest.mark.parametrize(
    ("rest", "text", "order"), [("Durum ne?", "Dur. Durum ne?", ""), (PUSH, "Dur.", "stop")]
)
def test_half_a_word_before_the_reading_is_no_order_until_its_rest_is_heard(
    monkeypatch, rest, text, order
):
    monkeypatch.setitem(WORDS, MORE, (rest, "tr"))
    monkeypatch.setitem(WORDS, HELLO, ("", "tr"))  # (what is in both parts)
    heard = Heard()
    heard.read.add(PUSH)
    came = heard.hears(STOP, 0.3) + heard.hears(HELLO, 0.5)
    came += heard.hears(MORE, 1.5, reading=True) + heard.hears(0, 1.0)
    (one,) = [one for part in came for one in part["said"]]
    assert (one["text"], one["order"]) == (text, order)
