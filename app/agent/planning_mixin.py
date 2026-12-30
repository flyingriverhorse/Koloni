"""Agreeing on the work first because the user said so in words (0.2.3) - `PlanningMixin`: the
agree_first tool of the Orchestrator at its own work. The model reads what the user wants, in any
language; its plan - a design, where the chat has Spec and plan on - then waits on the card a plan
turn's does (`Run.plan`), or the chat's Spec and plan goes on (`Conversation.plan_first`). It turns
nothing off: that is the user's. And their yes in words to a plan turn's plan (start_plan), and
which model writes that plan (`_lead_model`)."""

from collections.abc import Collection, Sequence
from dataclasses import replace
from datetime import date, datetime
from typing import TYPE_CHECKING

from fastapi import HTTPException
from sqlalchemy import and_, literal_column, or_, select

from app.agent import asks_open, best_way_plans, open_folder, plan_document
from app.agent.best_way import ROUND_WHY
from app.agent.chain import plan_work
from app.agent.ctx import TERMINAL, Ctx
from app.agent.tiers_mixin import MOVED_ON, NOT_HAD, _with_last
from app.agent.words import SPEC_AND_PLAN
from app.db.models import (
    Agent,
    Conversation,
    FileChange,
    Message,
    Provider,
    Question,
    Run,
    ToolCall,
)
from app.llm.limits import ACCOUNT_LIMITS
from app.llm.providers import mode_of, window_said
from app.shapes.schemas import PlanApproveIn
from app.shapes.serialize import conversation_out, run_out
from app.teams.roles import ALL_TOOLS, find_role, shown_name, title_of, tools_off
from app.teams.team import Would, plans_itself, quoted, would_run
from app.toolbox.tools import ToolError, role_lines
from app.toolbox.tools_at_work import AGREE_FIRST_SCHEMA, DETAILS, PLAN_SHAPE, TRY_WAYS_SCHEMA

if TYPE_CHECKING:
    from app.agent import AgentRunner, _LeadTurn

