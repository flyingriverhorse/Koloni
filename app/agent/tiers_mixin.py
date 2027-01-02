"""Providers, tiers and tokens: the tokens and model a step reports (`_count_tokens`, `_ran_on`),
whether a provider may still run an agent, why a model failed as its opener is told, the advice
of one tier up, and the desktop notices of the monthly budget and of a card that waits -
`TiersMixin`."""

import asyncio
import contextlib
import re
from dataclasses import replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import memory as kept
from app.agent.cards import _in_its_chat, _then
from app.agent.ctx import Ctx
from app.agent.model_gate import on_list, reported_off
from app.agent.words import MAX_WHY
from app.api.usage import month_spend, over_month, past_its_limit
from app.db.models import Agent, Conversation, Message, Project, Provider, Run
from app.db.settings_models import app_settings
from app.llm import not_on_plan, plan_fresh
from app.llm.limits import ACCOUNT_LIMITS, another_account, classify, has_room
from app.llm.model_client import ModelClient, ModelUnavailable, NotInstalled, OwnStop
from app.llm.plan_left import plans_left
from app.llm.providers import (
    TIERS,
    NotListed,
    allowed,
    is_on,
    list_providers,
    mode_of,
    own_request,
    window_said,
)
from app.shapes.serialize import agent_out, run_out
from app.teams.roles import find_role, shown_name, title_of
from app.teams.team import (
    Entry,
    closed_to_agents,
    guide,
    nth_choice,
    place_of,
    quoted,
    tier_for,
    tier_of,
    tier_range,
    would_run,
)
from app.told.orchestrator import AS_THESE, NOT_THIS_NOTES
from app.toolbox import web

if TYPE_CHECKING:
    from app.agent import AgentRunner

# Cards that start to wait within this of the first are one desktop notice.
WAITS_SECONDS = 2.0

# Copilot refusing a model - as not on the account, or at a routing.
COPILOT_REFUSED = re.compile(
    r"from --model flag is not available|Copilot can't use \S+ on your account"
    r"|Copilot refused \S+ at "
)
# On its record, beside its level (`Agent.effort_note`): why Copilot's auto - or its fusion, the
# model it was `asked` for - picked its model. The chat reads it back (modelName.ts `pickedWhy`).
AUTO_PICKED = "Copilot's {asked} picked {model}: “{why}”"
# ...which the next pick's replaces, the rest of the note kept: one, the latest, on record.
AUTO_PICKED_SAID = re.compile(r" ?Copilot's (?:auto|fusion) picked [^“]*: “[^”]*”")

# A sub-agent whose provider failed before its first word was opened once more on the next
# model in the user's order - said to its opener, and kept on its record.
MOVED_ON = "{name} moved from {old} to {new}, {where}: {why}."
# ...and one whose account does not have the model (`not_on_plan`), as often as that is said.
NOT_HAD = "Not on this account's plan: {old}. Now {new}, {where}."

# What the opener of a sub-agent that could not finish is told after that, where a model one
# tier above the one it ran on may be picked for its role. Advice: nothing is switched.
ONE_TIER_UP = "One tier up: {provider} · {model} ({tier}) - name it if you give the job again."
# ...and of one whose account has no model of its tier left to go to: KOLONİ takes none of another.
# {of}: "its tier", or the provider the user named.
NONE_LEFT = (
    "No other model of {of} could take it over: choose another model of your list for this job."
)
# ...and of one on the model or the provider the user named in the chat: never moved off it.
USERS_WORD = "The user named this {what}, so KOLONİ moved it to no other: tell them so."


def _unpicked(note: str | None) -> str | None:
    """An agent's note without the reason Copilot gave for its model (`AUTO_PICKED_SAID`), for a
    model it was not given for; None where nothing is left."""
    return AUTO_PICKED_SAID.sub("", note or "").strip() or None


