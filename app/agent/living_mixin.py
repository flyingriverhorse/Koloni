"""Agents that outlive their Orchestrator's answer (0.1.14) - `LivingMixin`.

An agent the API Orchestrator opened in the background and did not wait for (`_outlives`) goes on
working after the answer ends, as a background agent of a Claude Code session does: the answer is
over (its record, its Stop), the agent is not. What the agent holds - its place, its copy, its
files, the secrets given in its turn and the canary planted there - stays while it works; what the
turn held is let go when its last such agent ends (`_ended_living`). Its report is a note left for
the Orchestrator that opened it (`_comes_later`): an answer of the chat that is at work reads it at
its next step (`_adopt_notes`). Nothing wakes a new answer by itself.
"""

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, or_, select, update
from sqlalchemy.orm import aliased

from app.agent.cards import _changes_nothing
from app.agent.chain import chain_of
from app.agent.ctx import TERMINAL, Ctx
from app.agent.merge import _recover_agents
from app.db.models import Agent, Message, Run
from app.db.settings_models import app_settings
from app.memory import earlier
from app.shapes.serialize import agent_out, message_out
from app.teams import team_requests
from app.toolbox import web

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)


# KOLONİ's own notice when an agent nobody waited for ends - its name and how it ended.
DONE_FOUND = "{name} finished: {n} finding{s}"
DONE_SAID = "{name} {how}"
DONE_HOW = {"completed": "finished", "cancelled": "stopped", "interrupted": "stopped"}


