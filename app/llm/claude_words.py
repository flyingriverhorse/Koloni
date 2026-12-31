"""What Claude says to the user on its way, as Claude Code's stream hands it on."""

import re

# The API's own line where an answer was cut in a tool call: no word of the model's.
INTERRUPTED = "This part of the response was interrupted before it finished."

_WRITES_SO = re.compile(r"claude-(?:[a-z]+-)?(?![34](?:\D|$))\d")


def words_of(block: dict, event: dict) -> str:
    """The words in one piece of an answer: its text or, since Opus 5.5, a `thinking` block that
    is not empty. What such a model writes between its tool calls comes so (a progress update;
    its reasoning comes empty). Measured 31 Dec 2026, Claude Code 2.1.358: 269 of them in KOLONİ's
    trials, every one read a sentence to the user, an answer to their question among them.
    A model of the 3 or 4 line, or another maker's, may show its reasoning there: never handed on.
    (No list of those that write so: the next one would be silent again. Haiku 5.5's 3,451 were
    all empty.)"""
    if block.get("type") == "text":
        return str(block.get("text") or "")
    message = event.get("message")
    model = str(message.get("model") or "") if isinstance(message, dict) else ""
    if block.get("type") != "thinking" or not _WRITES_SO.search(model):
        return ""
    said = str(block.get("thinking") or "").strip()
    return "" if said == INTERRUPTED else said


def phase_of(block: dict) -> str | None:
    """Codex's name for words said on the way, never its answer (`model_client.Commentary`)."""
    return "commentary" if block.get("type") == "thinking" else None
