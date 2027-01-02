"""Agents that outlive their Orchestrator's answer (0.2.0) - `LivingMixin`.

An agent the Orchestrator - an API model's or a CLI's - opened in the background and did not wait
for (`_outlives`) goes on working after the answer ends, as a background agent of a Claude Code
session does: the answer is over (its record, its Stop), the agent is not. What the agent holds -
its place, its copy, its files, the secrets given in its turn and the canary planted there - stays
while it works; what the turn held is let go when its last such agent ends (`_ended_living`). Its
report is a note left for the Orchestrator that opened it (`_comes_later`): an answer of the chat
that is at work reads it at its next step (`_adopt_notes`), or in its CLI's turn
(`_steer_notes`); with none at work, it wakes a new answer (`_wake`).
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import Select, and_, exists, func, literal_column, or_, select, update
from sqlalchemy.orm import aliased

from app import git
from app.agent import answers_out, best_way, best_way_plans, findings_marked, secret_cards
from app.agent.cards import _changes_nothing
from app.agent.chain import chain_of, plan_waits, plan_work, request_of
from app.agent.ctx import TERMINAL, Ctx, _through_stops
from app.agent.merge import _recover_agents, work_of
from app.agent.plan_wait import PlanWaitMixin
from app.agent.take_in_mixin import NO_PLACE_WHY, own_branch
from app.agent.words import (
    AGENT_TERMINAL,
    NOT_ON_BRANCH_AGAIN,
    STOP_DONE,
    STOP_DONE_HERE,
    STOP_DONE_NOTHING,
    STOP_DONE_UNSEEN,
    STOPPED_BY,
    YOU_STOPPED,
    YOU_STOPPED_BRANCH,
    YOU_STOPPED_HERE,
    YOU_STOPPED_NOTHING,
    YOU_STOPPED_UNSEEN,
)
from app.checked.ledger import changed_nothing
from app.db.models import Agent, Conversation, Merge, Message, Role, Run, now
from app.db.settings_models import app_settings
from app.db.turn_models import CiWatch
from app.llm.limits import plan_holds
from app.llm.providers import CLI_KINDS, mode_of
from app.memory import earlier
from app.shapes.serialize import agent_out, message_out, run_out
from app.shell.commands import spellings_of
from app.teams.roles import LEAD
from app.teams.team import would_run
from app.todo import backlog
from app.told.orchestrator import PLAN_REFUSED, WOKEN
from app.toolbox import web
from app.toolbox.tools import CAN, who_line
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)
# The user's own Stop of one agent (`AtWorkMixin.stop_agent`'s why, as `_stopped_one` keeps it).
USERS_STOP = STOPPED_BY.format(who="the user")


# How many chains' starts are kept for their woken answers' pushes (`_chain_git`).
KEPT_CHAINS = 64
# An answer the user stopped while agents of it work on (`_stopped_says`).
STOPPED_WORKS_ON = (
    "{who} still works - its report will start a new answer; Stop everything ends that."
)
STOPPED_WORK_ON = (
    "{who} still work - their reports will start a new answer; Stop everything ends that."
)
# ...or a command it started with start_command (`LongCommandMixin`), with such agents or none.
STOPPED_RUNS_ON = (
    "Still at work: {who}. What comes of it will start a new answer; Stop everything ends that."
)
# Why a CLI Orchestrator's answer is not woken (`_lead_wakes`), in `WAKE_HELD`.
PLAN_REACHED = "{name}'s plan: its limit is reached, as it last said"
# Why no answer woke for a report (`_wake`): said once in the chat.
WAKE_HELD = "Reports wait: over {why}. They come to the answer to your next message."
# ...where they wait for the plan itself (`PlanWaitMixin`).
WAKE_FOR_PLAN = (
    "Reports wait: over {why}. They are read when it is back, or in the answer to your next "
    "message if that comes first."
)
WAKE_LEFT = "Reports wait: you stopped this answer. They come to the answer to your next message."
# ...while a plan waits for the user's word (`chain.plan_waits`): the chat's line, `_wake`'s why.
WAKE_PLANNED = (
    "Reports wait: a plan waits for your word. Approve it and they go into its work; reject it and "
    "they are read at once."
)
WAKE_PLAN = "a plan in this chat waits for the user's word"
WAKE_LIMIT = "the token limit for one message ({spent} of {limit} tokens used)"
# Why `_wake` woke no answer, where it says nothing in the chat: what an agent's message is told.
WAKE_STOPPED = "Stop everything holds (Resume wakes it)"
WAKE_NONE = (
    "the chat's Orchestrator cannot be woken now (an agy Orchestrator that only reads, no model it "
    "can run on, or a chat put away)"
)
WAKE_CLOSING = "KOLONİ is closing"
# What an agent that works on past its answer is told of its message to the Orchestrator
# (`_to_lead_later`).
LEAD_WOKEN = (
    "sent: the Orchestrator's answer had ended, so a new answer of its was started with your "
    "message. It does not reply unless it messages you; go on with your own work."
)
LEAD_NOTED = (
    "noted: the Orchestrator has an answer at work in this chat and is handed this now or at "
    "its next step; if that answer ends first, it is handed to the Orchestrator's next answer. "
    "It does not reply unless it messages you; go on with your own work."
)
LEAD_KEPT = (
    "kept for the Orchestrator's next answer: it is not woken now, because {why}. It does not "
    "reply unless it messages you; go on with your own work."
)
# Why an agent that outlived its answer stopped before its first write (`_no_copy_lives`).
NO_COPY_STOPPED = (
    "it got no copy or branch of its own ({why}): it was not started on the project while nobody "
    "waits for it"
)
NO_COPY_WHY = {
    "too_big": "the project is too big for one",
    "failed": "making it failed",
    "no_branch": "git holds no branch for it here",
}
# KOLONİ's own notice when an agent nobody waited for ends - its name and how it ended.
DONE_FOUND = "{name} finished: {n} finding{s}"
DONE_SAID = "{name} {how}"
DONE_HOW = {"completed": "finished", "cancelled": "stopped", "interrupted": "stopped"}


# One told to go on whose branch git will not open again (gone, checked out elsewhere) goes on on a
# new branch of its own (`_branch_refused`): its opener is told with its report, and it is told.
NOT_REOPENED_TOLD = (
    "{name} could not go on on its branch {branch} ({why}): it went on on {new}, from the "
    "project as it is now - its earlier work is not on it."
)
NOT_REOPENED_SAID = "{branch} could not be opened again ({why}); you are on {new}"
# {new} there: the new branch - or, where it bears the gone one's name (the same agent: its name
# and id), that it was made anew (G31, live: "there is no branch X any more ... a new branch, X").
NEW_BRANCH = "a new branch of its own, {new}"
SAID_NEW = "a new branch, {new}"
MADE_ANEW = "{new}, made anew"
NOT_REOPENED_HERE = (
    "{branch} could not be opened again ({why}), and git holds no branch for you here ({no}): "
    "you work in the project itself, your changes are in it as you write them"
)
# The branch an Orchestrator named that git refused (`_branch_refused`): its opener is told.
NAMED_REFUSED_TOLD = "{name} could not work on {branch} ({why}): it worked on {new}."


class LivingMixin(PlanWaitMixin):
    """`AgentRunner`'s part for agents that outlive their Orchestrator's answer."""

    def _living_init(self: "AgentRunner") -> None:
        """`AgentRunner.__init__`'s part for them."""
        # A turn -> its agents at work after its answer may end (`_outlives`); the turns whose
        # answer did end while some were (`_forget_turn`); the turns whose recall index waits
        # for them (`RecordMixin._finish`); each such answer's Orchestrator, as it was - asked to
        # answer an agent's question (`_lead_for`), never at work again; what ends with them.
        self._living: dict[str, set[str]] = {}
        # An agent stopped alone (`_stop_after`): its line once its stop is through, and the
        # Orchestrator's stop_agent's answer waiting for it.
        self._stop_through_do: dict[str, Callable[[], None]] = {}
        self._stop_told: dict[str, asyncio.Future[str]] = {}
        self._answer_over: set[str] = set()
        self._index_due: set[str] = set()
        self._leads_after: dict[str, Ctx] = {}
        self._run_ending: set[asyncio.Task] = set()
        # A chat -> the work KOLONİ's last end cut off in it being put on its branches
        # (`settle_cut_off`).
        self._cut_off: dict[str, asyncio.Task] = {}
        # Each such agent -> its opener and the note of its end (`_no_copy_lives`).
        self._living_later: dict[str, tuple[str, asyncio.Future]] = {}
        # The turns whose Orchestrator has given its last answer with such agents at work: it
        # waits for none of them any more (`_no_copy_lives`), though its end is not over yet.
        self._answer_closing: set[str] = set()
        # (chat, turn) whose agent's waiting report wakes an answer once what is at work in the
        # chat ends (`_wake`); and the chains whose held wake was said in the chat, once each.
        self._wake_due: set[tuple[str, str]] = set()
        self._wake_said: set[str] = set()
        self._plan_wait_init()
        # A chain's head -> the secrets given in it, kept past its turns' end for a wake still
        # to come (`_keep_chain_secrets`).
        self._chain_secrets: dict[str, dict[str, str]] = {}
        # A chain's head -> the repository as its message's turn began (`_git_at`'s), kept for
        # the pushes its woken answers rest on its words (`JudgeMixin._push_turn`).
        # shortcut: the newest `KEPT_CHAINS` heads, in memory; an older chain's woken push, or one
        # after a restart (a watch of GitHub's checks goes on over it), waits for the user.
        self._chain_git: dict[str, dict] = {}

    def _users_chain(self: "AgentRunner", run_id: str) -> bool:
        """Whether a turn that takes work in (`_takes_in`) is of the user's message's or click's
        chain (`Run.by_user`, `Run.users_click`): its agents may outlive its answer, and it reads
        the reports left for an earlier answer - the turns whose reports `_waiting_notes` finds. A
        Change or Allow click's turn, one not sent from the app's own page or a To-do task's waits
        for its agents (K1: a report left after such an answer would wake nobody)."""
        return self._takes_in(run_id) and run_id in self._users_turns

    def _outlives(self: "AgentRunner", ctx: Ctx, child: Ctx | None) -> bool:
        """Whether an agent the Orchestrator opens in the background goes on after its answer:
        one the Orchestrator at its own work opened itself - an API model's (`_background_offered`)
        or a CLI's, whose spawns are never waited for (`_cli_call`), but agy's reading only -, in a
        plain chat turn (`_users_chain`: not a To-do task's, Fix it on held work, Change's or
        Allow's) - not KOLONİ's own look - in a place of its own:
        its own copy or branch, or one that changes nothing. An agent that writes in the project
        itself shares the place with the next answer: it is waited for - one on a branch whose git
        holds none here too (`_in_project`)."""
        return (
            child is not None
            and child.depth == 1
            and not (ctx.depth or ctx.answering or ctx.discussion)
            and not getattr(ctx.model, "reads", False)  # (agy's: `_lead_wakes`)
            and self._users_chain(ctx.run_id)
            and (self._copy_owner(child) == child.agent_id or _changes_nothing(child))
            and not self._in_project(ctx, child)
        )

    def _line_on_branch(self: "AgentRunner", owner: str) -> None:
        """K3b-1: in a turn that takes work in (`_takes_in`) no line's copy is a plain one but a
        way's. An owner its opener put on no branch - one that only reads (a Researcher),
        one opened by an agent that works in the project itself, one KOLONİ opened - gets a branch
        of its own here, at its line's first write or command (`_made_copy`: one that only reads
        costs no worktree), or keeps the one it goes on on (`_branch_again`); where git refuses it,
        it works in the project itself (`_branch_only`)."""
        known = self._ctxs.get(owner)
        if known is not None and self._takes_in(known.run_id):
            self._branch_unasked(known, self._on_branch.get(owner))

    def _branch_refused(
        self: "AgentRunner",
        ctx: Ctx,
        owner: str,
        name: str,
        left: dict | None,
        why: str,
        short: str = "",
    ) -> copies.Copy:
        """`make_branch` refused `owner` (in its thread, `_make_copy`) its branch `short`. One
        told to go on whose branch could not be opened again (`left`: gone, checked out
        elsewhere), or on a branch its opener named, gets a new branch of its own from the project
        as it is; it and its opener are told (`_new_branch`), and `left` is emptied - nothing of the
        old branch goes on its record. Else git holds no branch here: the fact is kept for its
        opener (`_no_place_told`), a go-on is told it too, and `git.Refused` is raised - it works in
        the project itself (`_made_copy`: "no_branch"). shortcut: a Stop while that new branch is
        made keeps it, as an old branch reopened is kept (`_unmade`'s `again`); it holds only
        KOLONİ's snapshot."""
        known, gone = self._ctxs[owner], why.partition(": ")[0]
        no, own = gone, own_branch(known.name or known.role, owner)
        if left or short not in ("", own):  # (once more, on a branch of its own)
            try:
                made = copies.make_branch(Path(known.folder), self.settings.runtime_root, name, own)
            except (git.Refused, copies.TooBig) as exc:
                no = str(exc).partition(": ")[0] or NO_PLACE_WHY["too_big"]
            else:
                self._told_anew(known, made, left, short, gone)
                return made
            if left:
                here = NOT_REOPENED_HERE.format(branch=left["branch"], why=gone, no=no)
                self._nudges.setdefault(owner, []).append(
                    (left["at"], NOT_ON_BRANCH_AGAIN.format(why=here))
                )
                left.clear()
        self._no_place[owner] = no
        raise git.Refused(why)

    def _told_anew(
        self: "AgentRunner", known: Ctx, made: copies.Copy, left: dict | None, short: str, gone: str
    ) -> None:
        """`_branch_refused`'s new branch, told: to its opener (`_new_branch`) - and, one told to go
        on, to itself (`left`, emptied: nothing of the old branch goes on its record). One on a
        branch its opener named hears of its own branch where it is told of its worktree."""
        owner = known.agent_id
        if not left:
            named = short if short.startswith(git.BRANCH_PREFIX) else git.BRANCH_PREFIX + short
            self._new_branch[owner] = NAMED_REFUSED_TOLD.format(
                name=known.name, branch=named, why=gone, new=NEW_BRANCH.format(new=made.branch)
            )
            return
        anew = made.branch == left["branch"]
        said = {"branch": left["branch"], "why": gone}
        told = (MADE_ANEW if anew else NEW_BRANCH).format(new=made.branch)
        self._new_branch[owner] = NOT_REOPENED_TOLD.format(name=known.name, new=told, **said)
        own = (MADE_ANEW if anew else SAID_NEW).format(new=made.branch)
        self._nudges.setdefault(owner, []).append(
            (left["at"], NOT_ON_BRANCH_AGAIN.format(why=NOT_REOPENED_SAID.format(new=own, **said)))
        )
        left.clear()

    def _in_project(self: "AgentRunner", ctx: Ctx, child: Ctx) -> bool:
        """Whether an agent the Orchestrator opened on a branch works in the project itself: as
        its copy is - made before its opener hears it began (`_see_through`) -, or, its copy not
        made yet, as the turn began (`_git_holds`): one whose branch then cannot
        be made after its answer is over is stopped before its first write (`_no_copy_lives`)."""
        if child.agent_id not in self._branch_only:
            return False
        if child.agent_id in self._copies:
            return self._copies[child.agent_id] is None
        return not self._git_holds(ctx.run_id)

    def _to_branch(self: "AgentRunner", ctx: Ctx, agent_id: str) -> bool:
        """Whether an agent the Orchestrator sent on, its copy not made yet, changes files on a
        branch of its own."""
        one = self._ctxs.get(agent_id)
        return one is not None and self._gets_branch(one) and not self._in_project(ctx, one)

    def _stop_after(
        self: "AgentRunner", agent_id: str, name: str, at: tuple[str, str], by: Ctx | None
    ) -> None:
        """The line on an agent stopped by the user (the chat's, `at`: the chat and the turn) or
        by the Orchestrator (`by`: its stop_agent's answer, `_stop_told`), once its stop is
        through - its work kept on a card or let go, in the call that opened it
        (`_stop_through`) - as that work then stands (`_you_stopped`). Where it works is read now:
        its copy is gone by then."""
        copy = self._copies.get(agent_id, False)
        place = "here" if copy is None else getattr(copy, "branch", None) or ""
        told = asyncio.get_running_loop().create_future()
        if by is not None:  # (its answer waits for it)
            self._stop_told[agent_id] = told

        def through() -> None:
            try:
                line = self._you_stopped(agent_id, name, place, by is not None)
            except Exception:  # (a look that broke: the line as its place says it)
                log.warning("agent %s: its stop's line could not be read", agent_id, exc_info=True)
                line = (STOP_DONE if by else YOU_STOPPED).format(name=name)
            told.set_result(line)
            if by is None:
                self._koloni_line(*at, line)

        self._stop_through_do[agent_id] = through

    def _stop_through(self: "AgentRunner", agent_id: str) -> None:
        """`_stop_after`'s line, said once the call that opened the stopped agent is over (its
        `_take_in` with it) - at once where no such call is at work."""
        if (through := self._stop_through_do.pop(agent_id, None)) is None:
            return
        task = asyncio.current_task()
        if task is None:
            through()
        else:
            task.add_done_callback(lambda _task: through())

    def _you_stopped(
        self: "AgentRunner", agent_id: str, name: str, place: str, lead: bool = False
    ) -> str:
        """`_stop_after`'s line, by what its stop left: a card - its branch's (`place`: the branch)
        or a kept copy's -, or none (the look that makes a card - git's at its branch, a copy's
        own - found no change). Where it worked in the project itself (`place` "here") nothing is
        kept apart: only KOLONİ's record says whether it wrote (`changed_nothing`). One stopped at a
        question left the card of the work it went on with as it was (`work_of`)."""
        nothing, here, unseen, branch, kept = (
            (STOP_DONE_NOTHING, STOP_DONE_HERE, STOP_DONE_UNSEEN, STOP_DONE, STOP_DONE)
            if lead
            else (
                YOU_STOPPED_NOTHING,
                YOU_STOPPED_HERE,
                YOU_STOPPED_UNSEEN,
                YOU_STOPPED_BRANCH,
                YOU_STOPPED,
            )
        )
        with self._factory() as session:
            if place == "here":
                return (unseen if changed_nothing(session, agent_id) else here).format(name=name)
            card = session.execute(
                select(Merge.branch).where(
                    Merge.agent_id == work_of(session, agent_id),
                    Merge.status.in_(("kept", "interrupted")),
                )
            ).first()
        if card is None:
            return nothing.format(name=name)
        if named := place or (card[0] or {}).get("name"):
            return branch.format(name=name, branch=named)
        return kept.format(name=name)

    def _lives(
        self: "AgentRunner", ctx: Ctx, child_id: str, later: asyncio.Future, work: asyncio.Future
    ) -> None:
        """`child_id` outlives the answer (`_outlives`): its turn is over only once its report is
        left and its work - saving its copy on a Stop too - is done."""
        self._living.setdefault(ctx.run_id, set()).add(child_id)
        self._living_later[child_id] = (ctx.agent_id, later)
        self._arm_living_ceiling(child_id)  # (its hours, nobody watching: Settings' ceiling)
        with self._factory() as session:  # (on record: what alone may wake an answer, `_wake`)
            session.execute(update(Run).where(Run.id == ctx.run_id).values(outlived=True))
            session.commit()
            self._keep_start(session, ctx.run_id)

        def ended(_done: asyncio.Future) -> None:
            # (its report never came: its work is still being stopped - or one it opened and did
            # not wait for still works in its place: a CLI sub-agent's helper, `_line_at_work`)
            if (left := work if not work.done() else self._line_left(child_id)) is not None:
                left.add_done_callback(lambda _w: ended(_done))
                return
            task = asyncio.ensure_future(self._living_over(ctx, child_id))
            self._run_ending.add(task)
            task.add_done_callback(self._run_ending.discard)

        later.add_done_callback(ended)

    def _keep_start(self: "AgentRunner", session, run_id: str) -> None:
        """Something of the turn goes on past its answer (an agent, a watch of GitHub's checks):
        the repository as the turn began is kept, where it is its chain's head (`_chain_git`)."""
        head = chain_of(session, run_id)[0]
        if head == run_id and isinstance(start := self._git_at.get(head), dict):
            self._chain_git[head] = start
            while len(self._chain_git) > KEPT_CHAINS:
                self._chain_git.pop(next(iter(self._chain_git)))

    async def _living_over(self: "AgentRunner", ctx: Ctx, child_id: str) -> None:
        """`_lives`' end of `child_id`, its line back: a worktree its own end left to a helper
        still at work (`_line_at_work`) that no helper's end took in - one stopped with it, or
        declined - goes on its card as its own stop puts it (`_stopped_in_copy`); its report wakes
        an answer - not one you or KOLONİ
        stopped, nor one of a turn its limit or its canary stopped (`_over`)."""
        if child_id in self._given_back and (known := self._ctxs.get(child_id)) is not None:

            def still_over() -> None:  # (else gone on with since: its worktree is at work again)
                with self._factory() as session:
                    if session.get_one(Agent, child_id).status not in AGENT_TERMINAL:
                        raise asyncio.InvalidStateError

            with contextlib.suppress(Exception):
                still_over()
                await self._through_any_stop(ctx.run_id, self._stopped_in_copy(known, still_over))
        stopped = self._stopped_one.pop(child_id, None)
        self._ended_living(ctx.run_id, child_id, ctx.cid)
        if stopped is None and ctx.run_id not in self._over:
            self._wake(ctx.cid, ctx.run_id)

    def _line_left(self: "AgentRunner", agent_id: str) -> asyncio.Future | None:
        """The work of an agent below `agent_id` that its opener did not wait for (a CLI's
        spawn, `_later_work`) and that is not over yet; None: none is."""

        def below(one: str) -> bool:
            known = self._ctxs.get(one)
            while known is not None and known.parent_id != agent_id:
                known = self._ctxs.get(known.parent_id or "")
            return known is not None

        return next(
            (
                one[3]
                for every in self._later_work.values()
                for one in every
                if not one[3].done() and below(one[1])
            ),
            None,
        )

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

    def _living_in(self: "AgentRunner", cid: str) -> list[str]:
        """The chat's agents that work on past their answer, whichever message opened them."""
        return [
            one
            for living in self._living.values()
            for one in living
            if (known := self._ctxs.get(one)) is not None and known.cid == cid
        ]

    def work_joined(self: "AgentRunner", session, cid: str, topic_id: str | None) -> str | None:
        """The request a message of the user's goes on with where it starts a turn of its own: the
        newest of its topic an agent of which works on past its answer - by its newest answer begun,
        the turn's `woken_by`. Where none is at work, the topic's newest answer begun, if its work
        was cut short (`_cut_work`). None where there is neither, and where it is about a plan:
        one is written or waits for their word, or the chat agrees on work first and this is no
        approved one's. None past its token limit too: what goes on with it starts from zero."""
        living = [one for one in self._living_in(cid) if one not in self._stopped_one]
        newest = (Run.created_at.desc(), literal_column("runs.rowid").desc())
        its = select(Run.id).where(Run.topic_id.is_not_distinct_from(topic_id)).order_by(*newest)
        of = select(Agent.run_id).where(Agent.id.in_(living))
        plans = select(Run.id).where(
            Run.conversation_id == cid, Run.plan_turn, Run.status.not_in(TERMINAL)
        )
        run_id = session.scalar(its.where(Run.id.in_(of)).limit(1)) or self._cut_work(
            session, its.where(Run.conversation_id == cid, Run.started_at.is_not(None))
        )
        if run_id is None or session.scalar(plans.limit(1)) or plan_waits(session, cid):
            return None
        first = session.get_one(Conversation, cid).plan_first
        if first != "off" and not plan_work(session, run_id):
            return None
        if self._over_tokens(session, run_id):
            return None
        # (never one still queued: taken out of the queue, it is no answer to go on from)
        begun = its.where(Run.id.in_(request_of(session, run_id)), Run.started_at.is_not(None))
        return session.scalar(begun.limit(1))

    def _cut_work(self: "AgentRunner", session, begun: Select[str]) -> str | None:
        """The newest answer of `begun`, where its work was cut short (`_cut_why`): no plan's own,
        which is no work yet."""
        run = session.get(Run, session.scalar(begun.limit(1)) or "")
        if run is None or run.plan_turn:
            return None
        why = self._cut_why(session, run.id, request_of(session, run.id), now())
        return run.id if why else None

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
        self._living_later.pop(child_id, None)
        if (timer := self._away_timers.pop(child_id, None)) is not None:
            timer.cancel()
        with contextlib.suppress(Exception):  # (what it opened ends with it: no row left at work)
            self._close_line(run_id, cid, child_id)
        if living:
            return
        self._living.pop(run_id, None)
        if run_id not in self._answer_over:
            return  # (its answer is still at work: its own end lets go of it all)
        self._answer_over.discard(run_id)
        self._leads_after.pop(run_id, None)
        task = asyncio.ensure_future(self._run_over(run_id, cid))
        self._run_ending.add(task)
        task.add_done_callback(self._run_ending.discard)

    async def _run_over(self: "AgentRunner", run_id: str, cid: str) -> None:
        """`_ended_living`'s last: once every copy's work being saved on a Stop is on its card
        (`_through_any_stop`, two Stops in a race too), what the turn held goes."""
        for saving in self._saving.pop(run_id, ()):
            await _through_stops(saving)
        with contextlib.suppress(Exception):
            self._keep_chain_secrets(run_id, cid)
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
            await self._stopped_later(ended)

    def _keep_chain_secrets(self: "AgentRunner", run_id: str, cid: str) -> None:
        """The turn's end is no end of the secrets given in its chain while a report of the chain
        still waits to wake an answer (`_wake`: held, or behind an answer at work), or it waits for
        its plan (`PlanWaitMixin`), or KOLONİ
        watches GitHub's checks for it (`CiWatch`): they are kept for that answer, by the chain's
        head, and go with it - or once nothing of the chain is to come (`_let_go_secrets`)."""
        with self._factory() as session:
            chain = chain_of(session, run_id)
            if not self._chain_goes_on(session, cid, chain):
                return
        for one in chain:
            if given := self._secrets_given.get(one):
                self._chain_secrets.setdefault(chain[0], {}).update(given)

    def _chain_goes_on(self: "AgentRunner", session, cid: str, chain: list[str]) -> bool:
        """Whether something of a chain may still wake an answer: a waiting report, a watch, a
        command at work (`LongCommandMixin`), a learning (`LearnMixin`) or a plan's reset."""
        at_work = [run_id for run_id, _task in self._long_commands.values()]
        if (wait := self._limit_waits.get(cid)) is not None and wait.resets is not None:
            at_work.append(wait.run_id)
        if any(one in chain for one in (*at_work, *(x.run_id for x in self._learnings.values()))):
            return True
        return any(one.run_id in chain for one in self._waiting_notes(session, cid, None)) or (
            session.scalar(
                select(CiWatch.id)
                .where(CiWatch.run_id.in_(chain), CiWatch.status == "watching")
                .limit(1)
            )
            is not None
        )

    def _let_go_secrets(self: "AgentRunner") -> None:
        """What was kept of a chain's secrets (`_keep_chain_secrets`) goes once nothing of it is to
        come: its reports read, its watch stopped or replaced, its chat deleted."""
        with self._factory() as session:
            for head in list(self._chain_secrets):
                run = session.get(Run, head)
                if run is None or not self._chain_goes_on(
                    session, run.conversation_id, chain_of(session, head)
                ):
                    self._chain_secrets.pop(head, None)

    def _chain_spellings(self: "AgentRunner", chain: list[str]) -> list[str]:
        """The secrets given in a chain (`chain_of`), as `given_spellings` gives a turn's."""
        kept = spellings_of(self._chain_secrets.get(chain[0], {}).values())
        return [*kept, *(one for run in chain for one in self.given_spellings(run))]

    def _close_line(self: "AgentRunner", run_id: str, cid: str, child_id: str) -> None:
        """The agents one that ended opened, still open on record (cut with it), end with it:
        cancelled - interrupted as KOLONİ closes. (Never at an answer's end: what an agent that
        outlives it opened goes on with that one, till it ends itself.)"""
        with self._factory() as session:
            rows = session.execute(
                select(Agent.id, Agent.parent_agent_id, Agent.status).where(Agent.run_id == run_id)
            ).all()
        below, more = set(), {child_id}
        while more:
            more = {one for one, parent, _s in rows if parent in more} - below
            below |= more
        for one, _parent, status in rows:
            if one in below and status not in AGENT_TERMINAL:
                how = "interrupted" if self._closing else "cancelled"
                self._set_agent(cid, one, status=how, ended_at=now())

    def _no_copy_lives(self: "AgentRunner", owner: str) -> None:
        """An agent that outlives its answer whose own copy could not be made (`_working_copy`)
        never writes in the project while nobody waits for it: with its answer still at work it
        is no longer one that outlives it - waited for as before -; with its answer over it is
        stopped before its first write, saying why."""
        known = self._ctxs.get(owner)
        if known is None or owner not in self._living.get(known.run_id, ()):
            return
        closing = known.run_id in self._answer_over or known.run_id in self._answer_closing
        if not closing and (opener := self._living_later.get(owner)):
            self._living[known.run_id].discard(owner)
            self._answers_out.setdefault(opener[0], []).append(opener[1])
            return
        with self._factory() as session:
            why = str((session.get_one(Agent, owner).copy or {}).get("state") or "failed")
        said = NO_COPY_STOPPED.format(why=NO_COPY_WHY.get(why, why))
        self._stopped_one[owner] = said
        self._set_agent(known.cid, owner, error=said)
        raise asyncio.CancelledError

    def _answer_lives(self: "AgentRunner", run_id: str) -> bool:
        """`_forget_turn`'s question: whether agents of the turn work on past its answer - then only
        the answer's own is let go now, and its Orchestrator is kept as it was (`_lead_for`).
        Else the turn's recall is written where its end left it to them."""
        with contextlib.suppress(Exception):
            self._stopped_says(run_id)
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

    def _stopped_says(self: "AgentRunner", run_id: str) -> None:
        """An answer the user stopped while agents or long commands of it work on: the chat says
        that its Stop did not end them, what comes of them, and what ends them
        (`STOPPED_WORKS_ON`)."""
        with self._factory() as session:
            run = session.get_one(Run, run_id)
            if run.status != "cancelled":
                return
            cid = run.conversation_id
            lines = [f"`{line}`" for line in self._long_lines(session, run_id)]
        names = [
            known.name or known.role
            for one in self._living.get(run_id, ())
            if (known := self._ctxs.get(one)) is not None
        ]
        if names := [*names, *lines]:
            who = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            said = STOPPED_WORKS_ON if len(names) == 1 else STOPPED_WORK_ON
            said = STOPPED_RUNS_ON if lines else said
            self._koloni_line(cid, run_id, said.format(who=who))

    def _lead_for(self: "AgentRunner", ctx: Ctx) -> Ctx | None:
        """The Orchestrator an agent's question goes to (`lead_questions.ask`): its turn's at work,
        else the one whose answer ended while the agent works on."""
        return self._lead_of(ctx.run_id) or self._leads_after.get(ctx.run_id)

    def _lead_later(self: "AgentRunner", ctx: Ctx, to: str, match: tuple | None) -> Ctx | None:
        """`_message`'s question: the Orchestrator a message to `to` from an agent that works on
        past its answer (or from one below it) is left for (`_to_lead_later`) - its answer at work,
        ended, or out of the sender's reach (a native CLI's). None: the message goes as any other
        (`match`: where `_reachable` puts `to` - a turn to answer it stays one)."""
        if match is not None and (match[1] != "note" or match[0].depth):
            return None
        lead = self._lead_for(ctx) if self._lives_on(ctx.agent_id) else None
        return lead if lead is not None and to.casefold() == lead.name.casefold() else None

    def _lead_reach(
        self: "AgentRunner",
        ctx: Ctx,
        facts: dict[str, tuple[str | None, str | None, str, str | None]],
    ) -> list[str]:
        """message_agent's line for the Orchestrator `_lead_later` leaves a message for, where
        `_reachable` lists it not: its answer ended, or a native CLI's."""
        lead = self._lead_for(ctx) if self._lives_on(ctx.agent_id) else None
        if lead is None or lead.agent_id not in facts:
            return []
        if self._lead_of(ctx.run_id) is not None and not getattr(lead.model, "native", False):
            return []
        return [who_line(lead.name, lead.role, *facts[lead.agent_id], CAN["later"])]

    def _framed(self: "AgentRunner", said: str, sender: str, name: str) -> str:
        """An earlier answer's agent's note as the Orchestrator reads it, framed as data: its
        report - or, from one still at work (`_to_lead_later`), its message, never read as done."""
        still = self._lives_on(sender)
        what = f"message from {name}, still at work" if still else f"report of {name}"
        return findings_marked.framed(said, what, name)

    def _to_lead_later(self: "AgentRunner", ctx: Ctx, lead: Ctx, body: str, files: list) -> str:
        """Leave the message for the Orchestrator as a report is left (`_waiting_notes`), on the
        channel (the turn's message limit counts it), and wake an answer with it as a report does
        (`_wake`, with its bounds): an answer at work reads it at its next step, one ended is
        woken - or, where none can be, the Orchestrator's next answer takes it. What the sender is
        told: which of these it was."""
        self._hand_files(ctx, files, lead.agent_id)
        self._send(ctx, lead, body, delivered=False)
        self._channel(ctx, ctx.agent_id, lead.agent_id, "note", body)
        why = self._wake(ctx.cid, lead.run_id)
        if why is None:
            return LEAD_WOKEN
        return LEAD_KEPT.format(why=why) if why else LEAD_NOTED

    async def stop_living(self: "AgentRunner", cid: str | None = None) -> None:
        """Stop everything's part: every agent that outlived its answer - of the chat `cid`, or of
        all - stops as the turn's Stop stops an agent (its copy's work saved), and is waited for;
        so does one below it its CLI did not wait for (its opener over or not)."""
        ending = []
        for run_id in list(self._living):
            kept = []
            for one in self._later_work.pop(run_id, []):
                mine = self._lives_on(one[1]) and (cid is None or one[2] == cid)
                (ending if mine else kept).append(one)
            if kept:
                self._later_work[run_id] = kept
        for one in ending:
            if one[1] not in self._stopped_one:  # (a stop of it under way stands: one card)
                self._stopped_one[one[1]] = USERS_STOP  # (yours: its report wakes nothing)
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

    # shortcut: a secret is masked per reader's turn (`given_spellings(run_id)`): one a living agent
    # wrote into a project file reads unmasked to a later answer - as across chats today; the
    # chain's mask is S3's (plan 10.6).

    def _over_living(self: "AgentRunner", run_id: str, why: str | int) -> None:
        """`_over_budget`'s part: the turn's limit or its canary stops its agents that outlived
        its answer too - KOLONİ's stop, failed with why - and those below them."""
        said = why if isinstance(why, str) else self._why_over(run_id)
        for agent_id in [a for a, one in self._ctxs.items() if one.run_id == run_id]:
            if not self._lives_on(agent_id):
                continue
            work, known = self._own_work.get(agent_id), self._ctxs.get(agent_id)
            if work is not None and not work.done() and known is not None:
                self._stopped_one[agent_id] = said  # (its report says why: `_see_through_run`)
                self._set_agent(known.cid, agent_id, stopped_by_koloni=True)
                work.cancel()

    def _adoptable(self: "AgentRunner", session, ctx: Ctx) -> list[Message]:
        """The notes `_adopt_notes` moves under this answer's Orchestrator."""
        if ctx.depth or ctx.answering or ctx.discussion or not self._users_chain(ctx.run_id):
            return []
        run = session.get_one(Run, ctx.run_id)
        # (a plan's work, started by the user's click, reads what waited for that click: `_wake`)
        every = run.by_user or (run.users_click and plan_work(session, ctx.run_id))
        mine = None if every else chain_of(session, ctx.run_id)
        return [
            one
            for one in self._waiting_notes(session, ctx.cid, ctx.run_id)
            if mine is None or one.run_id in mine
        ]

    def _adopt_notes(self: "AgentRunner", ctx: Ctx, taken: set[str] | None = None) -> None:
        """The notes an earlier answer's Orchestrator in this chat never read - its agents' reports,
        left after it ended or as it did - are this answer's Orchestrator's now, moved under it:
        the API Orchestrator of a plain chat answer at its own work only (`_users_chain`); a woken
        answer takes only its own chain's (`chain_of`: one answer a chain), an answer to the user's
        message, or a plan's work, every one. Never another chat's, one left for an answer still at
        work, nor
        KOLONİ's own line an answer left unread as it ended (said in the chat then: `TOLD_UNREAD`).
        `taken`: of them only these, which its CLI took into its turn (`_steer_notes`); else none
        on its way there.
        shortcut: no topic filter and no age bound - an old stopped answer's unread report is read
        once too; bound it to the topic or an age if that is seen to confuse an answer."""
        # (a CLI's too: they reach it in its conversation, framed as data, as an API model's)
        on_way = self._on_way.get(ctx.agent_id, ())
        with self._factory() as session:
            waiting = self._adoptable(session, ctx)
            notes = [one for one in waiting if (one.id in taken if taken else one.id not in on_way)]
            if not notes:
                return
            came_from = {one.run_id for one in notes}
            session.execute(
                update(Message)
                .where(Message.id.in_([one.id for one in notes]))
                .values(agent_id=ctx.agent_id, run_id=ctx.run_id)
            )
            session.commit()
            # (nothing of theirs is due an answer any more: `best_way.ends` goes by it)
            left = {one.run_id for one in self._waiting_notes(session, ctx.cid, None)}
            self._wake_due -= {(ctx.cid, one) for one in came_from - left}
            best_way.reads(self, session, ctx, came_from)
            for one in notes:
                session.refresh(one)
            moved = [message_out(one) for one in notes]
        self._let_go_secrets()  # (read now: what was kept of their chains' for a wake)
        for payload in moved:
            self._notes[payload["id"]] = ctx.run_id
            self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)

    @staticmethod
    def _waiting_notes(session, cid: str, but: str | None) -> list[Message]:
        """`_adopt_notes`' notes - and what wakes an answer (`_wake`): the reports left for an
        Orchestrator of a plain chat answer of `cid` that ended, unread, oldest first; never
        those of the turn `but` (None: none left out)."""
        return list(
            session.scalars(
                _waiting(select(Message))
                .where(Message.conversation_id == cid, Run.id != (but or ""))
                .order_by(Message.created_at, literal_column("messages.rowid"))
            )
        )

    def _wake(self: "AgentRunner", cid: str, run_id: str) -> str | None:
        """A report waits for the chat's Orchestrator (`_waiting_notes`), no answer of the chat at
        work: a new answer is started for it (`Run.woken`, `woken_by` the turn the report was
        left for) - no message of the user's, its words never theirs. One at work, or queued, or
        Stop everything holding: it waits (`_wake_due`) - an answer at work reads it at its next
        step, the user's message goes first - and is looked at again as that ends or Resume lets
        go. Only the reports of the chain of `run_id` - the turn whose agent reported - wake it:
        never another turn's leftover. KOLONİ closing: nothing. Past what bounds the message (its
        token limit over the chain, the month's budget, the provider's limit): nothing wakes, the
        chat says so once a chain, and the report enters the user's next answer. Nor while a plan
        waits for the user's word: the report enters the answer they start (`_adoptable`), or
        wakes one once no plan waits (`plan_rejected`; a later answer ended without one).
        None: an answer was started; "": one at work takes it; else why none woke (`_to_lead_later`
        tells an agent's message so)."""
        if self._closing:
            return WAKE_CLOSING
        started = payload = None
        with self._factory() as session:
            busy = session.scalar(
                select(Run.id).where(Run.conversation_id == cid, Run.status.not_in(TERMINAL))
            )
            if busy is not None or backlog.held(session):
                self._wake_due.add((cid, run_id))
                if busy is not None and (lead := self._lead_of(busy)) is not None:
                    self._notes_now(lead)
                if (waits := self._word.get(busy or "")) is not None:
                    waits.set()  # (it may wait for another agent: `answers_out._each_back`)
                return "" if busy is not None else WAKE_STOPPED
            chain = chain_of(session, run_id)
            notes = [one for one in self._waiting_notes(session, cid, None) if one.run_id in chain]
            conversation = session.get_one(Conversation, cid)
            # Only a report left for a turn whose agent outlived it, on record (`_lives`), or how
            # GitHub's checks it watched, a command or a learning of its ended (`KOLONIS_END`); not
            # in a chat put away, nor where its Orchestrator could not run: there it waits for the
            # next answer, which reads it (`_adopt_notes`).
            woke = session.get(Run, notes[0].run_id) if notes else None
            goes_on = woke is not None and (
                woke.outlived
                or any(one.ci_watch or one.command_over or one.learning_over for one in notes)
            )
            if woke is None or not goes_on or conversation.archived_at is not None:
                return WAKE_NONE
            if (plan := self._lead_wakes(session, conversation)) is None:
                return WAKE_NONE
            planned = plan_waits(session, cid)
            why = "" if planned else plan or self._wake_bound(session, conversation, woke.id)
            if not (planned or why):
                started, payload = self._woken_run(session, woke)
            # (full, its time known: looked at again then, as at the next answer's end)
            waits = bool(plan and not planned) and self._reports_wait(
                session, conversation, woke.id
            )
        if planned:
            self._wake_due.add((cid, run_id))
            self._koloni_line(cid, planned, WAKE_PLANNED)
            return WAKE_PLAN
        if why or started is None:
            if waits:
                self._wake_due.add((cid, run_id))
            if chain[0] not in self._wake_said:  # (once a chain)
                self._wake_said.add(chain[0])
                said = WAKE_FOR_PLAN if waits else WAKE_HELD
                self._koloni_line(cid, woke.id, said.format(why=why))
            return f"it is over {why}" if why else WAKE_NONE
        self._begin_woken(cid, started, payload)
        return None

    def _woken_run(self: "AgentRunner", session, woke: Run) -> tuple[str, dict]:
        """A woken answer on record, of the chain of `woke`, whose secrets it is given: its id, and
        as the page has it. `_begin_woken` starts it."""
        run = Run(
            conversation_id=woke.conversation_id,
            topic_id=woke.topic_id,
            status="running",
            started_at=now(),
            woken=True,
            woken_by=woke.id,
        )
        session.add(run)
        session.flush()
        started, payload, chain = run.id, run_out(run), chain_of(session, woke.id)
        # (the secrets given in its chain: masked and held back in it, gone with it)
        given = [self._secrets_given.get(one, {}) for one in chain]
        session.commit()  # (nothing after it may fail before the answer starts)
        given.append(self._chain_secrets.pop(chain[0], {}))
        if kept := {name: value for one in given for name, value in one.items()}:
            self._secrets_given[started] = kept
        return started, payload

    def _begin_woken(
        self: "AgentRunner", cid: str, run_id: str, payload: dict | None, said: str | None = None
    ) -> None:
        """A woken answer starts; `said`: KOLONİ's line over it, why."""
        try:
            self.bus.emit(cid, run_id, "run.started", payload)
            if said:
                self._koloni_line(cid, run_id, said)
        finally:  # (its row is on record: it starts, though the page was not told of it)
            self.start(run_id)

    def _wake_bound(self: "AgentRunner", session, conversation: Conversation, run_id: str) -> str:
        """What a user's answer in this chat would be held by, for a wake of `run_id`'s chain:
        the token limit over the chain, the month's budget or the provider's limit. "": none."""
        from app.api.usage import over_budget  # (it imports this package)

        return self._over_tokens(session, run_id) or over_budget(session, conversation) or ""

    def _over_tokens(self: "AgentRunner", session, run_id: str) -> str:
        """The token limit for one message, where `run_id`'s chain is past it; "": it is not."""
        limit = app_settings(session).turn_token_limit
        spent = self._turn_spent(session, run_id)[0] if limit else 0
        return WAKE_LIMIT.format(spent=spent, limit=limit) if limit and spent > limit else ""

    def _lead_wakes(self: "AgentRunner", session, conversation: Conversation) -> str | None:
        """Whether the chat's Orchestrator, as it would run now (`would_run`), may be woken: ""
        for an API model's; for a CLI's in any mode why its plan holds it - its own last word of
        its limits says reached and no credits to run on (`limits.plan_holds`: the work the user
        types runs on Codex's credits too, 17 Dec 2026).
        A woken CLI answer goes on in its session where KOLONİ keeps it (`resumes`), else it is a
        new run sent the chat, as the user's next message would be. None: not woken - no
        Orchestrator, none it could run on (`client` refuses it), agy that only reads: it has no
        hook, and its own reads (a secret file, outside the project, the web) would run unasked in
        an answer nobody typed for (its agents are waited for: `_outlives`).
        shortcut: Codex's credits are as old as its last reading (a run's own word, Read now):
        credits gone since still wake one answer per report, which fails in sight; age them once a
        Codex run with its credits gone is measured.
        shortcut: a woken agy (a session or Native) was not measured on the real CLI; try one."""
        lead = session.scalar(select(Role).where(Role.name == LEAD))
        if lead is None:
            return None
        try:
            would = would_run(session, lead, conversation, tools=lead.tools)
            if would.provider is None or would.provider.kind not in CLI_KINDS:
                return ""
            if mode_of(would.provider) == "reads":
                return None
            self.providers.client(would.provider, would.model_id)  # (refuses one it cannot run)
        except Exception:
            return None  # (none it could run on: the user's next message says why)
        reached = plan_holds(self.providers.limits.last(would.provider), would.model_id)
        reached = reached or self._met_limit(conversation.id, would.provider)
        return PLAN_REACHED.format(name=would.provider.name) if reached else ""

    def wake_held(self: "AgentRunner", cid: str | None = None) -> None:
        """What `_wake` left waiting - for an answer's end (`_finish`), for Resume - looked at
        again: of the chat `cid`, or of every chat."""
        for one in [one for one in self._wake_due if cid in (None, one[0])]:
            self._wake_due.discard(one)
            self._wake(*one)

    def plan_rejected(self: "AgentRunner", run_id: str) -> None:
        """The user turned the plan of `run_id` down: the reports that waited for that wake an
        answer now. KOLONİ may have been restarted while it waited (`_wake_due` is empty then): the
        record says which wait - none of an agent the user stopped, nor one an answer they stopped
        left for their next message."""
        with self._factory() as session:
            cid = session.get_one(Run, run_id).conversation_id
            came = session.scalars(self._to_wake(cid).where(not_left()))
            self._wake_due |= {(cid, one) for one in came}
        self.wake_held(cid)

    def _to_wake(self: "AgentRunner", cid: str) -> Select:
        """The turns of the chat for which a report waits that may wake an answer: none of an agent
        the user stopped."""
        sender = aliased(Agent)
        return (
            _waiting(select(Message.run_id))
            .outerjoin(sender, sender.id == Message.from_agent_id)
            .where(
                Message.conversation_id == cid,
                # (KOLONİ's own word that the user stopped one has the Orchestrator as sender)
                or_(
                    KOLONIS_END,
                    (sender.id != Message.agent_id) & (sender.status != "cancelled"),
                ),
            )
        )

    def leave_held(self: "AgentRunner", cid: str, run_id: str) -> None:
        """`wake_held` at the end of an answer the user stopped (`run_id`): it starts none. What
        waits is said in one line and comes to the answer to their next message (`_adopt_notes`) -
        but where that is at work already, or Stop everything holds (Resume wakes it), all is as
        after any answer."""
        with self._factory() as session:
            busy = select(Run.id).where(Run.conversation_id == cid, Run.status.not_in(TERMINAL))
            as_ever = session.scalar(busy.limit(1)) is not None or backlog.held(session)
            waits = bool(self._waiting_notes(session, cid, None))
        if as_ever:
            self.wake_held(cid)
            return
        self._wake_due = {one for one in self._wake_due if one[0] != cid}
        if waits:
            self._koloni_line(cid, run_id, WAKE_LEFT)

    def _woken_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """What a woken answer's Orchestrator is told (`_history_lead`): nobody wrote to it now -
        once a word of the user's came into it, or where their message went into work that goes on
        (`work_joined`), only its request's steps, which go on."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return ""
        run = session.get(Run, ctx.run_id)
        if run is None or not (run.woken or run.woken_by):
            return ""
        if run.by_user:
            return self._steps_told(session, ctx)
        # The answer the user last asked for, where it is no part of this one's request too.
        newest = select(Run.id).where(Run.conversation_id == run.conversation_id, ~Run.woken)
        newest = newest.order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        asked = {*chain_of(session, run.id), session.scalar(newest.limit(1))}
        plans = [one.plan for one in session.scalars(select(Run).where(Run.id.in_(asked)))]
        refused = any(plan and plan["status"] == "rejected" for plan in plans)
        why = self._after_limit.get(run.id) or WOKEN  # (no report: its plan's limit is over)
        told = [why, PLAN_REFUSED if refused else "", self._steps_told(session, ctx)]
        if "spawn_agent" in ctx.tools:  # (no message of the user's to say it after)
            told.append(self._plans_told(session, ctx).strip())
        return "\n\n".join(filter(None, told))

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
            self._just_read.pop(agent_id, None)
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
        self._withdrawn.pop(agent_id, None)
        self._slot_lent.discard(agent_id)
        self._went_on.discard(agent_id)
        self._heard_started.discard(agent_id)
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
        self._commentary.pop(agent_id, None)
        self._summaries.pop(agent_id, None)
        self._counts.pop(agent_id, None)
        self._agent_clock_off(agent_id)
        self._own_counts.pop(agent_id, None)
        self._circling_told.discard(agent_id)
        self._started_again.discard(agent_id)
        self._refused_size.discard(agent_id)
        self._answer_again.discard(agent_id)
        self._budget_told.discard(agent_id)
        self._touched.pop(agent_id, None)
        self._given.pop(agent_id, None)
        self._looked_up.pop(agent_id, None)
        if best_way.of_agent(self, agent_id) is None:  # (else its round's order reads it)
            self._scored.pop(agent_id, None)
        self._seeded.pop(agent_id, None)
        self._halted.discard(agent_id)
        self._halt_why.pop(agent_id, None)
        self._codex_tries.pop(agent_id, None)
        self._nudges.pop(agent_id, None)
        self._discuss_later.pop(agent_id, None)
        self._doors.pop(agent_id, None)
        self._heard_later.pop(agent_id, None)
        self._read_first.pop(agent_id, None)

    def _forget_run(self: "AgentRunner", run_id: str, cid: str | None) -> list[tuple]:
        """`_forget_turn`'s part: what the turn itself held, once nothing of it is at work."""
        self._wish_ends(run_id, cid)  # (its ways)
        self._answered.discard(run_id)
        best_way_plans.forget(self, run_id)  # (a plan turn's agents)
        answers_out.ended(self, run_id)
        # (Cancelled here, waited for last: a second Stop skips none of what follows.)
        ended_later = self._cancel_later(run_id)
        with contextlib.suppress(Exception):  # (a line of KOLONİ's fails nothing)
            self._closed_not_opened(run_id, cid)
        self._slots.pop(run_id, None)
        self._measured.pop(run_id, None)
        self._plans_left.pop(run_id, None)
        self._checks_said.pop(run_id, None)
        self._after_limit.pop(run_id, None)
        self._git_at.pop(run_id, None)
        self._there.pop(run_id, None)
        self._git_late.pop(run_id, None)
        self._git_still_slow.discard(run_id)
        self._included.pop(run_id, None)
        self._maps.pop(run_id, None)
        self._noted_said.pop(run_id, None)
        if (making := self._map_tasks.pop(run_id, None)) is not None:
            making.cancel()  # (its thread runs on; what it finds is not kept for the turn)
        self._git_clis.pop(run_id, None)
        self._git_said.pop(run_id, None)
        if cid is not None:  # (a report of its chain that came as it closed still wakes one)
            with contextlib.suppress(Exception):
                self._keep_chain_secrets(run_id, cid)
        # (no card of it is answered any more)
        secret_cards.dropped(
            self, [c for c, one in self._secret_asks.items() if one.ctx.run_id == run_id]
        )
        self._secrets_given.pop(run_id, None)
        self._canaries.pop(run_id, None)
        self._saving.pop(run_id, None)
        self._todo_turns.discard(run_id)
        self._asked_again.pop(run_id, None)
        self._risk_cache.pop(run_id, None)
        if (timer := self._away_timers.pop(run_id, None)) is not None:
            timer.cancel()
        if (timer := self._progress_timers.pop(run_id, None)) is not None:
            timer.cancel()
        self._slow_dropped(run_id)
        self._worked_below.pop(run_id, None)
        # However it ended, the places its agents had are the next ones' in line.
        self.let_in()
        self._asking.pop(run_id, None)
        for message_id in [m for m, of in self._notes.items() if of == run_id]:
            del self._notes[message_id]
        self._over.pop(run_id, None)
        self._answer_closing.discard(run_id)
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


