"""Discussions (`app.teams.discussion`): one opened with the discuss tool, its rounds of speeches
and the posts in its shared place, the user's word in it, and its end - `DiscussionsMixin`."""

import asyncio
import contextlib
from dataclasses import replace
from typing import TYPE_CHECKING, cast

from sqlalchemy import literal_column, select

from app.agent.ctx import Ctx
from app.agent.model_gate import for_agent
from app.agent.words import (
    ANSWER_TOOLS,
    LEADS_LATER,
    PAID_NO,
    TURN_ANSWERED,
)
from app.api.usage import past_its_limit
from app.db.models import (
    Agent,
    Conversation,
    Discussion,
    DiscussionMember,
    DiscussionPost,
    Message,
    Provider,
    Role,
    Run,
    now,
)
from app.db.settings_models import app_settings
from app.llm.model_native import CodexNativeClient
from app.llm.providers import NotListed, allowed
from app.shapes.serialize import discussion_out, discussion_post_out
from app.teams import candidates_apart
from app.teams.discussion import (
    NOT_BETWEEN,
    SPEECH_OVER,
    SPEECH_STEPS,
    WHY,
    fit,
    is_pass,
    memory,
    plan_discussion,
    speaking_prompt,
    transcript,
)
from app.teams.roles import (
    Door,
    can_change_things,
    closed,
    effective_tools,
    find_agent_role,
    list_roles,
    shown_name,
)
from app.teams.team import ONLY_IN_THE_PROJECT, Would, only_in_project, would_run
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner


