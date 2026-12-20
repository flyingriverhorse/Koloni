"""What the chat calls a role (`_title`, `_titled`), and the turns whose message asked for
candidates (`_wish_*`) - `ChatRowsMixin`."""

from typing import TYPE_CHECKING

from app.agent import chat_candidates
from app.agent.ctx import Ctx
from app.db.models import Run
from app.teams.roles import title_of

if TYPE_CHECKING:
    from app.agent import AgentRunner


class ChatRowsMixin:
    """The part of the agent runner for what a chat calls a role, and its candidates' turns."""

    def _title(self: "AgentRunner", session, cid: str, name: str) -> str:
        """What the chat calls a role of that name (`app.teams.roles.title_of`): Lead is the
        Orchestrator, others their name."""
        return title_of(name)

    def _titled(self: "AgentRunner", session, cid: str, role: str, what: str) -> str:
        """How an agent is told who it is - its title, the role's name where that differs, then
        `what` ("Orchestrator (the role 'Lead') agent") - so it maps the tools' role names to it."""
        title = self._title(session, cid, role)
        return f"{title}" + (f" (the role {role!r})" if title != role else "") + f" {what}"

    # --- the Candidates a message asked for -----------------------------------------------

    def _wish_begins(self: "AgentRunner", session, run: Run, cid: str) -> None:
        """A turn starts: where its message asked for candidates (`chat_candidates`), its turns -
        its message's and the answers its reports wake - are marked; any other turn is not - set at
        each start, as the turn before may not have ended yet (`_wish_ends`)."""
        if chat_candidates.begins(self, session, run):
            self._wish_turns[cid] = run.id
        else:
            self._wish_turns.pop(cid, None)

    def _wish_ends(self: "AgentRunner", run_id: str, cid: str | None) -> None:
        """`_forget_turn`: the turn's picks let go, and its candidates' wish where it opened none
        (`chat_candidates.ends`) - unless a later turn of the chat has begun meanwhile."""
        chat_candidates.ends(self, run_id)
        if cid is not None and self._wish_turns.get(cid) == run_id:
            del self._wish_turns[cid]

    def _wish_turn(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent's turn is one whose message asked for candidates."""
        return self._wish_turns.get(ctx.cid) == ctx.run_id

    def _wish_open(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether spawn_agent's `ways` is this agent's: the Orchestrator at its own work, in a turn
        whose message asked for candidates (`_wish_turn`) - never a sub-agent, an answer, a
        discussion, nor another turn."""
        return self._wish_turn(ctx) and self._at_work_open(ctx)