class LivingMixin:
    """`AgentRunner`'s part for agents that outlive their Orchestrator's answer."""

    def _living_init(self: "AgentRunner") -> None:
        """`AgentRunner.__init__`'s part for them."""
        # A turn -> its agents at work after its answer may end (`_outlives`); the turns whose
        # answer did end while some were (`_forget_turn`); the turns whose recall index waits
        # for them (`RecordMixin._finish`); each such answer's Orchestrator, as it was - asked to
        # answer an agent's question (`_lead_for`), never at work again; what ends with them.
        self._living: dict[str, set[str]] = {}
        self._answer_over: set[str] = set()
        self._index_due: set[str] = set()
        self._leads_after: dict[str, Ctx] = {}
        self._run_ending: set[asyncio.Task] = set()

    def _outlives(self: "AgentRunner", ctx: Ctx, child: Ctx | None) -> bool:
        """Whether an agent the Orchestrator opens in the background goes on after its answer:
        one the API Orchestrator at its own work opened itself (`_background_offered`), in a
        plain chat turn (`_takes_in`: not a job's, a To-do task's, a story's, a plan's work, Fix
        it, nor one on a branch of its own), not a recipe's, a candidate's nor KOLONİ's own look,
        in a place of its own - its own copy, or one that changes nothing. An agent that writes
        in the project itself shares the place with the next answer: it is waited for."""
        return (
            child is not None
            and child.depth == 1
            and self._background_offered(ctx)
            and self._takes_in(ctx.run_id)
            and ctx.run_id not in self._recipe_copy
            and child.agent_id not in self._candidates
            and child.agent_id not in self._in_recipe
            and (self._copy_owner(child) == child.agent_id or _changes_nothing(child))
        )

    def _lives(
        self: "AgentRunner", ctx: Ctx, child_id: str, later: asyncio.Future, work: asyncio.Future
    ) -> None:
        """`child_id` outlives the answer (`_outlives`): its turn is over only once its report is
        left and its work - saving its copy on a Stop too - is done."""
        self._living.setdefault(ctx.run_id, set()).add(child_id)

        def ended(_done: asyncio.Future) -> None:
            if not work.done():  # (its report never came: its work is still being stopped)
                work.add_done_callback(lambda _w: self._ended_living(ctx.run_id, child_id, ctx.cid))
                return
            self._ended_living(ctx.run_id, child_id, ctx.cid)

        later.add_done_callback(ended)

    def _tell_done(self: "AgentRunner", ctx: Ctx, child_id: str) -> None:
        """An agent its opener did not wait for (a background one, a CLI's) is over: KOLONİ's own
        desktop notice - its name, how it ended, how many findings it reported; never a word of
        its own - where notices are on and nobody looks at its chat (`bus.looking`:
        on screen, its tab seen, its window not elsewhere), within `_toasts`. One waited for is
        said by its opener's next answer. Never fails the turn."""
        with contextlib.suppress(Exception):
            if self.bus.looking(ctx.cid):
                return
            with self._factory() as session:
                project = self._project(session, ctx.cid)
                child = session.get(Agent, child_id)
                if child is None or not app_settings(session).notify_desktop:
                    return
                found = len(child.findings or [])
                said = (
                    DONE_FOUND.format(name=child.name, n=found, s="" if found == 1 else "s")
                    if child.status == "completed" and found
                    else DONE_SAID.format(name=child.name, how=DONE_HOW.get(child.status, "failed"))
                )
                title = f"KOLONİ — {project.name}" if project else "KOLONİ"
            if not self._toasts.take(ctx.cid):
                return

            async def tell() -> None:
                # (agents that end together are said in the order they ended, not as threads race)
                async with self._toast_turn:
                    await web.show(title, said)

            told = asyncio.ensure_future(tell())
            self._telling.add(told)
            told.add_done_callback(self._telling.discard)

    def _lives_on(self: "AgentRunner", agent_id: str) -> bool:
        """Whether an agent is one that outlives its answer, or works below one."""
        one = self._ctxs.get(agent_id)
        while one is not None:
            if one.agent_id in self._living.get(one.run_id, ()):
                return True
            one = self._ctxs.get(one.parent_id or "")
        return False

    def _ended_living(self: "AgentRunner", run_id: str, child_id: str, cid: str) -> None:
        """One that outlived its answer ended: the last of them, its answer over, lets go of what
        the turn held - its copies, files and places, the secrets given in it - and its recall
        is written (`_forget_turn`)."""
        living = self._living.get(run_id, set())
        living.discard(child_id)
        if living:
            return
        self._living.pop(run_id, None)
        if run_id not in self._answer_over:
            return  # (its answer is still at work: its own end lets go of it all)
        self._answer_over.discard(run_id)
        self._leads_after.pop(run_id, None)
        ended: list[tuple] = []
        try:
            with contextlib.suppress(Exception):
                self._release_run(run_id)
            ended = self._forget_turn(run_id, cid)
            self._take_in_forget(run_id)
        except Exception:
            log.warning(
                "run %s: what its agents held was not let go cleanly", run_id, exc_info=True
            )
        if ended:
            task = asyncio.ensure_future(self._stopped_later(ended))
            self._run_ending.add(task)
            task.add_done_callback(self._run_ending.discard)

    def _answer_lives(self: "AgentRunner", run_id: str) -> bool:
        """`_forget_turn`'s question: whether agents of the turn work on past its answer - then only
        the answer's own is let go now, and its Orchestrator is kept as it was (`_lead_for`).
        Else the turn's recall is written where its end left it to them."""
        if self._living.get(run_id):
            self._answer_over.add(run_id)
            if (lead := self._lead_of(run_id)) is not None:
                self._leads_after[run_id] = lead
            return True
        if run_id in self._index_due:
            self._index_due.discard(run_id)
            with contextlib.suppress(Exception), self._factory() as session:
                earlier.index_run(session, run_id)
                session.commit()
        return False

    def _lead_for(self: "AgentRunner", ctx: Ctx) -> Ctx | None:
        """The Orchestrator an agent's question goes to (`_lead_answers`): its turn's at work, else
        the one whose answer ended while the agent works on."""
        return self._lead_of(ctx.run_id) or self._leads_after.get(ctx.run_id)

    async def stop_living(self: "AgentRunner", cid: str | None = None) -> None:
        """Stop everything's part: every agent that outlived its answer - of the chat `cid`, or of
        all - stops as the turn's Stop stops an agent (its copy's work saved), and is waited for."""
        ending = []
        for run_id, living in list(self._living.items()):
            kept = []
            for one in self._later_work.pop(run_id, []):
                mine = one[1] in living and (cid is None or one[2] == cid)
                (ending if mine else kept).append(one)
            if kept:
                self._later_work[run_id] = kept
        for one in ending:
            one[3].cancel()
        if ending:
            await self._stopped_later(ending)

    def settle_left(self: "AgentRunner", *where) -> int:
        """Agents on record at work whose turn ended and whom nothing of KOLONİ works any more
        (a turn settled with no task left, `runs.stop`): ended as a restart ends them
        (`merge._recover_agents`), of those `where` picks - never one that had finished (it may
        be taking a turn on a message). How many."""
        with self._factory() as session:
            found = _recover_agents(
                session,
                Agent.ended_at.is_(None),
                Agent.id.not_in(list(self._ctxs)),
                Agent.run_id.in_(select(Run.id).where(Run.status.in_(TERMINAL))),
                *where,
            )
            session.commit()
            told = [
                (session.get_one(Run, one.run_id).conversation_id, agent_out(one)) for one in found
            ]
        for cid, payload in told:
            self.bus.emit(cid, payload["run_id"], "agent.updated", payload)
        return len(told)

    def _over_living(self: "AgentRunner", run_id: str, why: str | int) -> None:
        """`_over_budget`'s part: the turn's limit or its canary stops its agents that outlived
        its answer too - KOLONİ's stop, failed with why."""
        said = why if isinstance(why, str) else self._why_over(run_id)
        for agent_id in list(self._living.get(run_id, ())):
            work, known = self._own_work.get(agent_id), self._ctxs.get(agent_id)
            if work is not None and not work.done() and known is not None:
                self._stopped_one[agent_id] = said  # (its report says why: `_see_through_run`)
                self._set_agent(known.cid, agent_id, stopped_by_koloni=True)
                work.cancel()

    def _adopt_notes(self: "AgentRunner", ctx: Ctx) -> None:
        """The notes an earlier answer's Orchestrator in this chat never read - its agents' reports,
        left after it ended or as it did - are this answer's Orchestrator's now, moved under it:
        the API Orchestrator of a plain chat answer at its own work only (`_takes_in`). Never
        another chat's, one left for an answer still at work, nor KOLONİ's own line an answer
        left unread as it ended (said in the chat then: `TOLD_UNREAD`)."""
        if not (self._background_offered(ctx) and self._takes_in(ctx.run_id)):
            return
        sender = aliased(Agent)
        with self._factory() as session:
            notes = list(
                session.scalars(
                    select(Message)
                    .join(Run, Run.id == Message.run_id)
                    .join(Agent, Agent.id == Message.agent_id)
                    .where(
                        Message.conversation_id == ctx.cid,
                        Message.role == "agent",
                        Message.delivered_at.is_(None),
                        Run.conversation_id == ctx.cid,
                        Run.id != ctx.run_id,
                        Run.status.in_(TERMINAL),
                        or_(Run.by_user, Run.woken),  # (a plain chat answer's: never a job's,
                        Run.task_id.is_(None),  # a To-do task's, a plan's or its work's)
                        Run.plan_turn.is_(False),
                        Agent.depth == 0,
                        or_(
                            Message.created_at > Run.ended_at,
                            Message.from_agent_id.in_(
                                select(sender.id).where(
                                    sender.run_id == Message.run_id, sender.depth == 1
                                )
                            ),
                        ),
                    )
                    .order_by(Message.created_at, literal_column("messages.rowid"))
                )
            )
            if not notes:
                return
            session.execute(
                update(Message)
                .where(Message.id.in_([one.id for one in notes]))
                .values(agent_id=ctx.agent_id, run_id=ctx.run_id)
            )
            session.commit()
            for one in notes:
                session.refresh(one)
            moved = [message_out(one) for one in notes]
        for payload in moved:
            self._notes[payload["id"]] = ctx.run_id
            self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)

    def _forget_turn(self: "AgentRunner", run_id: str, cid: str | None) -> list[tuple]:
        """`execute`'s `finally`, however the turn ended: what its agents and the turn held,
        let go. The sub-agents stopped later, for it to wait for. While agents of it outlive the
        answer (`_answer_lives`), only its Orchestrator's goes: the rest when the last of them
        ends (`_ended_living`)."""
        living = self._answer_lives(run_id)
        mine = [
            a
            for a, known in self._ctxs.items()
            if known.run_id == run_id and not (living and self._lives_on(a))
        ]
        for agent_id in mine:
            # A working copy still there is thrown away: nothing of it is taken.
            with contextlib.suppress(Exception):
                self._drop_copy(agent_id)
            self._native_turn.pop((cid, agent_id), None)  # pyrefly: ignore[no-matching-overload]  # (a None cid finds none) (its copy's place: `_native_place`)
            self._kept_live.pop(agent_id, None)  # (its card stays: only the turn is over)
            self._kept_apart.pop(agent_id, None)
            self._given_back.discard(agent_id)
            self._told_copy.discard(agent_id)
            self._below_in_copy.discard(agent_id)
        for agent_id in mine:
            # However the turn ended - Stop too, which is not an Exception: what its
            # agents held is let go, and whoever waited for it goes on.
            self.claims.release(agent_id)
            self._seen.pop(agent_id, None)
            self._lent.pop(agent_id, None)
            self._held_up.pop(agent_id, None)
            with contextlib.suppress(Exception):
                self._claims_changed(self._ctxs[agent_id].root, self._ctxs[agent_id].cid)
            del self._ctxs[agent_id]
            self._forget_agent(agent_id)
        if living:
            self.let_in()  # (its Orchestrator's place is the next one's in line)
            return []
        return self._forget_run(run_id, cid)

    def _forget_agent(self: "AgentRunner", agent_id: str) -> None:
        """`_forget_turn`'s part: what KOLONİ kept of one agent of the turn."""
        self._placed.discard(agent_id)
        self._slot_lent.discard(agent_id)
        self._went_on.discard(agent_id)
        self._asks.pop(agent_id, None)
        self._out.pop(agent_id, None)
        self._away.discard(agent_id)
        self._settling.pop(agent_id, None)
        self._turns.pop(agent_id, None)
        self._answering.pop(agent_id, None)
        self._failed.pop(agent_id, None)
        self._briefed.pop(agent_id, None)
        self._handed.pop(agent_id, None)
        self._schema_reports.pop(agent_id, None)
        self._summaries.pop(agent_id, None)
        self._counts.pop(agent_id, None)
        self._agent_clock_off(agent_id)
        self._own_counts.pop(agent_id, None)
        self._stuck.pop(agent_id, None)
        self._circling.pop(agent_id, None)
        self._circling_told.discard(agent_id)
        self._guard_ended.discard(agent_id)
        self._started_again.discard(agent_id)
        self._refused_size.discard(agent_id)
        self._answer_again.discard(agent_id)
        self._budget_told.discard(agent_id)
        self._touched.pop(agent_id, None)
        self._given.pop(agent_id, None)
        self._looked_up.pop(agent_id, None)
        self._about.pop(agent_id, None)
        self._in_recipe.discard(agent_id)
        self._candidates.discard(agent_id)
        self._scored.pop(agent_id, None)
        self._seeded.pop(agent_id, None)
        self._reviews.pop(agent_id, None)
        self._before_fix.discard(agent_id)
        self._leads.pop(agent_id, None)
        self._leads_gone.pop(agent_id, None)
        self._halted.discard(agent_id)
        self._halt_why.pop(agent_id, None)
        self._told_left.pop(agent_id, None)
        self._codex_tries.pop(agent_id, None)
        self._nudges.pop(agent_id, None)
        self._discuss_later.pop(agent_id, None)
        self._doors.pop(agent_id, None)
        self._heard_later.pop(agent_id, None)
        self._read_first.pop(agent_id, None)
        self._asked_leads.pop(agent_id, None)
        self._beside.pop(agent_id, None)
        self._paid_asked.pop(agent_id, None)

    def _forget_run(self: "AgentRunner", run_id: str, cid: str | None) -> list[tuple]:
        """`_forget_turn`'s part: what the turn itself held, once nothing of it is at work."""
        self._wish_ends(run_id, cid)  # (its picks, and its Candidates)
        self._answered.discard(run_id)
        self._pick_names.pop(run_id, None)
        self._round_scores.pop(run_id, None)
        self._picked_rows(run_id, drop=True)  # (a pick's Checked rows: gone with the turn)
        self._measure_yes.pop(run_id, None)
        self._measure_asking.pop(run_id, None)
        self._proofs.pop(run_id, None)
        self._kept_word.pop(run_id, None)
        team_requests.ended(self, run_id)
        # (Cancelled here, waited for last: a second Stop skips none of what follows.)
        ended_later = self._cancel_later(run_id)
        self._refused_roles.pop(run_id, None)
        with contextlib.suppress(Exception):  # (a line of KOLONİ's fails nothing)
            self._closed_not_opened(run_id, cid)
        self._slots.pop(run_id, None)
        self._measured.pop(run_id, None)
        self._checks_said.pop(run_id, None)
        self._git_at.pop(run_id, None)
        self._maps.pop(run_id, None)
        self._closed_cards = {key for key in self._closed_cards if key[0] != run_id}
        for key in [key for key in self._paid_word if key[0] == run_id]:
            del self._paid_word[key]
        if (making := self._map_tasks.pop(run_id, None)) is not None:
            making.cancel()  # (its thread runs on; what it finds is not kept for the turn)
        self._git_clis.pop(run_id, None)
        self._git_said.pop(run_id, None)
        self._secrets_given.pop(run_id, None)
        self._canaries.pop(run_id, None)
        for call_id in [c for c, (of, *_) in self._secret_asks.items() if of == run_id]:
            del self._secret_asks[call_id]  # (no card of it is answered any more)
        self._branch_runs.pop(run_id, None)
        self._story_runs.pop(run_id, None)
        self._closes_story.pop(run_id, None)
        self._went_in.discard(run_id)
        self._closed_red.pop(run_id, None)
        self._saving.pop(run_id, None)
        self._away_jobs.pop(run_id, None)
        self._todo_turns.discard(run_id)
        self._lead_asked.pop(run_id, None)
        self._lead_slots.pop(run_id, None)
        self._lead_spent.pop(run_id, None)
        self._lead_said.pop(run_id, None)
        self._asked_again.pop(run_id, None)
        self._judge_cache.pop(run_id, None)
        self._judge_refused.pop(run_id, None)
        self._risk_cache.pop(run_id, None)
        self._check_rounds.pop(run_id, None)
        self._away_cut.pop(run_id, None)
        if (timer := self._away_timers.pop(run_id, None)) is not None:
            timer.cancel()
        if (timer := self._progress_timers.pop(run_id, None)) is not None:
            timer.cancel()
        self._slow_dropped(run_id)
        self._worked_below.pop(run_id, None)
        self._recipe_copy.pop(run_id, None)
        self._held_back.pop(run_id, None)
        self._resume_in.pop(run_id, None)
        self._resumed.pop(run_id, None)
        self._resumed_from.pop(run_id, None)
        self._disputed.pop(run_id, None)
        # However it ended, the places its agents had are the next ones' in line.
        self.let_in()
        self._asking.pop(run_id, None)
        self._mcp_asking.pop(run_id, None)
        self._mcp_said.pop(run_id, None)
        for message_id in [m for m, of in self._notes.items() if of == run_id]:
            del self._notes[message_id]
        self._over.pop(run_id, None)
        return ended_later


def _opened_by(session, agent: Agent, by: Ctx) -> bool:
    """Whether `by` - an Orchestrator - opened `agent`: in its own turn, or an Orchestrator's agent
    of an earlier answer of its message's chain (`chain_of`: never another chat's)."""
    if agent.run_id == by.run_id:
        return agent.parent_agent_id == by.agent_id
    opener = session.get(Agent, agent.parent_agent_id or "")
    return (
        by.depth == 0
        and opener is not None
        and opener.depth == 0
        and agent.run_id in chain_of(session, by.run_id)
    )
