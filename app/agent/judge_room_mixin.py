"""Full auto's judge and its providers' room (0.1.13, `JudgeRoomMixin`): it is always asked - no
reading of a window nor the month's budget skips it -, and only its provider's refusal of KOLONİ's
own judge request for want of room moves on to the next judge (`no_room.chain`); where every one
was refused so, the line is done as with the judge's switch off and said in the turn's one line in
the chat (`_as_off`). Never anything an agent can write: the refusal is the model client's own
class of the provider's answer to that request (`no_room.refused_for_room`)."""

import asyncio
import math
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.ctx import Ctx
from app.agent.not_done_mixin import NotDoneMixin
from app.db.models import Command, Message
from app.judge import no_room
from app.shapes.serialize import message_out

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Where every judge of the chain was refused by its provider for want of room, the line is done as
# with the judge's switch off (the owner's word, 10 Dec 2026) - on its record, as its "why", and in
# the turn's one line in the chat (`_as_off`). Nothing of it is said to the agent.
UNASKED = "Judge could not be asked ({names}: no room) - done as with Full auto's judge off"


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

    def _as_off(
        self: "AgentRunner", ctx: Ctx, refused: list[str], record: dict, takes: bool
    ) -> tuple[str, dict | None]:
        """A line done as with Full auto's judge off, every judge refused for want of room
        (`refused`: their providers): as `_risk_judging` does with the switch off - the list's own
        card the judge would take (`takes`) stays the list's -, its record's verdict "unasked"
        (not the judge's "fine": never kept for the turn nor for a Run on a card) with the
        providers that refused, and the turn's one line in the chat said anew (`_unasked_said`).
        Its agent is told nothing of it."""
        if takes:
            return "", None
        names = list(dict.fromkeys(refused))
        self._unasked_said(ctx.cid, ctx.run_id, names)
        why = UNASKED.format(names=", ".join(names))
        return "", {**record, "verdict": "unasked", "why": why, "names": names}

    def _unasked_said(
        self: "AgentRunner", cid: str, run_id: str, names: list[str], coming: bool = True
    ) -> None:
        """The turn's one line in the chat of its commands done as with the judge off - made at
        the first, said anew at each later one, and once more as the turn ends (`coming` False:
        `_say_landed`, from the records alone - none made where none was said): one record a turn
        (a "koloni" message, which no agent is given; its fields in `blocks["unasked"]`), from the
        turn's own records of such commands that were not refused, and this one (`coming`: its
        record is made as it starts - counted before, so it may say one more till the next or the
        turn's end, never fewer)."""
        now = datetime.now(UTC)
        with self._factory() as session:
            found = session.execute(
                select(Command.judged, Command.created_at).where(
                    Command.run_id == run_id, Command.status != "refused"
                )
            ).all()
            ran = [(one, at) for one, at in found if (one or {}).get("verdict") == "unasked"]
            times = [at.replace(tzinfo=UTC) for _one, at in ran] + ([now] if coming else [])
            said = [name for one, _at in ran for name in one.get("names") or []]
            names = list(dict.fromkeys(said + names))
            lines = session.scalars(
                select(Message).where(Message.run_id == run_id, Message.role == "koloni")
            )
            note = next((one for one in lines if (one.blocks or {}).get("unasked")), None)
            if not times or note is None and not coming:
                return
            note = note or Message(conversation_id=cid, run_id=run_id, role="koloni")
            count = len(times)
            span = {"from": min(times).isoformat(), "to": max(times).isoformat()}
            if (note.blocks or {}).get("unasked") == {"count": count, "names": names, **span}:
                return
            note.blocks = {"unasked": {"count": count, "names": names, **span}}
            note.content = no_room.unasked_said(times, names, count)
            session.add(note)
            session.commit()
            payload = message_out(note)
        self.bus.emit(cid, run_id, "message.completed", payload)
