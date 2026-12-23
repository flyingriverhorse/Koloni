"""A word written into a CLI's running turn comes to one of three outcomes, said once.
The word is the user's Send now or Tell, or another agent's message. It is taken (its CLI showed it
took it into that turn), not sent (refused before it was written, or its CLI said no), or unknown
(written, and no sign by the turn's end that it was taken). Unknown is never sent again: it may have
been read. A no is "not sent" only as measured (Codex's -32600); any other error of a CLI's is
unknown.

What each CLI shows, measured 27 Nov 2026: Claude Code 2.1.332 echoes the line it takes before its
turn's result (`--replay-user-messages`; its echo carries no id of KOLONİ's, so the words are
matched, oldest first - lines it takes together it may echo as one, so words joined are too: from a
live case of 23 Dec 2026, that echo itself not recorded); Codex 0.172 answers `turn/steer` with its
turn's id, or -32600 "no active turn to steer"; Copilot 1.0.114 answers `session.send` with a
messageId, then says a `user.message` with that id before its idle where it took it into its work.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any

log = logging.getLogger(__name__)

TAKEN, NOT_SENT, UNKNOWN = "taken", "not sent", "unknown"
NO_TURN = -32600  # (Codex 0.172's "no active turn to steer": the one no measured as not sent)


class Delivery:
    """One word written into a running turn: its `outcome`, None while it is open.
    The outcome is taken, not sent or unknown."""

    def __init__(self, text: str, outcome: str | None = None) -> None:
        self.text = text
        self.outcome = outcome
        self.key: object = None  # what its CLI names it by, where it does (Copilot's messageId)
        self._waiting: list[Callable[[str], None]] = []
        self._late: Callable[[str], None] | None = None
        self._shown_late = False

    def then(self, do: Callable[[str], None]) -> None:
        """`do` is told the outcome once it is known: at once, where it is known already."""
        if self.outcome is None:
            self._waiting.append(do)
        else:
            _tell(do, self.outcome)

    def then_late(self, do: Callable[[str], None]) -> None:
        """`do` is told TAKEN where its CLI shows it took it only after the turn was over (Claude
        Code: it answers it in one turn more of the same run), its outcome said unknown by then: at
        once, where it was shown already."""
        self._late = do
        if self._shown_late:
            _tell(do, TAKEN)

    def shown_late(self) -> None:
        """Its CLI showed it took it after the turn was over: tell, or remember for, `then_late`."""
        self._shown_late = True
        if self._late is not None:
            _tell(self._late, TAKEN)

    def settle(self, outcome: str) -> None:
        """Set the outcome once and tell those waiting for it (`then`).
        A later call does nothing."""
        if self.outcome is not None:
            return  # (once)
        self.outcome = outcome
        waiting, self._waiting = self._waiting, []
        for do in waiting:
            _tell(do, outcome)


def _id(key: object) -> bool:
    """Whether a key is a non-empty string."""
    return isinstance(key, str) and bool(key)


def _dict(value: object) -> dict:
    """The value if it is a dict, else an empty one."""
    return value if isinstance(value, dict) else {}


def _tell(do: Callable[[str], None], outcome: str) -> None:
    """Tell `do` an outcome; if `do` fails it is logged, and never ends the run."""
    # (Told from a CLI's read loop or its end: what is done with it never ends that run.)
    try:
        do(outcome)
    except Exception:
        log.warning(
            "what came of a word sent into a turn (%s) was not taken in", outcome, exc_info=True
        )


class Deliveries:
    """A run's words written into its turn, each open until it is settled; `over` ends them all."""

    def __init__(self) -> None:
        self.open: list[Delivery] = []
        self.left: list[Delivery] = []  # (open as the turn ended: one may be shown taken yet)
        self.seen: set[object] = set()  # (ids it showed taken before KOLONİ knew them)
        # (Those sent as a request, by its number, with the field of the answer that names one.)
        self.asked: dict[object, tuple[Delivery, str | None]] = {}
        self.asking: set[asyncio.Future] = set()
        self.closed = False

    def sent(self, text: str) -> Delivery:
        """A new delivery of `text`, made before the word is written.
        Its sign may be read while it is written. Where the turn is over it is already settled as
        not sent."""
        one = Delivery(text, NOT_SENT if self.closed else None)
        if not self.closed:
            self.open.append(one)
        return one

    def settle(self, one: Delivery, outcome: str) -> None:
        """Settle one delivery with `outcome` and take it off the open ones."""
        if one in self.open:
            self.open.remove(one)
        one.settle(outcome)

    def took(self, key: object = None, text: object = None) -> None:
        """Record a sign from the CLI that it took a word into its turn.
        The word is found by the `key` it was answered with, else by its `text` (`_said`): one the
        turn ended without is told so late (`then_late`). A key must be a non-empty string: what
        else a CLI's line holds is no sign.
        A key shown before KOLONİ knows the word is remembered for it."""
        if (key is None and not isinstance(text, str)) or (key is not None and not _id(key)):
            return
        if isinstance(text, str) and key is None:
            for one in self._said(text):
                if one in self.left:
                    self.left.remove(one)
                    one.shown_late()
                else:
                    self.settle(one, TAKEN)
        elif (one := next((one for one in self.open if one.key == key), None)) is not None:
            self.settle(one, TAKEN)
        else:
            self.seen.add(key)

    def _said(self, text: str) -> list[Delivery]:
        """The words an echo shows taken: the oldest with just those, else those it is made of,
        whole, with nothing but space between them; none where anything else is in it."""
        waiting = [*self.open, *self.left]
        if (one := next((one for one in waiting if one.text == text), None)) is not None:
            return [one]
        found = []
        for one in waiting:
            if one.text in text:
                text = text.replace(one.text, "", 1)
                found.append(one)
        return [] if text.strip() else found

    def answered(self, number: object, message: dict) -> None:
        """Settle the word sent by a request of `steer_asked` from the CLI's answer to it.
        The read loop gives the answer before it reads the line after it (the turn's end). An error
        with code -32600 (no active turn) is not sent; any other error is unknown. A result is
        taken, or, where `named` is the field of the answer that names the word, taken once the CLI
        has shown that name (`took`), now or earlier. A number that is not one of its requests is
        ignored: it is KOLONİ's own int, and a bool is not one."""
        if type(number) is not int or (one_named := self.asked.pop(number, None)) is None:
            return  # (not one of its: a request's number is KOLONİ's own, an int - not a bool)
        one, named = one_named
        result, error = message.get("result"), message.get("error")
        if "result" not in message:  # (another no may have come after it took it: unknown)
            code = error.get("code") if isinstance(error, dict) else None
            self.settle(one, NOT_SENT if code == NO_TURN else UNKNOWN)
        elif named is None:
            self.settle(one, TAKEN)
        else:
            key = result.get(named) if isinstance(result, dict) else None
            one.key = key if _id(key) else None
            if one.key is not None and one.key in self.seen:
                self.settle(one, TAKEN)

    def echoed(self, lines: list[dict]) -> bool:
        """Claude Code's echo of the user lines it took (`isReplay`): each a sign, by its words.
        True where these lines are only that - none of its stream's (the prompt again, long)."""
        echoes = [one for one in lines if one.get("type") == "user" and one.get("isReplay")]
        for echo in echoes:
            content = _dict(echo.get("message")).get("content")
            if isinstance(content, list):  # (blocks: their words)
                content = "".join(str(_dict(block).get("text") or "") for block in content)
            self.took(text=content)
        return bool(echoes) and len(echoes) == len(lines)

    def over(self) -> bool:
        """End the turn: every delivery still open becomes unknown, never sent again.
        Requests still being written are cancelled. True if any delivery was still open."""
        self.closed = True
        left, self.open = self.open, []
        self.left += left
        for one in left:
            one.settle(UNKNOWN)
        for asking in list(self.asking):
            asking.cancel()
        return bool(left)


