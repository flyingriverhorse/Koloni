"""Small decisions on the words that were heard.
Its lists and limits are from Kovan (`source/voice/src/words.rs`, AGPL-3.0-or-later, the same
author)."""

import re
from difflib import SequenceMatcher

# (Python's `lower` makes "İ" two characters and "I" an "i": Turkish has it otherwise.)
_TURKISH = str.maketrans({"I": "ı", "İ": "i"})
# Said alone, they are an order and never a message (`order_of`); as the first word, they cut
# KOLONİ's reading at once, whatever else is not sure yet. ENDING: the answer is to stop too.
ENDING = frozenset(["dur", "durdur", "stop", "yeter", "enough", "iptal", "cancel"])
STOPS = ENDING | {"sus", "bekle", "wait"}
# Said alone: the conversation is over.
OVER = frozenset(["sesi kapat", "stop listening"])
SHORT = frozenset(["tamam", "hayır", "evet", "no", "yes", "okay"])
# What Whisper makes up of silence or noise: left over from subtitles.
MADE_UP = frozenset(
    (
        "altyazı",
        "altyazı m k",
        "abone ol",
        "abone olmayı unutmayın",
        "izlediğiniz için teşekkürler",
        "izlediğiniz için teşekkür ederim",
        "dinlediğiniz için teşekkürler",
        "thank you for watching",
        "thanks for watching",
        "subtitles by the amara org community",
        "bir sonraki videoda görüşmek üzere",
        "you",
        "bye",
        "müzik",
        "alkış",
        "thank you",
        "teşekkürler",
        "teşekkür ederim",
    )
)
ENGLISH = frozenset(
    [
        "the",
        "is",
        "a",
        "to",
        "and",
        "of",
        "you",
        "i",
        "it",
        "in",
        "on",
        "for",
        "your",
        "have",
        "are",
        "this",
        "that",
        "okay",
        "done",
        "opened",
        "what",
        "with",
        "now",
        "ı",
        "ıt",
        "ıs",
        "ın",
    ]
)
TURKISH = frozenset(
    [
        "bir",
        "ve",
        "bu",
        "tamam",
        "ne",
        "var",
        "mi",
        "de",
        "da",
        "ile",
        "evet",
        "daha",
        "olarak",
        "hemen",
        "bitti",
        "tamamen",
        "dosya",
        "ekran",
        "oldu",
        "ben",
        "sen",
        "yok",
        "sonra",
    ]
)


def plain(text: str) -> list[str]:
    """The words of `text`, lower case, without marks."""
    lower = text.translate(_TURKISH).lower()
    return "".join(c if c.isalnum() else " " for c in lower).split()


def _folded(text: str) -> list[str]:
    """Its words as `STOPS` has them ("WAIT", which `plain` makes a Turkish "waıt")."""
    return [word.replace("ı", "i") for word in plain(text)]


def order_of(text: str) -> str:
    """What a word said alone tells KOLONİ itself: "stop" (the reading, and the answer), "hush"
    (the reading), "end" (the conversation); "" for all else."""
    words = _folded(text)
    if " ".join(words) in OVER:
        return "end"
    if not words or not STOPS.issuperset(words):
        return ""
    return "hush" if ENDING.isdisjoint(words) else "stop"


def _no_numbers(text: str) -> list[str]:
    """Its words but for numbers: Whisper writes "üç" as "3", and echo as "3-4-3-3"."""
    return [word for word in plain(text) if not word.isdigit()]


def is_echo(heard: str, spoken: str) -> bool:
    """Whether what was heard is KOLONİ's own voice from the speakers: most of its words come one
    after the other in what it just read, whatever their ending ("dosya", "dosyada": the last one
    heard is a guess). Numbers alone are taken as they are: "3" may be the user's answer."""
    # shortcut: four letters alike are one word ("commit", "command"), till a sentence is lost by it
    words = [word[:4] for word in _no_numbers(heard) or plain(heard)]
    read = [word[:4] for word in plain(spoken)]
    wide = len(words) + 2  # (a word it misheard or left out, a number)
    in_order = max(
        sum(
            same.size
            for same in SequenceMatcher(
                None, words, read[at : at + wide], autojunk=False
            ).get_matching_blocks()
        )
        for at in range(max(1, len(read) - wide + 1))
    )
    return in_order >= len(words) * 0.7


def begins_there(order: str, spoken: str) -> bool:
    """Whether a word of `order` is in what was read, or begins one there: "dur" heard halfway may
    be KOLONİ's own "duruyor"."""
    return any(one.startswith(word) for word in plain(order) for one in plain(spoken))


def order_after(heard: str, spoken: str) -> str:
    """The words to stop the user said after KOLONİ's own voice in one breath ("Testler geçti.
    Dur."); "" where there are none, or what it read goes on so itself."""
    words, folded, read = plain(heard), _folded(heard), plain(spoken)
    at = len(words)
    while at and folded[at - 1] in STOPS:
        at -= 1
    if at in (0, len(words)) or not is_echo(" ".join(words[:at]), spoken):
        return ""
    goes_on = any(
        one[:4] == words[at - 1][:4] and then.startswith(words[at])
        for one, then in zip(read, read[1:], strict=False)
    )
    return "" if goes_on else " ".join(words[at:])


def cuts_in(heard: str, anything: bool, whole: bool) -> bool:
    """Whether the words are enough to cut the reading: a single one may be noise, "dur" is not.
    `anything`: any two words are, not a word to stop alone. `whole`: it is all that was said, not
    a guess as it goes: then four words always are."""
    words = _no_numbers(heard)
    if not words:
        return False
    return (
        words[0] in STOPS
        or (whole and len(words) >= 4)
        or (anything and (len(words) >= 2 or words[0] in SHORT))
    )


# What Whisper calls a sound that is no speech: "*BANG*", "[Music]", "(coughs)", "♪ la la ♪".
_NO_SPEECH = re.compile(r"\*[^*]*\*|\[[^\]]*\]|\([^)]*\)|♪[^♪]*♪")


def made_up(text: str) -> bool:
    """Whether Whisper made it up of silence or noise, or only names a sound."""
    heard = plain(_NO_SPEECH.sub(" ", text))
    words = " ".join(heard)
    if len(heard) >= 3 and len(set(heard)) == 1:  # ("Bu, bu, bu, bu" - but "no, no, no" is said)
        return not order_of(words) and heard[0] not in SHORT
    return (
        not words or words in MADE_UP or (words.startswith("altyazı") and len(words.encode()) < 24)
    )


def without_repeat(text: str) -> str:
    """`text` without what it says twice ("Show it. Show it."), the second time maybe cut short."""
    text = " ".join(text.split())
    for end in re.finditer(r"[.!?]", text):
        one, rest = text[: end.end()], text[end.end() :].strip()
        a, b = " ".join(plain(one)), " ".join(plain(rest))
        if len(b) >= 8 and (
            a.startswith(b) or (b.startswith(a) and len(a) >= 8 and len(b) <= len(a) * 3)
        ):
            return one
    return text


def language_of(text: str) -> str:
    """The language to read `text` in: "tr" or "en"."""
    if re.search("[ğĞşŞıİçÇöÖüÜ]", text):
        return "tr"
    words = plain(text)
    english, turkish = (sum(word in known for word in words) for known in (ENGLISH, TURKISH))
    return "tr" if turkish > english else "en"
