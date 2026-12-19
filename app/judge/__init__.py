"""What KOLONİ's judges read of the user's words (`said`, `sections`, the sentence reading
`push_ask` and `preference_words` share). The gates are `app.agent.risk_judge_mixin.RiskJudgeMixin`
(Full auto's judge) and `app.agent.judge_mixin.JudgeMixin` (the push question)."""

import re
from collections.abc import Iterator

# No judge model is held back for not being measured (the owner, 11 and 19 Dec 2026): every question
# is asked of whichever model is the judge. The measurements (`scripts/measure_day_push.py`,
# `scripts/measure_judge.py`) tune the questions' words and say honestly where a model went wrong;
# what was measured is on record in tests/data/day_push_measured.json.
MOST_MESSAGES, MOST_CHARS = 6, 4000
# A lone surrogate: a model's JSON "\ud83d" with no pair (`json.loads` makes a pair one character)
# - no UTF-8 can hold it, and a reply with it in fails whole (the chat, To-do, the decision log).
LONE = re.compile(r"[\ud800-\udfff]")
# Where a quote may stand, in this order: the user's preferences, the project's rules as saved
# on the Memory page, and the user's own messages in the chat.
SOURCES = ("preferences", "rules", "message")
HEADS = {
    "preferences": "The user's preferences",
    "rules": "This project's rules, as saved",
    "message": "The user's messages in this chat, newest first",
}
# Where a sentence of the user's ends, for a quote that must be one whole (`push_ask`): `.` `!`
# `?` `;` before a space - not after "e.g.", "i.e." or "vs.", whose tail is the same sentence. A
# line break ends one too (`UNIT`).
SENTENCE = re.compile(r"(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bvs\.)(?<=[.!?;])\s+", re.IGNORECASE)
UNIT = re.compile(rf"{SENTENCE.pattern}|\n+", re.IGNORECASE)
# Code and quoted text are no words of the user's - they may be an agent's they pasted: a fenced
# block (three backticks or tildes or more, to a line of the same alone, at least as many - or its
# end where it is not closed: "Ask about this" fences a text that holds ``` in ````; one in a
# list's item too), a line four spaces or a tab in, a line quoted with `>`, and a sentence with a
# backtick in it.
FENCE = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})")
# A list's mark before an item ("- ", "* ", "1. "): no part of what the item says.
LIST_MARK = re.compile(r"^(?:[-*+•]|\d+[.)])\s+")


def said(preferences: str | None, rules: str | None, messages: list[str]) -> dict[str, list[str]]:
    """What of the user's words the judge reads, by source: `messages` newest first, at most
    MOST_MESSAGES and MOST_CHARS together - the last one taken cut where a line or a sentence of
    it ends (`UNIT`): the start of one cut through would read as a whole one."""
    kept, left = [], MOST_CHARS
    for one in [one for one in messages if one.strip()][:MOST_MESSAGES]:
        if len(one) > left:
            cut = one[: max((end.start() for end in UNIT.finditer(one[:left])), default=0)]
            kept += [cut] if cut.strip() else []
            break
        kept.append(one)
        left -= len(one)
    return {
        "preferences": [preferences] if preferences and preferences.strip() else [],
        "rules": [rules] if rules and rules.strip() else [],
        "message": kept,
    }


def sections(said: dict[str, list[str]]) -> str:
    """`said` under its heads, "(none)" for an empty one (Full auto's judge reads them so too)."""
    return "\n\n".join(
        f"[{HEADS[source]}]\n" + ("\n".join(f"- {one}" for one in said[source]) or "(none)")
        for source in SOURCES
    )


def _plain(text: str) -> str:
    """Case, runs of spaces, a capital İ's dot and an apostrophe's other marks (’ ‘ ´ ʼ) evened
    out, and the punctuation a line ends with taken off."""
    evened = text.casefold().replace("\u0307", "").translate(_APOSTROPHES)
    return " ".join(evened.split()).rstrip(" .!?;")


_APOSTROPHES = str.maketrans("\u2019\u2018\u00b4\u02bc", "'" * 4)


def _prose(text: str) -> list[str | None]:
    """A source's lines, each code or quoted line None (`FENCE`) - not left out: a heading
    above it still holds below it, as only a blank line ends that."""
    lines: list[str | None] = []
    fence = ""
    for line in text.split("\n"):
        if fence:
            ends = re.fullmatch(rf"\s*{re.escape(fence[0])}{{{len(fence)},}}\s*", line)
            fence = "" if ends else fence
            lines.append(None)
        elif opened := FENCE.match(line):
            fence = opened[1]
            lines.append(None)
        else:
            lines.append(
                None if line.startswith(("    ", "\t")) or line.lstrip().startswith(">") else line
            )
    return lines


def _headed(text: str) -> Iterator[tuple[str, bool, str]]:
    """A source's lines that hold words, each with whether it is prose (not code nor a quote,
    `_prose`) and the heading it is read under: the nearest line above it that ends in `:`
    ("Never delete these:") - in its block (no blank line between), or for a list's item, code
    or a quote across blank lines and other items too (`listed`: a line of prose ends that). A
    heading right under another is read with it ("Never delete:" over "Outputs:"); one after the
    other's lines and a blank line (`parted`) starts a section of its own, which the other's words
    do not reach."""
    head = listed = top = ""
    under = parted = False  # (lines under the heading `top` yet; a blank line after them)
    for raw, line in zip(text.split("\n"), _prose(text), strict=True):
        if line is None:
            under = True
            yield raw, False, head or listed
        elif not line.strip():
            head, parted = "", parted or under
        else:
            item = bool(LIST_MARK.match(line.strip()))
            yield line, True, head or (listed if item else "")
            if line.rstrip().endswith(":"):
                top = f"{top} {line}" if top and not parted else line
                head = listed = top
                under = parted = False
            else:
                under, listed = True, listed if item else ""


def _units(text: str) -> list[tuple[str, str, str]]:
    """A source's sentences (`SENTENCE`), each as written (its list's mark off) and `_plain` -
    with what it is read with: its whole line, and its heading (`_headed`)."""
    return [
        (one.strip().rstrip(";"), plain, f"{line}\n{head}")
        for line, prose, head in _headed(text)
        if prose
        for one in SENTENCE.split(LIST_MARK.sub("", line.strip()))
        if "`" not in one and (plain := _plain(one))
    ]


def whole(text: str) -> str:
    """A model's words as they may be kept: each lone surrogate the replacement character."""
    return LONE.sub("\N{REPLACEMENT CHARACTER}", text)


# What turns a text's reading order around (left-to-right and right-to-left embeddings,
# overrides and isolates): never in a line kept as the user's (`preference_words`).
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
# What in a sentence of the user's names a push, a pull request or a merge: those are the user's
# word each time (`preference_words`).
MENTIONS = {
    "push": re.compile(r"\bpush"),
    "pr": re.compile(r"\b(?:prs?|pull requests?)\b"),
    "merge": re.compile(r"\b(?:merg|birleştir)"),
}
