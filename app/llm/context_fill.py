"""What a CLI says of itself beside its work: how full its context is (`_filled`; Claude Code is
asked, `ask_fill` and `last_fill`), and what Claude Code says it cost (`list_cost`; its run's own
part of it: `claude_since`)."""

import asyncio
import contextlib
import math
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from app.llm.model_cli import _dict, _events
from app.llm.model_client import count_of

if TYPE_CHECKING:
    from app.llm.model_session import SessionResult

Send = Callable[[dict], Awaitable[None]]
OnItem = Callable[[str, dict], Awaitable[None]]
# The most a turn that is over waits for Claude Code's last word on its context.
LAST_SECONDS = 2
# The most totals of a Claude Code session kept with it (`claude_since`).
KEPT_TOTALS = 100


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
    """What Claude Code's result says its session cost so far (its run's part: `claude_since`), in
    USD at list prices - no money billed, most of its users being on a plan. None where it says
    none, or does not say that each model's is by list prices (`costBasis`): it fills an amount in
    for a local model too (measured on 2.1.311).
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


def list_made(result: dict) -> int | None:
    """The output tokens behind `list_cost`: all its models wrote (`modelUsage`). None: not said."""
    models = _dict(result.get("modelUsage")).values()
    made = [count_of(_dict(one).get("outputTokens")) for one in models]
    known = [one for one in made if one is not None]
    return sum(known) if known and len(known) == len(made) else None


def claude_since(result: "SessionResult", spent: dict | None) -> "SessionResult":
    """A Claude Code turn with its own cost, and with its session every total it said so far
    ("spent": {"totals": [[output tokens, total], ...]}, [None, None] for one not known) for the
    next. `spent`: what the session it went on in had kept so; None: a new session.
    A total may hold an earlier one of its session, with what that held. Measured 31 Dec 2026: over
    three processes the last one; live, a third turn's held the first's alone, and most none.
    `modelUsage` holds the same ones, `usage` this run's own: what it says more is the tokens of
    the total it holds. One kept with just as many is taken off (of two, the lesser: never too
    much); with any other number the total stays as it is - or is not known (None), where one of
    the session's is not (kept before KOLONİ kept them, say).
    shortcut: tokens in no `usage` (seen live where Claude Code compacted in the turn; a sub-agent's
    of its own are not measured) hide which total a turn holds: it stays too high by that one; and
    a turn that holds none but wrote so just as many as a kept one is too low by it. Tell them apart
    once Claude Code says what it went on from."""
    cost, (made, own) = result.list_cost, result.list_made
    kept = [] if spent is None else spent.get("totals") or [[None, None]]
    held = None if made is None or own is None else made - own
    if cost is not None and spent is not None and (held is None or held > 0):
        earlier = [total for wrote, total in kept if wrote == held and total and total <= cost]
        if earlier:
            cost -= min(earlier)
        elif held is None or [None, None] in kept:
            cost = None
    if result.session is None:
        return replace(result, list_cost=cost)
    known = made is not None and result.list_cost is not None
    said = [made, result.list_cost] if known else [None, None]
    totals = kept if said in kept else [*kept, said]
    if len(totals) > KEPT_TOTALS:
        totals = [[None, None], *totals[-KEPT_TOTALS:]]
    return replace(result, list_cost=cost, session={**result.session, "spent": {"totals": totals}})
