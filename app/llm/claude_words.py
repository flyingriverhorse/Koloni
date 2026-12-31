"""What Claude says to the user on its way, as Claude Code's stream hands it on."""

# The API's own line where an answer was cut in a tool call: no word of the model's.
INTERRUPTED = "This part of the response was interrupted before it finished."


def words_of(block: dict, event: dict) -> str:
    """The words in one piece of an answer: its text or, since Opus 5.5, a `thinking` block that
    is not empty. What such a model writes between its tool calls comes so (a progress update;
    its reasoning comes empty). Measured 31 Dec 2026, Claude Code 2.1.358: 269 of them in KOLONİ's
    trials, every one read a sentence to the user, an answer to their question among them.
    A model of the 4 line shows its reasoning there unasked: never handed on."""
    if block.get("type") == "text":
        return str(block.get("text") or "")
    message = event.get("message")
    model = str(message.get("model") or "") if isinstance(message, dict) else ""
    if block.get("type") != "thinking" or not model or "-4-" in model:
        return ""
    said = str(block.get("thinking") or "").strip()
    return "" if said == INTERRUPTED else said
