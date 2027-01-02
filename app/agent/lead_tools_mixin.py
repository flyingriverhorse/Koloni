"""The Orchestrator's own tools beside its agents' work: its plan shown to the user, the advisor,
its noted decisions, a pull request's feedback and checks - `LeadToolsMixin`. They are offered
from `AtWorkMixin._at_work_offered` and called through `AtWorkMixin._at_work_call`; what they
keep of a turn goes with it (`_lead_tools_forget`)."""

import asyncio
import contextlib
import json
import logging
import os
import time
import uuid
from datetime import date
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app import git
from app import memory as kept
from app.agent import (
    canvas_tool,
    findings_marked,
    open_folder,
    plan_document,
    plan_list,
    tell_user,
    waiting,
)
from app.agent.cards import _answer
from app.agent.chain import plan_work, request_of, work_message
from app.agent.ci_watch_mixin import CiWatchMixin
from app.agent.ctx import Ctx
from app.agent.git_tool_mixin import GitToolMixin
from app.agent.learn_mixin import LearnMixin
from app.agent.planning_mixin import PlanningMixin
from app.agent.take_in_mixin import TakeInMixin
from app.agent.words import AGENT_TERMINAL, PLAN_KEPT, approved_text
from app.checked.proof import LISTED_CALL
from app.db.models import (
    Agent,
    Conversation,
    Memory,
    Message,
    Project,
    Provider,
    Run,
    ToolCall,
    now,
    project_of,
)
from app.db.turn_models import NotedDecision
from app.judge import injection, masking, push_judge
from app.llm import model_notes
from app.llm.limits import ACCOUNT_LIMITS
from app.llm.model_client import OwnStop, ToolCallRequest
from app.llm.providers import ask_once, per_token
from app.memory import preference_words
from app.shapes.serialize import channel_message_out, message_out
from app.teams.roles import LEAD, find_role, list_roles, title_of
from app.teams.team import quoted, would_run
from app.told.asked import ADVICE
from app.told.everyone import NOT_LEARNED
from app.told.orchestrator import (
    AGREE_PROMPT,
    CUT_BY,
    ONBOARDING_PROMPT,
    OTHER_WORK,
    PLAN_LISTED,
    PLAN_STEPS,
    ROLE_OPEN_HERE,
    SPEC_AND_PLAN,
    STANDING_NOTED,
    STEPS_CUT,
    STEPS_GO_ON,
    STEPS_LEFT,
    STEPS_SO_FAR,
    TALKS_PROMPT,
    WAYS_PROMPT,
)
from app.toolbox import advisor, pr_feedback
from app.toolbox.tools import ToolError
from app.toolbox.tools_at_work import (
    ADDED_TOLD,
    AGENTS_AT_WORK_SCHEMA,
    ALREADY_KEPT,
    ASK_ADVISOR_SCHEMA,
    BRING_UP_PROPERTY,
    CANVAS_SCHEMA,
    CLOSE_ROLE_SCHEMA,
    GIT_FULL_ACCESS_SCHEMA,
    GIT_SCHEMA,
    HEARD_FROM,
    KEPT_HERE_TOLD,
    LEARN_SOURCE_SCHEMA,
    LINE_MOST,
    MARK_FINDINGS_SCHEMA,
    MODEL_NOTED,
    MODEL_NOTED_ALREADY,
    MODEL_NOTED_OVER,
    NOT_KEPT_TOLD,
    NOT_OPEN,
    NOT_REPLACED,
    NOT_THEIRS,
    NOTE_DECISION_SCHEMA,
    NOTE_MODEL_SCHEMA,
    NOTED,
    OF_AGENTS,
    OPEN_FOLDER_SCHEMA,
    OWN_SENTENCE,
    OWN_WORDS,
    PLAN_OPEN,
    PLAN_SHOWN,
    QUOTE_LEAST,
    READS_AS_ORDERS,
    REPLACES,
    ROLE_CLOSED_HERE,
    STANDING_MOST,
    STANDING_SCOPE,
    START_PLAN_SCHEMA,
    STEP_PROPERTY,
    STOP_AGENT_SCHEMA,
    SUGGEST_PREFERENCE_SCHEMA,
    SUGGESTED,
    TELL_USER_SCHEMA,
    TOO_LONG_SAID,
    UPDATE_PLAN_SCHEMA,
    WATCH_CI_SCHEMA,
)

if TYPE_CHECKING:
    from app.agent import AgentRunner

log = logging.getLogger("app.agent")
LATE = "it did not answer in time, or could not be asked"
# The time of a look at git made again in the turn (`_git_look_again`): one call waits for it, not
# the turn's start.
LOOK_AGAIN_SECONDS = 15.0


BLANK_STEP = (
    "steps: a step has no words. Send the whole plan again, each step as "
    '{"id": 1, "step": "what is done in it", "status": "pending"} - status pending, inProgress, '
    "completed or left_out"
)


def _lists_shown(session, runs: list[str]) -> list[tuple[str, str]]:
    """What the Orchestrator's update_plan calls of those turns showed, oldest first, and the id of
    each."""
    rows = session.execute(
        select(ToolCall.arguments, ToolCall.provider_call_id)
        .join(Agent, Agent.id == ToolCall.agent_id)
        .where(
            ToolCall.run_id.in_(runs),
            ToolCall.name == "update_plan",
            ToolCall.status == "succeeded",
            Agent.depth == 0,
        )
        .order_by(literal_column("tool_calls.rowid"))
    )
    return [(said, made) for said, made in rows]


def _all_done(steps: list[dict], points: list[dict]) -> bool:
    """Whether a list is there, its steps all done and every point of `done_when` met."""
    over = all(one["status"] in plan_list.OVER for one in steps)
    return bool(steps) and over and all(one["met"] for one in points)


def _steps_of(plan: str, whole: bool = False) -> list[dict]:
    """The steps of a plan's text (`approved_steps`) as a list of them keeps them."""
    words = plan_document.approved_steps(plan, whole).items()
    return plan_list.shown_steps([{"id": at, "step": one} for at, one in words])


def _proposed_steps(session, cid: str, plan: str) -> tuple[list[dict], list[dict]]:
    """The steps the approved `plan` had on its card, and those the Orchestrator sent with it
    (`PLAN_MAP`), as shown last by the turn that wrote it (`of`: `_plan_goes_on`); [] of what is
    not on record."""
    newest = literal_column("runs.rowid").desc()
    said = session.scalars(select(Run).where(Run.conversation_id == cid).order_by(newest))
    known = (one for one in said if one.plan and one.plan["status"] == "approved")
    run = next((one for one in known if one.plan["text"] == plan), None)
    if run is None or not run.plan:
        return [], []
    rows = _lists_shown(session, [run.plan.get("of") or run.id])
    sent = json.loads(rows[-1][0])["steps"] if rows else []
    return _steps_of(run.plan.get("proposed") or plan), sent


def _as_sent(session, ctx: Ctx) -> dict[int, dict]:
    """In an approved plan's work, its steps as the Orchestrator had sent them with it
    (`plan_list.as_sent`); {} in any other."""
    message = work_message(session, ctx.run_id)
    if message is None:
        return {}
    plan = approved_text(message)
    card, sent = _proposed_steps(session, ctx.cid, plan)
    return plan_list.as_sent(_steps_of(plan, whole=True), card, sent)


