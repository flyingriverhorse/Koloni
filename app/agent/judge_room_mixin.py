"""Full auto's judge and its providers' room (0.1.13, `JudgeRoomMixin`): it is always asked - no
reading of a window nor the month's budget skips it -, and only its provider's refusal of KOLONİ's
own judge request for want of room moves on to the next judge (`no_room.chain`); where every one
was refused so, the line is its card (`ROOM_CARD`: fails closed, as a judge that errors or times
out - 0.1.14; before, it ran as with the switch off). Never anything an agent can write: the refusal
is the model client's own class of the provider's answer to that request
(`no_room.refused_for_room`)."""

import asyncio
import math
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.agent.not_done_mixin import NotDoneMixin
from app.judge import no_room

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Where every judge of the chain was refused by its provider for want of room - a quota or a rate
# limit, the likely state late at night - the line is its card, on its record as its "why": a
# judge the user turned on that cannot answer fails closed, one rule whether they are there or not
# (0.1.14; the switch off in Settings is theirs: it runs what the list does not hold).
ROOM_CARD = "it has no room right now ({names}: no room) - this waits for you"


class JudgeRoomMixin(NotDoneMixin):
    """The part of `AgentRunner` that picks Full auto's judges and asks them one by one."""

    @property
    def _refusals(self: "AgentRunner") -> no_room.Refusals:
        """The judges' providers that refused for want of room, remembered (in memory only)."""
        return vars(self).setdefault("_judge_refusals", no_room.Refusals())

    async def _judge_chain(
        self: "AgentRunner", ctx: Ctx, judges: list[tuple[Ctx, str | None, str]], asked: str
    ) -> tuple[dict | None, str, dict, list[str]]:
        """`asked` put to `judges` (`_judges_now`) in turn - the next only where one's provider
        refused it for want of room (each in this turn, or remembered from a refusal of the last
        minutes: `_refusals`, not asked again till then). The first that does not so refuse decides:
        its verdict, or - none in two tries (`_judge_twice`) - why ("" where it gave one), the card.
        Also who answered as the record says it ({"model"}, and "instead_of" the first where
        another answered) and the providers that refused. A provider that answers is forgotten in
        `_refusals`. A command that only confuses or fails the first judge never reaches another."""
        refused: list[str] = []
        for at, (asking, mode, provider_id) in enumerate(judges):
            if self._refusals.holds(provider_id, datetime.now(UTC)):
                refused.append(asking.provider or "")
                continue
            got, why, room = await self._judge_twice(ctx, asking, mode, asked)
            if "refused" in room:
                self._refusals.noted(provider_id, room["refused"], datetime.now(UTC))
                refused.append(asking.provider or "")
                continue
            self._refusals.answered(provider_id)
            answered = {"model": f"{asking.provider} · {asking.model_name}"}
            if at:
                first = judges[0][0]
                answered["instead_of"] = f"{first.provider} · {first.model_name}"
            return got, ("" if got is not None else why), answered, refused
        return None, "", {}, refused

    async def _judge_twice(
        self: "AgentRunner", ctx: Ctx, asking: Ctx, mode: str | None, asked: str
    ) -> tuple[dict | None, str, dict]:
        """One judge asked (`_risk_asks`) - and, where it gave no verdict for any reason but its
        provider's refusal for want of room, asked once more, the same request (after the wait
        its provider named, `retry_in`: a moment's throttle is no want of room): its verdict, why
        the first try gave none, and what its provider said of its room (`_judge_once`)."""
        room: dict = {}
        got, why = await self._risk_asks(ctx, asking, mode, asked, room)
        if got is not None or "refused" in room:
            return got, why, room
        if (wait := room.pop("retry_in", None)) is not None:
            # (no NaN, no less than none, no more than the most: what a provider said is data)
            wait = min(max(wait, 0.0), no_room.MOST_WAIT) if math.isfinite(wait) else 0.0
            await asyncio.sleep(wait)
        got, _again = await self._risk_asks(ctx, asking, mode, asked, room)
        return got, why, room