# KOLONİ's note of how GitHub's checks it watched ended, a command (`LongCommandMixin`) or a
# learning (`LearnMixin`).
KOLONIS_END = or_(
    Message.blocks["ci_watch"].as_string().is_not(None),
    Message.blocks["command_over"].as_string().is_not(None),
    Message.blocks["learning_over"].as_string().is_not(None),
)


# ...and of one its own end cut off (`cut_off_said`): read by the next answer, waking none.
KOLONIS_CUT = or_(
    and_(
        Message.blocks["command_id"].as_string().is_not(None),
        Message.blocks["command_over"].as_string().is_(None),
    ),
    Message.blocks["learning_cut"].as_string().is_not(None),
)


def not_left():
    """A report no later Stop left for the user's next message (`leave_held`)."""
    stopped = aliased(Run)
    return ~exists().where(
        stopped.conversation_id == Message.conversation_id,
        stopped.status == "cancelled",
        stopped.ended_at >= Message.created_at,
    )


def _waiting(query):
    """`query` (over `Message`) narrowed to the reports `_waiting_notes` reads: left for an
    Orchestrator of a plain chat answer of the message's chat that ended, unread."""
    sender = aliased(Agent)
    return (
        query.join(Run, Run.id == Message.run_id)
        .join(Agent, Agent.id == Message.agent_id)
        .where(
            Message.role == "agent",
            Message.delivered_at.is_(None),
            Run.conversation_id == Message.conversation_id,
            Run.status.in_(TERMINAL),
            # (a plain chat answer's - an approved plan's work's too -: never a job's,
            or_(Run.by_user, Run.users_click, Run.woken),
            Run.task_id.is_(None),  # a To-do task's, nor a plan's own)
            Run.plan_turn.is_(False),
            Agent.depth == 0,
            or_(
                Message.created_at > Run.ended_at,
                KOLONIS_END,  # (also just before it did)
                KOLONIS_CUT,
                Message.from_agent_id.in_(
                    select(sender.id).where(
                        sender.run_id == Message.run_id,
                        # (deeper: one below an agent that outlived the answer, whose
                        # message to it came as it ended - `_to_lead_later`)
                        or_(sender.depth == 1, Run.outlived & (sender.depth > 1)),
                    )
                ),
            ),
        )
    )


def reports_waiting(session, ids: list[str]) -> dict[str, int]:
    """How many reports `_waiting_notes` finds in each chat of `ids`, in one query (the chat
    list's: one query a chat made it slow); a chat with none is left out. A command cut off is no
    report: the chat's own line says it."""
    return dict(
        session.execute(
            _waiting(select(Message.conversation_id, func.count()))
            .where(Message.conversation_id.in_(ids), ~KOLONIS_CUT)
            .group_by(Message.conversation_id)
        )
        .tuples()
        .all()
    )
