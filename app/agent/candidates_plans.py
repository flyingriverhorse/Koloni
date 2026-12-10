"""The user's candidates with Plan first on: a `/candidates` message in a chat that plans first
(`candidates_chat.entry`'s `plans`) has its candidates write plans, and change nothing. Its turn is
no plan turn - its Orchestrator opens them with spawn_agent - but nothing of the project, its git
or `.koloni/` changes before the user's pick: every agent of the turn may call only an allow-list
(`allowed`) - a candidate the plan turn's tools and its own reads, any other agent (the
Orchestrator, a led team's lead, one they open) those and the tools that open, see and stop agents;
every other tool is refused before it runs (`refuses`, in `_refuse_call`) and never offered
(`offered`), a tool added later too. No MCP server; a CLI KOLONİ cannot hold to reading is no
candidate (`held`). Its answer is its plan, kept on the row cut at `MOST` (`written`) - no measure,
no test. The Judge, where it may be asked, reads the plans' texts under letters (`now`). The card
(`card`) always waits for the user - at every level, Full auto too (`users_only`) - and its pick
(`taken`) is an approved plan: its work starts in a new turn, as `approve_plan`'s does
(`runs.start_work`), recorded as the user's pick of that candidate's plan."""

import asyncio
import logging
import re
import secrets
from dataclasses import replace
from typing import TYPE_CHECKING

from app.agent import candidates_judged as judged
from app.agent import candidates_pick
from app.agent.risk_judge_mixin import FAILED, UNREAD
from app.agent.stronger_mixin import typed_of
from app.db.models import Agent, Conversation, Run
from app.shapes.schemas import RecipeStep
from app.teams import candidates, candidates_chat, candidates_judge, recipe_run
from app.teams.roles import LEAD, find_role, judge_role
from app.teams.team import quoted, would_run

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

log = logging.getLogger(__name__)