class LeadToolsMixin(GitToolMixin, TakeInMixin, CiWatchMixin, LearnMixin, PlanningMixin):
    """The Orchestrator's own tools of `AgentRunner` and the turn state they keep."""

    def _lead_tools_init(self: "AgentRunner") -> None:
        """`_at_work_init`'s part for the Orchestrator's own tools."""
        # The Orchestrator whose plan is shown, by its turn - its plan goes with the turn.
        self._planned: dict[str, Ctx] = {}
        # The turn a chat's request goes on in, by the turn that opened its folder (`open_folder`).
        self._folder_run: dict[str, str] = {}
        # How many times an advisor paid per token was asked, by the turn (`advisor.asks_most`).
        self._advised: dict[str, int] = {}
        # Whether gh is installed and the project's origin is on GitHub, by the turn.
        self._on_github: dict[str, bool] = {}
        # The project's git where the look as the turn began ran out of time, by the turn: None
        # while not known, then what a later look read (`_git_look_again`; {}: no repository). Never
        # the turn's start: what a push and the turn's end are compared with is `_git_at` alone.
        self._git_late: dict[str, dict | None] = {}
        # The turns a later look ran out of time in too: an agent no branch is named for waits for
        # no other (`_spawn_where`).
        self._git_still_slow: set[str] = set()
        self._ci_watch_init()
        self._learn_init()
        self._take_in_init()
        self._planning_init()

    def _lead_tools_forget(self: "AgentRunner", run_id: str) -> None:
        """`_shut_door`: the turn is over - what its Orchestrator's tools kept of it goes."""
        self._advised.pop(run_id, None)
        self._on_github.pop(run_id, None)
        self._plan_waits.discard(run_id)
        self._folder_run.pop(run_id, None)
        self._take_in_forget(run_id)
        if (planned := self._planned.pop(run_id, None)) is not None:
            self._end_live(planned)

    def _at_work_open(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the tools beside the turn's agents are this agent's - offered
        (`_at_work_offered`) and taken (`_at_work_call`) alike: the Orchestrator at its own work -
        not a sub-agent, an answer, a discussion or a plan turn (but one that opens ways).
        Those about agents (`OF_AGENTS`) go by `_opens_agents` too; update_plan and git's
        pr_comments hold to more where they are called."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return False
        return self._opens_agents(ctx) or not self._plans(ctx)

    def _plans(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this is a plan turn's Orchestrator, at its plan."""
        if ctx.depth or ctx.answering or ctx.discussion:
            return False
        with self._factory() as session:
            return bool(session.scalar(select(Run.plan_turn).where(Run.id == ctx.run_id)))

    def _opens_agents(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether this is the Orchestrator at its own work and it may open agents now: its role's
        tile, and the switch on the Tools page."""
        own = not (ctx.depth or ctx.answering or ctx.discussion)
        return own and "spawn_agent" in self._now(ctx)

    def _as_offered(self: "AgentRunner", ctx: Ctx, name: str) -> None:
        """ToolError where one of the tools beside the turn's agents is not this agent's now."""
        if name in ("update_plan", "start_plan", "canvas") and self._plans(ctx):
            return
        if not self._at_work_open(ctx):
            raise ToolError(f"{name} is not available: {NOT_OPEN}")
        if name in OF_AGENTS and not self._opens_agents(ctx):
            why = self._not_its_role(ctx, {"spawn_agent"}) or "its role does not have it"
            raise ToolError(f"{name} is not available without spawn_agent: {why}")

    def _lead_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_at_work_offered`'s part: the tools of the Orchestrator at its own work (in a plan turn
        update_plan, for the map its plan waits as, canvas, and start_plan where one waits), those
        about agents (`OF_AGENTS`) where it may open them - each where it is this one's. The same
        all through a turn: the tools are the prompt cache's first part."""
        if not self._at_work_open(ctx):
            schemas += [UPDATE_PLAN_SCHEMA, CANVAS_SCHEMA] if self._plans(ctx) else []
            schemas += [START_PLAN_SCHEMA] if self._start_open(ctx) else []
            return
        schemas += [STOP_AGENT_SCHEMA, AGENTS_AT_WORK_SCHEMA, UPDATE_PLAN_SCHEMA]
        schemas += [MARK_FINDINGS_SCHEMA] if self._opens_agents(ctx) else []
        for one in (s["function"] for s in schemas):
            if one["name"] in ("spawn_agent", "message_agent"):
                one["parameters"]["properties"]["step"] = STEP_PROPERTY
            if one["name"] == "message_agent":
                one["parameters"]["properties"]["bring_up"] = BRING_UP_PROPERTY
        self._by_words_offered(ctx, schemas)  # (agree_first, try_ways)
        schemas += [OPEN_FOLDER_SCHEMA] if open_folder.offered(self, ctx) else []
        # shortcut: a CLI's tools are listed as its run begins, so a role first named in a message
        # sent into that run is closed from the next one on; list them again if that is missed.
        with self._factory() as session:
            named = self._opens_agents(ctx) and self._said_in_chat(session, ctx.run_id)
            if named:  # (closed again too)
                schemas.append(CLOSE_ROLE_SCHEMA)
        schemas.append(ASK_ADVISOR_SCHEMA)
        schemas.append(NOTE_DECISION_SCHEMA)
        schemas += [TELL_USER_SCHEMA, CANVAS_SCHEMA]
        schemas += [SUGGEST_PREFERENCE_SCHEMA, NOTE_MODEL_SCHEMA]
        if self._git_offered(ctx):  # (a repository's top folder: `_git_start`)
            # (a Full access chat's says no question looks at a push: `levels`)
            schemas.append(GIT_FULL_ACCESS_SCHEMA if self._full_access(ctx) else GIT_SCHEMA)
        if self._watch_ci_offered(ctx):
            schemas.append(WATCH_CI_SCHEMA)
        if self._learn_offered(ctx):
            schemas.append(LEARN_SOURCE_SCHEMA)
            for at, one in enumerate(schemas):
                if (tool := one["function"])["name"] == "remember":  # (a copy: it is everyone's)
                    told = tool["description"] + NOT_LEARNED
                    schemas[at] = {**one, "function": {**tool, "description": told}}
        self._take_in_offered(ctx, schemas)  # (in a plain chat turn the user started)

    async def _lead_tool(self: "AgentRunner", ctx: Ctx, call_id: str, name: str, args: dict) -> str:
        """`_at_work_call`'s part for the Orchestrator's own tools, held to where they are offered
        (a model may name one it was not given). ToolError for a name that is none of them."""
        if name == "update_plan":
            return await self._update_plan(ctx, call_id, args)
        alone = {
            "start_plan": self._start_plan,
            "try_ways": self._try_ways,
            "ask_advisor": self._ask_advisor,
            "watch_ci": self._watch_ci,
            "tell_user": partial(tell_user.tell, self),
            "canvas": partial(canvas_tool.canvas, self, call_id),
        }
        if name in alone:
            return await alone[name](ctx, args)
        if name == "agree_first":
            return self._agree_first(ctx, args)
        if name == "open_folder":
            return await open_folder.open_folder(self, ctx, call_id, args)
        if name == "close_role":
            return self._close_role(ctx, call_id, args)
        if name == "note_decision":
            return self._note_decision(ctx, call_id, args)
        if name == "suggest_preference":
            return self._suggest_preference(ctx, args)
        if name == "note_model":
            return self._note_model(ctx, args)
        if name == "mark_findings":
            return self._mark_findings(ctx, args)
        if name == "learn_source":
            return await self._learn_source(ctx, call_id, args)
        if name == "take_in":
            return await self._take_in_call(ctx, call_id, args)
        raise ToolError(f"unknown tool: {name}")

    async def _update_plan(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """The update_plan tool: the Orchestrator's plan, shown to the user as its own words.
        It is shown in its window, as a CLI's own plan is (`_show_live`), till the
        turn ends (`_lead_tools_forget`), and stays on record as the call's own arguments, as shown,
        brought together with the list as it stood (`plan_list.brought_up`): the chat's steps are
        the request's last such call. Under a wholly new list, the agents of the old one's steps
        are of none. Changes nothing else. The model gets `PLAN_SHOWN`, what KOLONİ kept
        of an approved plan's steps and which steps went back to pending (`taken_back`). ToolError
        where `steps` holds no step, or one with no words (seen of agy: three calls in a row), or
        nobody can tell which of the approved plan's they are (`plan_list.nobodys`)."""
        given = plan_list.shown_steps(args.get("steps"))
        if not given:
            raise ToolError("steps: the plan's steps, each {step, status}")
        with self._factory() as session:
            runs = request_of(session, ctx.run_id)
            before, points, approved = self._list_so_far(session, runs)
            on_steps = select(Agent.id).where(Agent.run_id.in_(runs), Agent.step.is_not(None))
            begun = plan_list.begun((*given, *before)) or session.scalar(on_steps.limit(1))
            if approved:
                given = plan_list.in_plans_words(given, _as_sent(session, ctx), approved)
        # (Nobody goes by its numbers yet: a list sent anew has its own.)
        if self._plans(ctx) or not (approved or begun):
            before = []
        if plan_list.nobodys(given, before, approved):
            raise ToolError(plan_list.NO_IDS.format(steps=plan_list.told(before)))
        steps, told = plan_list.brought_up(given, before, approved)
        said, not_met = plan_list.shown_points(args.get("done_when"))
        points = said or points  # (left unsaid, it stands)
        if any(not one["step"].strip() for one in steps):
            raise ToolError(BLANK_STEP)
        kept = {"steps": steps} | ({"done_when": points} if points else {})
        self._set_call(ctx.cid, call_id, arguments=json.dumps(kept, ensure_ascii=False))
        self._show_steps(ctx, steps)
        if plan_list.begun_anew(steps, before):
            canvas_tool.forget_steps(self, ctx)
            if names := self._off_the_old_steps(ctx):
                told += plan_list.LET_GO.format(names=", ".join(names))
        await self._document_marked(ctx, steps, approved)
        done = sum(one["status"] == "completed" for one in steps)
        most = sum(one["status"] != plan_list.LEFT_OUT for one in steps)
        told += plan_list.taken_back(steps, before)
        # (Of a plan nobody approved yet, none is to be ticked.)
        waits = ctx.run_id in self._plan_waits or self._plans(ctx)
        shown = PLAN_SHOWN.format(k=done, m=most) + (PLAN_OPEN if done < most and not waits else "")
        return shown + told + not_met

    def _off_the_old_steps(self: "AgentRunner", ctx: Ctx) -> list[str]:
        """The request's agents are of no step, those at work too, whose names it returns: their
        numbers were the steps of a list that is gone. A message to one may name its step here."""
        with self._factory() as session:
            old = session.execute(
                select(Agent.id, Agent.name, Agent.status).where(
                    Agent.run_id.in_(request_of(session, ctx.run_id)),
                    Agent.step.is_not(None),
                )
            ).all()
        for agent_id, _name, _status in old:
            self._set_agent(ctx.cid, agent_id, step=None)
        return [name for _id, name, status in old if status not in AGENT_TERMINAL]

    async def _document_marked(
        self: "AgentRunner", ctx: Ctx, steps: list[dict], approved: dict[int, str]
    ) -> None:
        """The boxes of an approved plan's or design's document, set by the request's list as it now
        stands (`plan_document.mark`). What is in its way is logged."""
        if not (approved and ctx.root):
            return
        with self._factory() as session:
            message = work_message(session, ctx.run_id) or ""
        if (document := PLAN_KEPT.match(message)) is None:
            return
        done = {one["id"] for one in steps if one["status"] == "completed"}
        name, plan = document[1].replace("\\", "/"), approved_text(message)
        secrets = self.given_spellings()
        try:
            await asyncio.to_thread(plan_document.mark, ctx.root, name, plan, done, secrets)
        except Exception:  # (the user's file: whatever became of it, the list stands)
            log.warning("a plan's document was not marked", exc_info=True)

    def _show_steps(self: "AgentRunner", ctx: Ctx, steps: list[dict]) -> None:
        """The steps in its window, till its turn ends (`_lead_tools_forget`)."""
        self._planned[ctx.run_id] = ctx
        self._show_live(ctx, {"type": "live", "plan": steps})

    @staticmethod
    def _list_so_far(session, answers: list[str]) -> tuple[list[dict], list[dict], dict[int, str]]:
        """The steps those answers of a request showed last ([]: none did; none of an answer whose
        plan is on its card, or on a later one's: `_plan_goes_on`), when it is done (`done_when`),
        and the words of those KOLONİ listed from its approved plan, by their number."""
        runs = session.scalars(select(Run).where(Run.id.in_(answers))).all()
        chat, of = {one.conversation_id for one in runs}, Run.plan["of"].as_string()
        moved = session.scalars(select(of).where(Run.conversation_id.in_(chat), of.in_(answers)))
        gone = {*moved, *(one.id for one in runs if one.plan)}
        rows = _lists_shown(session, [one.id for one in runs if one.id not in gone])
        plan = next((said for said, made in rows if made.startswith(LISTED_CALL)), None)
        approved = json.loads(plan)["steps"] if plan else []
        last = json.loads(rows[-1][0]) if rows else {"steps": []}
        words = {one["id"]: one["step"] for one in approved}
        return last["steps"], last.get("done_when") or [], words

    def _cut_why(self: "AgentRunner", session, run_id: str, answers: list[str], at) -> str:
        """Why the work of the request `answers` stopped before it was done, as it stood at `at`, by
        its newest answer `run_id` (a key of `CUT_BY`): that did not end well, or an agent was cut
        off after it had ended. One that ended well and showed no steps of its own (a question's)
        leaves the work as the answer it went into did. "": none of it, something of it was at work
        then, its steps are all done, or it showed none and is no approved plan's."""
        steps, points, _approved = self._list_so_far(session, answers)
        if _all_done(steps, points) or len(steps) < 2 and not plan_work(session, run_id):
            return ""
        runs = {one.id: one for one in session.scalars(select(Run).where(Run.id.in_(answers)))}
        agents = session.scalars(select(Agent).where(Agent.run_id.in_(answers))).all()
        below = [one for one in agents if one.depth]
        if any(x.ended_at > at if x.ended_at else x.status not in AGENT_TERMINAL for x in below):
            return ""
        spent = {x.id for x in agents if x.status == "failed" and x.failure in ACCOUNT_LIMITS}
        cut = [one for one in below if one.status == "interrupted" or one.id in spent]
        showed = select(ToolCall.run_id).where(ToolCall.run_id.in_(answers))
        done = ToolCall.name == "update_plan", ToolCall.status == "succeeded"
        listed = set(session.scalars(showed.where(*done)))
        run = runs.get(run_id)
        while run and run.status == "completed":
            if late := [one for one in cut if one.ended_at > run.ended_at]:
                return "limit" if late[0].id in spent else "interrupted"
            if run.woken or not listed or run.id in listed:
                return ""
            run = runs.get(run.woken_by or "")
        if run and any(one.run_id == run.id and one.id in spent for one in agents if not one.depth):
            return "limit"
        return run.status if run and run.status in CUT_BY else ""

    def _plan_listed(self: "AgentRunner", ctx: Ctx) -> None:
        """An approved plan's work begins: KOLONİ puts its steps on the request's list itself,
        by the plan's own numbers, as the user approved them (`plan_document.approved_steps`) - the
        Orchestrator goes on with them (`PLAN_LISTED`) - and what each waits for and who does it as
        it sent them with the plan (`plan_list.as_proposed`). Its own kind of call (`LISTED_CALL`).
        Not where the plan is no list of steps, nor for one with no update_plan to go on with it."""
        with self._factory() as session:
            message = work_message(session, ctx.run_id)
            if (
                message is None
                or not session.get_one(Run, ctx.run_id).users_click
                or not self._at_work_open(ctx)
                or not getattr(ctx.model, "collaborates", True)
            ):
                return
            plan = approved_text(message)
            steps = _steps_of(plan)
            if not steps:
                return
            card, sent = _proposed_steps(session, ctx.cid, plan)
            steps = plan_list.as_proposed(steps, _steps_of(plan, whole=True), card, sent)
            note = Message(
                conversation_id=ctx.cid,
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                role="assistant",
                content="",
            )
            session.add(note)
            session.commit()
            message_id, payload = note.id, message_out(note)
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", payload)
        request = ToolCallRequest(
            f"{LISTED_CALL}{uuid.uuid4().hex[:16]}",
            "update_plan",
            json.dumps({"steps": steps}, ensure_ascii=False),
        )
        ((call_id, _payload),) = self._record_calls(ctx, message_id, [request])
        self._set_call(ctx.cid, call_id, status="succeeded", started_at=now(), ended_at=now())
        self._show_steps(ctx, steps)

    def _on_step(
        self: "AgentRunner", ctx: Ctx, agent: Ctx, args: dict, opened: bool = False
    ) -> None:
        """spawn_agent's and message_agent's `step`, on the agent's record: which step of its list
        the Orchestrator says it works on. None said for one it opens now: the one step left that
        is meant for its role, or the one step in progress, if there is just one - seen live, three
        of a step's agents stood beside the map, and the step read "By the Orchestrator". It is
        told which (`_step_said`). It may say the number a step had before the plan was approved
        (`plan_list.meant`)."""
        if ctx.depth:
            return
        step, role = plan_list.number(args.get("step")), title_of(agent.role)
        with self._factory() as session:
            steps, _points, approved = self._list_so_far(session, request_of(session, ctx.run_id))
            sent = _as_sent(session, ctx) if step and approved else {}
        step = plan_list.meant(steps, sent, step, role)
        if step is None and opened:
            left = [one for one in steps if one["status"] not in plan_list.OVER]
            meant = [one for one in left if plan_list.is_for(one, role)]
            going = [one for one in left if one["status"] == "inProgress"]
            step = next((own[0].get("id") for own in (meant, going) if len(own) == 1), None)
        if step:
            self._set_agent(agent.cid, agent.agent_id, step=step)

    def _step_said(self: "AgentRunner", session, agent: Ctx) -> str:
        """The step an agent was opened for, back to its opener in the list's own words: seen live,
        haiku gave two of step 3 the number 4, and the map showed them at a later step."""
        if (step := session.get_one(Agent, agent.agent_id).step) is None:
            return ""
        steps, _points, _approved = self._list_so_far(session, request_of(session, agent.run_id))
        words = next((one["step"] for one in steps if one.get("id") == step), None)
        return plan_list.ON_STEP.format(id=step, words=words) if words else ""

    def _steps_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The steps an earlier answer of this request showed last, for one a report woke
        (`STEPS_SO_FAR`) or the user's message into its work started (`STEPS_GO_ON`; `STEPS_CUT`
        where that work was cut short, an approved plan's with no list too): its own list
        to go on with, as the page has it (`stepList.ts`: the newest, and one step is no list),
        with all it said of them. The same at each step of the answer. "" where none was shown, all
        are done - and every point of `done_when` met - or it has no update_plan."""
        if not self._at_work_open(ctx):
            return ""
        earlier = [one for one in request_of(session, ctx.run_id) if one != ctx.run_id]
        steps, points, _approved = self._list_so_far(session, earlier)
        run, listed = session.get_one(Run, ctx.run_id), plan_list.told(steps, points)
        if not run.woken and (why := self._cut_why(session, run.woken_by, earlier, run.started_at)):
            other = OTHER_WORK[session.get_one(Conversation, ctx.cid).plan_first != "off"]
            return STEPS_CUT.format(why=CUT_BY[why], other=other, steps=listed or "(none shown)")
        if len(steps) < 2 or _all_done(steps, points):
            return ""
        if self._after_limit.get(run.id):
            return STEPS_LEFT.format(steps=listed)
        return (STEPS_SO_FAR if run.woken else STEPS_GO_ON).format(steps=listed)

    # --- the turn's git, and the git tool's pr_comments --------------------------

    async def _git_start(self: "AgentRunner", ctx: Ctx) -> None:
        """The project's git as the turn begins: what a CLI of it is told, and what its end is
        compared with. Once a turn, by its Orchestrator, before any agent of the turn works
        (`_attempt`: where Stop is taken) - never at an agent's steps. A folder with no `.git`
        is not looked at (no thread); one that is, in a thread: `git.where` keeps to its own
        time limit.
        shortcut: also a turn none of whose agents turns out to be a CLI or run a command;
        which will is not known yet as it begins.
        It also records, where gh is installed, whether the project's origin is on GitHub -
        git's pr_comments goes by it, the same all through the turn (`_pr_offered`). What a
        push goes by as it begins ("push", `push_judge.at_start`): a push of the feature branch
        the judge decides is compared with it (`_push_takes`) - a turn with no git read has
        none: refused. A git that did not answer in time is not known, not none (`_git_late`),
        and on the log."""
        await self.cut_off_over(ctx.cid)  # (its branches as they wait: before git is looked at)
        if ctx.root is None or ctx.run_id in self._git_at:
            return
        self._git_at[ctx.run_id] = None  # (None: no git, or not read - nothing to compare)
        if os.path.lexists(Path(ctx.root) / ".git"):
            # Once more where the look gave up: past LOOK_SECONDS on a busy machine (5.03 s,
            # measured 15 Dec) a repository read as none costs the turn its git - its agents
            # waited for, no git tool, no end compared. The top bar's look stays one.
            # Still none: looked at again where it is needed, not here (`_git_look_again`).
            began, late, timed_out = time.monotonic(), False, False
            for _again in range(2):
                try:
                    self._git_at[ctx.run_id] = await asyncio.to_thread(git.looked, Path(ctx.root))
                    late = False
                except git.NotInTime:
                    late = timed_out = True
                if self._git_at[ctx.run_id] is not None:
                    break
            if late:
                self._git_late[ctx.run_id] = None
            if timed_out:
                log.warning(
                    "run %s: git did not answer in time as the turn began: %s after %.1f s",
                    ctx.run_id,
                    "not known" if late else "known the second time",
                    time.monotonic() - began,
                )
        if (seen := self._git_at[ctx.run_id]) is None:
            self._others_dirty.pop(ctx.cid, None)  # (nor what is changed in it: not known now)
            return
        if not ctx.depth:  # (`_pr_offered`)
            with contextlib.suppress(git.NotInTime):  # (the turn goes on without pr_comments)
                self._on_github[ctx.run_id] = await asyncio.to_thread(_on_github, Path(ctx.root))
        seen["push"] = await asyncio.to_thread(push_judge.at_start, Path(ctx.root))
        seen["nameless"] = await asyncio.to_thread(git.nameless, Path(ctx.root))  # (`git_prompt`)
        await asyncio.to_thread(self._changed_before, ctx.cid, Path(ctx.root))

    def _changed_before(self: "AgentRunner", cid: str, root: Path) -> None:
        """Keep which files hold someone else's uncommitted change as an answer of the chat begins
        (`waiting.Began`): all that are changed, but those a command of its earlier answers built
        (`waiting.built`) or that were written as one ran (`waiting.made_in_answers`) - one answer
        may make a file, the next commit it. Not known where git does not
        say; the first answer since KOLONİ started, or in another folder, begins anew.
        shortcut: one row a chat, in memory till KOLONİ stops; drop the oldest if that is felt."""
        was, earlier = self._others_dirty.pop(cid, (root, None))
        began = earlier if was == root else None
        at, found = now(), git.changes(root)
        if found is None:
            return
        paths = [path for one in found for path in (one["path"], one.get("was")) if path]
        ours = waiting.built(self._factory, cid, root, paths, began)
        ours |= waiting.made_in_answers(self._factory, cid, root, paths, began)
        dirty = {waiting.path_key(path) for path in paths if path not in ours}
        self._others_dirty[cid] = root, (began[0] if began else at, dirty)

    def _git_began(self: "AgentRunner", cid: str) -> waiting.Began:
        """What `_changed_before` keeps of the chat; None: not known."""
        return self._others_dirty.get(cid, (None, None))[1]

    def _git_unread(self: "AgentRunner", run_id: str) -> bool:
        """Whether the project has a `.git` and git has not answered in this turn yet: it is not
        known whether it is a repository - never told as none."""
        return self._git_late.get(run_id, {}) is None

    def _git_seen(self: "AgentRunner", run_id: str) -> dict | None:
        """The project's git as the turn began, or as a later look read it. Not for what is
        compared with the turn's start - a push, the turn's end: that is `_git_at`."""
        return self._git_at.get(run_id) or self._git_late.get(run_id)

    async def _git_look_again(self: "AgentRunner", ctx: Ctx) -> bool:
        """Where git did not answer as the turn began, one more look, now that it is needed - an
        agent to open, the git tool -, within LOOK_AGAIN_SECONDS. Whether it is known now."""
        if self._git_unread(ctx.run_id):
            root = Path(ctx.root or ".")
            with contextlib.suppress(git.NotInTime):
                seen = await asyncio.to_thread(git.looked, root, LOOK_AGAIN_SECONDS)
                # (not where another call read it meanwhile, or the turn is over)
                if self._git_unread(ctx.run_id):
                    self._git_late[ctx.run_id] = seen or {}
                    # (kept first: this running out of time takes nothing of the look back)
                    if seen:
                        self._on_github[ctx.run_id] = await asyncio.to_thread(_on_github, root)
            if self._git_unread(ctx.run_id):
                self._git_still_slow.add(ctx.run_id)
        return not self._git_unread(ctx.run_id)

    async def _read_pr_feedback(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """git's pr_comments: one pull request's reviews, comments, line comments and checks, read
        with the user's own gh off the event loop (`pr_feedback.read`) - data, masked, cut, framed.
        Only where it was offered (gh installed, origin on GitHub: `_git_start`); else, or where gh
        is not logged in or the pull request is another repository's, refused with why. A missing
        `pr` is refused too. What reads like orders in it warns the user."""
        raw = args.get("pr")
        if not isinstance(raw, str | int) or isinstance(raw, bool) or not str(raw).strip():
            raise ToolError("missing required argument: pr")
        root = Path(ctx.root or ".")
        if not self._on_github.get(ctx.run_id):
            _repo, why = await asyncio.to_thread(git.pr_ready, root)
            raise ToolError(f"pr_comments is not available: {why or git.NO_ANSWER}")
        try:
            text, said = await asyncio.to_thread(pr_feedback.read, root, str(raw))
        except git.Refused as refused:
            raise ToolError(str(refused)) from None
        # (anyone on the internet writes there: the user is warned, as of a page or an MCP tool)
        self._orders(ctx, "web", "a pull request's reviews and comments", said, call_id)
        return text

    # --- ask_advisor ---------------------------------------------------------------

    async def _ask_advisor(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The ask_advisor tool: a second model's advice. An advisor paid per token
        (`providers.per_token`) is asked at most the user's `advisor.asks_most` times a turn
        (counted once it is picked, before anything is awaited: a CLI may call twice at once; one
        more is refused, `advisor.TOO_MANY`); one on a subscription, a plan or this machine is
        never counted. A missing `question` or `summary` is refused. Who is asked
        is `advisor.pick`'s - only a model that answers with its tools off, on another provider
        than the Orchestrator's unless the user chose it - and what it is sent is masked, as data
        (`advisor.prompt`); its request is KOLONİ's own in the turn (`_own_request`: under its
        model on Usage, in the turn's spend). Where none can be asked now - no model, no room, the
        turn past its token limit, no answer in its time - the Orchestrator is told so and goes
        on: never a failure, never a wait; why, where it is the room or the turn's tokens, only
        in the chat (KOLONİ's line, which no agent is given). Its answer is data: masked, cut,
        quoted, marked where it reads like orders."""
        summary, question = args.get("summary"), args.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ToolError("missing required argument: question")
        if not isinstance(summary, str):
            raise ToolError("missing required argument: summary")
        found = self._advisor_of(ctx)
        if found == advisor.NO_MODEL:
            return advisor.NOT_NOW.format(why=found)
        if isinstance(found, str):
            # (its provider's room, the turn's tokens: the user's to read, never the agent's -
            # it would learn when Full auto's judge is off, and time its commands)
            self._koloni_line(ctx.cid, ctx.run_id, advisor.NOT_ASKED_SAID.format(why=found))
            return advisor.NOT_NOW_PLAIN
        asking, mode, steps, paid, most = found
        if paid:  # (none awaited since it was picked: two asks at once are both counted)
            asked = self._advised.get(ctx.run_id, 0)
            if most is not None and asked >= most:
                raise ToolError(advisor.TOO_MANY.format(most=most))
            self._advised[ctx.run_id] = asked + 1
        mask = advisor.mask  # (`\\"` read as `"`: escaped JSON hid a secret's shape)
        at_work = self._still_at_work(ctx)
        sent = advisor.prompt(
            advisor.cut(mask(summary), advisor.SUMMARY_MOST),
            advisor.cut(mask(question), advisor.QUESTION_MOST),
            [advisor.cut(mask(one), advisor.STEP_MOST) for one in steps],
            mask(at_work) if at_work else None,
        )
        said = await self._advice(ctx, asking, mode, sent)
        if said is None or not said.strip():
            return advisor.NOT_NOW.format(why=LATE if said is None else "it gave no answer")
        answer = advisor.cut(mask(said.strip()), advisor.ANSWER_MOST)
        # (looked at as written, every rule: a model of another provider's, not an agent's)
        marked = f"{injection.NOTE}\n" if injection.scan(said) else ""
        return advisor.ANSWERED.format(
            who=f"{asking.provider} · {asking.model_name}", answer=marked + quoted(answer)
        )

    def _advisor_of(
        self: "AgentRunner", ctx: Ctx
    ) -> "tuple[Ctx, str | None, list[str], bool, int | None] | str":
        """Whom the advisor is now, how its provider runs, the Orchestrator's last steps to send
        it, whether it is paid per token and the user's most asks of such a one (None: no limit) -
        or why none can be asked (`_risk_no_room`'s, as Full auto's judge is held)."""
        with self._factory() as session:
            conversation = session.get_one(Conversation, ctx.cid)
            try:
                would = would_run(session, find_role(session, LEAD), conversation)
            except OwnStop:  # (no provider at all)
                return advisor.NO_MODEL
            picked = advisor.pick(
                session, would, self.providers, advisor.chosen(session), ctx.provider_id
            )
            if picked is None:
                return advisor.NO_MODEL
            project = session.get(Project, conversation.project_id or "")
            if project is not None and (why := self._risk_no_room(session, ctx, picked, project)):
                return why
            asking, mode = self._on(session, ctx, *picked)
            paid = per_token(session.get_one(Provider, picked[0].provider_id))
            most = advisor.asks_most(session)
            calls = session.execute(
                select(ToolCall.name, ToolCall.arguments, ToolCall.status, ToolCall.result)
                .where(
                    ToolCall.run_id == ctx.run_id,
                    ToolCall.agent_id == ctx.agent_id,
                    ToolCall.name != "ask_advisor",  # (its own answers are not sent back to it)
                    ~ToolCall.provider_call_id.startswith(LISTED_CALL),  # (KOLONİ's, not its)
                )
                .order_by(literal_column("tool_calls.rowid").desc())
                .limit(advisor.STEPS_MOST)
            ).all()
        # (each string of its arguments masked as it is: JSON hid a secret's shape - `masked_call`)
        steps = [
            f"{name}({advisor.masked_call(arguments)}) -> {status}: "
            + advisor.masked_call(result or "")
            for name, arguments, status, result in reversed(calls)
        ]
        return asking, mode, steps, paid, most

    async def _advice(
        self: "AgentRunner", ctx: Ctx, asking: Ctx, mode: str | None, sent: str
    ) -> str | None:
        """The advisor's one request, tool-less, in its time (a CLI's start counts in it): what it
        said, its thinking taken off - None where it did not answer in time or failed. On record
        as KOLONİ's own request either way; Stop goes on as Stop."""
        try:
            try:
                limit = advisor.API_SECONDS if mode is None else advisor.CLI_SECONDS
                async with asyncio.timeout(limit):
                    said, answer = await ask_once(
                        asking.model,
                        asking.model_name or "",
                        [
                            {"role": "system", "content": ADVICE},
                            {"role": "user", "content": sent},
                        ],
                    )
            except BaseException:
                self._own_request(ctx, asking, mode, None)  # sent, and not heard out
                raise
            self._own_request(ctx, asking, mode, answer)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("run %s: the advisor was not answered", ctx.run_id, exc_info=True)
            return None
        return _answer(said)

    # --- mark_findings --------------------------------------------------------------

    def _numbered(self: "AgentRunner", ctx: Ctx, agent_id: str, found: list[dict] | None) -> str:
        """What the opener of `agent_id` is told of what it just found, each by its number, and to
        say what became of it where `mark_findings` is the opener's. None: it was no look."""
        if found is None:
            return ""
        marks = self._at_work_open(ctx) and self._opens_agents(ctx)
        with self._factory() as session:
            return findings_marked.numbered(session, ctx.cid, agent_id, found, marks)

    def _mark_findings(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The mark_findings tool: what became of an agent's findings, kept on each of them and
        shown to the user as the Orchestrator's word. KOLONİ checks none of it, and asks for none
        that is not said."""
        with self._factory() as session:
            said, rows, newest = findings_marked.mark(session, ctx.cid, args, _line)
            session.commit()
            changed = [(row.run_id, channel_message_out(row)) for row in rows]
        for run_id, payload in changed:
            # (The page puts it in the place of the one it has.)
            self.bus.emit(ctx.cid, run_id, "channel.created", payload)
        for agent_id, findings in newest.items():
            self._set_agent(ctx.cid, agent_id, findings=findings)
        return said

    # --- note_decision --------------------------------------------------------------

    def _note_decision(self: "AgentRunner", ctx: Ctx, call_id: str, args: dict) -> str:
        """The note_decision tool: a row of Decided for you (`app.nights.decisions`) - who and when
        KOLONİ's, what and why the Orchestrator's words, masked, on one line, cut at LINE_MOST.
        ToolError for a missing `what` or `why`. It only adds: nothing here changes or deletes a
        row, and the row changes nothing by itself; its OK and Change are the user's, from the
        app's own page (`api.decisions`).
        shortcut: Ready for you reads the row when it reads its log again (its chips, a focus, the
        board's count every 5 s); send an event if a row is seen to come late."""
        what, why = args.get("what"), args.get("why")
        if not isinstance(what, str) or not what.strip():
            raise ToolError("missing required argument: what")
        if not isinstance(why, str) or not why.strip():
            raise ToolError("missing required argument: why")
        replaces = args.get("replaces") or None
        with self._factory() as session:
            old = None
            if replaces is not None:
                # (one the user saw or Changed too: their Change names its id to the Orchestrator)
                one = _standing(ctx.cid, seen=True).where(NotedDecision.id == str(replaces))
                old = session.scalar(one)
                if old is None:
                    raise ToolError(NOT_REPLACED.format(id=quoted(_line(str(replaces)))))
            row = NotedDecision(
                run_id=ctx.run_id,
                agent_id=ctx.agent_id,
                tool_call_id=call_id,
                what=_line(what),
                why=_line(why),
            )
            session.add(row)
            session.flush()
            if old is not None:
                old.replaced_by = row.id
            session.commit()
            told = NOTED.format(id=row.id, what=quoted(row.what))
            return told + (REPLACES.format(id=old.id) if old is not None else "")

    def _spec_told(self: "AgentRunner", session, ctx: Ctx) -> str:
        """How to agree on the work first, where the chat has Spec and plan on (`SPEC_AND_PLAN`) -
        as it is set now: switched in the middle, the next step or answer is told so. Not in a chat
        with no folder, nor in a plan answer Plan first queued before the switch, nor in the work
        of an approved one: that is agreed on, and its message says how it goes. Where it is not
        on, when the user's words ask for it (`AGREE_PROMPT`, beside agree_first). And when to try
        a job several ways (`WAYS_PROMPT`, beside try_ways). And what /grill and /explain are, with
        no folder too (`TALKS_PROMPT`), and with one /onboarding (`ONBOARDING_PROMPT`); and in an
        approved plan's work, its steps as KOLONİ listed them (`PLAN_LISTED`), or to show them
        (`PLAN_STEPS`)."""
        on = session.get_one(Conversation, ctx.cid).plan_first == "spec"
        run = session.get_one(Run, ctx.run_id)
        talks = not (run.plan_turn or ctx.answering or ctx.discussion)
        work = bool(ctx.root) and talks
        # (the day by this machine's clock, as the user's files are dated: no model knows it)
        agreed = work and (on or run.users_click) and plan_work(session, run.id)
        told = []
        if on and work and not agreed:
            told.append(SPEC_AND_PLAN.format(today=date.today().isoformat()))
        if self._by_words(session, ctx):
            told += [] if on else [AGREE_PROMPT]
            told += [WAYS_PROMPT] if self._opens_agents(ctx) else []
        if talks and not (ctx.depth or run.task_id):
            told += [TALKS_PROMPT, ONBOARDING_PROMPT] if ctx.root else [TALKS_PROMPT]
        if agreed and run.users_click:
            _last, _points, steps = self._list_so_far(session, [run.id])
            listed = "\n".join(f"{at}. {step}" for at, step in steps.items())
            told.append(PLAN_LISTED.format(steps=listed) if steps else PLAN_STEPS)
        return "\n\n".join(told)

    def _noted_told(self: "AgentRunner", session, ctx: Ctx, has: set[str]) -> str:
        """The decisions noted for the user earlier in this chat that still stand (not seen, not
        replaced), told to the Orchestrator once in an answer to the user's word - with
        note_decision's `replaces` to record what their word decides otherwise (`STANDING_NOTED`).
        Made once a turn: its instructions stay the same at each step. "" where none stands."""
        if ctx.depth or ctx.answering or ctx.discussion or "note_decision" not in has:
            return ""
        if (made := self._noted_said.get(ctx.run_id)) is not None:
            return made
        rows = []
        if session.get_one(Run, ctx.run_id).by_user:
            found = session.scalars(
                _standing(ctx.cid)
                .where(NotedDecision.run_id != ctx.run_id)
                .order_by(NotedDecision.created_at.desc())
                .limit(STANDING_MOST)
            )
            rows = [f"decision {one.id}: {quoted(one.what)}" for one in found]
        made = self._noted_said[ctx.run_id] = (
            STANDING_NOTED.format(rows="; ".join(rows)) if rows else ""
        )
        return made

    def _opened_told(self: "AgentRunner", session, ctx: Ctx, has: set[str]) -> str:
        """The roles that are off and open in this chat now, a line for each (`ROLE_OPEN_HERE`):
        a CLI may read close_role's description only once it reaches for the tool (seen live:
        native Claude Code said "I won't use it again" and closed nothing)."""
        if "close_role" not in has:
            return ""
        names = self._named(session, ctx.run_id)
        here = [role.name for role in list_roles(session) if role.name.casefold() in names]
        return "\n".join(ROLE_OPEN_HERE.format(role=title_of(name)) for name in here)

    # --- suggest_preference -------------------------------------------------

    def _refuse_of_a_role(self: "AgentRunner", session, ctx: Ctx, did: str) -> None:
        """ToolError, once, in an answer that closed a role (close_role): its words were kept for
        every chat of the project too (seen live). Called again, the model has judged them: kept.
        shortcut: a wish sent before close_role is kept (seen in the chat, with Undo)."""
        calls = select(ToolCall.id).where(ToolCall.run_id == ctx.run_id)
        shut = calls.where(
            ToolCall.name == "close_role",
            ToolCall.origin == "koloni",
            ToolCall.status == "succeeded",
        )
        asked = calls.where(
            ToolCall.name == "suggest_preference", ToolCall.result.contains(ROLE_CLOSED_HERE)
        )
        if did != "not_kept" and session.scalar(shut) and not session.scalar(asked):
            raise ToolError(ROLE_CLOSED_HERE)

    def _suggest_preference(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The suggest_preference tool: a line for the user's preferences or this project's rules
        from their own words, in a turn they started from KOLONİ's page or an approved plan's work
        they wrote into. Only a `quote` found in one sentence of their own prose of this turn
        (`preference_words.sentence_of`: not a fenced, `>`-quoted, indented or backticked line -
        what they pasted) in what they typed of their messages (`preference_words.users_own`) may be
        added by itself; any other waits on the card with the model's `line` - its `quote` where it
        sent none - (`_heard`) and the note that it is the Orchestrator's wording
        (`preference_words.WORDED`): a wish for this project goes into the project's rules on the
        user's This project (`preference_words.by_click`).
        The Orchestrator judges `standing` and `scope`; what KOLONİ does with a sentence of theirs
        is `preference_words.decided`'s:
        - not standing: nothing kept - the record and KOLONİ's line in the chat say "not kept,
          for this task only", with Keep it anyway on the page;
        - at their setting "add" (the default): their sentence itself - never the model's wording -
          is kept at once, unconfirmed (no judge reads it until their Keep as mine), and the chat's
          line says so, with Undo: scope "all" in Your preferences, scope "project" for this
          project's agents (`preference_words.by_itself`) - its rules, which the judges read, are
          written on the user's click alone;
        - at "ask": a card (This project / Every project / Not now), with their sentence for this
          project, `line` for every one.
        Masked, on one line, cut; one that reads like orders to an agent refused
        (`injection.scan`: a preference reaches the judges once confirmed); one kept already
        (`preference_words.held`) said to be so, with no card; one that waits already refused. On
        the record (`noted_by`): the masked quote and sentence (words shown, a piece of a sentence:
        `not_own`, a fact), `standing`, `scope` and what KOLONİ did (`did`); the user's answer is
        its decision. The record is the one `memory.suggest_preference` makes for the summariser,
        with the Orchestrator named as its origin."""
        quote = args.get("quote")
        if not isinstance(quote, str) or len(preference_words.plain(quote)) < QUOTE_LEAST:
            raise ToolError(f"quote: {OWN_SENTENCE}")
        standing, scope = args.get("standing"), args.get("scope")
        if not isinstance(standing, bool) or scope not in preference_words.SCOPES:
            raise ToolError(STANDING_SCOPE)
        with self._factory() as session:
            project = project_of(session, session.get_one(Conversation, ctx.cid))
            if project is None or not preference_words.users_own(session, ctx.run_id):
                raise ToolError(NOT_THEIRS)
            sentence, did, not_own, worded = _heard(session, ctx, quote, standing, scope)
            self._refuse_of_a_role(session, ctx, did)
            line = args.get("line") if worded else sentence
            if sentence is None and (not isinstance(line, str) or not line.strip()):
                line = quote.strip()  # (no line: its quote is the Orchestrator's wording shown)
            if not isinstance(line, str) or not line.strip():
                raise ToolError("missing required argument: line")
            said = preference_words.kept_line(line)
            if injection.scan(line) or injection.scan(said):
                raise ToolError(READS_AS_ORDERS)
            if preference_words.held(session, project, said, scope):
                return ALREADY_KEPT.format(line=quoted(said))
            noted_by = {
                "provider_name": ctx.provider,
                "model_id": ctx.model_name,
                "quote": preference_words.kept_line(quote),
                **{"standing": standing, "scope": scope, "did": did},
            }
            try:
                if did == "added":  # (one that does not fit leaves no record behind)
                    if scope == "project":
                        preference_words.check_here(session, project, said)
                    else:
                        preference_words.preferences_with(session, said)
                record = kept.suggest_preference(
                    session,
                    project.id,
                    said,
                    run_id=ctx.run_id,
                    conversation_id=ctx.cid,
                    noted_by=noted_by,
                )
                # (the Orchestrator's, not the summariser's: the Memory page names who it was)
                record.origin, record.agent_id = "agent", ctx.agent_id
                _where_heard(record, sentence, not_own, worded)
                told = _preference_told(session, ctx, record, did, said)
            except kept.Refused as refused:
                raise ToolError(str(refused)) from None
            session.commit()
            line_said = message_out(told) if told is not None else None
            project_id = project.id
        if line_said is not None:
            self.bus.emit(ctx.cid, ctx.run_id, "message.completed", line_said)
        self.bus.emit(ctx.cid, ctx.run_id, "memory.changed", {"project_id": project_id})
        added = KEPT_HERE_TOLD if scope == "project" else ADDED_TOLD
        answer = {"added": added, "not_kept": NOT_KEPT_TOLD}.get(did, SUGGESTED)
        heard = HEARD_FROM.format(fact=not_own) if not_own else OWN_WORDS
        return answer.format(line=quoted(said), heard=heard)

    def _note_model(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The note_model tool: a word of the user's on a model, kept as its note (`model_notes`).
        Only from a turn suggest_preference takes one from, with a `quote` found in one sentence of
        their own prose of it, as suggest_preference's; the wording is the Orchestrator's ("this"
        says nothing to who reads it later), shown with that sentence in the chat, with Undo.
        shortcut: written at once also where new preferences are to be asked first; a card of its
        own if that is missed."""
        model, note, quote = (args.get(key) for key in ("model", "note", "quote"))
        if not isinstance(model, str) or not isinstance(note, str):
            raise ToolError("model and note: both are needed")
        if not isinstance(quote, str) or len(preference_words.plain(quote)) < QUOTE_LEAST:
            raise ToolError(f"quote: {OWN_SENTENCE}")
        if injection.scan(note):
            raise ToolError(READS_AS_ORDERS)
        with self._factory() as session:
            theirs = preference_words.users_own(session, ctx.run_id)
            if not theirs:
                raise ToolError(NOT_THEIRS)
            message, sentence = preference_words.sentence_of(theirs, quote) or ("", "")
            # (Nobody looks at it on a card first, as at a preference: words of others are refused.)
            if (
                not sentence
                or preference_words.not_own(message, sentence) == preference_words.SHOWN
                or preference_words.pasted(session, ctx.run_id, message, sentence)
            ):
                raise ToolError(f"quote: {OWN_SENTENCE} - typed by them, not pasted or quoted")
            try:
                line, before, was = model_notes.write(session, model.strip(), note, sentence)
            except ValueError as exc:
                raise ToolError(str(exc)) from None
            if not line:
                return MODEL_NOTED_ALREADY
            told = Message(
                conversation_id=ctx.cid,
                run_id=ctx.run_id,
                role="koloni",
                content=line,
                blocks=before,
            )
            session.add(told)
            session.commit()
            shown = message_out(told)
        self.bus.emit(ctx.cid, ctx.run_id, "message.completed", shown)
        return MODEL_NOTED + (MODEL_NOTED_OVER.format(was=was) if was else "")


def _heard(
    session, ctx: Ctx, quote: str, standing: bool, scope: str
) -> tuple[str | None, str, str | None, bool]:
    """What `_suggest_preference` keeps of `quote`: the user's own sentence that holds it - of what
    they typed (`preference_words.users_own`: never a model's words the page wrote around it) -,
    what KOLONİ does (`preference_words.decided`), whether that sentence is words shown, a piece
    of one (`preference_words.not_own`) or words they pasted (`PASTED`) - a fact for the record,
    never a hold - and whether the line is the model's
    wording (an "all" card at Ask me first).
    Where the quote is in no one sentence of theirs (several, another language's wording, words
    not theirs): never added by itself - the model's `line` (else its quote) waits on the card, as
    at Ask me first, or is not kept (not standing); no sentence. ToolError where their sentence is
    too long to keep whole (a line is their sentence word for word, never cut)."""
    found = preference_words.sentence_of(preference_words.users_own(session, ctx.run_id), quote)
    if found is None:
        return None, "asked" if standing else "not_kept", None, True
    message, sentence = found
    setting = preference_words.mode(session)
    did = preference_words.decided(setting, standing)
    worded = setting == "ask" and scope == "all" and did == "asked"
    if not worded and len(sentence) > preference_words.LINE_MOST:
        raise ToolError(TOO_LONG_SAID)
    heard = preference_words.not_own(message, sentence)
    if heard is None and preference_words.pasted(session, ctx.run_id, message, sentence):
        heard = preference_words.PASTED
    return sentence, did, heard, worded


def _where_heard(record: Memory, sentence, not_own, worded) -> None:
    """On a suggestion's record, where KOLONİ heard it: their sentence, as the line is kept where it
    is the line (`own_sentence`) - words they showed or a piece of a sentence kept apart, with
    which (`not_own`): never a project's rule by a click (and a sentence over the cap: what a line
    could show of it is cut); with no sentence of theirs, the note that the line is the
    Orchestrator's wording (`WORDED`)."""
    if sentence is None:
        record.checked_how = preference_words.WORDED
        return
    whole = len(sentence) <= preference_words.LINE_MOST
    own = "sentence" if whole and not_own is None else "shown"
    record.noted_by = {
        **(record.noted_by or {}),
        own: preference_words.kept_line(sentence) if worded else record.text,
        **({"not_own": not_own} if not_own else {}),
    }


def _preference_told(session, ctx: Ctx, record: Memory, did: str, said: str) -> Message | None:
    """`_suggest_preference`'s step after its record: an added line goes into Your preferences, or
    is kept for this project, and a set-aside one ("not_kept", by the agent) is put aside - each
    with KOLONİ's line in the chat (Undo, Keep it anyway: `line_id`); a card's is none. Not
    committed."""
    if did == "asked":
        return None
    said_as = preference_words.NOT_KEPT
    if did == "added" and (record.noted_by or {}).get("scope") == "project":
        preference_words.keep_here(record)
        said_as = preference_words.KEPT_HERE
    elif did == "added":
        said_as = preference_words.ADDED
        # (added by itself, until Keep as mine: marked first, so one commit writes both)
        preference_words.mark(session, record.text)
        kept.add_preference(session, record)
        record.noted_by = {**(record.noted_by or {}), "kept_in": "all"}
    else:
        kept._retire(record, "rejected", "agent", "rejected")
    told = Message(
        conversation_id=ctx.cid,
        run_id=ctx.run_id,
        role="koloni",
        content=said_as.format(line=quoted(said)),
    )
    session.add(told)
    session.flush()
    record.noted_by = {**(record.noted_by or {}), "line_id": told.id}
    return told


def _on_github(root: Path) -> bool:
    """Whether gh is installed and the project's origin is on github.com - read from its config,
    never from GitHub: git's pr_comments asks gh whether it is logged in when it is called."""
    return git.gh() is not None and git.github_remote(root)


def _standing(cid: str, seen: bool = False):
    """The decisions noted in chat `cid` that still stand: not replaced, and - unless `seen` -
    not seen by the user."""
    found = (
        select(NotedDecision)
        .join(Run, Run.id == NotedDecision.run_id)
        .where(Run.conversation_id == cid, NotedDecision.replaced_by.is_(None))
    )
    return found if seen else found.where(NotedDecision.seen_at.is_(None))


def _line(text: str) -> str:
    """An agent's words as a noted decision keeps them: masked, on one line, cut."""
    shown = masking.masked(text)
    return shown if len(shown) <= LINE_MOST else shown[: LINE_MOST - 1] + "…"
