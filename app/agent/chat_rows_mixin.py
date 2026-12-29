"""What the chat calls a role (`_title`, `_titled`), and the turns whose message asked for
candidates (`_wish_*`) - `ChatRowsMixin`."""

import asyncio
from typing import TYPE_CHECKING

from app.agent import chat_candidates
from app.agent.chain import chain_of, plan_work
from app.agent.ctx import Ctx
from app.agent.planning_mixin import NOT_ASKED
from app.db.models import Conversation, Run
from app.teams.roles import title_of
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner


class ChatRowsMixin:
    """The part of the agent runner for what a chat calls a role, and its candidates' turns."""

    def _title(self: "AgentRunner", session, cid: str, name: str) -> str:
        """What the chat calls a role of that name (`app.teams.roles.title_of`): Lead is the
        Orchestrator, others their name."""
        return title_of(name)

    def _titled(self: "AgentRunner", session, cid: str, role: str, what: str) -> str:
        """How an agent is told who it is: its title, then `what` ("Orchestrator agent")."""
        return f"{self._title(session, cid, role)} {what}"

    # --- the Candidates a message asked for -----------------------------------------------

    def _wish_begins(self: "AgentRunner", session, run: Run, cid: str) -> None:
        """A turn starts: where its message asked for candidates (`chat_candidates`), its turns -
        its message's and the answers its reports wake - are marked; any other turn is not - set at
        each start, as the turn before may not have ended yet (`_wish_ends`)."""
        if chat_candidates.begins(self, session, run):
            self._wish_turns[cid] = run.id
        else:
            self._wish_turns.pop(cid, None)

    def _one_round_said(self: "AgentRunner", run_id: str, cid: str) -> None:
        """An evolve that starts in this answer and will run one round says so in the chat."""
        if chat_candidates.one_round(self, run_id):
            self._koloni_line(cid, run_id, chat_candidates.ONE_ROUND_SAID)

    def _wish_ends(self: "AgentRunner", run_id: str, cid: str | None) -> None:
        """`_forget_turn`: the turn's picks let go, and its candidates' wish where it opened none
        (`chat_candidates.ends`) - unless a later turn of the chat has begun meanwhile."""
        chat_candidates.ends(self, run_id)
        if cid is not None:
            chat_candidates.read(self, cid, run_id)
            if self._wish_turns.get(cid) == run_id:
                del self._wish_turns[cid]

    def _wish_turn(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this agent's turn is one whose message asked for candidates."""
        return self._wish_turns.get(ctx.cid) == ctx.run_id

    def _wish_open(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the wish is this agent's: the Orchestrator at its own work, in a turn whose
        message asked for candidates (`_wish_turn`) - never a sub-agent, an answer, a discussion,
        nor another turn."""
        return self._wish_turn(ctx) and self._at_work_open(ctx)

    def _wish_told(self: "AgentRunner", ctx: Ctx, has: set[str]) -> str:
        """What the wish asks of this answer now, in its own words (`chat_candidates.told`): after
        the user's words of the turn, where a CLI's session takes notice (`_to_say`), or - nobody
        wrote, a report woke it - at the end of its instructions. "" for any other agent. Read
        anew at each step: it changes as they are opened and as a round ends. In an answer to
        another message of the user's, while a round is at work: what it looks for, and how to
        change that (`chat_candidates.beside`)."""
        if "spawn_agent" not in has:
            return ""
        if self._wish_open(ctx):
            said = chat_candidates.told(self, ctx)
        else:
            with self._factory() as session:
                theirs = session.get_one(Run, ctx.run_id).by_user and self._by_words(session, ctx)
            said = chat_candidates.beside(self, ctx.cid) if theirs else None
        return f"\n\n{chat_candidates.THIS_ANSWER.format(said=said)}" if said else ""

    def _wish_read(self: "AgentRunner", ctx: Ctx) -> None:
        """Before an answer's tools are made: where it is about to read the round of an `/evolve`
        that waits for the Orchestrator's word (`_adopt_notes`), it is that wish's already - a
        CLI's tools stay as they were at its start."""
        if chat_candidates.waits(self, ctx.cid):
            with self._factory() as session:
                left = {one.run_id for one in self._adoptable(session, ctx)}
                chat_candidates.reads(self, session, ctx, left)

    # --- ...or its plain words did: try_ways ----------------------------------------------

    def _ways_open(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether try_ways is this answer's: the Orchestrator's to the user's own message, or the
        work of a plan they approved, which may name it - and the answers their agents' reports
        woke (`chain_of`): a long list of jobs goes on in those. Never a To-do task's, a plan
        turn's, nor one of a chain nobody asked in."""
        run = session.get_one(Run, ctx.run_id)
        head = session.get_one(Run, chain_of(session, run.id)[0])
        if not (ctx.root and self._at_work_open(ctx)) or any(
            one.task_id or one.plan_turn or one.unattended for one in (run, head)
        ):
            return False
        return plan_work(session, run.id) or head.by_user and not head.users_click

    async def _ways_changed(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """try_ways with `change`: in the round's own answers, or in any that may start one."""
        with self._factory() as session:
            its = chat_candidates.of_run(self, ctx.run_id) or self._ways_open(session, ctx)
        if not its:
            raise ToolError(NOT_ASKED.format(tool="try_ways"))
        return await chat_candidates.changed(self, ctx, args.get("looks_for"))

    async def _try_ways(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The try_ways tool: the round `/candidates` or `/evolve` starts, in the answer at work -
        the same checks (`chat_candidates.refused`), the same wish; said in the chat. The model is
        told what the wish asks of it (`told`): a CLI's tools stay as they were at its start. Where
        a round is open - the user's own command started it, say - it is told the same again, what
        it looks for put on it (`chat_candidates.looks`). With `change` that alone is done
        (`_ways_changed`). ToolError, in words for the user, where it cannot start."""
        if args.get("change") is True:
            return await self._ways_changed(ctx, args)
        kind, count, looks_for = args.get("kind"), args.get("count"), args.get("looks_for")
        if kind not in ("candidates", "evolve"):
            raise ToolError("kind: candidates or evolve")
        if count is not None and (type(count) is not int or count < 2):
            raise ToolError("count: a whole number, 2 or more")

        async def one_open() -> str | None:
            """That a round is open in this answer, with what it asks now; None: none is - one
            alone that is done (`ONLY_ONE`) makes way for the next."""
            if (wish := chat_candidates.of_run(self, ctx.run_id)) is None:
                return None
            if chat_candidates.told(self, ctx) is None:
                chat_candidates._close(self, wish)
                return None
            heard = await chat_candidates.looks(self, wish, ctx.run_id, looks_for)
            now = chat_candidates.told(self, ctx)
            return f"The round is open in this answer already: {now}.{heard}"

        if already := await one_open():
            return already

        def looked() -> str | None:
            """Why not. Blocking: it reads git."""
            with self._factory() as session:
                if not self._ways_open(session, ctx):
                    return NOT_ASKED.format(tool="try_ways")
                conversation = session.get_one(Conversation, ctx.cid)
                return chat_candidates.refused(session, conversation, count)

        if why := await asyncio.to_thread(looked):
            raise ToolError(why)
        # (one more call of the same step may have started it meanwhile)
        if already := await one_open():
            return already
        wish = chat_candidates.asked(self, ctx.run_id, ctx.cid, kind, count)
        wish.looks_for = chat_candidates.criteria(looks_for)
        with self._factory() as session:
            self._wish_begins(session, session.get_one(Run, ctx.run_id), ctx.cid)
        what = "Evolve" if kind == "evolve" else "Candidates"
        self._koloni_line(ctx.cid, ctx.run_id, chat_candidates.started(wish))
        self._one_round_said(ctx.run_id, ctx.cid)
        return f"{what} started: {chat_candidates.told(self, ctx)}." + (
            chat_candidates.NO_MEASURE_SET if chat_candidates.one_round(self, ctx.run_id) else ""
        )