MOST = 16 * 1024  # (bytes of a plan kept: longer, cut there - and said so)
# What a plan's candidate is told before its first step.
TOLD = (
    "KOLONİ: you are one of the user's candidates, and Plan first is on: write a plan only. Read "
    "and search the project as much as you need, but change nothing - you have no tool that "
    "writes or runs. Answer with your plan: the steps in order, the files that will change, and "
    "the risks. The user reads each candidate's plan and picks one; its work is done later, once."
)
# Why a candidate has no score: what its row and the strip say (never "tests passed").
WROTE = "wrote a plan"
OUT = "it changed files, though it only writes a plan: out"
NONE = "it wrote no plan"
WHY = {"written": WROTE, "out": OUT, "none": NONE}
DID_NOT = {
    "failed": "it did not finish",
    "stopped": "it was stopped",
    "refused": "its CLI works with tools of its own, which KOLONİ cannot hold to reading: not run",
}
CLI_CANNOT = (
    "{provider} cannot write a candidate's plan: it works with tools of its own, which KOLONİ "
    "cannot hold to reading - a candidate that writes a plan runs on a model KOLONİ's own tools "
    "hold"
)
NOT_FOR_PLAN = "{tool} is not available: a candidate that writes a plan only reads"
NOT_IN_PLANS = (
    "{tool} is not available: this turn's candidates write plans - nothing changes before the "
    "user picks one"
)
# The turn's allow-list (`allowed`). Every agent's own reads, no role's: what a call of its own
# printed (show, recall_output) and the files the user's message brought (read_attachment).
OWN_READS = ("show", "recall_output", "read_attachment")
# Besides, for an agent of the turn that is no candidate: opening agents (the candidates too -
# `ways` is a parameter of spawn_agent, no tool of its own), seeing and stopping them.
OPENS = ("spawn_agent", "stop_agent", "agents_at_work")
# Said of a candidate's copy at its start, in place of the measured candidate's words.
IN_A_PLAN = (
    "it is yours alone, and you change nothing in it: you write a plan only, the user picks one "
    "of the candidates' plans, and KOLONİ measures nothing"
)
# What the opener of plans' candidates is told of their step (`_where`) - in place of the
# measured step's words.
STEP_PLANS = (
    "each writes its own plan for the whole task, changing nothing; the user picks one, and its "
    "work starts in a new turn"
)
STEP_MEASURED = (
    "each gets the whole task to do its own way, in a copy of its own; KOLONİ measures each as "
    "it finishes, and the best one's work goes on"
)
# spawn_agent's `ways`, in a turn of plans' candidates.
WAYS_PLANS = {
    **candidates_chat.WAYS_PROPERTY,
    "description": (
        "Only in this turn, whose message asked for candidates with Plan first on: how many agents "
        "of this role each write their own plan for the whole task, changing nothing. Give it on "
        "one call: KOLONİ opens the others beside it, and the user picks one plan"
    ),
}
# A led team's lead that opens them (`_ways_taken`).
LEAD_TASK = (
    "The user asked for candidates with Plan first on: {n} {role} each write their own plan for "
    "the whole task, changing nothing. Open {role} once with spawn_agent - KOLONİ opens the "
    "others beside it, and the user picks one plan. {said}The task, as given (its quotes and "
    "escapes kept):\n{task}"
)
# KOLONİ's candidates beside the opener's (`_candidates_beside`).
BESIDE = (
    "{step} takes {most} candidates, {opened} opened: KOLONİ opened {more} more {role} at the "
    "same time, beside it, each writing its own plan - their reports follow"
)
# One more candidate KOLONİ opens beside the Orchestrator's (`_candidates_beside`).
TASK = (
    "KOLONİ opened you as one more candidate for the {step} step of the {recipe} recipe: write "
    "your own plan for the whole task - a plan only, changing nothing. The task, as given (its "
    "quotes and escapes kept):\n{task}"
)
# The card (`card`).
CARD = "{team}: {step}: nothing was changed - {head}. {said}Which plan goes on?"
HEAD_ALL = "{n} candidates each wrote a plan"
HEAD_SOME = "{n} of {m} candidates wrote a plan"
HEAD_NONE = "none of the {m} candidates wrote a plan, and nothing can be picked"
# (A card takes two options at least: with none written, the user's word that ends it, and Stop.)
NO_PLAN = "End with no plan"
NONE_WHY = "none of the {m} candidates wrote a plan: nothing was picked"
NOT_ONE = "{name}: {why}"
OPTION = "{name}'s plan"
CUT_SAID = "{names}: cut at 16 KB"
HIGHER = "the Judge scored it higher ({n} against {others})"
WORDS = "The Judge's words on {name}: {why}"
READ_ONCE = (
    "The Judge's scores are a small model's reading of the plan texts, not a test - nothing was "
    "run: one reading, a recommendation."
)
READ_TWICE = (
    "The Judge's scores are a small model's reading of the plan texts, not a test - nothing was "
    "run: the mean of its two readings, a recommendation."
)
NOTED = (
    "KOLONİ noted instructions in what the Judge read: its scores are shown, and KOLONİ "
    "recommends no plan."
)
PARTIAL = "The Judge was not shown all of {names}: cut."
GOES_ON = "Its work starts in a new turn, as an approved plan's does."
# The pick (`taken`).
PICKED_WHY = "the user picked {name}: its work starts in a new turn"
NOT_STARTED = "the user picked {name}, but its work was not started: {why}"
LATER = "a later message was sent since - send the request again"
OVER = "KOLONİ is {over}"
TOLD_PICKED = (
    "The user picked {name}. Nothing was changed in this turn and nothing more is done in it: the "
    "plan's work starts in a new turn once this one ends, as an approved plan's does. Answer the "
    "user in one short line, and open nothing."
)
TOLD_NOT_STARTED = (
    "The user picked {name}, but its work was not started: {why}. Nothing was changed. Tell the "
    "user so in one short line, and open nothing."
)
TOLD_NOBODY = (
    "Nothing was done: nobody was there to answer the plans' card. Nothing was changed; the plans "
    "stay on the row, none picked. Answer the user in one short line, and open nothing."
)
TOLD_STOPPED = (
    "Nothing was done: the user stopped at the plans' card. Nothing was changed; the plans stay on "
    "the row, none picked. Answer the user in one short line, and open nothing."
)
TOLD_NO_PLAN = (
    "Nothing was done: no candidate wrote a plan, and the user ended the step. Nothing was "
    "changed. Answer the user in one short line, and open nothing."
)
TOLD_CLOSED = (
    "Nothing was done: the plans' card was closed as the step was stopped. Nothing was changed; "
    "none of the plans was picked. Answer the user in one short line, and open nothing."
)
CHECKED_PICKED = "Candidates: {n} plans, the user picked {name}'s"
CHECKED_NOT_STARTED = "Candidates: {n} plans, the user picked {name}'s - its work was not started"
CHECKED_STOPPED = "Candidates: {n} plans, none picked - the user stopped"
CHECKED_NOBODY = "Candidates: {n} plans, none picked - nobody was there to answer"
CHECKED_NO_PLAN = "Candidates: no plan was written - the user ended the step"
CHECKED_CLOSED = "Candidates: {n} plans, none picked - the step was stopped"
# What a formatted view would hide of a plan (`hides`): a link reference definition, a link's or
# an image's title, a link with no text, an HTML comment. The tab then opens as written.
HIDDEN = re.compile(
    r"^ {0,3}\[[^\]\n]+\]:"  # [x]: url "title"  (and [//]: # (...))
    r"|\]\([^)\n]*?\s[\"'(]"  # [text](url "title")
    r"|(?<!!)\[\s*\]\("  # [](url)
    r"|<!--",
    re.MULTILINE,
)


