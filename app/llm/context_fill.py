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
    """A Claude Code turn with its own cost, and its session's total by its end kept with that
    session ("spent") for its next turn. `spent`: what the session it went on in had kept so; None:
    a new session, all of it this turn's.
    Measured 31 Dec 2026: the total and `modelUsage` run on through a session, its later processes
    too, while `usage` is each result's own. Seen live too: a total that started again in a session
    gone on in. It ran on where the models wrote at least what they had by then besides what this
    run did; else all of it is this turn's. Where that cannot be told (a session kept with no
    total, before KOLONİ kept it) the cost is not known: None, never made up.
    shortcut: a total that started again in a turn whose own sub-agents wrote more than the whole
    session before is taken for one that ran on, and that turn's cost is too low by the kept total;
    tell them apart by the id or a count of its own once Claude Code says one."""
    cost, (made, own) = result.list_cost, result.list_made
    total = {"list_cost": cost, "made": made}
    if cost is None:
        total = spent  # (the one before it stays, for the next turn to be told from)
    elif spent is not None:
        had, wrote = spent.get("list_cost"), spent.get("made")
        before = None if made is None or own is None else made - own
        if before is None or before > 0 and (had is None or wrote is None):
            cost = None
        elif had is not None and wrote is not None and before >= wrote and cost >= had:
            cost -= had
    session = {**result.session, "spent": total} if result.session and total else result.session
    return replace(result, list_cost=cost, session=session)
