"""Who holds which file (`app.workspace.claims`), as `AgentRunner` keeps it.
`ClaimsMixin` holds an agent's line and name, its claims and what the other agents are told of
them, and their release when the agent or its turn stops.
"""

import asyncio
import re
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import select

from app import canvas_chart
from app.agent.ctx import Ctx
from app.agent.merge import _digest_now
from app.db.models import Agent, Conversation, Run
from app.teams.roles import title_of
from app.teams.team import quoted
from app.toolbox.tools import MAX_LINE_CHARS
from app.workspace import Workspace, WorkspaceError, sha256_text
from app.workspace.claims import place

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.workspace import copies

# A wait that would never end is not begun. {chain}: "you", or the agents in between.
NEVER_ENDS = (
    "{name} holds {path} and is waiting for {chain}, so waiting for the file would "
    "never end. Nothing was changed. Go on with what does not need this file; if this "
    "change is still to be made when you are done, say so in your report."
)

# After a wait: the change is not made over what the agent waited for has left.
READ_AGAIN = (
    "conflict: {name} has finished with {path}, and the file is not as you last read "
    "it; read it again, then make your change"
)
# The same for a file the agent has not read (and that is there): nothing is said of what it read.
READ_FIRST = (
    "conflict: {name} has finished with {path}, and you have not read it as it is now; "
    "read it again, then make your change"
)
# Without a wait: whoever changed the file since it was read was done before: nobody is named.
NOT_AS_READ = "conflict: {path} is not as you last read it; read it again, then make your change"
# ...and a file that is there and was not read in this answer: an earlier answer may have read it,
# and another agent written it since.
NOT_READ = (
    "not written: {path} is there already and you have not read it in this answer; read it first "
    "with read_file, then make your change"
)
# ...of which it read a part: the rest of it would be lost unseen. (A line cut short is never
# shown whole: edit_file is the way there.)
PART_READ = (
    "not written: you have read only a part of {path} in this answer; read the rest of it too, or "
    "change it with edit_file, which leaves the rest as it is"
)
# ...or read beside this very call.
JUST_READ = (
    "not written: you asked to read {path} in this same step, so you composed this before you saw "
    "what it holds; look at it, then make your change"
)
# read_file's last line but one.
SHOWING = re.compile(r"\[showing lines (\d+)-(\d+) of (\d+)\]")


class Seen(NamedTuple):
    """What an agent knows of a file: a digest of what it held then, and how far it was shown it
    from line 1 on - None, all of it."""

    digest: str | None
    through: int | None = None


def shown_through(shown: str, through: int) -> int | None:
    """How far an agent shown a file up to line `through` knows it once read_file said `shown`;
    None: to its end.
    shortcut: only a read that goes on from there counts, not one that leaves a gap for later;
    keep the ranges if a model is seen to read a file from its end."""
    *rows, said, _form = shown.split("\n") if "\n" in shown else ("", "", "")
    if (found := SHOWING.fullmatch(said)) is None:
        return through
    first, last, total = map(int, found.groups())
    if first > through + 1:
        return through
    for n, row in enumerate(rows, first):
        if len(row.partition("\t")[2]) > MAX_LINE_CHARS:  # (cut short)
            return max(through, n - 1)
    return None if max(last, through) == total else max(last, through)


class ClaimsMixin:
    """File claims of `AgentRunner`: who holds which file, who waits, and their release."""

    # --- what an agent has seen of a file --------------------------------------

    @staticmethod
    def _seen_as(ctx: Ctx, ws: Workspace, path: object) -> tuple[tuple[str, str], str] | None:
        """A file as `_seen` knows it, and its path in `ws`: one of the project by its place there,
        also where it is named by its full path in the agent's copy; one outside by where it leads.
        None for what is no path the agent may name."""
        if not isinstance(path, str):
            return None
        try:
            target = ws.resolve(path)
        except (WorkspaceError, ValueError, OSError):
            return None
        shown = ws.rel(target)
        return place(ctx.folder, shown) or (("", str(target).casefold()), shown)

    def _was_shown(
        self: "AgentRunner", ctx: Ctx, key: tuple[str, str], digest: str | None, shown: str
    ) -> None:
        """read_file showed this agent `shown` of a file that held `digest`."""
        mine = self._seen.setdefault(ctx.agent_id, {})
        was = mine.get(key)
        through = was.through if was is not None and was.digest == digest else 0
        if through is None:
            return
        mine[key] = Seen(digest, shown_through(shown, through))
        if ctx.agent_id in self._just_read:
            self._just_read[ctx.agent_id].add(key)

    def _known(self: "AgentRunner", ctx: Ctx, ws: Workspace, path: str) -> Seen | None:
        """What this agent knows of the file as it is now: all of it, where there is nothing in it
        to lose (it is not there, or empty); None where it has not seen it so."""
        found = self._seen_as(ctx, ws, path)
        held = _digest_now(ws, found[1]) if found else None
        if found is None or held in (None, sha256_text("")):
            return Seen(held)
        seen = self._seen.get(ctx.agent_id, {}).get(found[0])
        return seen if seen is not None and seen.digest == held else None

    def _look_first(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, path: str, name: str, waited: str | None
    ) -> str | None:
        """Why a change is not made over what another agent left: the agent looks first. After a
        wait (for `waited`) that goes for every change; without one, for a whole write - `edit_file`
        is made on what the file holds now, or fails for not finding its piece. A file it has not
        read in this answer too: it may remember it from an earlier one (seen live: three functions
        of other chats gone). But for an agent with no read_file, which could not look. (An attached
        file is the user's, not composed from what stood there: save_attachment goes as an edit.)"""
        known, found = self._known(ctx, ws, path), self._seen_as(ctx, ws, path)
        read = found is not None and found[0] in self._seen.get(ctx.agent_id, {})
        if known is None and waited:
            return (READ_AGAIN if read else READ_FIRST).format(name=waited, path=path)
        if name != "write_file" or "read_file" not in set(ctx.tools) - self._off():
            return None
        if known is None:
            return (NOT_AS_READ if read else NOT_READ).format(path=path)
        if known.through is not None:
            return PART_READ.format(path=path)
        just = found is not None and found[0] in self._just_read.get(ctx.agent_id, ())
        return JUST_READ.format(path=path) if just else None

    def _wrote(
        self: "AgentRunner", ctx: Ctx, ws: Workspace, path: str, name: str, known: Seen | None
    ) -> None:
        """This agent has just changed the file, of which it knew `known`: one written whole is all
        its own; an edit shows nothing of the rest."""
        found = self._seen_as(ctx, ws, path)
        if found is None or name != "write_file" and known is None:
            return
        whole = name == "write_file" or known is not None and known.through is None
        now = Seen(_digest_now(ws, found[1]), None if whole else 0)
        self._seen.setdefault(ctx.agent_id, {})[found[0]] = now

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

    def copies_in(self: "AgentRunner", cid: str) -> list[tuple[str, Path]]:
        """The working copies of a chat's agents, each by its owner and where it lies."""
        return [
            (owner, copy.root)
            for owner, copy in [*self._copies.items()]
            if copy is not None and owner in self._ctxs and self._ctxs[owner].cid == cid
        ]

    def _let_go(self: "AgentRunner", owner: str) -> "copies.Copy | None":
        """A working copy taken off the running ones, its charts read once more; None: there was
        none."""
        if owner in self._ctxs and self._copies.get(owner) is not None:
            canvas_chart.last_look(self, self._ctxs[owner].cid, owner)
        self._copying.pop(owner, None)
        return self._copies.pop(owner, None)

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