# The turns of plans' candidates now at work, as `of` found them (`step_said`; let go: `forget`).
# shortcut: one set for the process - turn ids are unique; key it by runner if two share a turn.
_TURNS: set[str] = set()


def _wish(run: Run | None) -> bool:
    """Whether the turn's message asked for candidates that write plans."""
    return (candidates_chat.wish_of(run) or {}).get("plans") is True


def of(runner: "AgentRunner", run_id: str) -> bool:
    """Whether `run_id` is a turn of candidates that write plans (read from its Run once - the
    wish is fixed at send - and kept for the turn: `forget`)."""
    known = runner.__dict__.setdefault("_plans_turns", {})
    if run_id not in known:
        with runner._factory() as session:
            known[run_id] = _wish(session.get(Run, run_id))
        if known[run_id]:
            _TURNS.add(run_id)
    return known[run_id]


def reads_only(run: Run) -> bool:
    """Whether a turn only reads: a plan turn, or one of plans' candidates (`_holds_teams`: no
    team's work is held to it)."""
    return run.plan_turn or _wish(run)


def lead_tools(run: Run, tools: list[str]) -> list[str]:
    """The Orchestrator's tools in its turn: in one of candidates that write plans, the turn's
    allow-list for an agent that is no candidate (`allowed`) - its sub-agents are capped by them
    (`_caps`); else `tools`."""
    from app.agent import PLAN_TOOLS  # (it imports this module)

    return [t for t in tools if t in (*PLAN_TOOLS, *OWN_READS, *OPENS)] if _wish(run) else tools


def allowed(runner: "AgentRunner", ctx: "Ctx") -> tuple[str, ...] | None:
    """The tools an agent of a turn of plans' candidates may call - an allow-list, so a tool added
    to KOLONİ later is refused here until it is put on it: a candidate the plan turn's
    (`PLAN_TOOLS`) and its own reads (`OWN_READS`); any other agent of the turn those and `OPENS`.
    None: no such turn."""
    from app.agent import PLAN_TOOLS  # (it imports this module)

    if not of(runner, ctx.run_id):
        return None
    reads = (*PLAN_TOOLS, *OWN_READS)
    return reads if _candidate(runner, ctx.agent_id) else (*reads, *OPENS)


def _candidate(runner: "AgentRunner", agent_id: str) -> bool:
    return agent_id in runner._candidates or agent_id in runner.__dict__.get("_plan_writers", ())


def offered(runner: "AgentRunner", ctx: "Ctx", schemas: list[dict]) -> list[dict]:
    """The tool schemas an agent is offered, as `_offered` built them - in a turn of plans'
    candidates, only those of its allow-list (`allowed`)."""
    tools = allowed(runner, ctx)
    return schemas if tools is None else [s for s in schemas if s["function"]["name"] in tools]


