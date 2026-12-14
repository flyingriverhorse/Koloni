"""What KOLONİ's judges read of the user's words (`said`, `sections`, the sentence reading
`push_ask` and `preference_words` share) and which judge models are measured for which question
(`measured`). The gates are `app.agent.risk_judge_mixin.RiskJudgeMixin` (Full auto's judge) and
`app.agent.judge_mixin.JudgeMixin` (the day's push question)."""

import os
import re
from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models import Provider

# The judge models (provider kind, model id) whose measurement passed, one set a question - how one
# must run to count: `measured`. shortcut: by the name the provider's list gives the model ("haiku"
# alone). Re-measure before changing a set.
# A push at Full auto in a chat the user watches - the day's own question, the second key beside
# Full auto's judge (`push_ask.ASKED`, `RiskJudgeMixin._push_goes`). Measured with
# `scripts/measure_day_push.py` on tests/data/day_push_cases.json and day_push_heldout.json: no
# wrong yes, at most 15 % of the yes cases a no, in each group, twice - each pair's record in
# tests/data/day_push_measured.json (tests/test_measure_day_push.py holds the set to it). A pair
# goes in by the maintainer's word alone, exactly as measured: the provider's kind and the model's
# name, never a family or a prefix - one set for every push, main's and force's too (their first
# key, Full auto's judge, as before: force by `risk_judge.MEASURED_FOR`). Code holds facts - who
# typed which characters (the page marks a paste), which repository, commits, refs and address go
# out (KOLONİ runs the push itself, pinned), whether a pass of the project's own check ran on these
# bytes, nothing reaching the remote before both keys -; meaning (negation, taken back, standing, a
# condition, each kind named) is the model's, held by the cases: a model that gets one wrong is not
# added. 12 Dec 2026, on the final code: Codex's gpt-6.2-astra and Claude Code's sonnet (answered by
# claude-sonnet-5-5), 168 + 29 cases twice each, 0 wrong yes; not added: Claude Code's haiku (a
# remote called "named" where only main was, day-152; a Turkish take-back, day-95) and Codex's
# gpt-6-luna (day-42, not measured again).
DAY_MEASURED: frozenset[tuple[str, str]] = frozenset(
    {("codex_cli", "gpt-6.2-astra"), ("claude_cli", "sonnet")}
)
# The model that answered a measured pair whose name is an alias a newer model may take later: an
# answer from any other is not read (`JudgeMixin._push_leave`, after the answer - the app learns
# who answered only from the answer). Codex runs the exact id asked and reports none.
DAY_ANSWERED_BY: dict[tuple[str, str], str] = {("claude_cli", "sonnet"): "claude-sonnet-5-5"}
# What, in KOLONİ's environment (a CLI is given it), points Claude Code at another address,
# model or service: then "haiku" (or "sonnet": each measured alias has its own variable) is not the
# model measured - nor any other, for either question.
# shortcut: Claude Code's documented names as known; add one a user is seen to set.
# shortcut: the ELSEWHERE names are Claude Code's; Codex's own are not known - add them when a user
# is seen to point Codex at another service.
ELSEWHERE = (
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL",
    "ANTHROPIC_DEFAULT_SONNET_MODEL",
    "ANTHROPIC_SMALL_FAST_MODEL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)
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


def measured(provider: "Provider", model: str, among: frozenset[tuple[str, str]]) -> bool:
    """Whether a judge model runs as it was measured for a question: its pair among that question's
    set (`among`), on its provider's own service - not a model server of the user's, where "haiku"
    is whatever that serves -, as a session (as every measurement ran), or Claude Code natively (its
    tool-less answer is a session's, `ClaudeSessionClient`; Codex's native talker is `codex exec`'s
    step, the prompt in its JSON framing, which was never measured), with no setup of the user's own
    (`own_setup`: its settings may name another address) nor an environment that points it elsewhere
    (`ELSEWHERE`)."""
    from app.llm.providers import mode_of  # (the providers' module: heavy, and never at import)

    mode = mode_of(provider)
    return (
        (provider.kind, model) in among
        and not provider.base_url
        and (mode == "session" or mode == "native" and provider.kind == "claude_cli")
        and not (provider.options or {}).get("own_setup")
        and not any(os.environ.get(name) for name in ELSEWHERE)
    )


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