# What a plan turn's Orchestrator is told.
PLAN_TURN = (
    "This turn is for a plan only. Read and search the project as much as you need, but "
    "change nothing. Answer with the plan alone, which the user will approve, edit or turn down. "
    "Its first line is a heading, `# ` and what the job is in two to four words: its document is "
    "named so. The plan stands under it. "
    f"{PLAN_SHAPE} What the one who does the work needs goes last, under a line that is exactly "
    f"`{DETAILS}` (that line alone is the same in every language): the files that will change, "
    "which role does which part, cases, checks, risks. The page folds that part away. The work "
    "itself starts in a later turn, once the user approves the plan. Where a plan of yours waits "
    "already, what they write is about that plan. If they approve it, call start_plan and end your "
    'answer; where their yes changes it too ("leave the last step out, then go ahead"), send the '
    "whole changed plan with the call. Where you have no start_plan, say that Approve on its card "
    "starts it. If they change it without a yes, answer with the whole plan anew, that change in "
    f"it, and its `{DETAILS}`. If they do neither (a question, a word sent by mistake), answer "
    f"only that, with no `{DETAILS}` line: the plan that waits stays on its card."
)
PLAN_MOST = 20_000  # characters
CHATS_OWN = "this chat's own model"  # (where a plan is written with no strongest model to be had)
ON_ITS_CARD = (
    "Your plan is on its card: the user approves it, changes it or turns it down there. End your "
    "answer now, in one short sentence. Change nothing and start nothing: approved, the work "
    "starts as a new answer with the plan in it."
)
HELD = (
    "refused: your plan waits for the user's word on its card, and nothing changes or starts "
    "before it. End your answer now."
)
# What such an answer may still call: KOLONİ's tools that only read - with git, its actions that do
# -, each with its own cards and rules as ever, and the plan's own two. A list of what it may use:
# a tool added later is not in it unasked.
PLAN_READS = asks_open.WHILE_ASKED | {
    *best_way_plans.OWN_READS,
    *best_way_plans.WEB_READS,
    *("command_output", "view_image", "browser_read", "browser_console", "browser_screenshot"),
    *("agree_first", "update_plan"),
}
GIT_READS = frozenset({"status", "log", "pr_comments"})
# agree_first in an answer that is none to a message of the user's, or try_ways in one that does not
# go back to one (`ChatRowsMixin._ways_open`).
NOT_ASKED = (
    "{tool} is not for this answer: it is for the user's own message, and they wrote none now. Go "
    "on without it."
)
# start_plan, answered. STARTED_BY: KOLONİ's line in the chat, over the work
# (the page keeps it out of the steps' fold by its first words: `TAKEN_AS_YES`, MessageList.tsx).
STARTED = (
    "The plan is approved, and its work starts as a new answer once this one ends. End your answer "
    "now, in one short sentence: change nothing."
)
STARTED_BY = (
    "The Orchestrator took your message {words} as your yes to the {what}, so its work starts"
    "{changed}. If you did not mean that, press Stop."
)
ANSWERED = "{words}, with your answer {answer} to {question},"  # (`words`, where it asked first)
CHANGED = " from the plan as it changed it, which stands on the card above"
STARTED_ALREADY = (
    "refused: the work of this plan starts once this answer ends. End your answer now."
)
NOT_STARTED = (
    "not started: {why}. Nothing is lost: tell the user so in a sentence. Where the plan still "
    "waits, only Approve on its card starts it now."
)
WORDS_MOST = 200  # (characters of their message, and of each other, in that line)
NONE_WAITS = "no plan of yours waits: the user decided on it on its card, or wrote again since"
NOT_SEEN = "the user wrote this message before your plan was on its card"
ENDING = "this answer is over or being stopped"
# Said after an answer whose start_plan's work never began (`chain.work_let_go`): that call's own
# result, which stays in the history, says that it starts.
NEVER_BEGAN = (
    "The work of the plan you started never began: it was stopped before its start, and the plan "
    "waits for the user's word again."
)
# Said to the chat's next answer, as the user's own decision (`_plans_refused`).
TURNED_DOWN = "The user turned down the {what} you put on its card{why}"
TURNED_DOWN_TOO = "The user turned down an earlier {what} of yours too{why}"
IN_THEIR_WORDS = ". Why, in their own words: {why}"
NO_WHY = ", and gave no reason."
SPEC_ON = (
    "Spec and plan is on in this chat now. It holds for this answer, and for a later one only "
    "where your instructions say so.\n\n"
)
# A CLI that would plan with tools of its own that act unasked, and cannot be started with
# them off.
NO_PLAN_ON = (
    "{provider} cannot write a plan here: it works with its own tools, which write files and "
    "run commands without asking, and cannot be started with them off. Choose another model "
    "for this conversation, give a model the strongest tier, or turn Plan first off."
)


def _said(words: str) -> str:
    """The user's words in KOLONİ's line: quoted, on one line, and "…" where they are cut."""
    line = " ".join(words.split())
    return quoted(line if len(line) <= WORDS_MOST else f"{line[:WORDS_MOST]}…")


def _turns_plans(session, ctx: Ctx, ends: Collection[str]) -> tuple[dict[str, tuple], Sequence]:
    """The turns `ends` in order, and those of the topic whose approved work never began: each
    with its plan and since when it runs. And which of `ends` started a plan's work."""
    topic = select(Run.topic_id).where(Run.id == ctx.run_id).scalar_subquery()
    unbegun = and_(
        Run.conversation_id == ctx.cid,
        Run.topic_id.is_not_distinct_from(topic),
        Run.users_click,
        Run.started_at.is_(None),
        Run.status.in_(TERMINAL),
    )
    turns = session.execute(
        select(Run.id, Run.plan, Run.started_at)
        .where(or_(Run.id.in_(ends), unbegun))
        .order_by(Run.created_at, literal_column("runs.rowid"))
    )
    started = select(ToolCall.run_id).where(
        ToolCall.run_id.in_(ends), ToolCall.name == "start_plan", ToolCall.status == "succeeded"
    )
    return {one: (plan, since) for one, plan, since in turns}, session.scalars(started).all()


# Why a plan turn's Orchestrator may not do what its role may (`_not_its_role`). (Seen of agy: told
# that its role may not, it believed so after the approval too, and ran no test.)
NOT_IN_A_PLAN = (
    "not in a plan answer: this answer only plans, and once the user has approved the plan you can"
)
# ...and by the Tools page, whoever asks.
SWITCHED_OFF = (
    "it is switched off on the Tools page for every project, where only the user can switch it on"
)


def _own(would: Would) -> str:
    """The Orchestrator's own model, as the reason on its row names it."""
    return "the role's own model" if would.source == "role" else CHATS_OWN