def step_said(run_id: str) -> str:
    """What the opener of a step of candidates is told they do (`_where`, a static method: by the
    turns `of` found to be plans' - read as each turn starts, before any opener is told)."""
    return STEP_PLANS if run_id in _TURNS else STEP_MEASURED


def in_a_candidate(runner: "AgentRunner", ctx: "Ctx") -> str:
    """What a candidate is told of its own copy (`_told_of_copy`): a plan's, that it changes
    nothing and nothing is measured; a measured one's, as ever."""
    from app.agent.candidates_mixin import IN_A_CANDIDATE  # (it imports this module)

    return IN_A_PLAN if of(runner, ctx.run_id) else IN_A_CANDIDATE + runner._measure_as_is(ctx)


def ways_property(runner: "AgentRunner", run_id: str) -> dict:
    """spawn_agent's `ways` as offered in the turn (`_at_work_offered`)."""
    return dict(WAYS_PLANS if of(runner, run_id) else candidates_chat.WAYS_PROPERTY)


def lead_task(runner: "AgentRunner", run_id: str) -> str:
    """What a led team's lead that opens the user's candidates is told (`_ways_taken`)."""
    return LEAD_TASK if of(runner, run_id) else candidates_chat.LEAD_WISH_TASK


def beside(runner: "AgentRunner", run_id: str) -> str:
    """What the opener is told of the candidates KOLONİ opened beside its call."""
    from app.agent.candidates_mixin import CANDIDATES_BESIDE  # (it imports this module)

    return BESIDE if of(runner, run_id) else CANDIDATES_BESIDE


def held(runner: "AgentRunner", child: "Ctx") -> tuple["Ctx", str | None]:
    """A sub-agent as it starts in a turn of candidates that write plans: no MCP server; a
    candidate with the plan turn's tools alone (`PLAN_TOOLS`), told it writes a plan (`TOLD`) -
    or why it cannot start: a CLI that works with tools of its own, which KOLONİ cannot hold to
    reading (`_cannot_be_held`: its own tools are never asked through `refuses`) - fails closed,
    as KOLONİ's Reviewer before the pick does; its row says so. Any other turn: as it is."""
    from app.agent import PLAN_TOOLS  # (it imports this module)
    from app.db.models import Provider

    if not of(runner, child.run_id):
        return child, None
    if child.agent_id in runner._candidates:
        with runner._factory() as session:
            provider = session.get(Provider, child.provider_id or "")
        if runner._cannot_be_held(child.model, provider):
            _kept(runner, child, {"state": "refused", "text": None, "cut": False})
            return child, CLI_CANNOT.format(provider=child.provider or "its CLI")
        tools = tuple(tool for tool in child.tools if tool in PLAN_TOOLS)
        child = replace(child, tools=tools, mcp=())
        runner.__dict__.setdefault("_plan_writers", {})[child.agent_id] = child.run_id
        runner._nudge(child, TOLD)
    else:
        child = replace(child, mcp=())
    runner._ctxs[child.agent_id] = child
    runner._set_agent(child.cid, child.agent_id, mcp=[])
    return child, None


def refuses(runner: "AgentRunner", ctx: "Ctx", tool: str) -> str | None:
    """Why an agent of a turn of plans' candidates may not call `tool` - any not on its
    allow-list (`allowed`), whatever it was offered or its role holds: checked first thing in
    `_refuse_call`, before anything is asked, run or dispatched (git, a team's shared notes, MCP).
    None: it may, or it is no such turn."""
    tools = allowed(runner, ctx)
    if tools is None or tool in tools:
        return None
    return (NOT_FOR_PLAN if _candidate(runner, ctx.agent_id) else NOT_IN_PLANS).format(tool=tool)


def hides(text: str) -> bool:
    """Whether a formatted view of `text` would hide part of what is handed on (`HIDDEN`)."""
    return HIDDEN.search(text) is not None


def capped(text: str, most: int = MOST) -> tuple[str, bool]:
    """`text` as it is kept: at most `most` bytes of UTF-8 (cut on a character), and whether it
    was cut."""
    data = text.encode("utf-8", "replace")
    if len(data) <= most:
        return text, False
    return data[:most].decode("utf-8", "ignore"), True


