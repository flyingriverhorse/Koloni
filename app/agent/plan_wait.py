"""An answer that its Orchestrator's own plan cut short goes on by itself when the plan is back -
`PlanWaitMixin`, part of `LivingMixin`. Reports that woke none for the same reason wait for it too.

One wait a chat, in memory alone: closed, KOLONİ forgets it, and nothing starts by itself after.
The wall clock is looked at every `LOOK_SECONDS`, not one long timer: this computer may sleep. What
it starts is a woken answer (`Run.woken`, of the cut one's chain), within the bounds of one a report
wakes (`LivingMixin._wake_bound`); so is the one the user's "Go on" starts (`app.api.go_on`), or
their putting in finished work that the rest waits for (`card_decided`): a press, no words of
theirs, so no leave for anything."""

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.agent import plan_list
from app.agent.chain import busy_runs, chain_of, plan_waits, request_of
from app.config import is_local
from app.db.models import Agent, Conversation, Merge, Message, Provider, Role, Run, ToolCall, now
from app.llm.limits import ACCOUNT_LIMITS, account, at_limit, on_server
from app.llm.providers import per_token
from app.teams.roles import LEAD, shown_name, title_of
from app.teams.team import Would, would_run
from app.todo import backlog
from app.told.orchestrator import LIMIT_OVER, WORK_PUT_IN, WORK_PUT_IN_ALONE

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

LOOK_SECONDS = 60.0
AFTER = timedelta(minutes=1)  # past the time the plan gave: a CLI may say the old one that long
MOST = timedelta(hours=24)  # a plan back later than this is not waited for
# KOLONİ's line over such an answer (frontend `MessageList.UNFOLDED`).
IS_BACK = "{name}'s plan is back, so the work goes on."
NOT_GONE_ON = "The work did not go on by itself: it is over {why}."
# ...and over one that their putting work in started (`card_decided`; frontend `woken.PLAN_OVER`).
PUT_IN = "You put {whose} work in, so the rest goes on."
# ...with no list of steps, where nobody but the Orchestrator knows whether something is left.
PUT_IN_ALONE = "You put {whose} work in, so the Orchestrator looks whether something is left."
# ...and where they threw it away, or some of it, so that none was started (frontend, both as
# `NOT_GONE_ON`: `MessageList.UNFOLDED`).
THROWN_AWAY = (
    "You threw {whose} work away, so nothing goes on by itself. Write “go on” if something is left."
)


@dataclass(frozen=True)
class Wait:
    """`run_id`: the answer cut short (`cut`), or the one reports wait for. `resets`: when the plan
    is back; None: the user said Cancel, which holds until an answer starts."""

    run_id: str
    provider_id: str
    cut: bool
    resets: datetime | None


@dataclass(frozen=True)
class StepsAfter:
    """What goes on once a card's work is put in (`PlanWaitMixin.steps_after`): `run`, the answer it
    goes on from; `listed`, whether steps of its list are left (False: it has no list, and whether
    something is left is its to judge); `others`, the request's other cards, which wait too;
    `put` and `thrown`, whose work of it they put in and threw away since; `why`, what it would be
    over ("": nothing holds it)."""

    run: Run
    listed: bool
    others: int
    put: list[str]
    thrown: list[str]
    why: str


def _at_work(session: Session, cid: str) -> bool:
    """Whether an answer or an agent of the chat is at work, or waits to be."""
    busy = select(Run.id).where(Run.conversation_id == cid, busy_runs())
    return session.scalar(busy.limit(1)) is not None


def _wrote_since(session: Session, cid: str, decided: set[str]) -> bool:
    """Whether the user wrote in the chat after the last of those cards was decided."""
    at = select(func.max(Merge.decided_at)).where(Merge.id.in_(decided)).scalar_subquery()
    wrote = select(Message.id).where(
        Message.conversation_id == cid, Message.role == "user", Message.created_at > at
    )
    return session.scalar(wrote.limit(1)) is not None


