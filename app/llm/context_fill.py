"""What a CLI says of itself beside its work: how full its context is (`_filled`; Claude Code is
asked, `ask_fill` and `last_fill`), and what Claude Code says it cost (`list_cost`)."""

import asyncio
import contextlib
import math
from collections.abc import Awaitable, Callable

from app.llm.model_cli import _dict, _events
from app.llm.model_client import count_of

Send = Callable[[dict], Awaitable[None]]
OnItem = Callable[[str, dict], Awaitable[None]]
# The most a turn that is over waits for Claude Code's last word on its context.
LAST_SECONDS = 2


def _filled(used: object, window: object) -> dict | None:
    """How full its context is, as its own CLI counts it; None where either is no count."""
    used, window = count_of(used), count_of(window)
    if used is None or not window:
        return None
    return {"type": "live", "context": {"used": used, "window": window}}


async def ask_fill(
    send: Send, replies: dict[str, asyncio.Future], number: str, on_item: OnItem
) -> None:
    """How full Claude Code's context is, by its own count (`get_context_usage`).
    "summary" answers from its last response's usage, with no token-count call; never awaited
    where its lines are read, and nothing is said where it does not answer. Measured 22 Dec 2026:
    {totalTokens: 21235, maxTokens: 400000, rawMaxTokens: 400000, percentage: 5}."""
    replies[number] = asyncio.get_running_loop().create_future()
    try:
        await send(
            {
                "type": "control_request",
                "request_id": number,
                "request": {"subtype": "get_context_usage", "detail": "summary"},
            }
        )
        told = _dict((await asyncio.wait_for(replies[number], 10)).get("response"))
    except Exception:
        return
    finally:
        replies.pop(number, None)
    # (`maxTokens`: what its own `percentage` is of.)
    # shortcut: a step asked about while the last ask is open is skipped, "summary" counting its
    # last finished response: the fill shown at work can be a step behind (`last_fill` is not).
    filled = _filled(told.get("totalTokens"), told.get("maxTokens"))
    if filled:
        await on_item("live", filled)


async def last_fill(
    stdout: asyncio.StreamReader,
    send: Send,
    replies: dict[str, asyncio.Future],
    number: str,
    on_item: OnItem,
) -> None:
    """`ask_fill` once its turn is over: a short turn's result comes before any answer is read.
    Its lines are read here, only for that answer, for at most LAST_SECONDS (measured 22 Dec 2026:
    it answers after its result, with no delay seen).
    shortcut: Stop pressed in that time stops a turn that was over; end the turn first and ask
    after it if that is ever seen."""

    async def read() -> None:
        with contextlib.suppress(Exception):
            async for raw in stdout:
                for line in _events(raw.decode("utf-8", errors="replace")):
                    reply = _dict(line.get("response"))
                    future = replies.get(str(reply.get("request_id")))
                    if line.get("type") == "control_response" and future and not future.done():
                        future.set_result(reply)

    both = {
        asyncio.ensure_future(read()),
        asyncio.ensure_future(ask_fill(send, replies, number, on_item)),
    }
    try:
        await asyncio.wait(both, timeout=LAST_SECONDS, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in both:
            task.cancel()


def list_cost(result: dict) -> float | None:
    """What Claude Code's result says its run cost, in USD at list prices - no money billed, most of
    its users being on a plan. None where it says none, or does not say that each model's is by list
    prices (`costBasis`): it fills an amount in for a local model too (measured on 2.1.311).
    Measured 22 Dec 2026: total_cost_usd 0.00180781, modelUsage[model].costBasis "list"."""
    said, models = result.get("total_cost_usd"), _dict(result.get("modelUsage")).values()
    if (
        isinstance(said, bool)
        or not isinstance(said, int | float)
        or not 0 < said < math.inf  # (0: from one that does not count)
        or not models
        or any(_dict(one).get("costBasis") != "list" for one in models)
    ):
        return None
    return float(said)