async def written(runner: "AgentRunner", child: "Ctx") -> dict | None:
    """A plan's candidate that finished: its last answer is its plan, kept on its row capped
    (`capped`; `state["plans"][agent]`); one whose copy changed anyway is out, one that answered
    nothing wrote none. Its score row - no score, and why ("wrote a plan"): no measure runs, no
    test. None: no such candidate (measured as ever)."""
    if child.agent_id not in runner.__dict__.get("_plan_writers", ()):
        return None
    with runner._factory() as session:
        message = runner.last_answer(session, child.run_id, child.agent_id)
        # (One rule, once - what nobody sees out, secrets masked: kept = judged = shown = handed on)
        text, cut = capped(candidates_judge._plain(message.content if message else ""))
    copy, seeded = runner._copies.get(child.agent_id), runner._seeded.get(child.agent_id)
    # (No copy or seed to read: whether it changed is not known - out.)
    moved = await asyncio.to_thread(copy.moved_since, seeded[0]) if copy and seeded else True
    state = "out" if moved else "written" if text.strip() else "none"
    kept = {"state": state, "text": text or None, "cut": cut, "as_written": hides(text)}
    _kept(runner, child, kept)
    return {"score": None, "line": None, "exit_code": None, "why": WHY[state], "evidence": None}


def _kept(runner: "AgentRunner", child: "Ctx", kept: dict) -> None:
    """`kept` on the candidate's row as its plan (`state["plans"][agent]`)."""

    def keep(_row, _team, _lead, held: dict) -> bool:
        if not recipe_run.entry_of(held, child.agent_id):
            return False
        held.setdefault("plans", {})[child.agent_id] = kept
        return True

    runner._change_rows(child.cid, child.run_id, keep)


def _mean(verdict: dict | None, agent: str) -> int | None:
    """The Judge's score of `agent` as the card shows it: its one reading, or the mean of two
    rounded half up; None: none."""
    scores = [one[agent] for one in (verdict or {}).get("scores") or [] if agent in one]
    return (sum(scores) * 2 + len(scores)) // (2 * len(scores)) if scores else None


def _judged(verdict: dict | None, plans: dict, here: list[str]) -> tuple[str | None, str]:
    """KOLONİ's recommendation of the Judge's verdict (its agent; None: none) and what the card
    says of it: its sentence, the Judge's words, what was cut and its constant line."""
    if verdict is None:
        return None, ""
    from app.nights.decisions import said as shown  # (the nights import the agent's modules)

    names = {a: OPTION.format(name=plans[a]["name"]) for a in here}
    # (Only where KOLONİ read nothing like orders in the plans: fail closed.)
    first = verdict.get("first") if verdict.get("noted") is False else None
    lines = [verdict["line"].rstrip(".") + "."] if verdict.get("line") else []
    if first:
        others = [_mean(verdict, a) for a in verdict["who"] if a != first]
        because = HIGHER.format(
            n=_mean(verdict, first), others=" and ".join(str(n) for n in others)
        )
        lines.append(candidates.PICKED.format(name=names[first], because=because) + ".")
        if words := shown(verdict.get("why")):
            lines.append(WORDS.format(name=names[first], why=quoted(words)))
    if verdict.get("scores"):
        lines += [NOTED] if verdict.get("noted") else []
        if partial := [names[a] for a in verdict.get("partial", ()) if a in names]:
            lines.append(PARTIAL.format(names=", ".join(partial)))
        lines.append(READ_TWICE if len(verdict["scores"]) == 2 else READ_ONCE)
    return first, " ".join(lines) + " " if lines else ""


