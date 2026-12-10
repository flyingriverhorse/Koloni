"""The Judge asked at a pick (`candidates_pick.card`, `CandidatesMixin._judge_now`). Where two or
more candidates that pass the gate are level on every rule before the judge's place in the order
(`candidates.tied`: no score or the same, tests alike, each flagless) and the recipe's copy did
not move under the round, the card waits for the built-in Judge role's model: below Full auto one
request, whose order is KOLONİ's recommendation on the card (the card still comes); at Full auto
two - the second the same shuffle backwards (`candidates_judge.brief`, one seed), so the one shown
first is shown last - which count only where both are read and the same candidate is first in
both (`candidates_judge.agree`): that one goes on with no card - only where, besides, the Judge
was shown all of every tied candidate's work (nothing cut, no file named alone), no KOLONİ note
stood on anything it was shown, the work picked is still what it read (`fresh`: a digest of it),
the pick's sentence is the Judge's, and the chat is still at Full auto when the card is built;
else its readings are a recommendation on the card, as below Full auto. Anything else - the role
off, no model, a limit reached, a time-out, a failure, an answer not read, level scores, two
orders that disagree, the work changed after it was read - is a constant line on the card and the
order's next rule (no pick). Not asked in an Evolve round whose tie cannot beat the work kept.

Whom: the Judge role's own model where the user gave it one (its list, its model, its tier) and it
can answer with every tool off now (`judge_choices`); else the judges' model (`judge_pick`:
Settings' Judge model, else the Fast tier's first) - never the strongest by default. The Judge
role's switch is the user's word for asking it (Full auto's judge's switch in Settings is for
commands); candidates never run in a job while the user is away (`CANDIDATES_WATCHED`). Before
each request: the month's budget, the provider's limits and the turn's token limit
(`_risk_no_room`). Each request is KOLONİ's own, in the turn's usage, bounded as Full auto's
judge's (`_judge_once`); at most two a round, never asked again for it: the verdict is kept on the
row by the part's round (`state["judged"]`), with the candidates it was of.

What it is shown: the user's request (`typed_of`; none typed: the step's task as an agent wrote
it, fenced as data and never called the user's), each candidate's diff - cut where its window
asks (`candidates_judge.fitted`, from the catalogue's window of its model) - and KOLONİ's evidence
line - never a name, a model, a score. Its sentence on the
work picked is said as its words, quoted and masked as Decided for you shows a judge's.

Later: the gate's own reading of a change (`candidates._lines`: the flags and the "+N −M" count)
has the same blind spot - a line break a diff cannot show, a dropped character - for a score's
no-card pick; listed, not fixed here."""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import secrets
from typing import TYPE_CHECKING

from app.agent.risk_judge_mixin import FAILED, OVER_LIMIT, UNREAD
from app.agent.stronger_mixin import typed_of
from app.db.judge_models import PICK, JudgedRead
from app.db.models import Agent, Conversation, Project
from app.teams import candidates_judge, recipe_run
from app.teams.candidates import Change
from app.teams.candidates_judge import Judged
from app.teams.roles import LEAD, find_role, judge_role
from app.teams.team import judge_choices, judge_chosen, judge_pick, quoted, would_run
from app.workspace import copies, unified_diff

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

log = logging.getLogger(__name__)

NOT_ASKED = "Judge not asked: {why}"
NOT_COUNTED = "Judge not counted: {why}"
ROLE_OFF = "the Judge role is off"
NO_MODEL = "no model can be asked"
TURN_LIMIT = "the turn is past its token limit"
NO_ROOM = "its model has no room now (the month's budget or its provider's limits)"
LEVEL = "it scored them level"
APART = "the two orders did not agree"
HIGHER = "the Judge scored its work higher ({n} against {m})"
HIGHER_BOTH = (
    "the Judge scored its work higher in both orders ({n} against {m}, then {n2} against {m2})"
)
WORDS = "The Judge's words on {name}'s work: {why}"
CHANGED = "the work changed after it was read"
# Where its two orders agree but the pick still asks (a recommendation): why.
PARTIAL = "The Judge was not shown all of {names}'s work: its word is a recommendation"
NOTED = "KOLONİ noted instructions in what the Judge read: its word is a recommendation"
# Line breaks `str.splitlines` (and so a diff) splits on that a diff cannot show; `\r\n` is one.
ODD_BREAKS = re.compile("[\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]|\r(?!\n)")