class DiscussionsMixin:
    """Discussions between agents: opening one, its rounds of speeches, the user's word in it,
    its end."""

    # --- discussions ---------------------------------------------------------

    def _posts(self: "AgentRunner", discussion_id: str) -> tuple[Discussion, list[str], str]:
        """A discussion, its members' agent ids in speaking order, and what was said."""
        with self._factory() as session:
            talk = session.get_one(Discussion, discussion_id)
            session.expunge(talk)
            members = list(
                session.scalars(
                    select(DiscussionMember.agent_id)
                    .where(DiscussionMember.discussion_id == discussion_id)
                    .order_by(DiscussionMember.position)
                )
            )
            names = dict(
                session.execute(
                    select(Agent.id, Agent.name).where(Agent.run_id == talk.run_id)
                ).all()
            )
            posts = session.scalars(
                select(DiscussionPost)
                .where(DiscussionPost.discussion_id == discussion_id)
                .order_by(DiscussionPost.created_at, literal_column("discussion_posts.rowid"))
            ).all()
            said = transcript(
                [
                    (
                        p.round,
                        p.kind,
                        names.get(p.agent_id, "You") if p.agent_id else "You",
                        p.content,
                    )
                    for p in posts
                ]
            )
        return talk, members, said

    def _shared_place(self: "AgentRunner", ctx: Ctx) -> str:
        """What a speaker reads when its turn comes: the topic and all that was said."""
        talk, members, said = self._posts(ctx.discussion or "")
        others = [
            self._ctxs[agent_id].name
            for agent_id in members
            if agent_id != ctx.agent_id and agent_id in self._ctxs
        ]
        return speaking_prompt(talk.topic, others, said, talk.round, talk.max_rounds)

    def _post(
        self: "AgentRunner",
        cid: str,
        run_id: str,
        discussion_id: str,
        agent_id: str | None,
        number: int,
        content: str,
        kind: str = "said",
        passed: bool = False,
    ) -> dict:
        """Write a post of a discussion (`kind` "said" or "left"; `passed`: the speaker passed)
        and send it to the page; returns the post as sent."""
        with self._factory() as session:
            post = DiscussionPost(
                discussion_id=discussion_id,
                agent_id=agent_id,
                round=number,
                kind=kind,
                content=content,
                passed=passed,
            )
            session.add(post)
            session.commit()
            payload = discussion_post_out(post)
        self.bus.emit(cid, run_id, "discussion_post.created", payload)
        return payload

    def _set_discussion(self: "AgentRunner", cid: str, discussion_id: str, **fields) -> None:
        """Set fields on a discussion's record and send it to the page."""
        with self._factory() as session:
            talk = session.get_one(Discussion, discussion_id)
            for key, value in fields.items():
                setattr(talk, key, value)
            session.commit()
            run_id, payload = talk.run_id, discussion_out(session, talk)
        self.bus.emit(cid, run_id, "discussion.updated", payload)

    def say_in_discussion(self: "AgentRunner", discussion_id: str, content: str) -> dict | None:
        """The user speaks in the shared place; None if the discussion is over."""
        if discussion_id not in self._ending or self._ending[discussion_id].is_set():
            return None
        with self._factory() as session:
            talk = session.get_one(Discussion, discussion_id)
            run_id, number = talk.run_id, talk.round
            cid = session.get_one(Run, run_id).conversation_id
        self._user_spoke[discussion_id] = True
        return self._post(cid, run_id, discussion_id, None, max(number, 1), content)

    def end_discussion(self: "AgentRunner", discussion_id: str) -> bool:
        """The user ends a discussion; False if it is already over."""
        ending = self._ending.get(discussion_id)
        if ending is None or ending.is_set():
            return False
        ending.set()
        return True

    async def _discuss(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> tuple[str, str]:
        """The discuss tool: open a discussion, let its members speak in rounds, and return
        ("succeeded", what was said). Every invitation is checked before anything is opened or
        written down: refused where another discussion is going on in this turn, where the caller
        invites itself, where an invited agent of the turn is still at work, where a name is
        neither an agent of the turn nor a role that may be opened, where a new member would be
        opened after the turn's last answer, and where a new member would break the turn's
        limits, need the user's approval or word, or run on a provider or model that cannot have
        it (`_discuss_joins`, `_discuss_role`, `_discuss_within`, `_discuss_unasked`,
        `_discuss_paid`, `_discuss_on`). Members from teams other than the caller's are invited
        only by one that leads teams. In a recipe's step the members it opens are the step's
        agents, as spawn_agent opens them: the step goes on as the discussion ends - it writes no
        file. The discussion ends by agreement, the round limit, the budget, too few members
        left, or the user (`WHY`)."""
        topic, invited, rounds = plan_discussion(args)
        with self._factory() as session:
            self._start_runs(session, ctx, None)
            if session.scalar(
                select(Discussion.id).where(
                    Discussion.run_id == ctx.run_id, Discussion.status == "running"
                )
            ):
                raise ToolError("another discussion is going on in this turn; wait for it")
            conversation = session.get_one(Conversation, ctx.cid)
            own = app_settings(session)
            mode, approval = conversation.permission_mode, own.spawn_approval
            max_depth, max_agents = own.spawn_max_depth, own.spawn_max_agents
            budget = own.discussion_budget
            states = dict(
                session.execute(
                    select(Agent.id, Agent.status).where(Agent.run_id == ctx.run_id)
                ).all()
            )
            opened = self._opened_this_turn(session, ctx.run_id)
            recipe = self._in_a_recipe(ctx)
            named = self._names_past(session, ctx)
            teams = self._door(session, ctx)
            # (Those it may invite now: as spawn_agent's list.)
            role_names = ", ".join(
                shown_name(r.name) for r in list_roles(session) if not closed(r, teams, named)
            )
            here = {c.name.casefold(): c for c in self._ctxs.values() if c.run_id == ctx.run_id}
            apart = self._candidates_apart(session, ctx.cid, ctx.run_id, ctx.agent_id)
            # Every invitation is checked before anything is opened or written down.
            plans: list[tuple] = []
            for name in invited:
                if name.casefold() == ctx.name.casefold():
                    raise ToolError("leave yourself out of `with`: you take part yourself")
                known = here.get(name.casefold())
                if known is not None and known.agent_id in apart:
                    raise ToolError(candidates_apart.NOT_WITH_A_SIBLING.format(name=known.name))
                if known is not None:
                    self._discuss_joins(ctx, known, states)
                    plans.append((known, None))
                    continue
                role = self._discuss_role(session, ctx, name, here, role_names, teams, named)
                new = sum(1 for _known, spec in plans if spec is not None)
                self._discuss_within(session, ctx, role, new, opened, max_depth, max_agents)
                tools = effective_tools(role.tools, self._caps(ctx))
                self._discuss_unasked(role, tools, mode, approval)
                # shortcut: no `step` here (no pass-over as a step): a recipe's discussion member
                # on a provider it cannot be a step on is refused below; pass it if that is seen.
                would = would_run(session, role, conversation, tools=tools)
                provider, model_name = would.provider, would.model_id
                self._discuss_paid(session, ctx, role, conversation, provider, tools, approval)
                self._discuss_on(session, ctx, role, would, tools, recipe)
                # (The user's list for agents holds for a new member too: `model_gate`.)
                model_name, off, _took = for_agent(would, role, provider, model_name)
                if off is not None:
                    raise ToolError(off.to_agent)
                plans.append(
                    (
                        None,
                        (
                            role,
                            tools,
                            provider.name,
                            self.providers.client(provider, model_name),
                            provider.id,
                            model_name,
                        ),
                    )
                )

            between = self._between(
                session,
                ctx,
                [spec[0].name for _known, spec in plans if spec is not None],
                [ctx.agent_id, *(known.agent_id for known, _spec in plans if known is not None)],
            )
            if between and not self._leads_teams(session, ctx):
                raise ToolError(NOT_BETWEEN.format(teams=", ".join(between)))
        if any(spec is not None for _known, spec in plans):
            await self._recipe_copy_ready(ctx)
        members = self._discuss_opens(ctx, call_id, topic, plans, recipe)

        with self._factory() as session:
            talk = Discussion(
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                tool_call_id=call_id,
                topic=topic,
                max_rounds=rounds,
            )
            session.add(talk)
            session.flush()
            session.add_all(
                [
                    DiscussionMember(
                        discussion_id=talk.id,
                        agent_id=member.agent_id,
                        position=position,
                        opened_here=new,
                    )
                    for position, (member, new) in enumerate(members)
                ]
            )
            session.commit()
            talk_id, payload = talk.id, discussion_out(session, talk)
        self.bus.emit(ctx.cid, ctx.run_id, "discussion.created", payload)

        ending = self._ending[talk_id] = asyncio.Event()
        self._spent_in[talk_id] = 0
        left: dict[str, str] = {}  # agent id -> why it is out
        last_word: dict[str, str] = {}
        try:
            async with self._handing_over(ctx):
                outcome = await self._discuss_rounds(
                    ctx, talk_id, members, rounds, budget, ending, left, last_word
                )
                # Over before the one who opened it takes its place back: from here on
                # nothing more can be said in it, and ending it has nothing left to end.
                self._ending.pop(talk_id, None)
                self._set_discussion(
                    ctx.cid, talk_id, status="ended", outcome=outcome, ended_at=now()
                )
        except BaseException as exc:
            self._discuss_cut(ctx, call_id, members, exc)
            raise
        finally:
            self._ending.pop(talk_id, None)
            self._user_spoke.pop(talk_id, None)
            self._spent_in.pop(talk_id, None)

        _talk, _members, said_all = self._posts(talk_id)
        kept = memory(topic, outcome, said_all)
        self._discuss_told(ctx, members, kept, left, last_word)
        told = ""
        for member, new in members if recipe else ():
            if new:  # (Its step's places, as a step's agents end theirs.)
                told = (
                    await self._after_step(
                        ctx,
                        member,
                        member.agent_id not in left,
                        self._found(member, last_word.get(member.agent_id)),
                    )
                    or told
                )
        return "succeeded", f"The discussion ended: {WHY[outcome]}\n\n{said_all}{told}"

    def _discuss_cut(
        self: "AgentRunner",
        ctx: Ctx,
        call_id: str,
        members: list[tuple[Ctx, bool]],
        exc: BaseException,
    ) -> None:
        """`_discuss` cut short by a raise - Stop too: none opened for it is left "waiting" for
        good, nor the discussion "running" (cut off, as Stop leaves it; "failed", as its call,
        where an error broke it). Measured 20 Nov: a CLI that gives up on the call goes on and
        its turn completes - no Stop closes them then."""
        cancelled = isinstance(exc, asyncio.CancelledError)
        status = "cancelled" if cancelled else "failed"
        for member, new in members:
            if new:
                with contextlib.suppress(Exception):
                    self._set_agent(ctx.cid, member.agent_id, ended_at=now(), status=status)
        with contextlib.suppress(Exception):
            self._interrupt_talks(ctx.run_id, ctx.cid, ctx.agent_id, status=status)
        if cancelled:  # (any other raise: its call is closed by `_run_call` or the turn's end)
            with contextlib.suppress(Exception):
                self._interrupt_open_calls(ctx.run_id, ctx.cid, ctx.agent_id, only={call_id})

    def _discuss_joins(self: "AgentRunner", ctx: Ctx, known: Ctx, states: dict) -> None:
        """`_discuss`: an invited agent of the turn can join only when it has finished, failed or
        is waiting; else ToolError, and the caller is told once it waits (`_discuss_later`)."""
        state = self._answering.get(known.agent_id, states.get(known.agent_id))
        if state not in ("completed", "failed", "waiting"):
            # The caller is told once it waits (`_set_agent`): a coordinator at work
            # waits for its team's agents before long.
            self._discuss_later.setdefault(known.agent_id, set()).add(ctx.agent_id)
            raise ToolError(
                f"{known.name} cannot join now: only an agent that has finished "
                "or is waiting can. You are told when it is waiting."
            )

    def _discuss_role(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        name: str,
        here: dict[str, Ctx],
        role_names: str,
        teams: Door,
        named: frozenset[str],
    ) -> Role:
        """`_discuss`: the role a new member is invited in - one there is, and may be opened."""
        role = find_agent_role(session, name)
        if role is None:
            if self._a_lead(session, ctx.cid, name):
                raise ToolError(f"{name} is not at work yet: {LEADS_LATER}")
            agents = ", ".join(c.name for c in here.values() if c is not ctx)
            raise ToolError(
                f"{name} is neither an agent of this turn nor a role. "
                f"Agents: {agents or 'none yet'}. Roles: {role_names}."
            )
        if ctx.run_id in self._answered:  # (none opened after the last answer)
            raise ToolError(TURN_ANSWERED)
        # The same door as spawn_agent's.
        shut = closed(role, teams, named)
        if shut:
            raise ToolError(f"{shut}. Roles: {role_names}.")
        return role

    def _discuss_within(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        role: Role,
        new: int,
        opened: int,
        max_depth: int,
        max_agents: int,
    ) -> None:
        """`_discuss`: a new member is within the turn's limits - how deep, how many."""
        if self._level(ctx) + 1 > max_depth:
            raise ToolError(
                f"depth limit reached: no {role.name} can be opened below you. "
                "Invite agents that already exist."
            )
        # (In a recipe, what its step draws.)
        step = self._recipe_count(session, ctx, role, max_agents)
        if step is not None and step[0] + new >= step[1]:
            raise ToolError(step[2])
        if step is None and opened + new >= max_agents:
            raise ToolError(
                f"limit of {max_agents} sub-agents per turn reached: no {role.name} "
                "can be opened. Invite agents that already exist."
            )

    def _discuss_unasked(
        self: "AgentRunner", role: Role, tools: list[str], mode: str, approval: str
    ) -> None:
        """`_discuss`: a new member is opened only where that needs nobody's approval: refused
        where the app's spawn approval is "always", or is "auto" at the Ask level for a role that
        can change things - open it with spawn_agent first, which asks, then invite it by name."""
        if approval == "always" or (
            approval == "auto" and mode == "ask" and can_change_things(tools)
        ):
            raise ToolError(
                f"opening a {role.name} needs the user's approval: open it with "
                "spawn_agent first, then invite it by its name"
            )

    def _discuss_paid(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        role: Role,
        conversation: Conversation,
        provider: Provider,
        tools: list[str],
        approval: str,
    ) -> None:
        # PAID_SWITCH: a move onto a provider paid per token is the user's word - on
        # spawn_agent's card, as a member needing approval is opened (above).
        """`_discuss`: KOLONİ's move of a new member off its role's first model onto a provider
        paid per token that the role does not name, from one that is not (`_paid_for`), is the
        user's word, given on spawn_agent's card as a member needing approval is opened. Refused
        where the user declined it in this turn (`PAID_NO`), and where it has not been asked -
        unless the app's spawn approval is "never"."""
        if paid := self._paid_for(session, ctx, role, conversation, provider, tools):
            said = self._paid_word.get((ctx.run_id, provider.id))
            if said is False:
                raise ToolError(PAID_NO.format(to=shown_name(provider.name)))
            if said is None and approval != "never":
                raise ToolError(
                    f"opening a {role.name} needs the user's word ({paid}): "
                    "open it with spawn_agent first, then invite it by its "
                    "name"
                )

    def _discuss_on(
        self: "AgentRunner",
        session,
        ctx: Ctx,
        role: Role,
        would: Would,
        tools: list[str],
        recipe: bool,
    ) -> None:
        """`_discuss`: a new member can be had on the provider and model it would run on: refused
        where the model is not listed, is closed to agents, or its provider is past its limit
        (`past_its_limit`), and, in a recipe, where the client would write in the project itself."""
        provider, model_name = would.provider, would.model_id
        try:
            allowed(provider, model_name)
        except NotListed as exc:
            raise ToolError(f"no {role.name} can be opened: {exc.to_agent}") from None
        if would.refused is not None:  # (a model closed to agents)
            raise ToolError(would.refused.to_agent)
        if over := past_its_limit(session, provider):  # (past its limit, as for any sub-agent)
            raise ToolError(over)
        if recipe and only_in_project(self.providers.client(provider, model_name), tools):
            # (As `_propose`: gone on with later, it would write in the project itself.)
            raise ToolError(ONLY_IN_THE_PROJECT.format(provider=shown_name(provider.name)))

    def _discuss_opens(
        self: "AgentRunner", ctx: Ctx, call_id: str, topic: str, plans: list[tuple], recipe: bool
    ) -> list[tuple[Ctx, bool]]:
        """`_discuss`'s members, those invited that are not agents yet opened - and itself last."""
        members: list[tuple[Ctx, bool]] = []
        for known, spec in plans:
            if known is not None:
                members.append((known, False))
                continue
            role, tools, provider_name, model, provider_id, model_name = spec
            new_ctx = self._open_agent(
                ctx.run_id,
                ctx.cid,
                ctx.root,
                ctx.agent_id,
                role.name,
                tools,
                topic,
                ctx.depth + 1,
                status="waiting",
                instructions=role.instructions,
                parent_role=ctx.role,
                provider_name=provider_name,
                model=model,
                model_name=model_name,
                provider_id=provider_id,
                # (In a recipe: where a card of its step is put.)
                call_id=call_id if recipe else None,
            )
            self._set_agent(ctx.cid, new_ctx.agent_id, started_at=now())
            self._in_run(ctx, new_ctx, role)
            members.append((new_ctx, True))
        members.append((ctx, False))
        return members

    def _discuss_over(self: "AgentRunner", talk_id: str, budget: int | None) -> bool:
        """Whether the speeches so far reported more than the budget: looked at
        between speeches, so the one that went over it is on record whole."""
        return budget is not None and self._spent_in[talk_id] > budget

    async def _discuss_rounds(
        self: "AgentRunner",
        ctx: Ctx,
        talk_id: str,
        members: list[tuple[Ctx, bool]],
        rounds: int,
        budget: int | None,
        ending: asyncio.Event,
        left: dict[str, str],
        last_word: dict[str, str],
    ) -> str:
        """`_discuss`'s rounds of speeches: how they ended (a key of `WHY`)."""
        for number in range(1, rounds + 1):
            self._user_spoke[talk_id] = False
            self._set_discussion(ctx.cid, talk_id, round=number)
            passes = await self._discuss_round(
                ctx, talk_id, members, number, budget, ending, left, last_word
            )
            if ending.is_set():
                return "ended_by_user"
            if len(members) - len(left) < 2:
                return "too_few"
            if self._discuss_over(talk_id, budget):
                return "budget"  # nobody else speaks, and no round begins
            if passes and all(passes) and not self._user_spoke[talk_id]:
                return "agreed"
        return "round_limit"

    async def _discuss_round(
        self: "AgentRunner",
        ctx: Ctx,
        talk_id: str,
        members: list[tuple[Ctx, bool]],
        number: int,
        budget: int | None,
        ending: asyncio.Event,
        left: dict[str, str],
        last_word: dict[str, str],
    ) -> list[bool]:
        """One round of `_discuss`: each member still in speaks; who passed."""
        passes: list[bool] = []
        for member, _new in members:
            if (
                ending.is_set()
                or self._discuss_over(talk_id, budget)
                or (len(members) - len(left) < 2)
            ):
                break
            if member.agent_id in left:
                continue
            said = await self._speak(member, talk_id, ending)
            if said is None:
                break  # the user ended it in the middle of this speech
            ok, text_ = said
            if not ok:
                left[member.agent_id] = text_
                with self._factory() as session:
                    row = session.scalar(
                        select(DiscussionMember).where(
                            DiscussionMember.discussion_id == talk_id,
                            DiscussionMember.agent_id == member.agent_id,
                        )
                    )
                    if row:
                        row.status = "left"
                        session.commit()
                self._post(
                    ctx.cid, ctx.run_id, talk_id, member.agent_id, number, text_, kind="left"
                )
                self._set_discussion(ctx.cid, talk_id)
                continue
            passed = is_pass(text_)
            passes.append(passed)
            text_ = fit(text_)
            last_word[member.agent_id] = text_
            self._post(
                ctx.cid,
                ctx.run_id,
                talk_id,
                member.agent_id,
                number,
                text_ or "(said nothing)",
                passed=passed,
            )
        return passes

    def _discuss_told(
        self: "AgentRunner",
        ctx: Ctx,
        members: list[tuple[Ctx, bool]],
        kept: str,
        left: dict[str, str],
        last_word: dict[str, str],
    ) -> None:
        """`_discuss`'s end for its members: each is given what was said, and one opened for
        it is over."""
        for member, new in members:
            if member is ctx:
                continue  # it gets the same as the result of its call
            self._send(ctx, member, kept, delivered=True)
            if new and member.agent_id in left:
                # Opened for the discussion and dropped out of it: that is not "done".
                self._set_agent(
                    ctx.cid,
                    member.agent_id,
                    status="failed",
                    ended_at=now(),
                    error=left[member.agent_id],
                    report=last_word.get(member.agent_id) or None,
                )
            elif new:
                # Opened for the discussion: what it said last is all it has to show.
                self._set_agent(
                    ctx.cid,
                    member.agent_id,
                    status="completed",
                    ended_at=now(),
                    report=last_word.get(member.agent_id) or None,
                )

    async def _speak(
        self: "AgentRunner", member: Ctx, discussion_id: str, ending: asyncio.Event
    ) -> tuple[bool, str] | None:
        """One member's turn to speak. Returns (True, what it said), (False, why it
        dropped out), or None when the user ended the discussion in mid-speech."""
        # The one who opened it from inside a turn it was given is that turn: its lock
        # is its sender's already. Anyone else speaks only when no other turn has it -
        # and the user ending the discussion is not kept waiting for that.
        lock = None if member.in_turn else self._turn_of(member.agent_id)
        if lock is not None and not await self._unless_ended(lock, ending):
            return None
        try:
            return await self._speech(member, discussion_id, ending)
        finally:
            if lock is not None:
                lock.release()

    @staticmethod
    async def _unless_ended(lock: asyncio.Lock, ending: asyncio.Event) -> bool:
        """Take the lock, unless the discussion is ended first; whether it was taken."""
        taking = asyncio.ensure_future(lock.acquire())
        stop = asyncio.ensure_future(ending.wait())
        try:
            await asyncio.wait({taking, stop}, return_when=asyncio.FIRST_COMPLETED)
        except BaseException:
            taking.cancel()
            if taking.done() and not taking.cancelled() and taking.exception() is None:
                lock.release()
            raise
        finally:
            stop.cancel()
        if taking.done() and not taking.cancelled():
            return True
        taking.cancel()
        await asyncio.gather(taking, return_exceptions=True)
        if not taking.cancelled() and taking.exception() is None:
            lock.release()  # it came through just as the discussion was ended
        return False

    async def _speech(
        self: "AgentRunner", member: Ctx, discussion_id: str, ending: asyncio.Event
    ) -> tuple[bool, str] | None:
        """The speech itself, as `_speak` returns it (`_speak` holds the lock): (True, what it
        said), (False, why it dropped out) or None where the user ended the discussion in
        mid-speech."""
        with self._factory() as session:
            previous = session.get_one(Agent, member.agent_id).status
        if previous not in ("completed", "failed", "waiting"):
            # It was invited while it waited, and has taken its own work up again:
            # it cannot be held to reading now, and one agent does not run twice.
            return False, "it went back to its own work"
        model = member.model
        if getattr(model, "native", False):
            # It cannot be held to reading with its own tools on: it speaks step by step.
            model = cast(CodexNativeClient, model).talker()
        turn = replace(
            member,
            answering=True,
            in_turn=True,
            own_calls=set(),
            speech_ids=[],
            discussion=discussion_id,
            max_steps=SPEECH_STEPS,
            model=model,
            tools=tuple(t for t in member.tools if t in ANSWER_TOOLS),
        )
        self._answering[member.agent_id] = previous
        cut = False

        async def speak() -> tuple[str, str | None]:
            # The wait for a place is part of the speech: the user ending the
            # discussion ends that too, and is not kept waiting for a place.
            async with self._working(turn):
                self._set_agent(member.cid, member.agent_id, status="running")
                return await self._run_child(turn)

        try:
            work = asyncio.ensure_future(speak())
            stop = asyncio.ensure_future(ending.wait())
            try:
                await asyncio.wait({work, stop}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                stop.cancel()
                if not work.done():
                    cut = True
                    work.cancel()
                    await asyncio.gather(work, return_exceptions=True)
                    # Here, not after: cut off from above too (its opener's call given up
                    # on), when nothing else closes them in a turn that completes.
                    with contextlib.suppress(Exception):
                        self._interrupt_open_calls(
                            member.run_id, member.cid, member.agent_id, only=turn.own_calls
                        )
        finally:
            # It only spoke: it is what it was, also when it was cut off.
            self._answering.pop(member.agent_id, None)
            self._set_agent(member.cid, member.agent_id, status=previous)
        if cut:
            return None
        status, error = work.result()
        with self._factory() as session:
            words = session.scalars(
                select(Message.content)
                .where(Message.id.in_(turn.speech_ids or []), Message.content != "")
                .order_by(literal_column("messages.rowid").desc())
            ).first()
        if status != "completed":
            if error == SPEECH_OVER:
                return False, "it did not get to the point"
            return False, self._told(turn.agent_id, error)
        return True, (words or "").strip()