def card(
    runner: "AgentRunner", run_id: str, team: str, step: RecipeStep, state: dict, full: bool
) -> tuple[str, list[str]] | None:
    """The card a step of plans' candidates waits on, all of them done (`_pick_card`), and its
    options - each written plan's ("Coder 2's plan"), then Stop; where none wrote one, `NO_PLAN`
    and Stop (a card takes two options at least). Its one option `JUDGE_DUE` while the Judge is
    due (two plans or more: `now`, then built again). Its names, scores and KOLONİ's
    recommendation go on the row's plans, in the order the candidates were opened (the page's
    tabs). Never answered but by the user (`users_only`), whatever the level (`full`). None: no
    turn of plans' candidates (`candidates_pick.card`)."""
    if not of(runner, run_id):
        return None
    here = [e["agent"] for e in recipe_run.at_work(state) if e["step"] == step.id]
    plans = state["plans"] = _named(runner, state, here)
    ok = [a for a in here if plans[a]["state"] == "written"]
    verdict = judged.kept(state, ok) if len(ok) >= 2 else None
    if len(ok) >= 2 and verdict is None:  # (asked, and the card built again: `now`)
        runner.__dict__.setdefault("_plans_due", {})[run_id] = (judged.round_key(state), ok)
        return "", [candidates_pick.JUDGE_DUE]
    first, said = _judged(verdict, plans, here)
    for agent in here:
        plans[agent].update(score=_mean(verdict, agent), recommended=agent == first)
    if cut := [OPTION.format(name=plans[a]["name"]) for a in ok if plans[a]["cut"]]:
        said += CUT_SAID.format(names=", ".join(cut)) + ". "
    options = {OPTION.format(name=plans[a]["name"]): a for a in ok} if ok else {NO_PLAN: None}
    runner.__dict__.setdefault("_plan_picks", {})[run_id] = options
    said += GOES_ON + " " if ok else ""
    text = CARD.format(team=team, step=step.name, head=_head(plans, here, ok), said=said)
    return text, [*options, "Stop"]


def _named(runner: "AgentRunner", state: dict, here: list[str]) -> dict:
    """The row's plans in the order their candidates were opened, each with its name as KOLONİ
    says it (`shown_name`, kept for the row as the pick card's are) - one that did not finish too
    (failed, or stopped before its end)."""
    shown, kept, plans = state.setdefault("shown", {}), state.get("plans", {}), {}
    for agent in here:
        if agent not in shown:
            shown[agent] = candidates.shown_name(runner._name_of(agent), len(shown), ("Stop",))
        ok = (recipe_run.entry_of(state, agent) or {}).get("ok")
        lost = {"state": "failed" if ok is False else "stopped"}
        plans[agent] = {**lost, **kept.get(agent, {}), "name": shown[agent]}
    return plans


def _head(plans: dict, here: list[str], ok: list[str]) -> str:
    """What the card says first: how many wrote a plan, and why each other did not."""
    lost = [
        NOT_ONE.format(
            name=plans[a]["name"], why=WHY.get(plans[a]["state"]) or DID_NOT[plans[a]["state"]]
        )
        for a in here
        if a not in ok
    ]
    head = (
        HEAD_ALL.format(n=len(ok))
        if len(ok) == len(here)
        else HEAD_SOME.format(n=len(ok), m=len(here))
        if ok
        else HEAD_NONE.format(m=len(here))
    )
    return "; ".join([head, *lost])


def forget(runner: "AgentRunner", run_id: str) -> None:
    """The turn is over: what was held of its plans' candidates in memory goes (`_forget_turn`)."""
    _TURNS.discard(run_id)
    for key in ("_plans_due", "_plan_picks", "_plans_turns"):
        runner.__dict__.get(key, {}).pop(run_id, None)
    writers = runner.__dict__.get("_plan_writers", {})
    for agent in [agent for agent, turn in writers.items() if turn == run_id]:
        del writers[agent]


def users_only(runner: "AgentRunner", run_id: str) -> bool:
    """The one rule: a card of plans' candidates (`card`) is the user's alone - never KOLONİ's word
    with no card at Full auto (`_step_over`), and, kept out of `_pick_names`, never a card the
    Orchestrator answers (`FULL_AUTO_CARDS`): its kind waits for the user at every level."""
    return run_id in runner.__dict__.get("_plan_picks", {})