def _waited(merge: Merge, run: Run) -> bool:
    """Whether the card stood there as the answer `run` ended - and did not come back by Undo, after
    it had been put in once."""
    there = run.ended_at is not None and merge.created_at <= run.ended_at
    return there and not (merge.branch or {}).get("taken_out")


def _listed(whose: list[str]) -> str:
    """As a sentence has them: Coder's, Coder 2's and Tester's."""
    return " and ".join(part for part in (", ".join(whose[:-1]), *whose[-1:]) if part)


def back_at(reading: dict, model: str | None) -> datetime | None:
    """When a plan at its limit is back, by its reading; None: it has room, or does not say."""
    if not at_limit(reading, model):
        return None
    full = [w["resets_at"] for w in reading["windows"] if (w["used_percent"] or 0) >= 100]
    return max(full) if full and all(full) else None


def in_time(resets: datetime | None) -> datetime | None:
    """A time near enough to wait for, as UTC; else None."""
    if resets is not None and resets.tzinfo is None:
        resets = resets.replace(tzinfo=UTC)  # (as the database gives it back)
    return resets if resets is not None and now() < resets <= now() + MOST else None


def cut_at_limit(session: Session, cid: str) -> tuple[Run, Agent] | None:
    """The chat's newest turn and its Orchestrator, where its plan's limit cut short an answer to
    the user (`chain_of`): no plan's own, which is no work yet, nor one whose plan waits."""
    newest = select(Run).where(Run.conversation_id == cid)
    newest = newest.order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
    run = session.scalar(newest.limit(1))
    if run is None or run.status != "failed" or run.plan_turn or run.task_id or run.unattended:
        return None
    head = session.get_one(Run, chain_of(session, run.id)[0])
    if not (head.by_user or head.users_click) or (run.plan or {}).get("status") == "proposed":
        return None
    lead = session.scalar(
        select(Agent).where(
            Agent.run_id == run.id, Agent.depth == 0, Agent.failure.in_(ACCOUNT_LIMITS)
        )
    )
    return (run, lead) if lead is not None else None


def paid_by_use(provider: Provider) -> bool:
    """Whether what it writes is, or may be, paid for one by one: an API key that is no plan, or a
    CLI on a model server elsewhere (how that one is paid for is not known)."""
    return per_token(provider) or (on_server(provider) and not is_local(provider.base_url))


def provider_of(session: Session, agent: Agent) -> Provider | None:
    """The provider an agent ran on (its record has the name, which a rename takes along)."""
    return session.scalar(select(Provider).where(Provider.name == agent.provider_name))


def lead_now(session: Session, conversation: Conversation) -> Would | None:
    """Where the chat's Orchestrator would run now; None: nowhere."""
    lead = session.scalar(select(Role).where(Role.name == LEAD))
    try:
        return would_run(session, lead, conversation, tools=lead.tools) if lead else None
    except Exception:  # (no provider is set up)
        return None