async def steer_asked(
    deliveries: Deliveries,
    text: str,
    asking: Coroutine[Any, Any, object],
    number: object,
    seconds: float,
    named: str | None = None,
) -> Delivery:
    """Send `text` as request `number`, which its CLI answers (Codex's turn/steer, Copilot's
    session.send), and return its delivery. What came of it is the CLI's answer
    (`Deliveries.answered`), whenever it comes, or, where `named` is the field of the answer that
    names it, the CLI's showing that name (`Deliveries.took`). It returns once answered, or after
    `seconds`; with no answer by the turn's end the delivery is unknown (`over`). Where the turn
    is over it is not sent and nothing is written; where the write fails (its pipe) it is not
    sent either."""
    one = deliveries.sent(text)
    if one.outcome is not None:
        asking.close()  # (never written)
        return one
    deliveries.asked[number] = (one, named)
    task = asyncio.ensure_future(asking)
    deliveries.asking.add(task)
    task.add_done_callback(deliveries.asking.discard)

    def failed(done: asyncio.Future) -> None:
        if not done.cancelled() and done.exception() is not None:  # (not written: its pipe)
            deliveries.asked.pop(number, None)
            deliveries.settle(one, NOT_SENT)

    task.add_done_callback(failed)
    await asyncio.wait({task}, timeout=seconds)
    return one