class PlanningMixin:
    """The agree_first and start_plan tools of `AgentRunner`, what holds an answer whose plan
    waits, and a plan turn's model."""

    def _planning_init(self: "AgentRunner") -> None:
        """`_lead_tools_init`'s part."""
        self._plan_waits: set[str] = set()  # the turns at work whose agree_first plan waits

    def _plan_words(self: "AgentRunner", session, run: Run, tools: list[str]) -> str:
        """What a plan turn's Orchestrator is told, whose role has `tools`: `PLAN_TURN`, and the
        roles its plan may name - spawn_agent, which lists them, is not offered it. (Live, 29 Dec
        2026: plans for web pages had "a separate reviewer" open them, who has no browser.)"""
        if "spawn_agent" not in tools:
            return PLAN_TURN
        caps = {*ALL_TOOLS} - tools_off(session)
        lines = role_lines(self._roles_open(session, run.id), caps=caps)
        return f"{PLAN_TURN}\n\nThe roles:\n{lines}"

    def _agree_open(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether agree_first is this answer's: the Orchestrator's to the user's own message, in a
        project. Not one a report woke, a click or a To-do task started, nor a plan turn: none of
        them turns planning on by itself."""
        run = session.get_one(Run, ctx.run_id)
        others = run.woken or run.users_click or run.task_id or run.plan_turn
        return bool(ctx.root and self._at_work_open(ctx) and run.by_user and not others)

    def _design_waits(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether a job of this answer is agreed on first, on a card it can still put up: Spec and
        plan is on, and this is no approved work's answer."""
        on = session.get_one(Conversation, ctx.cid).plan_first == "spec"
        return on and self._agree_open(session, ctx) and not plan_work(session, ctx.run_id)

    @staticmethod
    def _plan_before(session, run: Run) -> Run | None:
        """The chat's newest turn but `run`, of its topic, where its plan waits on the card."""
        before = session.scalar(
            select(Run)
            .where(Run.conversation_id == run.conversation_id, Run.id != run.id)
            .order_by(Run.created_at.desc(), literal_column("runs.rowid").desc())
            .limit(1)
        )
        waits = before and before.topic_id == run.topic_id and before.plan
        return before if waits and before.plan["status"] == "proposed" else None

    @staticmethod
    def _plan_moved(before: Run, run: Run, **more) -> None:
        """The plan that waited on `before` is `run`'s. `of`: the turn that wrote it, whose request
        it is for (`api.runs.start_work`)."""
        plan = before.plan or {}
        run.plan, before.plan = {**plan, "of": plan.get("of") or before.id, **more}, None

    def _users_plan_turn(self: "AgentRunner", session, ctx: Ctx) -> Run | None:
        """The turn, where it is a plan turn that answers the user's own message, for the
        Orchestrator alone: never one that a report, a click, a task or a trigger started, nor one
        whose ways are plans."""
        run = session.get_one(Run, ctx.run_id)
        others = run.woken or run.users_click or run.task_id or run.unattended
        own = self._plans(ctx) and run.by_user and not others
        return run if own and not best_way_plans.of(self, run.id) else None

    def _start_open(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether start_plan is offered: a plan waits for the user's word in their own plan turn
        - and on after it was started, the tools being the same all through a turn."""
        with self._factory() as session:
            run = self._users_plan_turn(session, ctx)
            return bool(run and (run.plan or self._plan_before(session, run)))

    def _answer_ends(self: "AgentRunner", ctx: Ctx) -> bool:
        """Whether the turn is over, has given its last answer or is being stopped: a CLI's call
        may come back as late as that."""
        gone = ctx.run_id not in self._tasks or ctx.run_id in self._answered
        return gone or self._turn_ends(ctx)

    async def _start_plan(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The start_plan tool: the user's message approves the plan that waits - so the model reads
        it - and KOLONİ does what the card's Approve does (`api.runs.approved`), with `plan` as its
        edit. Only a plan that was on its card before they wrote, and once: of this and a click the
        first counts. Over a budget the card asks, so only the card starts it. The chat says which
        message it was (`STARTED_BY`), and so does the plan's record (`by_message`; `changed`: with
        a `plan` that never stood on a card, which this one then shows)."""
        from app.api.runs import approved, typed_of  # (it imports this package)

        plan = args.get("plan")
        if plan is not None and (not isinstance(plan, str) or len(plan) > 2 * PLAN_MOST):
            raise ToolError(f"plan: the whole plan anew, at most {2 * PLAN_MOST} characters")
        with self._factory() as session:
            if (run := self._users_plan_turn(session, ctx)) is None:
                raise ToolError(NOT_ASKED.format(tool="start_plan"))

            left: list[Run] = []  # (the turn the plan waited on)

            def put() -> None:
                if self._answer_ends(ctx):
                    raise ToolError(NOT_STARTED.format(why=ENDING))
                if run.plan:
                    raise ToolError(STARTED_ALREADY)
                before = self._plan_before(session, run)
                if before is None:
                    raise ToolError(NOT_STARTED.format(why=NONE_WAITS))
                wrote = session.get(Run, (before.plan or {}).get("of") or before.id)
                said = session.scalars(
                    select(Message)
                    .where(Message.run_id == run.id, Message.role == "user")
                    .order_by(Message.created_at, literal_column("messages.rowid"))
                    .limit(1)
                ).one()
                # shortcut: two times of one clock tick (Windows: ~15 ms) pass as after it; nobody
                # reads a plan that fast.
                if not wrote or not wrote.ended_at or said.created_at < wrote.ended_at:
                    raise ToolError(NOT_STARTED.format(why=NOT_SEEN))
                was = (before.plan or {})["text"].strip()
                changed = (plan or "").strip() not in ("", was)
                self._plan_moved(before, run, by_message=said.id, changed=changed)
                left.append(before)

            try:
                work = await approved(self, session, run.id, PlanApproveIn(text=plan), put)
            except HTTPException as no:
                raise ToolError(NOT_STARTED.format(why=no.detail)) from None
            words = _said(typed_of(session, run.id))
            asked = session.scalar(
                select(Question)
                .where(Question.run_id == run.id, Question.status == "answered")
                .where(Question.answer.is_not(None), Question.lead_why.is_(None))
                .order_by(Question.answered_at.desc())
                .limit(1)
            )
            if asked:  # (which of the two was the yes is the model's reading: both are shown)
                answer, question = _said(asked.answer), _said(asked.question)
                words = ANSWERED.format(words=words, answer=answer, question=question)
            kept = run.plan or {}
            what = "design" if kept.get("design") else "plan"
            changed = CHANGED if kept.get("changed") else ""
            self.bus.emit(ctx.cid, left[-1].id, "run.updated", run_out(left[-1]))
        said = STARTED_BY.format(words=words, what=what, changed=changed)
        self._koloni_line(ctx.cid, work, said)
        return STARTED

    def _by_words(self: "AgentRunner", session, ctx: Ctx) -> bool:
        """Whether agree_first and try_ways, and when to call them, are told in this answer: the
        Orchestrator's in a project, but in a plan turn or a To-do task's work. In one that is
        not theirs too, where the call refuses (`NOT_ASKED`): what a chat's Orchestrator is
        sent first stays the same from answer to answer (the prompt cache)."""
        run = session.get_one(Run, ctx.run_id)
        return bool(ctx.root and self._at_work_open(ctx) and not (run.task_id or run.plan_turn))

    def _by_words_offered(self: "AgentRunner", ctx: Ctx, schemas: list[dict]) -> None:
        """`_lead_offered`'s part."""
        with self._factory() as session:
            if self._by_words(session, ctx):
                schemas.append(AGREE_FIRST_SCHEMA)
                if self._opens_agents(ctx):
                    schemas.append(TRY_WAYS_SCHEMA)
                    # (in every such answer, for a round begun or read later in it: a CLI's tools
                    # stay as they were at its start)
                    for one in (s["function"] for s in schemas):
                        if one["name"] == "spawn_agent":
                            one["parameters"]["properties"]["round_why"] = ROUND_WHY
        if best_way_plans.of(self, ctx.run_id):  # (to say what it looks for in the plans)
            schemas.append(TRY_WAYS_SCHEMA)

    def _agree_first(self: "AgentRunner", ctx: Ctx, args: dict) -> str:
        """The agree_first tool: `way` "plan" puts `plan` on the approval card (`_plan_on_card`),
        "spec" turns the chat's Spec and plan on (`_spec_on`) - where it is on already, a `plan`
        with it is the design it asks for. ToolError where it is not offered, or `way` is
        neither."""
        with self._factory() as session:
            if not self._agree_open(session, ctx):
                raise ToolError(NOT_ASKED.format(tool="agree_first"))
            design = session.get_one(Conversation, ctx.cid).plan_first == "spec"
            way = args.get("way")
            if way == "plan" or way == "spec" and design and args.get("plan"):
                return self._plan_on_card(session, ctx, args, design)
            if way == "spec":
                return self._spec_on(session, ctx)
        raise ToolError("way: plan or spec")

    def _lead_model(
        self: "AgentRunner",
        session,
        t: "_LeadTurn",
        would: Would,
        tried: Collection[tuple] = (),
    ) -> tuple[str | None, str | None]:
        """What a turn's Orchestrator runs on, set on `t`: the model's name, and why it is not the
        first of its tier or of its role's list, said on its row from the start. `tried`: what this
        plan turn was refused on (provider id, model)."""
        t.provider, wanted = would.provider, would.model_id
        # shortcut: the Lead's own move onto a provider paid per token is only shown on the
        # turn by this line, not in PAID_SWITCH's words; say it so if it is missed.
        moved = would.moved
        # A plan is written by the conversation's own model where that is of the strongest tier
        # (K321), else by the team guide's strongest where there is one (one a pick could open
        # with the plan's tools), else by the conversation's own.
        again = (would.provider.id, wanted) in tried
        own = t.planning and not again and plans_itself(session, would, "strongest")
        found, stepped = would.pick("strongest") if t.planning and not own else (None, None)
        t.strongest = own or bool(found)
        if found:
            t.provider = session.get_one(Provider, found[0].provider_id)
            wanted, moved = found[1], stepped
        elif stepped and stepped not in (moved or ""):
            moved = f"{stepped}; {moved}" if moved else f"{stepped}: {_own(would)}"
        t.model = self.providers.client(t.provider, wanted, tries=True)
        if (
            t.planning
            and getattr(t.model, "native", False)
            and (not getattr(t.model, "asks", False) or getattr(t.model, "looks_by_running", False))
        ):
            # A CLI that cannot ask before its own tools act plans as it speaks in a
            # discussion: with them off. (One that asks keeps them, and is told no -
            # but not one that can only look by running commands: Codex.)
            talker = getattr(t.model, "talker", None)
            t.model = talker() if talker else t.model
        return wanted, moved

    async def _plan_written(
        self: "AgentRunner", ctx: Ctx, t: "_LeadTurn"
    ) -> tuple[Ctx, str, str | None]:
        """A plan turn's work, on the next model (`_plans_on_next`) while its account does not have
        the one asked, or is at its limit - midway too: it only read, and the next goes on from
        there. Its context as it ran last, how it ended, and why."""
        tried: set[tuple] = set()
        spent: set[str] = set()  # (the providers at their limit)
        while True:
            if getattr(t.model, "native", False) and not (
                getattr(t.model, "asks", False) or getattr(t.model, "reads", False)
            ):
                return ctx, "failed", NO_PLAN_ON.format(provider=t.provider.name)
            status, error = await self._attempt(ctx)
            tried.add((ctx.provider_id, ctx.model_name))
            _said, failure, _resets, refused = self._failed.get(ctx.agent_id, (None,) * 4)
            if failure in ACCOUNT_LIMITS and ctx.provider_id:
                spent.add(ctx.provider_id)
            moves = status == "failed" and (refused or failure in ACCOUNT_LIMITS)
            if not moves or (went := self._plans_on_next(ctx, t, tried, spent)) is None:
                return ctx, status, error
            ctx = went

    def _plans_on_next(
        self: "AgentRunner", ctx: Ctx, t: "_LeadTurn", tried: set[tuple], spent: set[str]
    ) -> Ctx | None:
        """The Orchestrator of a plan turn on the model that plans now that the refused one is off
        (`_refused`) or its provider is at its limit (`spent`): the next strongest, else the next of
        the role's list, else the chat's own, the user's pick (`would_run`). None where that was
        `tried` too."""
        with self._factory() as session:
            role, chat = find_role(session, ctx.role), session.get_one(Conversation, ctx.cid)
            would = would_run(session, role, chat, tools=t.lead_tools, spent=spent)
            wanted, moved = self._lead_model(session, t, would, tried)
            had, paid = session.get_one(Agent, ctx.agent_id).chosen_why, None
            if role and t.strongest:  # (the chat's own model is the user's pick)
                left = session.get(Provider, ctx.provider_id)
                paid = self._paid_switch(role, left, t.provider)
        if (t.provider.id, wanted) in tried:
            return None
        said, _failure, _resets, refused = self._failed.pop(ctx.agent_id)  # (the model's it left)
        new = shown_name(t.provider.name) + (f" · {wanted}" if wanted else "")
        where = moved or ("the next strongest model" if t.strongest else _own(would))
        note = (
            NOT_HAD.format(old=ctx.model_name, new=new, where=where)
            if refused
            else MOVED_ON.format(
                name=title_of(ctx.role),
                old=shown_name(ctx.provider or "its provider"),
                new=new,
                where=where,
                why=said.rstrip("."),
            )
        )
        self._set_agent(
            ctx.cid,
            ctx.agent_id,
            provider_name=t.provider.name,
            model_id=wanted,
            model_from=None,
            provider_mode=mode_of(t.provider),
            chosen_why=_with_last(had or "", note),
            paid=paid,
        )
        self._ctxs[ctx.agent_id] = went = replace(
            ctx,
            model=t.model,
            provider=t.provider.name,
            provider_id=t.provider.id,
            model_name=wanted,
            context_window=window_said(t.provider, wanted),
        )
        return went

    def _plan_on_card(self: "AgentRunner", session, ctx: Ctx, args: dict, design: bool) -> str:
        """This answer's plan, proposed as a plan turn's is (`_take_plan`), its `details` last under
        `DETAILS` as there: approved or turned down by the same routes. `design`: on record as one,
        so that its card stays one though the chat's choice changes. The rest of the answer changes
        nothing (`_plan_holds`)."""
        plan, details, name = (args.get(one) for one in ("plan", "details", "name"))
        text = plan.strip() if isinstance(plan, str) else ""
        if not text or len(text) > PLAN_MOST:
            raise ToolError(f"plan: the whole plan, at most {PLAN_MOST} characters")
        more = details.strip() if isinstance(details, str) else ""
        if len(more) > PLAN_MOST:
            raise ToolError(f"details: at most {PLAN_MOST} characters")
        more = more.removeprefix(DETAILS).lstrip()  # (a head the model wrote itself)
        text += f"\n\n{DETAILS}\n\n{more}" if more else ""
        run = session.get_one(Run, ctx.run_id)
        if run.plan and run.plan["status"] != "proposed":
            raise ToolError("the user has decided on this answer's plan already")
        run.plan = {
            "text": text,
            "status": "proposed",
            "model_id": run.model_id,
            "strongest": False,
            "why": None,
            "design": design,
            "name": name[:200] if isinstance(name, str) else None,  # (its document's)
        }
        session.commit()
        self._plan_waits.add(ctx.run_id)
        self.bus.emit(ctx.cid, ctx.run_id, "run.updated", run_out(run))
        return ON_ITS_CARD

    def _spec_on(self: "AgentRunner", session, ctx: Ctx) -> str:
        """The chat's Spec and plan on, as its level's menu turns it on, and its text at once.
        Refused where Plan first was turned on meanwhile: leaving that is the user's own."""
        conversation = session.get_one(Conversation, ctx.cid)
        if conversation.plan_first == "plan":
            raise ToolError("the user has Plan first on in this chat: only they turn it off")
        if conversation.plan_first != "spec":
            conversation.plan_first = "spec"
            session.commit()
            self.bus.emit(ctx.cid, None, "conversation.updated", conversation_out(conversation))
        return SPEC_ON + SPEC_AND_PLAN.format(today=date.today().isoformat())

    def _plan_written_in(self: "AgentRunner", ctx: Ctx, text: str) -> bool:
        """Whether this is a plan turn's Orchestrator and `text` its plan (`is_plan`)."""
        if ctx.depth or not plan_document.is_plan(text):
            return False
        with self._factory() as session:
            return bool(session.scalar(select(Run.plan_turn).where(Run.id == ctx.run_id)))

    def _plan_goes_on(self: "AgentRunner", run_id: str) -> None:
        """The plan that waited when the user wrote again goes on waiting, on this answer's card,
        where the answer is neither work nor another plan: seen live (28 Dec 2026), half a sentence
        sent by mistake was answered "Go on, I'm listening", that stood as the plan to approve, and
        the plan itself could only be rejected."""
        with self._factory() as session:
            run = session.get(Run, run_id)
            before = run and self._plan_before(session, run)
            if not run or not before:
                return
            plan = before.plan or {}
            if run.plan and (
                not run.plan_turn
                or plan_document.is_plan(run.plan["text"])
                or not plan_document.is_plan(plan["text"])
            ):
                return
            changed = select(FileChange.id).where(FileChange.run_id == run_id)
            opened = select(Agent.id).where(Agent.run_id == run_id, Agent.depth > 0)
            if session.scalar(changed.limit(1)) or session.scalar(opened.limit(1)):
                return
            self._plan_moved(before, run)
            session.commit()
            for one in (before, run):
                self.bus.emit(one.conversation_id, one.id, "run.updated", run_out(one))

    def _plans_refused(
        self: "AgentRunner",
        ctx: Ctx,
        rows: Sequence[Message],
        nudged: dict[str | None, list[str]],
    ) -> None:
        """Adds to what an Orchestrator's history says after its messages (`_history_nudged`) that
        the work an answer started never began (`NEVER_BEGAN`: its plan is another turn's now), and
        each plan or design of its topic they turned down, and why: after the last answer begun by
        then, so that a CLI's session, which is sent what came after its last word, is told it with
        their next message, once. The answer at work as they did is not: the next one is. One that
        had a newer beside it is told with that one, where it was turned down too, else not: said
        alone after the newer, it would read as its answer."""
        if ctx.depth:
            return
        ends = {row.run_id: row.id for row in rows}  # each turn's last message, the turns in order
        with self._factory() as session:
            turns, started = _turns_plans(session, ctx, ends)
        for run_id in started:
            if not turns[run_id][0]:
                nudged.setdefault(ends[run_id], []).append(NEVER_BEGAN)
        # (work that never began has no message here: what became of its plan is said where it was
        # started)
        order, at_end = list(turns), ""
        for run_id in order:
            at_end = ends.setdefault(run_id, at_end)
        # (none of a plan turned down before 0.2.3, which kept no time)
        refused = {
            run_id: datetime.fromisoformat(plan["decided_at"])
            for run_id, (plan, _since) in turns.items()
            if plan and plan["status"] == "rejected" and plan.get("decided_at")
        }
        for run_id in (one for one in order if one in refused):
            newest, at, last = run_id, refused[run_id], run_id
            while newest in refused:
                at = max(at, refused[newest])
                later = order[order.index(newest) + 1 :]
                begun = [one for one in later if (since := turns[one][1]) and since <= at]
                last = begun[-1] if begun else newest
                if not (newer := [one for one in begun if turns[one][0]]):
                    break
                newest = newer[-1]
            if newest not in refused or last == ctx.run_id:
                continue
            plan = turns[run_id][0]
            why = IN_THEIR_WORDS.format(why=quoted(plan["why"])) if plan["why"] else NO_WHY
            what = "design" if plan.get("design") else "plan"
            told = TURNED_DOWN if newest == run_id else TURNED_DOWN_TOO
            nudged.setdefault(ends[last], []).append(told.format(what=what, why=why))

    def _not_its_role(self: "AgentRunner", ctx: Ctx, tools: Collection[str]) -> str | None:
        """What refuses `tools` to an agent whose own role has one of them: `NOT_IN_A_PLAN` for a
        plan turn's Orchestrator, `SWITCHED_OFF` where the Tools page took it: no plan's approval
        gives that one back. None: the role."""
        with self._factory() as session:
            role = find_role(session, ctx.role)
            ticked = set(tools) & set(role.tools if role else ALL_TOOLS)
            off = tools_off(session)
            plans = select(Run.plan_turn).where(Run.id == ctx.run_id)
            if ticked - off and not ctx.depth and session.scalar(plans):
                return NOT_IN_A_PLAN
            return SWITCHED_OFF if ticked & off else None

    def _plan_holds(self: "AgentRunner", ctx: Ctx, tool: str, reads: frozenset[str]) -> str | None:
        """`HELD` for a tool that is none of `reads` in an answer whose plan waits on its card.
        shortcut: a CLI's call sent before agree_first in the same step is made - each reaches
        KOLONİ alone and is run as it comes (`ToolServer._call`), so none is known to be the
        plan's; hold a CLI's changing calls back a moment if that is seen to matter. Where the chat
        moved to its folder in this answer, every tool is held (`open_folder.HELD`)."""
        if ctx.run_id in self._folder_run:
            return open_folder.HELD
        return HELD if ctx.run_id in self._plan_waits and tool not in reads else None