def _with_last(had: str, note: str) -> str:
    """An agent's reason and its latest move (`_then`): too long, what is between is shortened -
    where it runs now is never cut off."""
    if len(said := _then(had, note)) <= MAX_WHY:
        return said
    return f"{had[: max(0, MAX_WHY - len(note) - 2)].rstrip()}… {note}"[:MAX_WHY]


class TiersMixin:
    """The part of the agent runner for providers, tiers and tokens: a step's usage and model,
    whether a provider may still run an agent, and the advice when a model failed."""

    def _on(
        self: "AgentRunner", session, ctx: Ctx, entry: Entry, model: str
    ) -> tuple[Ctx, str | None]:
        """An agent as it stands on another provider and model of the team guide, and
        how that provider runs (a CLI's mode)."""
        provider = session.get_one(Provider, entry.provider_id)
        return replace(
            ctx,
            model=self.providers.client(provider, model),
            provider=provider.name,
            provider_id=provider.id,
            model_name=model,
            context_window=window_said(provider, model),
        ), mode_of(provider)

    def _has_room(self: "AgentRunner", session, provider: Provider, project: Project) -> bool:
        """Whether KOLONİ may spend a request on `provider` for the project now: under the month's
        budget (KOLONİ's) and the provider's own limit, and its plan not known to be used up."""
        return (
            not (over_month(session) or past_its_limit(session, provider))
            and has_room(
                session, provider, self.providers.limits.last(provider), never_ran_is_room=True
            )
            is not None
        )

    def _own_request(self: "AgentRunner", ctx: Ctx, asking: Ctx, mode: str | None, answer) -> None:
        """A request KOLONİ made of a model itself goes on record: on a record of its own, under the
        provider and model it went to - not on the Orchestrator's, which may run somewhere else.
        `answer`: what came back, with what it spent; None where it was sent and not heard out
        (Stop, a failure), which is recorded as a model step that ends that way is: what it spent is
        not known."""
        with self._factory() as session:
            # Under the provider's name now: one renamed while this run went on keeps its record
            # (the record goes by the name, which a rename takes along).
            now_named = session.get(Provider, asking.provider_id) if asking.provider_id else None
            own_request(
                session,
                now_named.name if now_named else asking.provider,
                mode,
                asking.model_name,
                answer,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
            )
            session.commit()

    async def _tell_budget(self: "AgentRunner", cid: str) -> None:
        """At 80% of KOLONİ's monthly budget the desktop is told so, once a month, where the user
        has desktop notifications on (`notify_desktop`). Called at the end of every turn, a plain
        chat's (no folder) too. Never fails the turn."""
        with contextlib.suppress(Exception):
            month = datetime.now(UTC).astimezone().strftime("%Y-%m")
            with self._factory() as session:
                own = app_settings(session)
                if not own.notify_desktop or own.monthly_budget is None or own.budget_told == month:
                    return
                spend = month_spend(session)
                if not spend["warn"]:
                    return
                # Told before it is shown: a failed toast loses this month's notice, and two
                # conversations ending together may both show it - rare, and only a notice.
                own.budget_told = month
                session.commit()
            # What is left, in the words of the top bar (usage/budgetText.ts `budgetWarning`).
            left = 100 - int(spend["share"] * 100 + 1e-9)  # (0.29 * 100 is 28.999999999999996)
            least, most = ("at least ", "at most ") if spend["at_least"] else ("", "")
            said = (
                f"is {least}{-left}% over its monthly budget"
                if left < 0
                else f"has {most}{left}% of its monthly budget left"
            )
            await web.show("KOLONİ", f"KOLONİ {said}")

    def _tell_waits(self: "AgentRunner", ctx: Ctx, asked: asyncio.Future) -> None:
        """A card or a question that starts to wait for the user (`_users_word`) shows one desktop
        notice where they are on in Settings (`notify_desktop`) - those that start within
        `WAITS_SECONDS` of the first as one, none for what was answered meanwhile (by the user, or
        by the Orchestrator for them). Never fails the turn.
        shortcut: it says who waits, not on what - a command or a question is an agent's words and
        may hold a secret; add each card's own KOLONİ-written title if users ask for it."""
        with contextlib.suppress(Exception):
            waiting = self._users_awaited.get(ctx.cid)
            if waiting is None:
                with self._factory() as session:
                    project = self._project(session, ctx.cid)
                    if not app_settings(session).notify_desktop:
                        return
                    title = f"KOLONİ — {project.name}" if project else "KOLONİ"
                later = self.call_later or asyncio.get_running_loop().call_later
                later(WAITS_SECONDS, self._show_waits, ctx.cid, title)
                waiting = self._users_awaited[ctx.cid] = []
            if any(asked is one for *_told, one in waiting):
                return  # (told again by the Orchestrator that gave it up before its notice)
            question = any(asked is one for one in self._answers.values())
            who = ctx.name if ctx.depth and ctx.name else title_of(ctx.role)
            waiting.append((who, question, asked))

    def _show_waits(self: "AgentRunner", cid: str, title: str) -> None:
        """Show the one desktop notice for the cards and questions of chat `cid` that still wait
        once `WAITS_SECONDS` are over: nothing where all were answered (or taken by the
        Orchestrator), where someone is looking at the chat, or where the six notices a minute of
        the chat are spent (`_toasts`). It says that N cards wait, or who asks a question or waits.
        """
        still = [
            (who, question)
            for who, question, asked in self._users_awaited.pop(cid, [])
            if not asked.done()
        ]
        if not still or self.bus.looking(cid) or not self._toasts.take(cid):
            return  # (herdr's rule: told only where nobody looks at the chat)
        (who, question), *more = still
        said = (
            f"{len(still)} cards wait for you"
            if more
            else f"{who} asks you a question"
            if question
            else f"{who} waits for you"
        )

        async def show() -> None:
            with contextlib.suppress(Exception):
                await web.show(title, said)

        self._telling.add(task := asyncio.ensure_future(show()))
        task.add_done_callback(self._telling.discard)

    def _keep_fill(self: "AgentRunner", ctx: Ctx, context: dict | None) -> None:
        """How full its CLI last said its context is, and of what window, kept on its record as it
        ends (`_end_live`). Apart from `context_window`, which KOLONİ compacts against. Nothing
        where it said none."""
        if context:
            with contextlib.suppress(Exception):  # (told only: it never breaks an agent's end)
                self._set_agent(
                    ctx.cid,
                    ctx.agent_id,
                    cli_context_used=context["used"],
                    cli_context_window=context["window"],
                )

    def _count_tokens(
        self: "AgentRunner",
        ctx: Ctx,
        sent: int | None,
        made: int | None,
        step: bool = True,
        read: int | None = None,
        written: int | None = None,
        nano_aiu: int | None = None,
        premium: float | None = None,
        list_cost: float | None = None,
    ) -> None:
        """Add a model's reported usage to the agent, and to the run for the Orchestrator. Not a
        `step` of the agent's own (a web search the API made for it): what that sent is spent, but
        it is not the size of the agent's conversation. `read`, `written`: what of `sent` the
        provider says came from its cache and went into it. `nano_aiu`, `premium`: Copilot's own
        units, and `list_cost`, what Claude Code says it cost at list prices (in no budget): added
        to the agent's. A speech in a discussion counts against that discussion's budget too."""
        if ctx.discussion in self._spent_in:
            # A speech: what it reports is held against the discussion's budget too.
            self._spent_in[ctx.discussion] += (sent or 0) + (made or 0)
        with self._factory() as session:
            agent = session.get_one(Agent, ctx.agent_id)
            holders = [agent, session.get_one(Run, ctx.run_id)] if ctx.depth == 0 else [agent]
            # What was spent: every step's, added up - a step is paid for whole.
            for name, more in (
                ("input_tokens_total", sent),
                ("cache_read_tokens", read),
                ("cache_write_tokens", written),
                ("nano_aiu", nano_aiu),
                ("premium_requests", premium),
                ("list_cost", list_cost),
            ):
                if more is not None:
                    setattr(agent, name, (getattr(agent, name) or 0) + more)
            for holder in holders:
                if sent is not None and step:
                    # Each step resends the whole history, so the latest prompt size is
                    # the conversation's size; summing would count earlier turns again.
                    holder.input_tokens = sent
                if made is not None:
                    holder.output_tokens = (holder.output_tokens or 0) + made
            session.commit()
            agent_payload = agent_out(agent)
            run_payload = run_out(session.get_one(Run, ctx.run_id))
        self.bus.emit(ctx.cid, ctx.run_id, "agent.updated", agent_payload)
        if ctx.depth == 0:
            self.bus.emit(ctx.cid, ctx.run_id, "run.updated", run_payload)

    def _ran_on(self: "AgentRunner", ctx: Ctx, model: str | None, why: str | None = None) -> None:
        """Put the model a CLI says it used on record: that, not the name it was asked for or the
        one in its settings, is what ran - in a turn taken on a message too. A model Copilot's auto
        or fusion picked is marked so (`model_from` "auto" or "fusion", the model its client was
        asked for: an agent going on from it asks for that again, `_ran_on_before`, `_ctx_after`),
        with `why` it picked it. Nothing where `model` is empty; nothing new is told where it is on
        record already."""
        if not model:
            return
        # (Copilot's level_named: its client was built for auto or fusion, `level_in_name`.)
        copilot = getattr(ctx.model, "level_named", False) and (
            getattr(ctx.model, "command", "") == "copilot"
        )
        asked = getattr(ctx.model, "_model", None) if copilot else None
        picked = asked if asked in ("auto", "fusion") and model != asked else None
        with self._factory() as session:
            agent = session.get_one(Agent, ctx.agent_id)
            known = agent.model_id == model and agent.model_from == picked
            note = agent.effort_note
            # (Asked for one model, it says it ran on one off the list: said on its row.)
            off = (
                None
                if picked
                else reported_off(
                    session.get(Provider, ctx.provider_id or ""), ctx.model_name, model
                )
            )
        self._reported.add(ctx.agent_id)
        if picked and why:  # (the CLI's words: one line each, cut, and no closing quote of ours)
            said = AUTO_PICKED.format(
                asked=picked,
                model=kept.one_line(model)[:200],
                why=kept.one_line(str(why)).replace("”", '"')[:MAX_WHY],  # pyrefly: ignore[unnecessary-type-conversion]  # (a CLI's word)
            )
            others = _unpicked(note) or ""
            if f"{others} {said}".strip() != note:
                self._set_agent(ctx.cid, ctx.agent_id, effort_note=f"{others} {said}".strip())
        elif not known and note and AUTO_PICKED_SAID.search(note):
            # Another model, said with no reason of its own: the reason for the one before goes.
            self._set_agent(ctx.cid, ctx.agent_id, effort_note=_unpicked(note))
        if known:
            return  # said again at every step: nothing new to tell anyone
        fresh = off and off not in (note or "")
        told = {"effort_note": f"{_unpicked(note) or ''} {off}".strip()} if fresh else {}
        self._set_agent(ctx.cid, ctx.agent_id, model_id=model, model_from=picked, **told)
        if ctx.depth == 0:
            self._update_run(ctx.run_id, ctx.cid, model_id=model)

    def _still_allowed(self: "AgentRunner", ctx: Ctx) -> None:
        """Before an agent takes a turn - its first, or one on a message - refuse what it may not
        do: its provider may have been told since to run only the models listed for it
        (NotListed)."""
        if ctx.provider_id is None:
            return
        with self._factory() as session:
            provider = session.get(Provider, ctx.provider_id)
            if provider is not None:
                allowed(provider, ctx.model_name, tries=not ctx.depth)

    @staticmethod
    def _model_of(ctx: Ctx) -> ModelClient:
        """The model client of `ctx`; OwnStop where no model provider is set up."""
        if ctx.model is None:
            raise OwnStop("no model provider is set up")
        return ctx.model

    def _why(self: "AgentRunner", ctx: Ctx, exc: ModelUnavailable) -> str:
        """What a model's failure says, with its class kept for the agent's record: only from what
        the provider's side said. (A stop that is KOLONİ's own - a rule of its own, a setting of the
        user's, a CLI that cannot be started as this machine is set up - is not the provider's
        failure: no class, and so no advice; one not installed (`NotInstalled`) has its own.) A
        model the CLI refused as not on the account is switched off (`_refused`), and the agent may
        move to its tier's next (`_moved_on`), as on any failure of the provider."""
        own = isinstance(exc, OwnStop) and not isinstance(exc, NotInstalled)
        refused = self._refused(ctx, exc)
        if refused or not own:
            with self._factory() as session:
                provider = session.get(Provider, ctx.provider_id) if ctx.provider_id else None
                failure, resets = self.providers.limits.why(provider, exc)
                self._failed[ctx.agent_id] = (str(exc), failure, resets, refused)
        # A model it may not run with is a setting: whose, so the user knows where to look - its
        # role as the screen names it (the Lead's is the Orchestrator).
        return f"{title_of(ctx.role)}: {exc}" if isinstance(exc, NotListed) else str(exc)

    async def _plan_met(self: "AgentRunner", ctx: Ctx, exc: Exception) -> None:
        """A model's failure, before what it says is kept (`_why`): at its plan's limit, the plan is
        read again first (`plan_fresh.met`) - no model is called."""
        if not isinstance(exc, ModelUnavailable) or isinstance(exc, OwnStop):
            return
        if classify(exc)[0] in ACCOUNT_LIMITS:
            with self._factory() as session:
                provider = session.get(Provider, ctx.provider_id or "")
            if provider is not None:
                await plan_fresh.met(self.providers.limits, provider)

    def _plans_told(self: "AgentRunner", session: Session, ctx: Ctx) -> str:
        """What is left of the plans an Orchestrator's sub-agents may run on, as it stood at its
        answer's first step: the same at every step. It goes after the user's message, not in the
        instructions: there, changed at every answer, it would cost the prompt cache each time."""
        if ctx.depth or ctx.in_turn:
            return ""
        told = self._plans_left.get(ctx.run_id)
        if told is None:
            providers = list_providers(session)
            offered = {entry.provider_id for entry in guide(providers)}
            left = plans_left(session, [p for p in providers if p.id in offered])
            left += self._in_language(session, ctx) if left else ""
            told = self._plans_left[ctx.run_id] = f"\n\n(KOLONİ: {left})" if left else ""
        return told

    def _in_language(self: "AgentRunner", session: Session, ctx: Ctx) -> str:
        """`NOT_THIS_NOTES` with the language of "Answer in", else with the user's own first words
        of the turn, what they pasted left out; "" where they wrote none, or too few to tell by."""
        if not (language := kept.answer_in(session)):
            own = select(Message.typed, Message.pasted).where(
                Message.run_id == ctx.run_id, Message.typed.is_not(None)
            )
            typed, pasted = session.execute(own.limit(1)).first() or ("", None)
            typed = cast(str, typed)  # (the query leaves NULL out)
            for start, end in reversed(pasted or ()):
                typed = f"{typed[:start]} {typed[end:]}"
            words = " ".join(typed.split())
            if words.count(" ") < 2:
                return ""
            language = AS_THESE.format(words=quoted(words[:80]))
        return " " + NOT_THIS_NOTES.format(language=language)

    def _refused(self: "AgentRunner", ctx: Ctx, exc: ModelUnavailable) -> bool:
        """Whether the failure is a CLI refusing the agent's model as not on the account
        (`not_on_plan`): its row is then switched off. After Copilot's words of it, or `Copilot
        refused x at` (a routing its plan lacks, whose row stays on), its account is asked again at
        once what it offers (`Limits.refresh`)."""
        with self._factory() as session:
            provider = session.get(Provider, ctx.provider_id or "")
            if provider is None:
                return False
            refused = not_on_plan.refused(provider, ctx.model_name, str(exc))
            if provider.kind == "copilot_cli" and (refused or COPILOT_REFUSED.search(str(exc))):
                self.providers.limits.refresh(provider, now=True)
            if refused:
                not_on_plan.switch_off(session, provider, ctx.model_name or provider.default_model)
        return refused

    async def _until_it_runs(
        self: "AgentRunner", ctx: Ctx, child: Ctx
    ) -> tuple[Ctx, str, str | None, str]:
        """A sub-agent's work, on the next model (`_moved_on`) where its provider failed before its
        first word: once - but from each model its account does not have, until one runs. Returns
        its context as it ran last, how it ended, why, and the moves as its opener is told them."""
        tried: set[tuple] = set()
        moved, once = "", False
        status, error = await self._see_through_run(ctx, child)
        while status == "failed" and child.agent_id in self._failed:
            refused = self._failed[child.agent_id][3]
            if once and not refused:
                break
            once = once or not refused
            tried.add((child.provider_id, child.model_name))
            if (went := await self._moved_on(ctx, child, tried)) is None:
                moved += self._stayed(child, refused)
                break
            self._failed.pop(child.agent_id, None)  # (the model's it left)
            child, moved = went[0], f"{moved}\n\n{went[1]}"
            status, error = await self._see_through_run(ctx, child)
        return child, status, error, moved

    def _stayed(self: "AgentRunner", child: Ctx, refused: bool) -> str:
        """What the opener of a sub-agent that failed before its first word, and was moved nowhere
        (`_moved_on`), is told of that: `USERS_WORD`, `NONE_LEFT`, or nothing."""
        whose = self._named_there.get(child.agent_id)
        if whose == "model" or (whose == "provider" and not refused):
            return "" if self._began(child) else f"\n\n{USERS_WORD.format(what=whose)}"
        of = child.provider if whose == "provider" else "its tier"
        return f"\n\n{NONE_LEFT.format(of=of)}" if refused else ""

    def _began(self: "AgentRunner", child: Ctx) -> bool:
        """Whether a sub-agent did or said anything yet."""
        return bool(self._calls_of(child) or self._last_text(child.agent_id, final_only=False))

    async def _moved_on(
        self: "AgentRunner", ctx: Ctx, child: Ctx, tried: set[tuple]
    ) -> tuple[Ctx, str] | None:
        """A sub-agent whose provider failed before its first word - the server down, a limit -
        opened once more on the next model in the user's order: along the role's list of models
        (`Would.preferred`), then the ladder of the tier it is given with none named - or, for a
        role with a model of its own, that model instead; none it `tried`, past its limit or on a
        used-up plan (`Would.past`), down, or barred now. Its opener is told (`MOVED_ON`,
        `NOT_HAD`), its record keeps both (`chosen_why`). Returns its context on the new model and
        those words; None, among them, where it stays as it failed (told which providers have room,
        `_room`): nobody after it, on the model the user named, as its opener says (`user_named`),
        and - unless its account does not have the model - on the provider they named, a role with a
        model of its own and no list, a model outside its list and tier, an agent gone on with on a
        model once picked for it. One its opener picked itself (`_named_there`) moves as one picked
        by tier. One refused on the provider the user named goes to that provider's other models of
        the tier alone. A move onto a provider paid per token is said in those words too
        (`PAID_SWITCH`): nobody is asked."""
        whose = self._named_there.get(child.agent_id)
        if child.agent_id not in self._failed or whose == "model" or self._began(child):
            return None
        with self._factory() as session:
            agent = session.get_one(Agent, child.agent_id)
            role = find_role(session, child.role)
            provider = session.get(Provider, child.provider_id) if child.provider_id else None
            said, failure, resets, refused = self._failed[child.agent_id]
            if (
                role is None
                or provider is None
                or (
                    not refused
                    and whose != "own"
                    and (whose or agent.chosen or (role.provider_id and not role.models))
                )
            ):
                return None
            listed = any(
                (one["provider_id"], one["model_id"]) == (provider.id, child.model_name)
                for one in role.models or []
            )
            tier = tier_of(provider, child.model_name)
            held = whose == "provider"  # (the user's word: "use Codex")
            if not listed and tier not in tier_range(role):  # (stepped down: `Would.pick`)
                if not refused and whose != "own":
                    return None
                tier = tier if held and role.provider_id else tier_for(role, None)
            conversation = session.get_one(Conversation, child.cid)
            would = would_run(
                session,
                role,
                conversation,
                tools=child.tools,
                tier=None if listed else tier,
                sub=True,
            )
            if listed:
                tier = tier_for(role, None)
            # The role's own model, where it has one, is the last step after its list
            # (`would_run`'s order); its tier's ladder is the last where it has none.
            own = (
                next(
                    (
                        e
                        for e in guide(list_providers(session))
                        if e.provider_id == role.provider_id
                    ),
                    None,
                )
                if role.provider_id
                else None
            )
            if own is not None and closed_to_agents(
                session.get_one(Provider, own.provider_id), role.model_id or own.default
            ):
                own = None  # (its model is closed to agents)
            # (Each once, in its first place: a list entry also on the ladder is not moved onto
            # itself.)
            ladder = list(
                dict.fromkeys(
                    [
                        *would.preferred,
                        *(would.tried(tier) if tier and (held or not role.provider_id) else []),
                        *([(own, role.model_id or own.default)] if own else []),
                    ]
                )
            )
            # (One switched off as it failed - `_refused` - is no longer on it, and an opener's pick
            # skipped those before it: from the ladder's start.)
            at = next(
                (
                    i
                    for i, (entry, name) in enumerate(ladder)
                    if (entry.provider_id, name) == (provider.id, child.model_name)
                ),
                -1 if refused or not is_on(provider, child.model_name) else len(ladder),
            )
            at = -1 if whose == "own" else at
            # (Not one past its limit, nor one a pick could not open now - a list entry needing Full
            # auto, say: `with_room`. Nor one that was not answering when last looked at.)
            # shortcut: a subscription past its step-down share (`plan_used`) is not stepped
            # down here as `Would.pick` does: the tier's next is taken; step it down too if a
            # move is seen landing on one.
            # (Nor, past a limit, another account of its CLI, the chat's too: `another_account`.)
            found, _passed = would.with_room(
                (
                    (entry, name)
                    for entry, name in ladder[at + 1 :]
                    if (entry.provider_id, name) not in tried
                    and (not held or entry.provider_id == provider.id)
                    and entry.name not in would.down
                    and on_list(session.get_one(Provider, entry.provider_id), name)  # (model_gate)
                    and not another_account(
                        provider, session.get_one(Provider, entry.provider_id), failure
                    )
                ),
                gone=[entry for entry, name in ladder[: at + 1] if would.past(entry, name)],
            )
            if found is None:
                return None
            to, model_name = session.get_one(Provider, found[0].provider_id), found[1]
            where = (
                f"the role's {nth_choice(place_of(role, found))}"
                if found in would.preferred
                else "the role's own model"
                if found[0] is own
                else f"the next {tier} model"
            )
            old, new = shown_name(provider.name), shown_name(to.name)
            note = (
                NOT_HAD.format(
                    old=child.model_name or provider.default_model,
                    new=new if model_name is None else f"{new} · {model_name}",
                    where=where,
                )
                if refused
                else MOVED_ON.format(
                    name=child.name, old=old, new=new, where=where, why=said.rstrip(".")
                )
            )
            # (where it runs now, against its role's first - its list's, else its tier's ladder's -
            # or the one that failed, where that was the ladder's first and is off now)
            paid = self._paid_for(
                session, ctx, role, conversation, to, list(child.tools), None if listed else tier
            ) or self._paid_switch(role, provider, to)
            had = agent.chosen_why
            left = {"provider": provider.name, "resets_at": resets and resets.isoformat()}
        if await plan_fresh.fresh(
            self.providers.limits, to
        ):  # (as `_spawn_one`: picked by what it says now)
            return await self._moved_on(ctx, child, tried)
        self._set_agent(
            # (model_from: none - not auto's pick any more.)
            ctx.cid,
            child.agent_id,
            provider_name=to.name,
            model_id=model_name,
            model_from=None,
            provider_mode=mode_of(to),
            cli_context_used=None,  # (the CLI's it left, not where it runs now)
            cli_context_window=None,
            chosen_why=_with_last(had or "", note),
            paid=paid,
            **({"left_full": left} if failure in ACCOUNT_LIMITS else {}),
        )
        note += f" {paid}." if paid else ""
        model = _in_its_chat(ctx, self.providers.client(to, model_name))
        moved = replace(
            child,
            model=model,
            provider=to.name,
            provider_id=to.id,
            model_name=model_name,
            context_window=window_said(to, model_name),
        )
        self._ctxs[child.agent_id] = moved
        return moved, note

    def _why_failed(
        self: "AgentRunner", agent_id: str, error: str | None
    ) -> tuple[str | None, datetime | None]:
        """What `_why` kept for an agent, for the error it was kept with and no other: an
        agent that ends another way - or well - has none."""
        said, failure, resets, _ = self._failed.pop(agent_id, (None, None, None, False))
        return (failure, resets) if said is not None and said == error else (None, None)

    def _room(self: "AgentRunner", child: Ctx, told: str = "") -> str:
        """What the opener of an agent whose model failed is told last: why, as it is on
        record, and which other providers have room now. Advice: nothing is switched for
        it. Nothing for an agent KOLONİ's own rules stopped: no other provider helps there - and
        no providers where it is `told` already to choose another model (`NONE_LEFT`)."""
        with self._factory() as session:
            agent = session.get_one(Agent, child.agent_id)
            if not agent.failure:
                return ""
            resets = agent.failure_resets_at
            # (By this computer's clock: a model told the user an hour off UTC, 28 Dec 2026.)
            why = f"Why it failed: {agent.failure}" + (
                f", resets {resets.replace(tzinfo=UTC).astimezone():%Y-%m-%d %H:%M}, local time. "
                if resets
                else ". "
            )
            if NONE_LEFT.partition("{")[0] in told:
                return f"\n\n{why.rstrip()}"
            return (
                "\n\n"
                + why
                + self.providers.limits.room(
                    session, list_providers(session), child.provider_id, agent.failure
                )
            )

    def _one_tier_up(self: "AgentRunner", child: Ctx) -> str:
        """What the opener of a sub-agent that could not finish is told after that: the first model
        of the tier above the one it ran on, where its role's rule lets the opener give that tier
        and one may be picked for it now. Advice: nothing is switched."""
        if child.provider_id is None:
            return ""
        with self._factory() as session:
            role = find_role(session, child.role)
            provider = session.get(Provider, child.provider_id)
            if role is None or provider is None or role.provider_id or role.models:
                return ""
            own = tier_of(provider, child.model_name)
            up = TIERS[TIERS.index(own) + 1] if own in TIERS[:-1] else None
            if up is None or up not in tier_range(role):
                return ""
            found = would_run(
                session,
                role,
                session.get_one(Conversation, child.cid),
                tools=child.tools,
                tier=up,
                sub=True,
            )
        if found.source != "tier" or found.model_id is None:
            return ""
        return "\n\n" + ONE_TIER_UP.format(
            provider=quoted(shown_name(found.provider.name)),
            model=quoted(found.model_id),
            tier=up,
        )

    def _told(self: "AgentRunner", agent_id: str, error: str | None) -> str:
        """Why an agent's turn failed, as another agent is told it."""
        return self._for_agents.pop(agent_id, None) or str(error)