def round_key(state: dict) -> str:
    """The part at work and its round, as a row keeps what is of that round ("build 1")."""
    return f"{state['at']} {recipe_run.round_at(state, recipe_run.graph_of(state), state['at'])}"


def due_key(run_id: str, state: dict) -> tuple[str, ...]:
    """Which pick waits on the Judge, as its card and `now` both read it from the row: the turn
    and the candidates of the step due."""
    step = recipe_run.pick_due(state)
    here = [e["agent"] for e in recipe_run.at_work(state) if step and e["step"] == step.id]
    return (run_id, *here)


def kept(state: dict, agents: list[str]) -> dict | None:
    """The verdict kept for the round, where it was of these candidates; None: none."""
    found = state.get("judged", {}).get(round_key(state))
    return found if found and found["who"] == agents else None


def ranks(verdict: dict | None, here: list[str], level: list[int]) -> tuple[list[int] | None, str]:
    """The Judge's ranks by position (`candidates.judged`) and KOLONİ's because with its numbers,
    from a counted verdict; (None, "") from none."""
    if not verdict or not verdict["first"] or not level:
        return None, ""
    first, scores = verdict["first"], verdict["scores"]
    pairs = [(one[first], max(n for a, n in one.items() if a != first)) for one in scores]
    because = (
        HIGHER_BOTH.format(n=pairs[0][0], m=pairs[0][1], n2=pairs[1][0], m2=pairs[1][1])
        if len(pairs) == 2
        else HIGHER.format(n=pairs[0][0], m=pairs[0][1])
    )
    return [1 if here[at] == first else 2 for at in range(len(here))], because


def said(verdict: dict | None, names: dict[str, str]) -> str:
    """What the card says of the verdict: the Judge's own words on the work it put first - quoted,
    masked and marked as Decided for you shows them -, and why its word is a recommendation here
    (`PARTIAL`, `NOTED`); or its constant line; "" for none. `names`: by agent, as KOLONİ says
    them."""
    from app.nights.decisions import said as shown  # (the nights import the agent's modules)

    if not verdict:
        return ""
    if not verdict["first"]:
        return verdict["line"]
    words = shown(verdict["why"])
    lines = [WORDS.format(name=names[verdict["first"]], why=quoted(words))] if words else []
    if partial := [names[one] for one in verdict.get("partial", ()) if one in names]:
        lines.append(PARTIAL.format(names=", ".join(partial)))
    if verdict.get("noted"):
        lines.append(NOTED)
    return ". ".join(lines)


def alone(verdict: dict | None, agent: str, its_word: bool) -> bool:
    """Whether the Judge's verdict lets `agent` go on with no card: two orders, both read, it
    first in both; all of every tied candidate's work shown whole, no KOLONİ note on any of it;
    and the pick's sentence is the Judge's (`its_word`: no other rule made it)."""
    return bool(
        verdict
        and verdict["both"]
        and verdict["first"] == agent
        and its_word
        and not verdict.get("partial", True)
        and not verdict.get("noted", True)
    )


def _digest(runner: "AgentRunner", agent: str) -> str:
    """One digest of a candidate's change by its files' own bytes: each changed path, its digest
    at the seed and now - the copies' own (`copies.digest`, as `moved_since` reads them), so a
    change a diff does not show (a line break swapped) changes it too. Blocking."""
    copy, seeded = runner._copies.get(agent), runner._seeded.get(agent)
    if copy is None or seeded is None:
        return ""
    files = [
        (path, seeded[0].get(path), copies.digest(here) if (here := copy.here(path)) else None)
        for path in copy.moved_since(seeded[0])
    ]
    return hashlib.sha256(json.dumps(files, ensure_ascii=False).encode()).hexdigest()


