"""Who holds which file (`app.workspace.claims`), as `AgentRunner` keeps it.
`ClaimsMixin` holds an agent's line and name, its claims and what the other agents are told of
them, and their release when the agent or its turn stops.
"""

import asyncio
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.ctx import Ctx
from app.db.models import Agent, Conversation, Run
from app.teams.roles import title_of
from app.teams.team import quoted
from app.workspace import Workspace
from app.workspace.claims import place

if TYPE_CHECKING:
    from app.agent import AgentRunner

# A wait that would never end is not begun. {chain}: "you", or the agents in between.
NEVER_ENDS = (
    "{name} holds {path} and is waiting for {chain}, so waiting for the file would "
    "never end. Nothing was changed. Go on with what does not need this file; if this "
    "change is still to be made when you are done, say so in your report."
)


class ClaimsMixin:
    """File claims of `AgentRunner`: who holds which file, who waits, and their release."""

    # --- who holds which file --------------------------------------------------

    def _line(self: "AgentRunner", ctx: Ctx) -> tuple[str, ...]:
        """The agents above this one in its own chain, the nearest first (ids, not repeated)."""
        line: list[str] = []
        walk = ctx.parent_id
        while walk is not None and walk not in line:
            line.append(walk)
            parent = self._ctxs.get(walk)
            walk = parent.parent_id if parent else None
        return tuple(line)

    def _name_of(self: "AgentRunner", agent_id: str) -> str:
        """What an agent is called: its running name, else its name on record, else "an agent".
        The agent may be of any conversation, since a file is the project's."""
        known = self._ctxs.get(agent_id)
        if known is not None:
            return title_of(known.name)
        with self._factory() as session:
            name = session.scalar(select(Agent.name).where(Agent.id == agent_id))
            return title_of(name) if name else "an agent"

    def _told_of(self: "AgentRunner", ctx: Ctx, agents: list[str]) -> str:
        """The agents an agent waited for, as it is told of them: their names joined by "and".
        Where they are of another conversation, the conversation's title follows in quotes: two
        conversations wanted one file, and the one that waited is told which the other was. The
        names are read from the record, since an agent whose work is over may still have held
        the file; one the record does not know is "an agent" of this conversation."""
        with self._factory() as session:
            known = {
                agent_id: (title_of(name), cid, title)
                for agent_id, name, cid, title in session.execute(
                    select(Agent.id, Agent.name, Conversation.id, Conversation.title)
                    .join(Run, Run.id == Agent.run_id)
                    .join(Conversation, Conversation.id == Run.conversation_id)
                    .where(Agent.id.in_(agents))
                )
            }
        said: dict[str, list[str]] = {}  # "" for this conversation, else the other's words
        for agent_id in agents:
            name, cid, title = known.get(agent_id, ("an agent", ctx.cid, ""))
            where = "" if cid == ctx.cid else f" (of the conversation {quoted(title)})"
            if name not in said.setdefault(where, []):
                said[where].append(name)
        return " and ".join(" and ".join(names) + where for where, names in said.items())

    def claims_of(self: "AgentRunner", root: str) -> list[dict]:
        """The files of a project that are held now, each as `path` and the holder's `agent_id`."""
        return [{"path": path, "agent_id": agent} for path, agent in self.claims.of(root)]

    def copy_workspace(self: "AgentRunner", owner: str) -> Workspace | None:
        """The working copy of `owner`'s line while it is there (`app.api.views`).
        None once it was taken in, turned down or stopped."""
        copy = self._copies.get(owner)
        return copy.workspace() if copy is not None else None

    def holds(self: "AgentRunner", root: str, path: str) -> tuple[str, str] | None:
        """The agent that holds a file of a project now, as (id, name); None where none does."""
        holder = self.claims.holder(root, path)
        return (holder, self._name_of(holder)) if holder else None

    def _claims_changed(self: "AgentRunner", root: str | None, cid: str) -> None:
        """Tell the project's conversations who holds what, when that is no longer what
        they were last told. It is on record for the conversation `cid` it happened in; the
        others are told if someone is watching, and read it with their next snapshot. A plain
        chat (`root` is None) holds no file, so nothing is told.

        When only who waits for a file has changed - an agent began to wait, or its wait
        was stopped - the others are told to look again, and nothing goes on record: what
        they show of two conversations wanting one file is read from the board."""
        if root is None:  # (a plain chat holds no file)
            return
        held = self.claims_of(root)
        folder = str(Workspace(root).root).casefold()
        waited = self.claims.waited(root)
        same_held = self._claims_told.get(folder, []) == held
        if same_held and self._waits_told.get(folder, []) == waited:
            return
        if held:
            self._claims_told[folder] = held
        else:
            self._claims_told.pop(folder, None)
        if waited:
            self._waits_told[folder] = waited
        else:
            self._waits_told.pop(folder, None)
        with self._factory() as session:
            # The other conversations of this one's project, and of no other.
            project = select(Conversation.project_id).where(Conversation.id == cid)
            others = list(
                session.scalars(
                    select(Conversation.id).where(
                        Conversation.project_id == project.scalar_subquery(),
                        Conversation.id != cid,
                    )
                )
            )
        if not same_held:
            self.bus.emit(cid, None, "claims.changed", {"claims": held})
        for other in others:
            self.bus.emit_transient(other, "claims.changed", {"claims": held})

    def _release(self: "AgentRunner", agent_id: str) -> None:
        """An agent's work is over: the files it held are free, or are again the agent's
        it took them from, and the agents that waited for them are woken in their order.
        The project's conversations are told if that changes who holds what."""
        self.claims.release(agent_id)
        known = self._ctxs.get(agent_id)
        if known is not None:
            self._claims_changed(known.root, known.cid)

    def _no_wait(self: "AgentRunner", ctx: Ctx, holder: str, path: str) -> str | None:
        """Why an agent does not begin to wait for a file `holder` holds: the wait would never
        end - the holder waits, by whatever way round, for this agent. None: it waits."""
        chain = self.claims.cycle(ctx.agent_id, holder)
        return self._never_ends(chain, path) if chain is not None else None

    def _never_ends(self: "AgentRunner", chain: tuple[str, ...], path: str) -> str:
        """Why a file is not waited for: `chain` leads from its holder back to the agent
        that asked, each waiting for the next."""
        between = [self._name_of(agent_id) for agent_id in chain[1:-1]]
        found = place(self._ctxs[chain[-1]].folder, path) if chain[-1] in self._ctxs else None
        return NEVER_ENDS.format(
            name=self._name_of(chain[0]),
            path=found[1] if found else path,
            chain=", which is waiting for ".join([*between, "you"]),
        )

    def _waiting_for(self: "AgentRunner", agent_id: str, path: str) -> dict:
        """Where an agent waits for a file another agent holds, perhaps behind another chat's
        Ready for you: the holder, its chat, and whether that chat waits for the user - whose
        answer there frees the file."""
        with self._factory() as session:
            found = session.execute(
                select(Conversation.id, Conversation.title, Run.status)
                .join(Run, Run.conversation_id == Conversation.id)
                .join(Agent, Agent.run_id == Run.id)
                .where(Agent.id == agent_id)
            ).first()
        cid, title, status = found if found is not None else (None, None, None)
        return {
            "agent_id": agent_id,
            "agent_name": self._name_of(agent_id),
            "path": path,
            "conversation_id": cid,
            "conversation_title": title,
            "asks_you": status == "waiting_approval",
        }

    def _waited(self: "AgentRunner", ctx: Ctx) -> None:
        """One wait of an agent's for a file, or for the computer, has ended: it is not counted."""
        self._held_up[ctx.agent_id] -= 1
        if not self._held_up[ctx.agent_id]:
            del self._held_up[ctx.agent_id]

    async def _back_from_wait(self: "AgentRunner", ctx: Ctx) -> None:
        """After such a wait the agent works on: its place is taken again and its row says so,
        unless it waits for something else still."""
        if self._held_up.get(ctx.agent_id):
            pass  # still waiting for another file
        elif self._out.get(ctx.agent_id, 0) > 0:
            # It is also waiting for a sub-agent: `_back_to_work` takes its place.
            self._set_agent(ctx.cid, ctx.agent_id, status="waiting", waiting_for=None)
        else:
            free = (
                ctx.agent_id in self._placed
                or self._asks.get(ctx.agent_id)
                or not (self._slots[ctx.run_id].locked() or self._full(ctx))
            )
            self._set_agent(
                ctx.cid,
                ctx.agent_id,
                status="running" if free else "queued",
                waiting_for=None,
            )
            await self._settle(ctx, queued=False)

    def _work_over(self: "AgentRunner", agent_id: str) -> None:
        """An agent's work is over: the files it held are let go - unless it changed
        them in a working copy that is still to be taken into the project. Then they
        stay held until that is decided (`_drop_copy`): its own stay its own, and the
        ones of an agent that worked in the copy of the agent above it go on to that."""
        known = self._ctxs.get(agent_id)
        self._close_browser(agent_id)
        owner = self._copy_owner(known) if known is not None else None
        if owner is None or self._copies.get(owner) is None:
            self._release(agent_id)
        elif owner != agent_id and known is not None:
            self.claims.release(agent_id, to=owner)
            self._claims_changed(known.root, known.cid)

    def _close_browser(self: "AgentRunner", agent_id: str) -> None:
        """An agent's browser ends with it (or with its run), and its profile goes.
        Nothing happens where the agent has none; the close runs as a task kept until done.
        The user's computer is free of it too (`_computer_over`)."""
        self._computer_over(agent_id)
        one = self._browsers.pop(agent_id, None)
        if one is not None:
            task = asyncio.ensure_future(one.close())
            self._browser_closing.add(task)
            task.add_done_callback(self._browser_closing.discard)

    def _release_run(self: "AgentRunner", run_id: str) -> None:
        """A run is over: each of its agents drops its working copy and closes its browser, then
        the files they held are released."""
        mine = [  # (not one that outlives its answer: its copy is its work's - `_outlives`)
            a for a, known in self._ctxs.items() if known.run_id == run_id and not self._lives_on(a)
        ]
        for agent_id in mine:
            self._drop_copy(agent_id)
            self._close_browser(agent_id)
        for agent_id in mine:
            self._release(agent_id)
        for agent_id, known in self._ctxs.items():
            if known.run_id == run_id and agent_id not in mine:
                self._computer_over(agent_id, lives_on=True)
        self._desk.allowed.pop(run_id, None)
        self._desk.free.pop(run_id, None)
        self._desk.words.pop(run_id, None)