async def now(runner: "AgentRunner", ctx: "Ctx", child: "Ctx") -> None:
    """The Judge asked of the plans `card` left due, its verdict kept on the row for the round
    (`state["judged"]`, as a pick's is) - on every way out: a failure is "not counted", never
    asked again."""
    due = runner.__dict__.get("_plans_due", {}).pop(child.run_id, None)
    held = runner._candidates_round(child)
    if due is None or held is None or held[1] != due[0]:
        return
    key, agents = due
    plans = held[0].get("plans", {})
    try:
        verdict = await _verdict(runner, ctx, agents, plans, runner._full_auto(ctx))
    except asyncio.CancelledError:
        raise
    except Exception:
        log.warning("run %s: the Judge was not asked of the plans", child.run_id, exc_info=True)
        verdict = judged._record(agents, judged.NOT_COUNTED.format(why=FAILED))
    runner._keep_round(child, "judged", key, verdict)


async def _verdict(
    runner: "AgentRunner", ctx: "Ctx", agents: list[str], plans: dict, full: bool
) -> dict:
    """The Judge asked of the plans - once, or at Full auto twice, the second in the opposite
    order (`candidates_judged._verdict`'s rules: the Judge role on, a model, the budget, limits):
    the user's request and each plan's text under a letter (`candidates_judge.briefed`, `plans`)
    - no name, no model. A plan cut where it was kept is not shown whole (`partial`)."""
    with runner._factory() as session:
        judge = judge_role(session)
        if judge is None or not judge.enabled:
            return judged._record(agents, judged.NOT_ASKED.format(why=judged.ROLE_OFF))
        conversation = session.get_one(Conversation, ctx.cid)
        would = would_run(session, find_role(session, LEAD), conversation)
        picked = judged._whom(session, judge, would, runner.providers)
        why = judged.NO_MODEL if picked is None else judged._room(runner, session, ctx, picked)
        if picked is None or why:
            return judged._record(agents, judged.NOT_ASKED.format(why=why))
        asking, mode = runner._on(session, ctx, *picked)
        typed = typed_of(session, ctx.run_id)
        request = typed or getattr(session.get(Agent, agents[0]), "task", None) or ""
        guidance = judge.instructions
        window = runner._catalogued_window(session, asking, asking.model_name)
    model = f"{asking.provider} · {asking.model_name}"
    each = [
        candidates_judge.Shown(a, (), (), plans[a].get("text") or "", bool(plans[a].get("cut")))
        for a in agents
    ]
    chars = candidates_judge.fitted(len(each), window)
    seed = secrets.randbelow(2**31)
    readings, seen = [], candidates_judge.Seen(frozenset(agents), True)
    for reverse in (False, True) if full else (False,):
        if reverse:
            with runner._factory() as session:
                if why := judged._room(runner, session, ctx, picked):
                    return judged._record(agents, judged.NOT_COUNTED.format(why=why), model)
        text, letters, seen = candidates_judge.briefed(
            request,
            each,
            guidance=guidance,
            seed=seed,
            reverse=reverse,
            chars=chars,
            task=not typed,
            plans=True,
        )
        answer, failed = await runner._judge_once(ctx, asking, mode, text)
        got = candidates_judge.read(answer, letters) if answer is not None else None
        if got is None:
            return judged._record(agents, judged.NOT_COUNTED.format(why=failed or UNREAD), model)
        readings.append(got)
    partial = seen.partial | {a for a in agents if plans[a].get("cut")}
    verdict = judged._counted(agents, readings, model)
    verdict.setdefault("scores", [one.scores for one in readings])  # (level or apart: shown too)
    return verdict | {"partial": sorted(partial), "noted": seen.noted}


