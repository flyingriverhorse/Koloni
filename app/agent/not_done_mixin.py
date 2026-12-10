"""The one-use allowances of a going-on turn the user opened from "Not done this turn"
(`app.nights.not_done`, 0.1.13): each the exact call the judge refused or a read not read - in
that turn alone, once, and only in place of that refusal (what asks at every level still asks).
In memory: a restart, or the turn's end, leaves none that can match (each is that turn's)."""

from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.db.judge_models import JudgedRead

if TYPE_CHECKING:
    from app.agent import AgentRunner


class NotDoneMixin:
    """The part of `AgentRunner` that keeps and spends the user's one-use allowances."""

    @property
    def _allowances(self: "AgentRunner") -> dict[str, set[tuple]]:
        """By the going-on turn's run id: what the user allowed in it, not spent yet."""
        return vars(self).setdefault("_not_done_allowed", {})

    def allow_once(self: "AgentRunner", run_id: str, allowed: list[tuple]) -> None:
        """The user allowed these (`not_done.Line.key`) for turn `run_id`, once each."""
        self._allowances.setdefault(run_id, set()).update(allowed)

    def _allowed_once(self: "AgentRunner", ctx: Ctx, key: tuple) -> bool:
        """Whether `key` (("command", the line, its folder) or ("read", the tool, the path it
        really leads to)) was allowed in this very turn and not spent yet - spent here, if so."""
        held = self._allowances.get(ctx.run_id)
        if not held or key not in held:
            return False
        held.discard(key)
        return True

    def _not_read_kept(
        self: "AgentRunner", ctx: Ctx, call_id: str, name: str, real: str, why: str
    ) -> None:
        """A read outside not read (why: `NOT_READ_WHY`'s key), on record for the turn's list."""
        with self._factory() as session:
            session.add(
                JudgedRead(
                    run_id=ctx.run_id,
                    agent_id=ctx.agent_id,
                    tool_call_id=call_id,
                    action=name,
                    path=real,
                    why="",
                    model="",
                    unread=why,
                )
            )
            session.commit()