def fresh(runner: "AgentRunner", run_id: str, verdict: dict | None) -> dict | None:
    """The verdict, where the work it put first is still what it read: the same change, read the
    same way (`_digest`), gives the same digest; else one not counted (`CHANGED`). Read at the
    card, before it may go on.
    shortcut: the copy is read on the event loop, the first's alone, at each card built (as
    `_recipe_moved` walks it); hand it to a thread if a large change is felt."""
    if not verdict or not verdict["first"]:
        return verdict
    if _digest(runner, verdict["first"]) == verdict.get("seen", {}).get(verdict["first"]):
        return verdict
    return _record(verdict["who"], NOT_COUNTED.format(why=CHANGED), verdict.get("model", ""))


def note(runner: "AgentRunner", run_id: str, decided: tuple[str, str, str], row: str) -> None:
    """A pick on the Judge's word, kept for Decided for you (`JudgedRead`, `PICK`): the candidate,
    KOLONİ's row of it, the Judge's sentence, its model."""
    agent, why, model = decided
    with runner._factory() as session:
        session.add(
            JudgedRead(run_id=run_id, agent_id=agent, action=PICK, path=row, why=why, model=model)
        )
        session.commit()


def _record(agents: list[str], line: str, model: str = "") -> dict:
    """A verdict that does not count: its constant line."""
    return {"who": agents, "both": False, "first": None, "line": line, "model": model}


def _counted(agents: list[str], readings: list[Judged], model: str) -> dict:
    """The readings as a verdict: counted where one candidate is first - in both, where two."""
    if len(readings) == 2:
        rank = candidates_judge.agree(readings[0], readings[1]).ranks
    else:
        rank = {
            w: 1 + sum(o > n for o in readings[0].scores.values())
            for w, n in readings[0].scores.items()
        }
    first = [who for who, place in rank.items() if place == 1]
    if len(first) != 1:
        level = any(
            list(one.scores.values()).count(max(one.scores.values())) > 1 for one in readings
        )
        return _record(agents, NOT_COUNTED.format(why=LEVEL if level else APART), model)
    return {
        "who": agents,
        "both": len(readings) == 2,
        "first": first[0],
        "line": "",
        "scores": [one.scores for one in readings],
        "why": readings[0].why.get(first[0], ""),
        "model": model,
    }


def _whom(session, judge, would, clients) -> tuple | None:
    """The model the Judge is asked on (the module says which)."""
    choices = judge_choices(session, would, clients)
    own = [(one["provider_id"], one["model_id"]) for one in judge.models or []]
    own += [(judge.provider_id, judge.model_id)] if judge.provider_id and judge.model_id else []
    for chosen in own:
        found = next(((e, n) for e, n, _t in choices if (e.provider_id, n) == chosen), None)
        if found:
            return found
    tiered = next(((e, n) for e, n, tier in choices if tier == judge.tier), None)
    return tiered or judge_pick(session, would, clients, judge_chosen(session))


def _room(runner: "AgentRunner", session, ctx: "Ctx", picked) -> str:
    """Why the Judge may not be asked now ("": it may)."""
    project = session.get_one(Project, session.get_one(Conversation, ctx.cid).project_id)
    why = runner._risk_no_room(session, ctx, picked, project)
    return TURN_LIMIT if why == OVER_LIMIT else NO_ROOM if why else ""


def _shown(change: Change) -> str | None:
    """A changed file's diff where it shows the change as it is: read (`Change.known`), neither
    text holding a line break a diff splits on but cannot show (`ODD_BREAKS`: the line after it
    would read as unchanged), and not empty (a new empty file); None: named alone, not whole."""
    if not change.known or any(
        ODD_BREAKS.search(one or "") for one in (change.before, change.after)
    ):
        return None
    return unified_diff(change.before, change.after or "", change.path)[0] or None


def _files(runner: "AgentRunner", run_id: str, agent: str) -> tuple[list, str]:
    """A candidate's changed files as the Judge is shown them (`_shown`; KOLONİ's read caps:
    `_changes_of`), and the digest of their bytes (`_digest`) - taken first, so a change made
    while they are read shows as one at the card (`fresh`). Blocking: in a thread."""
    copy, seeded = runner._copies.get(agent), runner._seeded.get(agent)
    if copy is None or seeded is None:
        return [], ""
    digest = _digest(runner, agent)
    moved = copy.moved_since(seeded[0])
    changes = runner._changes_of(run_id, copy, seeded[0], moved)
    return [(one.path, _shown(one)) for one in changes], digest