async def taken(
    runner: "AgentRunner",
    ctx: "Ctx",
    child: "Ctx",
    word: str | None,
    options: list[str],
    ids: list[str],
) -> str | None:
    """The user's word at a card of plans' candidates (`_pick_taken`): a plan - approved and its
    work started in a new turn (`_start`), the row done, the user's pick on it; Stop (or nobody
    to ask) - nothing done. Every candidate's copy goes either way: none holds a change. What the
    Orchestrator is told; "" for a word that is no option (asked again); None: no such card."""
    picks = runner.__dict__.get("_plan_picks", {}).pop(child.run_id, None)
    if picks is None:
        return None
    if word is not None and word != "Stop" and (word not in picks or word not in options):
        runner.__dict__["_plan_picks"][child.run_id] = picks  # (asked again)
        return ""
    held = runner._candidates_round(child)
    plans = held[0].get("plans", {}) if held else {}
    for agent in plans:
        runner._seeded.pop(agent, None)
        runner._drop_copy(agent)
    written = sum(one.get("state") == "written" for one in plans.values())
    agent = picks.get(word or "")
    if agent is None:  # (Stop, nobody to ask - or none was written: the row ends, nothing done)
        checked, told = _no_pick(runner, child, word, ids, written)
        if word == NO_PLAN:
            _ended(runner, child, None, NONE_WHY.format(m=len(plans)))
        candidates_pick._checked(runner, child.run_id, checked)
        return f"\n\n{told}"
    why = _start(runner, child, plans[agent]["text"] or "", plans[agent]["name"], agent)
    # (Picked only where its work started: `PlanTab.picked` says its work went on.)
    done = NOT_STARTED.format(name=word, why=why) if why else PICKED_WHY.format(name=word)
    _ended(runner, child, None if why else agent, done)
    name = plans[agent]["name"]
    checked = (CHECKED_NOT_STARTED if why else CHECKED_PICKED).format(n=written, name=name)
    candidates_pick._checked(runner, child.run_id, checked)
    told = TOLD_NOT_STARTED.format(name=word, why=why) if why else TOLD_PICKED.format(name=word)
    return f"\n\n{told}"


def _no_pick(
    runner: "AgentRunner", child: "Ctx", word: str | None, ids: list[str], written: int
) -> tuple[str, str]:
    """The Checked row and what the Orchestrator is told where no plan was picked: none written
    and the user ended it, KOLONİ closed the card (the step stopped), nobody to ask, or the user's
    Stop."""
    if word == NO_PLAN:
        return CHECKED_NO_PLAN, TOLD_NO_PLAN
    if any((child.run_id, one) in runner._closed_cards for one in ids):
        return CHECKED_CLOSED.format(n=written), TOLD_CLOSED
    if word is None:
        return CHECKED_NOBODY.format(n=written), TOLD_NOBODY
    return CHECKED_STOPPED.format(n=written), TOLD_STOPPED


def _ended(runner: "AgentRunner", child: "Ctx", agent: str | None, why: str) -> None:
    """The row of plans' candidates done, saying `why` - with `agent`'s plan picked, if any."""

    def done(_row, _team, _lead, state: dict) -> bool:
        if not recipe_run.entry_of(state, child.agent_id):
            return False
        if agent is not None:
            state.get("plans", {}).get(agent, {})["picked"] = True
        state["status"], state["why"] = recipe_run.DONE, why
        return True

    runner._change_rows(child.cid, child.run_id, done)


def _start(runner: "AgentRunner", child: "Ctx", plan: str, name: str, agent: str) -> str:
    """The picked plan approved and its work started in a new turn - `approve_plan`'s own path
    (`runs.start_work`), with its guards: no later turn, the month's budget. Why not ("": it
    started)."""
    from app.api.runs import later_turn, start_work  # (it imports the agent)
    from app.api.usage import over_budget
    from app.shapes.serialize import conversation_out, message_out, run_out

    with runner._factory() as session:
        run = session.get_one(Run, child.run_id)
        conversation = session.get_one(Conversation, run.conversation_id)
        if later_turn(session, run):
            return LATER
        if over := over_budget(session, conversation):
            return OVER.format(over=over)
        model = getattr(session.get(Agent, agent), "model_id", None)
        proposed = {"model_id": model, "strongest": False, "why": None, "picked": name}
        work, message = start_work(session, run, plan, proposed)
        session.commit()
        said = run_out(run), run_out(work), message_out(message), conversation_out(conversation)
        work_id, running = work.id, work.status == "running"
    cid = child.cid
    runner.bus.emit(cid, child.run_id, "run.updated", said[0])
    runner.bus.emit(cid, work_id, "run.started", said[1])
    runner.bus.emit(cid, work_id, "message.created", said[2])
    runner.bus.emit(cid, None, "conversation.updated", said[3])
    if running:  # (never while its own turn is at work: queued behind it, `start_next`)
        runner.start(work_id)
    return ""
