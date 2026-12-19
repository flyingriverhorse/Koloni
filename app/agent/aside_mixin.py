"""An agent's working copy kept aside where its work is over and nothing takes it in by itself -
a recipe's work its turn ended before taking in, a candidate not picked, a turn stopped -
`AsideMixin`: kept as a kept copy is, for the user's Take in or Discard."""

from typing import TYPE_CHECKING

from app.agent.ctx import Ctx
from app.agent.words import AGENT_TERMINAL
from app.db.models import Agent

if TYPE_CHECKING:
    from app.agent import AgentRunner


class AsideMixin:
    """The part of `AgentRunner` that keeps a finished agent's copy for the user."""

    def _set_aside(
        self: "AgentRunner",
        owner: str,
        why: str,
    ) -> None:
        """Keeps what the agent `owner` changed in its working copy, where its work is over
        and nothing takes it in by itself: the copy stays, kept as a kept copy is (`_keep_copy`,
        `why` its reason), for the user's choice to take in or throw away (`decide_kept`). A copy
        that changed nothing (a new file git ignores alone is no change) is not kept. Does nothing
        where `owner` has no copy."""
        copy = self._copies.get(owner)
        if copy is None:
            return
        if any(not copy.ignored(one[0]) for one in copy.changes()):
            self._keep_copy(owner, why)  # (not for a new file git ignores alone)

    def _line_at_work(self: "AgentRunner", owner: Ctx, ctx: Ctx) -> bool:
        """`_take_in`'s look: whether an agent of `owner`'s line other than `ctx` still works in
        its copy - it is taken in at the last one's end (a lead KOLONİ stopped while its Coder
        works: the Coder's end takes the lead's worktree in). The owner over first, the turn's end
        keeps the copy for the user till then (`_keep_given_back`: a Stop lost it all before)."""
        with self._factory() as session:
            busy = any(
                session.get_one(Agent, a).status not in AGENT_TERMINAL
                for a in self._line_of(owner.agent_id)
                if a != ctx.agent_id
            )
        if busy and owner.agent_id == ctx.agent_id:
            self._given_back.add(owner.agent_id)
        elif not busy and owner.agent_id != ctx.agent_id:
            # (its way in now: a Stop on it is `_into_project`'s, a secret's branch dropped)
            self._given_back.discard(owner.agent_id)
        return busy
