"""A model's answer to KOLONİ's own question, read strictly (`whole_object`): one JSON object
that is the whole answer. Full auto's judge (`risk_judge.verdict`), the Orchestrator's pick on a
card (`cards.lead_pick`) and the candidates' judge (`candidates_judge.read`) read so - what they
are shown holds agents' words, and an object an answer only quotes (a path, a file name, a diff
can hold a whole answer) is never its own. Or one exact line of it (`line_of`): a knowledge's
guide says so whether its documents answered KOLONİ's question (`knowledge.answered`)."""

import json
import re

# An answer is a few hundred characters; past this it is not read at all.
MOST_ANSWER = 16 * 1024
# The answers' own shapes are three deep; json's recursion limit differs by Python version.
MOST_DEPTH = 8
# The object alone, but for a byte-order mark, white space and one code fence (no language or
# "json"). One run of white space at each end, so no input makes it backtrack long.
WHOLE = re.compile(
    r"\ufeff?\s*(?:```(?:json)?\s*)?(\{.*\})\s*(?:```\s*)?", re.DOTALL | re.IGNORECASE
)
# What a local reasoning model thinks first comes in its answer, and is not the answer: one block,
# at the start, closed - an unclosed one may hold anything.
_THINK = re.compile(r"\ufeff?\s*<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_OPENS_THINK = re.compile(r"\ufeff?\s*<think>", re.IGNORECASE)


def _once(pairs: list[tuple[str, object]]) -> dict:
    """A JSON object whose every key is there once: `{"verdict": "risky", "verdict": "fine"}`
    says two things, and is read as neither (ValueError)."""
    if len({key for key, _value in pairs}) != len(pairs):
        raise ValueError("a key said twice")
    return dict(pairs)


def depth(text: str) -> int:
    """How deep a JSON text's objects and lists go, outside its strings."""
    deep = most = 0
    inside = escaped = False
    for ch in text:
        if inside:
            escaped, inside = (False, True) if escaped else (ch == "\\", ch != '"')
        elif ch == '"':
            inside = True
        elif ch in "[{":
            deep += 1
            most = max(most, deep)
        elif ch in "]}":
            deep -= 1
    return most


def whole_object(answer: object) -> dict | None:
    """The answer's JSON object, where it is the whole answer (`WHOLE`) - after one closed
    `<think>…</think>` at its start; None for anything else: not a string, over MOST_ANSWER bytes,
    an unclosed think, words before or after the object, two objects, a list, a key said twice,
    nested deeper than MOST_DEPTH. Never a guess, never part of an answer."""
    if not isinstance(answer, str) or len(answer) > MOST_ANSWER:
        return None
    if len(answer.encode("utf-8", "surrogatepass")) > MOST_ANSWER:
        return None
    if _OPENS_THINK.match(answer):
        thought = _THINK.match(answer)
        if thought is None:
            return None
        answer = answer[thought.end() :]
    found = WHOLE.fullmatch(answer)
    if found is None or depth(found[1]) > MOST_DEPTH:
        return None  # (the depth before json.loads: a deep nest is a RecursionError there)
    try:
        got = json.loads(found[1], object_pairs_hook=_once)
    except (ValueError, RecursionError):
        return None
    return got if isinstance(got, dict) else None


def line_of(answer: str, exact: re.Pattern, speaks: re.Pattern) -> str | None:
    """The one word an answer's own line says, as a Reviewer's verdict line is read
    (`review_mixin.verdict_of`): a line outside a fenced block, its stars and the spaces around it
    taken off, that is `exact` whole - its first group, in lower case. None where there is none,
    two that differ, a line `speaks` begins that is not one (an unclear word is no word), or an
    exact one inside a fence that says otherwise: a fence line in an echoed page can turn inside
    and out, so a word the model quoted never outweighs its own."""
    found: dict[bool, set[str]] = {False: set(), True: set()}
    fenced = False
    for plain in (line.replace("*", "").strip() for line in answer.splitlines()):
        fenced ^= plain.startswith(("```", "~~~"))
        if got := exact.fullmatch(plain):
            found[fenced].add(got[1].casefold())
        elif not fenced and speaks.match(plain):
            return None
    said = found[False]
    return said.pop() if len(said) == 1 and found[True] <= said else None