class PlanWaitMixin:
    """`AgentRunner`'s part for what waits for the Orchestrator's plan."""

    def _plan_wait_init(self: "AgentRunner") -> None:
        self._limit_waits: dict[str, Wait] = {}  # by chat
        # The answers started after a limit, by the wait or the user's press, or by their putting
        # work in -> what each is told of why (`LIMIT_OVER`, `WORK_PUT_IN`); None: a report woke
        # it, and it is told so as ever.
        self._after_limit: dict[str, str | None] = {}
        # By chat, the cards the user decided that nothing came of yet (`look_at_decided`).
        self._decided: dict[str, set[str]] = {}

    def plan_wait(self: "AgentRunner", cid: str) -> dict | None:
        """The chat's wait as the page shows it; None: none stands."""
        wait = self._limit_waits.get(cid)
        if wait is None or wait.resets is None:
            return None
        with self._factory() as session:
            plan = session.get(Provider, wait.provider_id)
        name = shown_name(plan.name) if plan else "The model"
        at = (wait.resets + AFTER).isoformat()
        return {"run_id": wait.run_id, "plan": name, "at": at, "cut": wait.cut}

    def stays_up(self: "AgentRunner") -> bool:
        """Whether the computer is to stay awake (`app.awake`): something is at work, or goes on by
        itself once its plan is back - a day at most (`MOST`)."""
        return self.busy() or any(wait.resets for wait in self._limit_waits.values())

    def _set_wait(self: "AgentRunner", cid: str, wait: Wait | None) -> None:
        had = self.plan_wait(cid)
        self._limit_waits.pop(cid, None)
        if wait is not None:
            self._limit_waits[cid] = wait
        if (stands := self.plan_wait(cid)) != had:
            self.bus.emit(cid, None, "plan_wait.updated", {"plan_wait": stands})
            if stands is None:
                self._let_go_secrets()

    def cancel_wait(self: "AgentRunner", cid: str) -> None:
        """The user's Cancel: nothing of the chat starts by itself for the plan. Reports come to the
        answer to their next message."""
        if (wait := self._limit_waits.get(cid)) is not None:
            self._set_wait(cid, replace(wait, resets=None))
            self._wake_due = {one for one in self._wake_due if one[0] != cid}

    def _wait_for_plan(self: "AgentRunner", cid: str, run_id: str) -> None:
        """An answer failed (`_finish`): where its plan's limit cut it short and is over within
        `MOST`, it waits for that. Not one started after a limit itself that did nothing since."""
        with self._factory() as session:
            cut = cut_at_limit(session, cid)
            if cut is None or cut[0].id != run_id or cut[1].failure != "rate_limited":
                return
            did = session.scalar(select(ToolCall.id).where(ToolCall.run_id == run_id).limit(1))
            if did is None and run_id in self._after_limit:
                return
            provider, resets = provider_of(session, cut[1]), in_time(cut[1].failure_resets_at)
            conversation = session.get_one(Conversation, cid)
            if (
                provider is None
                or resets is None
                or self._lead_wakes(session, conversation) is None
            ):
                return
            wait = Wait(run_id, provider.id, True, resets)
            if self._stands(session, cid, wait):
                self._set_wait(cid, wait)

    def wait_again(self: "AgentRunner", cid: str) -> bool:
        """The user's "Go on" while the plan is still full: it waits again. Whether it does."""
        with self._factory() as session:
            cut, conversation = cut_at_limit(session, cid), session.get_one(Conversation, cid)
            would = lead_now(session, conversation) if cut else None
            if cut is None or would is None:
                return False
            reading = self.providers.limits.last(would.provider)
            resets = in_time(back_at(reading, would.model_id))
            wait = Wait(cut[0].id, would.provider.id, True, resets)
            if resets is None or not self._stands(session, cid, wait):
                return False
        self._set_wait(cid, wait)
        return True

    def _reports_wait(self: "AgentRunner", session: Session, conversation: Conversation, run_id):
        """Reports that wake no answer as the plan is full (`_wake`) wait for it. Whether something
        of the chat does: not after the user's Cancel, nor where no time near enough is known."""
        cid = conversation.id
        if (stands := self._limit_waits.get(cid)) is None:
            would = lead_now(session, conversation)
            if would is None:
                return False
            reading = self.providers.limits.last(would.provider)
            resets = in_time(back_at(reading, would.model_id))
            if resets is None:
                return False
            stands = Wait(run_id, would.provider.id, False, resets)
            self._set_wait(cid, stands)
        return stands.resets is not None

    def _met_limit(self: "AgentRunner", cid: str, provider: Provider) -> bool:
        """Whether the chat waits for this provider's plan: it refused, whatever was read of it."""
        wait = self._limit_waits.get(cid)
        if wait is None or wait.resets is None or wait.provider_id != provider.id:
            return False
        return now() < wait.resets

    def _stands(self: "AgentRunner", session: Session, cid: str, wait: Wait) -> bool:
        """Whether a wait still has something to start: the chat there and not put away, Stop
        everything not holding, and its Orchestrator on that same plan, not one paid for by use."""
        conversation, plan = session.get(Conversation, cid), session.get(Provider, wait.provider_id)
        if self._closing or conversation is None or plan is None or backlog.held(session):
            return False
        would = lead_now(session, conversation)
        same = would is not None and account(would.provider) == account(plan)
        return same and not paid_by_use(plan) and conversation.archived_at is None

    def check_waits(self: "AgentRunner") -> None:
        """The waits that no longer stand end (a chat put away, its model changed, Stop
        everything)."""
        for cid, wait in list(self._limit_waits.items()):
            with self._factory() as session:
                if self._stands(session, cid, wait):
                    continue
                there = session.get(Conversation, cid) is not None
            if there:
                self._set_wait(cid, None)
            else:
                self._limit_waits.pop(cid)

    async def watch_plans(self: "AgentRunner") -> None:
        """Look at the waits again and again until cancelled."""
        while True:
            await asyncio.sleep(LOOK_SECONDS)
            await self.look_at_waits()

    async def look_at_waits(self: "AgentRunner") -> None:
        """What waits for a plan that is back by now goes on - not one back long ago, as this
        computer slept: what the user wanted may have changed (`MOST`)."""
        self.check_waits()
        for cid, wait in list(self._limit_waits.items()):
            try:
                if wait.resets is None or now() < wait.resets + AFTER:
                    continue
                if now() > wait.resets + MOST:
                    self._set_wait(cid, None)
                else:
                    await self._plan_due(cid, wait)
            except Exception:
                log.exception("chat %s: what waits for its plan was not looked at", cid)

    async def _plan_due(self: "AgentRunner", cid: str, wait: Wait) -> None:
        """The plan is asked again, no model called: still full, its new time is waited for; with
        room - or no answer: one try - the work goes on. Never on the account's credits: with some,
        a plan that does not answer is not tried."""
        limits = self.providers.limits
        with self._factory() as session:
            plan = session.get_one(Provider, wait.provider_id)
        had = limits.last(plan).get("read_at")
        if (reading := limits.refresh(plan, now=True)) is not None:
            await asyncio.wait({reading})
        if self._limit_waits.get(cid) is not wait:
            return  # (the user wrote, or said Cancel, meanwhile)
        with self._factory() as session:
            if not self._stands(session, cid, wait):
                return self._set_wait(cid, None)
            would = lead_now(session, session.get_one(Conversation, cid))
        model, told = would.model_id if would else None, limits.last(plan)
        if told.get("read_at") == had:
            credits = told.get("credits") or {}
            if credits.get("has_credits") or credits.get("unlimited"):
                return self._set_wait(cid, None)
        elif at_limit(told, model):
            resets = in_time(back_at(told, model))
            return self._set_wait(cid, replace(wait, resets=resets) if resets else None)
        said = IS_BACK.format(name=shown_name(plan.name))
        if wait.cut:
            if why := self.goes_on(cid, said, LIMIT_OVER["back"]):
                self._koloni_line(cid, wait.run_id, NOT_GONE_ON.format(why=why))
            return self._set_wait(
                cid, None
            )  # (after: what it kept of its chain's secrets is given)
        self._set_wait(cid, None)
        self.wake_held(cid)
        with self._factory() as session:
            woken = select(Run.id).where(Run.conversation_id == cid, Run.woken)
            started = session.scalar(woken.where(Run.status == "running").limit(1))
        if started:
            self._after_limit[started] = None
            self._koloni_line(cid, started, said)
        return None

    def goes_on(self: "AgentRunner", cid: str, said: str, told: str) -> str | None:
        """The work its plan's limit cut short goes on in a new answer, KOLONİ's line `said` over
        it. None: it was started; "": nothing to go on with, or it may not now; else what it is
        over (`_wake_bound`)."""
        with self._factory() as session:
            cut, conversation = cut_at_limit(session, cid), session.get_one(Conversation, cid)
            if cut is None or self._closing or conversation.archived_at is not None:
                return ""
            if self._lead_wakes(session, conversation) is None:
                return ""
            if why := self._wake_bound(session, conversation, cut[0].id):
                return why
            started, payload = self._woken_run(session, cut[0])
        self._after_limit[started] = told
        self._begin_woken(cid, started, payload, said)
        return None

    def steps_after(
        self: "AgentRunner", session: Session, cid: str, card: Merge | None = None
    ) -> StepsAfter | None:
        """What goes on once the user puts `card`'s work in, a waiting one of its request - or, with
        none, now that they decided on cards (`_decided`): the request whose list of steps is the
        chat's newest, where steps of it are left; or one with no list, where no later request
        showed one or left a card, and work stood on its card as its last answer ended (`_waited`).
        None: nothing does - something of the chat is at work or a plan waits for the user's word,
        the chat is put away or Stop everything holds; the request's last answer did not end well,
        or the user stopped some of its work that waited."""
        conversation = session.get_one(Conversation, cid)
        held = self._closing or conversation.archived_at is not None or backlog.held(session)
        if held or _at_work(session, cid) or plan_waits(session, cid):
            return None
        answers, steps = self._request_decided(session, cid, card)
        if not answers:
            return None
        head = session.get_one(Run, answers[0])
        ended = select(Run).where(Run.id.in_(answers), Run.started_at.is_not(None))
        ended = ended.order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
        run = session.scalar(ended.limit(1))
        if run is None or run.status != "completed" or run.plan or run.plan_turn or run.task_id:
            return None
        if not (head.by_user or head.users_click):
            return None
        if steps and all(one["status"] in plan_list.OVER for one in steps):
            return None
        if not steps and card is not None and not _waited(card, run):
            return None
        decided = self._decided_since(session, cid, answers, run, bool(steps))
        if decided is None:
            return None
        if (why := self._lead_wakes(session, conversation)) is None:
            return None
        others = session.scalar(
            select(func.count(Merge.id)).where(
                Merge.run_id.in_(answers),
                Merge.id != (card.id if card is not None else ""),
                Merge.status == "interrupted",
                Merge.kept_in.is_not(None),
            )
        )
        why = why or self._wake_bound(session, conversation, run.id)
        return StepsAfter(run, bool(steps), others or 0, *decided, why)

    def _request_decided(
        self: "AgentRunner", session: Session, cid: str, card: Merge | None
    ) -> tuple[list[str], list[dict]]:
        """The answers of the request of `card`, or of those decided on (`_decided`), and its list
        of steps (one is none, as on the page): the chat's newest list, or [] - then only of the
        chat's newest request that showed one or left a card. ([], []): neither."""
        of = select(Merge.run_id).where(Merge.id.in_(self._decided.get(cid, ())))
        cards = {card.run_id} if card is not None else set(session.scalars(of))
        shown = select(ToolCall.run_id).join(Agent, Agent.id == ToolCall.agent_id)
        shown = shown.where(
            Agent.depth == 0, ToolCall.name == "update_plan", ToolCall.status == "succeeded"
        )
        runs = select(Run.id).where(Run.conversation_id == cid)
        runs = runs.order_by(Run.created_at.desc(), literal_column("runs.rowid").desc()).limit(1)
        left = or_(Run.id.in_(shown), Run.id.in_(select(Merge.run_id)))
        for newest, listed in ((Run.id.in_(shown), True), (left, False)):
            last = session.scalar(runs.where(newest))
            answers = request_of(session, last) if last else []
            if cards.isdisjoint(answers):
                continue
            steps, _points, _approved = self._list_so_far(session, answers)
            if (len(steps) > 1) is listed:
                return answers, steps if listed else []
        return [], []

    def _decided_since(
        self: "AgentRunner",
        session: Session,
        cid: str,
        answers: list[str],
        run: Run,
        listed: bool,
    ) -> tuple[list[str], list[str]] | None:
        """Whose work of that request the user put in, and whose they threw away, oldest first:
        since its last answer `run` ended, or while the chat was at work (`_decided`); with no
        list (`listed`) only what `_waited`. None: with none thrown away, where they stopped an
        agent of it since, or one whose card this is."""
        rows = session.execute(
            select(Merge, Agent)
            .join(Agent, Agent.id == Merge.agent_id)
            .where(
                Merge.run_id.in_(answers),
                or_(
                    Merge.status == "interrupted",
                    Merge.decided_at >= run.ended_at,
                    Merge.id.in_(self._decided.get(cid, ())),
                ),
            )
            .order_by(Merge.decided_at, literal_column("merges.rowid"))
        ).all()
        put, thrown, by_user = [], [], False
        for merge, agent in rows:
            if not listed and not _waited(merge, run):
                continue
            whose = f"{title_of(agent.name or agent.role_name)}'s"
            if merge.status == "rejected":
                thrown.append(whose)
                continue
            by_user = by_user or bool((merge.branch or {}).get("by_user"))
            sent = (merge.commit or {}).get("state") == "pull_request"  # (not in the project)
            by_lead = (merge.taken or {}).get("by") == "orchestrator"
            if merge.status == "applied" and not (sent or by_lead):
                put.append(whose)
        stopped = select(Agent.id).where(
            Agent.run_id.in_(answers), Agent.status == "cancelled", Agent.ended_at >= run.ended_at
        )
        if not thrown and (by_user or session.scalar(stopped.limit(1))):
            return None
        return list(dict.fromkeys(put)), list(dict.fromkeys(thrown))

    def card_decided(self: "AgentRunner", merge_id: str) -> None:
        """The user put a card's work in, or threw it away; a pull request of it starts nothing.
        Where the Orchestrator asks them about that work meanwhile, it is told in that answer
        (`decided_while_asked`), so none starts for it later. Never fails the click."""
        try:
            with self._factory() as session:
                merge = session.get_one(Merge, merge_id)
                if (merge.commit or {}).get("state") == "pull_request":
                    return
                if self.decided_while_asked(session, merge):
                    return
                cid = session.get_one(Run, merge.run_id).conversation_id
            self._decided.setdefault(cid, set()).add(merge_id)
            self.look_at_decided(cid)
        except Exception:
            log.exception("merge %s: the rest did not go on", merge_id)

    def look_at_decided(self: "AgentRunner", cid: str) -> None:
        """What waited for work the user put in goes on in a new answer (`steps_after`):
        once nothing of the chat is at work - looked at again as each answer ends, and the last
        agent that outlived one - and no other card of the request waits, so that several in a row
        start one. Not where they wrote after it: that answer had their newest word. Where they
        threw some of it away, or over what bounds it (`_wake_bound`), the chat says so."""
        if cid not in self._decided:
            return
        with self._factory() as session:
            if _at_work(session, cid):
                return
            after = self.steps_after(session, cid)
            if after is not None and after.others:
                return  # (till the last of them is decided)
            decided = self._decided.pop(cid)
            if after is None or _wrote_since(session, cid, decided):
                return
            if not (after.put or after.thrown):
                return
            last = after.run.id
            stays = after.thrown or after.why
            started, payload = (None, None) if stays else self._woken_run(session, after.run)
        if started is None:
            thrown = THROWN_AWAY.format(whose=_listed(after.thrown))
            said = thrown if after.thrown else NOT_GONE_ON.format(why=after.why)
            self._koloni_line(cid, last, said)
            return
        whose = _listed(after.put)
        told, said = WORK_PUT_IN, PUT_IN
        if not after.listed:
            told, said = WORK_PUT_IN_ALONE, PUT_IN_ALONE
        self._after_limit[started] = told.format(whose=whose)
        self._begin_woken(cid, started, payload, said.format(whose=whose))