async def _verdict(
    runner: "AgentRunner", ctx: "Ctx", shown: list[tuple[str, str]], full: bool
) -> dict:
    """The Judge asked of the tied candidates (`shown`: each one's agent and KOLONİ's line of its
    evidence) - once, or at Full auto twice -, as a verdict to keep."""
    agents = [agent for agent, _line in shown]
    with runner._factory() as session:
        judge = judge_role(session)
        if judge is None or not judge.enabled:
            return _record(agents, NOT_ASKED.format(why=ROLE_OFF))
        conversation = session.get_one(Conversation, ctx.cid)
        would = would_run(session, find_role(session, LEAD), conversation)
        picked = _whom(session, judge, would, runner.providers)
        why = NO_MODEL if picked is None else _room(runner, session, ctx, picked)
        if picked is None or why:
            return _record(agents, NOT_ASKED.format(why=why))
        asking, mode = runner._on(session, ctx, *picked)
        typed = typed_of(session, ctx.run_id)
        request = typed or getattr(session.get(Agent, agents[0]), "task", None) or ""
        guidance = judge.instructions
        window = runner._catalogued_window(session, asking, asking.model_name)
    model = f"{asking.provider} · {asking.model_name}"
    read = {agent: await asyncio.to_thread(_files, runner, ctx.run_id, agent) for agent in agents}
    files = {agent: one for agent, (one, _digest) in read.items()}
    each = [
        candidates_judge.Shown(agent, files[agent], (line.split("; ") if line else ()))
        for agent, line in shown
    ]
    chars = candidates_judge.fitted(len(each), window)
    seed = secrets.randbelow(2**31)  # (one a round: the second order is the first backwards)
    readings: list[Judged] = []
    seen = candidates_judge.Seen(frozenset(agents), True)
    for reverse in (False, True) if full else (False,):
        if reverse:
            with runner._factory() as session:
                if why := _room(runner, session, ctx, picked):
                    return _record(agents, NOT_COUNTED.format(why=why), model)
        text, letters, seen = candidates_judge.briefed(
            request,
            each,
            guidance=guidance,
            seed=seed,
            reverse=reverse,
            chars=chars,
            task=not typed,
        )
        answer, failed = await runner._judge_once(ctx, asking, mode, text)
        got = candidates_judge.read(answer, letters) if answer is not None else None
        if got is None:
            return _record(agents, NOT_COUNTED.format(why=failed or UNREAD), model)
        readings.append(got)
    return _counted(agents, readings, model) | {
        "seen": {agent: digest for agent, (_files, digest) in read.items()},
        "partial": sorted(seen.partial),
        "noted": seen.noted,
    }


async def now(runner: "AgentRunner", ctx: "Ctx", child: "Ctx") -> None:
    """The Judge asked for the pick `card` left due (`_judge_due`), its verdict kept on the row
    for the round - on every way out: a failure is "not counted", never a card asked again for
    the Judge. One at a time a row's round; a verdict found once its turn came is not asked again.
    By the turn and the step's candidates (`due_key`): two rows of a turn may wait on it at once."""
    held = runner._candidates_round(child)
    found = due_key(child.run_id, held[0]) if held else ()
    due = runner.__dict__.get("_judge_due", {}).pop(found, None)
    if due is None:
        return
    key, shown, full = due
    agents = [agent for agent, _line in shown]
    locks = runner.__dict__.setdefault("_judge_locks", {})
    try:
        async with locks.setdefault(found, asyncio.Lock()):
            held = runner._candidates_round(child)
            if held is None or held[1] != key or kept(held[0], agents) is not None:
                return
            try:
                verdict = await _verdict(runner, ctx, shown, full)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("run %s: the Judge was not asked", child.run_id, exc_info=True)
                verdict = _record(agents, NOT_COUNTED.format(why=FAILED))
            runner._keep_round(child, "judged", key, verdict)
    finally:  # (a Stop while it is asked too)
        with contextlib.suppress(KeyError):
            del locks[found]
