"""Who holds which file (`app.workspace.claims`), as `AgentRunner` keeps it.
`ClaimsMixin` holds an agent's line and name, its claims and what the other agents are told of
them, and their release when the agent or its turn stops.
"""

import asyncio
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.ctx import Ctx
from app.db.models import Agent, Conversation, Merge, Run
from app.teams.team import quoted
from app.workspace import Workspace
from app.workspace.claims import Wait, place

if TYPE_CHECKING:
    from app.agent import AgentRunner

# A wait that would never end is not begun. {chain}: "you", or the agents in between.
NEVER_ENDS = (
    "{name} holds {path} and is waiting for {chain}, so waiting for the file would "
    "never end. Nothing was changed. Go on with what does not need this file; if this "
    "change is still to be made when you are done, say so in your report."
)
# 0.1.14: the holder's work is over and waits on its card for take_in, which nobody can call
# while this agent waits (`_card_bound`): the file stays the card's, and the agent goes on.
CARD_HOLDS = (
    "{name}'s change to {path} waits to be taken in and is not in the project, and it is not "
    "taken in while you wait. Nothing was changed. Go on with what does not need this file; if "
    "this change is still to be made when you are done, say so in your report."
)
# The same to the Orchestrator itself, which would wait for its own take_in.
CARD_YOURS = (
    "{name}'s change to {path} waits on its card and is not in the project. Nothing was changed. "
    "take_in puts it in first, where its facts say you may; else leave this file as it is."
)
# What the Orchestrator's held answer is woken with where an agent waits for such a card's files.
CARD_WAITED = (
    "Not the end yet: {what} - a change that waits on its card, not in the project. Where its "
    "facts say you may, take_in puts it in and they go on with it; answer without it and they "
    "go on without it."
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
            return known.name
        with self._factory() as session:
            return session.scalar(select(Agent.name).where(Agent.id == agent_id)) or "an agent"

    def _told_of(self: "AgentRunner", ctx: Ctx, agents: list[str]) -> str:
        """The agents an agent waited for, as it is told of them: their names joined by "and".
        Where they are of another conversation, the conversation's title follows in quotes: two
        conversations wanted one file, and the one that waited is told which the other was. The
        names are read from the record, since an agent whose work is over may still have held
        the file; one the record does not know is "an agent" of this conversation."""
        with self._factory() as session:
            known = {
                agent_id: (name, cid, title)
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
        The project's conversations are told if that changes who holds what. Not while its
        work waits on its card for take_in (`_cards_hold`): its files are not in the project
        yet - they are free once the card is decided (`_card_let_go`) or the turn is over."""
        if agent_id in self._cards_hold:
            return
        self.claims.release(agent_id)
        known = self._ctxs.get(agent_id)
        if known is not None:
            self._claims_changed(known.root, known.cid)

    # --- 0.1.14: a file stays with work that waits on its card --------------------------

    def _hold_for_card(self: "AgentRunner", owner: Ctx) -> None:
        """A finished agent's plain copy waits on its card for its Orchestrator's take_in: the
        files it holds stay held - "this file has a change not in the project yet" - until the
        card is decided or the turn is over. Called before it is kept (`_kept_for_lead`)."""
        if owner.parent_id is not None:
            self._cards_hold[owner.agent_id] = (owner.parent_id, owner.run_id)
            self._cards_offered.discard(owner.agent_id)  # (a go-on's card is new to its lead)

    def _lead_free(self: "AgentRunner", owner: str) -> bool:
        """Whether the Orchestrator that can take `owner`'s card in has steps to come while an
        agent waits for the card's files: it waits for no agent but those it went on beside
        (background) - its answer's hold wakes it for them (`_cards_waited`)."""
        lead, _run_id = self._cards_hold[owner]
        return all(one in self._went_on for one in self.claims.awaited(lead) if one != owner)

    def _card_bound(self: "AgentRunner", owner: str, force: bool = False) -> None:
        """The bound of a wait for a card's files: where its Orchestrator cannot take the card
        in before the waiters are done (it waits for them, or was woken for it and answered
        without taking it in; `force`: it has no step left), each is told so and goes on
        (`CARD_HOLDS`) - the card would hold them, and the turn, without end."""
        if owner in self._cards_hold and (force or not self._lead_free(owner)):
            known = self._ctxs.get(owner)
            for wait in self.claims.turn_away(owner):
                # (at work again on record at once: the turn's end counts it - `_still_at_work`)
                if (waiter := self._ctxs.get(wait.agent)) is not None:
                    self._set_agent(waiter.cid, wait.agent, status="running", waiting_for=None)
                if known is not None:
                    self._claims_changed(known.root, known.cid)

    def _cards_waited(self: "AgentRunner", run_id: str) -> str | None:
        """The Orchestrator's answer is held for its agents (`_held_for_work`): agents that wait
        for files a card of its turn holds, which it was not woken for yet - marked, and what it
        is told then (`CARD_WAITED`), so that it can take the card in; None: none."""
        said = []
        for owner, (_lead, of_run) in self._cards_hold.items():
            waits = self.claims.waiters(owner) if of_run == run_id else []
            if waits and owner not in self._cards_offered:
                self._cards_offered.add(owner)
                name = self._name_of(owner)
                said += [f"{self._name_of(w.agent)} waits for {w.path} ({name}'s)" for w in waits]
        return CARD_WAITED.format(what="; ".join(said)) if said else None

    def _cards_end(self: "AgentRunner", run_id: str, every: bool = False) -> None:
        """The Orchestrator answered again: whoever waits for a card of its turn it was woken for
        (`_cards_waited`) - or for any card of it, `every`, where it has no step left - is told
        so and goes on (`_card_bound`)."""
        for owner, (_lead, of_run) in list(self._cards_hold.items()):
            if of_run == run_id and (every or owner in self._cards_offered):
                self._card_bound(owner, force=True)

    def _card_let_go(self: "AgentRunner", merge_id: str, decided: bool) -> bool:
        """A kept card is decided (taken in, by take_in or the click; discarded; turned down):
        the files its agent held for it are free, and whoever waited goes on. `decided`, as
        given."""
        if decided:
            with self._factory() as session:
                owner = session.scalar(select(Merge.agent_id).where(Merge.id == merge_id))
            if owner is not None and self._cards_hold.pop(owner, None) is not None:
                self._cards_offered.discard(owner)
                self._release(owner)
        return decided

    def _no_wait(self: "AgentRunner", ctx: Ctx, holder: str, path: str) -> str | None:
        """Why an agent does not begin to wait for a file `holder` holds: the wait would never
        end - the holder waits, by whatever way round, for this agent; or its work waits on a
        card that nobody can decide while this agent waits (`_lead_free`). None: it waits."""
        chain = self.claims.cycle(ctx.agent_id, holder)
        if chain is not None:
            return self._never_ends(chain, path)
        if holder not in self._cards_hold:
            return None
        found = place(ctx.folder, path)
        said = {"name": self._name_of(holder), "path": found[1] if found else path}
        lead = self._cards_hold[holder][0]
        if ctx.agent_id == lead:  # (its own decision: it cannot wait for it)
            return CARD_YOURS.format(**said)
        # (An Orchestrator parked till its agents are back is woken by none: `_cards_parked`.)
        if lead in self._cards_parked or not self._lead_free(holder):
            return CARD_HOLDS.format(**said)
        return None

    def _not_waited(self: "AgentRunner", wait: Wait, path: str) -> str:
        """Why a wait ended without the file: "refused" (it would never end), or "kept" - its
        holder's work waits on its card (`_card_bound`)."""
        if wait.state == "kept":
            return CARD_HOLDS.format(name=self._name_of(wait.holder), path=wait.path)
        return self._never_ends(wait.through, path)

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
        Nothing happens where the agent has none; the close runs as a task kept until done."""
        one = self._browsers.pop(agent_id, None)
        if one is not None:
            task = asyncio.ensure_future(one.close())
            self._browser_closing.add(task)
            task.add_done_callback(self._browser_closing.discard)

    def _release_run(self: "AgentRunner", run_id: str) -> None:
        """A run is over: each of its agents drops its working copy and closes its browser, then
        the files they held are released."""
        mine = [a for a, known in self._ctxs.items() if known.run_id == run_id]
        for agent_id in mine:
            self._drop_copy(agent_id)
            self._close_browser(agent_id)
        for agent_id in mine:
            self._release(agent_id)
