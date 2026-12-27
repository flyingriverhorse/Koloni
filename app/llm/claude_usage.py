"""What is left of Claude Code's plan, asked of Claude Code itself with no model called: its
`get_usage` control request (measured on 27 Dec 2026 with 2.1.358: no cost, no API time, both
windows). Kept in `app.llm.limits`' name (`limits.claude_usage`, `limits.of_claude_usage`)."""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from app.llm import cli_surface
from app.llm.model_cli import ClaudeCliClient, _dict
from app.llm.model_client import ModelUnavailable

# (The page tells it by these words: `limitsText.ts` NO_LIMITS.)
# (Signed out and on an API key it answers the same, word for word: `rate_limits_available` false,
# no subscription. Measured on 2.1.358, 27 Dec 2026.)
NO_LIMITS = "Claude Code gives no plan limits here: it is signed out, or it runs on an API key"
# Said by one that answered, and gave neither window.
SAYS_NOTHING = "Claude Code's answer says nothing of its plan"
ASKED = "usage"  # the request's own id
NOT_SAID = "without saying what is left of its plan"


class _Usage(ClaudeCliClient):
    def _arguments(self, workdir: Path) -> list[str]:
        # The measured line: nothing of the user's own set-up, and no session kept.
        return [
            "-p",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--verbose",
            "--tools",
            "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--model",
            "haiku",
        ]


async def _usage(stdin: asyncio.StreamWriter, stdout: asyncio.StreamReader) -> dict:
    """For `claude_usage`: Claude Code is greeted and asked `get_usage`; its answer."""
    for number, asks in (("init", "initialize"), (ASKED, "get_usage")):
        line = {"type": "control_request", "request_id": number, "request": {"subtype": asks}}
        stdin.write((json.dumps(line) + "\n").encode())
    await stdin.drain()
    read = 0
    while raw := await stdout.readline():
        read += len(raw)
        if read > cli_surface.MAX_BYTES:
            raise ModelUnavailable(f"Claude Code said too much {NOT_SAID}")
        try:
            told = _dict(json.loads(raw))
        except ValueError:
            continue
        said = _dict(told.get("response"))
        if told.get("type") == "control_response" and said.get("request_id") == ASKED:
            if said.get("subtype") != "success":
                break
            return _dict(said.get("response"))
    raise ModelUnavailable("Claude Code would not say what is left of its plan")


async def claude_usage(
    executable: str | None,
    timeout: float = cli_surface.SECONDS,
    launcher: list[str] | None = None,
    home: Path | None = None,
) -> dict:
    """What Claude Code answers to `get_usage`: no model is called. TimeoutError past `timeout`, its
    start included; ModelUnavailable when it cannot be started or does not say - an older one, or
    one that could not read it just now."""
    told = await cli_surface.asked(
        _Usage(executable, launcher=launcher, home=home), _usage, timeout
    )
    # Only this of it is handed on: the rest says whose account it is and what it used.
    answer = {key: told.get(key) for key in ("rate_limits_available", "rate_limits")}
    if answer["rate_limits_available"] is not False and not isinstance(answer["rate_limits"], dict):
        raise ModelUnavailable("Claude Code did not say what is left of its plan")
    return answer


def of_claude_usage(told: dict, read_at: datetime) -> dict:
    """`claude_usage`'s answer as `of_claude` shows a run's own word: its 5 hours and its week, one
    it does not give left out. One that gives no plan limits here is a reading that says so.
    shortcut: one model's own week (its `limits` list) and the usage beyond the plan are not shown;
    show the first once its shape is measured on more than one account."""
    from app.llm.limits import (  # (here: `limits` takes this module's names at its import)
        CLAUDE_MINUTES,
        _iso,
        _number,
        of_claude,
    )

    if told["rate_limits_available"] is False:
        return {"unknown": NO_LIMITS, "read_at": read_at, "source": None, "windows": []}
    named = {}
    for name in CLAUDE_MINUTES:
        part = _dict(told["rate_limits"].get(name))
        # (The precise one first: 99.6 is not full, `of_claude`.)
        shares = (_number(part.get(key)) for key in ("utilization_precise", "utilization"))
        used = next((share for share in shares if share is not None), None)
        named[name] = {
            "utilization": None if used is None else used / 100,
            "resetsAt": _iso(part.get("resets_at")),
        }
    reading = of_claude({"unifiedWindows": named}, read_at)
    if "unknown" in reading:
        return {"unknown": SAYS_NOTHING}
    return {**reading, "source": None}
