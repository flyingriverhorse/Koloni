"""An answer that its Orchestrator's own plan cut short goes on by itself when the plan is back -
`PlanWaitMixin`, part of `LivingMixin`. Reports that woke none for the same reason wait for it too.

One wait a chat, in memory alone: closed, KOLONİ forgets it, and nothing starts by itself after.
The wall clock is looked at every `LOOK_SECONDS`, not one long timer: this computer may sleep. What
it starts is a woken answer (`Run.woken`, of the cut one's chain), within the bounds of one a report
wakes (`LivingMixin._wake_bound`); so is the one the user's "Go on" starts (`app.api.go_on`): a
press, no words of theirs, so no leave for anything."""

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select
from sqlalchemy.orm import Session

from app.agent.chain import chain_of
from app.config import is_local
from app.db.models import Agent, Conversation, Provider, Role, Run, ToolCall, now
from app.llm.limits import ACCOUNT_LIMITS, account, at_limit, on_server
from app.llm.providers import per_token
from app.teams.roles import LEAD, shown_name
from app.teams.team import Would, would_run
from app.todo import backlog
from app.told.orchestrator import LIMIT_OVER

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger(__name__)

LOOK_SECONDS = 60.0
AFTER = timedelta(minutes=1)  # past the time the plan gave: a CLI may say the old one that long
MOST = timedelta(hours=24)  # a plan back later than this is not waited for
# KOLONİ's line over such an answer (frontend `MessageList.UNFOLDED`).
IS_BACK = "{name}'s plan is back, so the work goes on."
NOT_GONE_ON = "The work did not go on by itself: it is over {why}."


@dataclass(frozen=True)
class Wait:
    """`run_id`: the answer cut short (`cut`), or the one reports wait for. `resets`: when the plan
    is back; None: the user said Cancel, which holds until an answer starts."""

    run_id: str
    provider_id: str
    cut: bool
    resets: datetime | None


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
        # The answers started after a limit, by the wait or the user's press -> what each is told
        # of why (`LIMIT_OVER`); None: a report woke it, and it is told so as ever.
        self._after_limit: dict[str, str | None] = {}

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
