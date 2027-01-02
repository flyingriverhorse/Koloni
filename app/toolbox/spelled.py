"""What a model writes to the user through a tool, with its letters as letters: a model may escape
twice in a tool's arguments, and its question came as `Anlad\\u0131m` (seen live, haiku)."""

import json
import re
import unicodedata
from dataclasses import replace

from app.llm.model_client import ToolCallRequest
from app.toolbox.tools import ToolError, parse_arguments

# The tools whose words the user reads.
TO_USER = frozenset(
    {
        "ask_user",
        "agree_first",
        "start_plan",
        "update_plan",
        "note_decision",
        "tell_user",
        "suggest_preference",
        "note_model",
        "learn_source",
        "remember",
        "mark_findings",
        "canvas",
    }
)
# A fenced block (one left open runs to the end) or a code span: kept as written.
_CODE = re.compile(
    r"^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\1[`~]*[ \t]*$|\Z)|(?<!`)(`+)(?!`).+?(?<!`)\2(?!`)",
    re.M | re.S,
)
_ESCAPE = re.compile(  # (an emoji's pair, or one character)
    r"\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4}"
)
# A backslash that starts no escape: a path (`C:\\Users\\u1234567`), a regex, one escaped itself.
_OTHER = re.compile(r"\\(?!u[0-9a-fA-F]{4})")
# What joins two emojis into one.
_EMOJI = r"[\u2190-\u2bff\ufe0f\U0001f000-\U0001faff]"
_JOINER = re.compile(rf"(?<={_EMOJI})\\u200[dD](?={_EMOJI})")


def _character(escape: re.Match) -> str:
    told = escape.group()
    one = bytes.fromhex(told.replace("\\u", "")).decode("utf-16-be", "surrogatepass")
    # (a letter, a mark some scripts write one with, a digit, punctuation, a symbol: none unseen)
    return one if ord(one) > 127 and unicodedata.category(one)[0] in "LMNPS" else told


def _word(found: re.Match) -> str:
    word = found.group()
    if "\\u" not in word or _OTHER.search(word):
        return word
    return _JOINER.sub("\u200d", _ESCAPE.sub(_character, word))


def letters(text: str) -> str:
    """`text` with `\\uXXXX` turned into its character where that is a letter, a sign or an emoji
    outside ASCII - outside code spans and fences, and in no word with another backslash in it. All
    else stays as written."""
    if "\\u" not in text:
        return text
    done, at = [], 0
    for code in _CODE.finditer(text):
        done += [re.sub(r"\S+", _word, text[at : code.start()]), code.group()]
        at = code.end()
    return "".join(done) + re.sub(r"\S+", _word, text[at:])


def _all(value):
    if isinstance(value, str):
        return letters(value)
    if isinstance(value, list):
        return [_all(one) for one in value]
    if isinstance(value, dict):  # (`file`: a path, no words)
        return {key: one if key == "file" else _all(one) for key, one in value.items()}
    return value


def spelled(request: ToolCallRequest) -> ToolCallRequest:
    """A call as it is run: the words of one that writes to the user in their letters."""
    if request.name not in TO_USER or r"\\u" not in request.arguments:
        return request
    try:
        args = parse_arguments(request.arguments)
    except ToolError:
        return request  # (its call says what is wrong)
    return replace(request, arguments=json.dumps(_all(args), ensure_ascii=False))
