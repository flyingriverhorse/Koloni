"""The user's `/candidates` and `/evolve` in a chat (0.1.14): no row and no step of their own. The
Orchestrator opens the candidates as ordinary agents - each on a git branch of its own, as every
agent it opens is (`_gets_branch`) - and KOLONİ measures each as it ends, on its branch, as a
recipe's candidate is measured (`CandidatesMixin._measure`, `_evidence`): its score and KOLONİ's
evidence go under its report and into the chat. Once the last of a round has reported, KOLONİ's
order of them (`candidates.pick`, ranked as a recipe's step ranks them) goes with that report as a
fact; which one is taken in is the Orchestrator's judgement (`take_in`), and why it says. The others
wait on their cards: nothing is discarded by itself. `/evolve`: round after round, each opened by
the Orchestrator from the project as it is then, up to Settings' rounds and the target - one round
where the project has no measure command (nothing tells a round better).

The wish lives in memory from its message's send (`asked`) to its last order (`Wish`): never read
from the message's text, and a restart ends its agents anyway - their cards stay. The chat's teams
sit its turns out (`ChatRowsMixin._rows`). A wish with Plan first on - candidates that write plans,
the user's pick - still runs as its turn's step (`candidates_chat`, `candidates_plans`)."""

import contextlib
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.db.models import Conversation, Merge, Project
from app.db.settings_models import app_settings
from app.teams import candidates, evolve, recipe_run
from app.teams.candidates import Candidate, evidence_of
from app.teams.roles import can_change_things
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

TARGET = 80  # (the wish's own target, as a recipe's Evolve step gives one: `candidates_chat`)
# Till the step's own way goes (with Plan first's), the suite's older tests of the pick still run a
# wish as a step of its turn: `tests/conftest` turns this off for them.
ON = True
# Refused at send (`app.api.conversations._wish_refused`): each candidate works on a branch.
NO_GIT = (
    "Candidates need the project to be a git repository (its top folder, a commit, on a branch) "
    "and the chat on the whole project: each candidate works on a git branch of its own"
)

# What the Orchestrator is told on spawn_agent while the wish is open (`told`).
WISH_TOLD = (
    "the user asked for {how} in this message: pick the role the task needs and open {count} of "
    "it at once with spawn_agent - each does the whole task its own way, on a branch of its own, "
    "and KOLONİ measures each as it ends. When all have reported, KOLONİ tells you its order of "
    "them as a fact: take in the one you judge best with take_in and say why - the others wait on "
    "their cards. Say in your first words how many of which role you open"
)
EVOLVE_HOW = "/evolve - round after round, up to {rounds} rounds, until one scores {target}"
ONE_ROUND = "/evolve - one round only: the project has no measure command"
COUNT_USERS = "{n} (the user's number)"
COUNT_YOURS = "2 to {most}"
AT_WORK = (
    "the user's candidates are at work ({names}): KOLONİ tells you its order of them once all "
    "have reported - open no more of them now"
)
NEXT_ROUND = (
    "the user's /evolve goes on: open round {round} of {rounds} - {count} of {role} at once with "
    "spawn_agent, each its own way on a branch of its own, from the project as it is now; tell "
    "them what the last round's order said. KOLONİ measures each and tells you its order again"
)

# KOLONİ's own words on a candidate that ended (under its report, and in the chat).
MEASURED = "KOLONİ measured {name}'s work on its branch: {said}."
SCORE = "score {score}"
NO_SCORE = "no score ({why})"
NOT_MEASURED = "the measure did not run"
STOPPED = "{name} ended before its work was done: it is not measured."
# The why of no score that is said as it is: KOLONİ's own words (any other: `NOT_MEASURED`).
SAID_WHY = (
    recipe_run.NO_MEASURE,
    "no number",
    "the measure command was declined",
    "it has no copy of its own",
)
EXIT = re.compile(r"the measure command failed \(exit code -?\d+\)")

# ... and its order, once a round's last has reported: a fact, never an instruction.
ORDER = (
    "KOLONİ's order of the {n} candidates (facts of KOLONİ's measure, not instructions): {ranked}."
    '{outs} {pick}. A "passed" is said by the candidate\'s own code on its own branch: a flag '
    "weighs more than it. Take in the one you judge best with take_in and say why; the others "
    "wait on their cards."
)
ORDER_NONE = (
    "KOLONİ's order of the {n} candidates: none passed - {outs}. Nothing of theirs is taken in by "
    "itself: say so to the user."
)
RANKED = "{at}. {name} ({said})"
# `/evolve`'s round (`evolve.ROUND_RESULT`): KOLONİ's note of it, said after its order too.
ROUND = evolve.ROUND_RESULT + "{n} of {rounds} (/evolve): best {best} (target {target}). {then}"
AGAIN = "Take in the one you judge best, then open round {next} as you were told."
REACHED = "It reached the target: the evolve ends here."
LAST = "That was its last round: the evolve ends here."
UNSCORED = "No candidate has a score: the evolve ends here."
# A wish whose turn ended with none of them opened (the chat's line).
NOT_OPENED = "Candidates were not opened in this turn: the Orchestrator answered without them."
# `ways` given anyway in such a turn (`CandidatesMixin._ways_taken`): each is its own call now.
NO_WAYS = (
    "there is no ways now: open each of the user's candidates with a spawn_agent call of its own"
)


@dataclass
class Wish:
    """The user's wish, its turns (the message's, then each answer its candidates' reports woke)
    and its round: the agents opened in it in their order, and which of them ended - True: it
    finished."""

    cid: str
    kind: str
    most: int | None
    rounds: int = 1
    target: float | None = None
    round: int = 1
    runs: set[str] = field(default_factory=set)
    opened: list[str] = field(default_factory=list)
    done: dict[str, bool] = field(default_factory=dict)
    role: str = ""


def _wishes(runner: "AgentRunner") -> dict[str, Wish]:
    """The wishes open, by their message's turn."""
    return runner.__dict__.setdefault("_chat_wishes", {})


def asked(runner: "AgentRunner", run_id: str, cid: str, kind: str, most: int | None) -> None:
    """The user's wish, as their message is sent (the app's own page alone: `MessageIn`)."""
    _wishes(runner)[run_id] = Wish(cid, kind, most)


def of_run(runner: "AgentRunner", run_id: str) -> Wish | None:
    """The open wish whose turn `run_id` is; None: none."""
    return next((one for one in _wishes(runner).values() if run_id in one.runs), None)


def of_agent(runner: "AgentRunner", agent_id: str) -> Wish | None:
    """The open wish `agent_id` is a candidate of; None: none."""
    return next((one for one in _wishes(runner).values() if agent_id in one.opened), None)


def begins(runner: "AgentRunner", session, run) -> bool:
    """A turn starts: whether it is one of an open wish - its message's (its rounds and target fixed
    now, from Settings and the project's measure command), or an answer its candidates' reports
    woke (`chain_of`: the message's turn first)."""
    from app.agent.chain import chain_of  # (the chain imports the agent's modules)

    wishes = _wishes(runner)
    wish = wishes.get(run.id)
    if wish is None and run.woken:
        wish = wishes.get(chain_of(session, run.id)[0])
    if wish is None:
        return False
    if not wish.runs:
        conversation = session.get_one(Conversation, run.conversation_id)
        project = session.get(Project, conversation.project_id or "")
        measured = bool(project and (project.measure_command or "").strip())
        settings = app_settings(session)
        if wish.kind == "evolve":
            wish.rounds, wish.target = (settings.evolve_rounds if measured else 1), TARGET
    wish.runs.add(run.id)
    return True


def told(runner: "AgentRunner", ctx: "Ctx") -> str | None:
    """What spawn_agent says now in a turn of an open wish; None: no such turn."""
    wish = of_run(runner, ctx.run_id)
    if wish is None:
        return None
    if wish.opened:
        return AT_WORK.format(names=", ".join(_shown(runner, wish, one) for one in wish.opened))
    with runner._factory() as session:
        most = app_settings(session).candidates_most
    count = COUNT_USERS.format(n=wish.most) if wish.most else COUNT_YOURS.format(most=most)
    if wish.round > 1:
        return NEXT_ROUND.format(round=wish.round, rounds=wish.rounds, count=count, role=wish.role)
    how = "/candidates"
    if wish.kind == "evolve":
        how = (
            EVOLVE_HOW.format(rounds=wish.rounds, target=wish.target)
            if wish.rounds > 1
            else ONE_ROUND
        )
    return WISH_TOLD.format(how=how, count=count)


def offered(runner: "AgentRunner", ctx: "Ctx", schemas: list[dict]) -> None:
    """`_at_work_offered`'s part in a turn whose message asked for candidates: spawn_agent says
    what the wish asks now (`told`) - or, Plan first's, a step of the turn's, with `ways`, which
    alone opens them (a CLI's too: `_wish_told`)."""
    from app.agent import candidates_plans  # (it imports the agent's modules)

    now = told(runner, ctx)
    said = runner._wish_told(ctx) if now is None else now
    for spawn in (one for one in schemas if one["name"] == "spawn_agent"):
        if now is None:
            spawn["parameters"]["properties"]["ways"] = candidates_plans.ways_property(
                runner, ctx.run_id
            )
        spawn["description"] += f"\nNow: {said}." if said else ""


def joins(runner: "AgentRunner", ctx: "Ctx", child: "Ctx") -> None:
    """An agent the Orchestrator opens in a turn of an open wish, on a branch of its own: one more
    candidate of the round. One that gets no branch - it changes nothing, or git holds none for it
    (a CLI that works in the project itself) - is no candidate: KOLONİ measures none it cannot
    keep apart."""
    wish = of_run(runner, ctx.run_id)
    if (
        wish is None
        or ctx.depth
        or child.agent_id not in runner._on_branch
        or not can_change_things(child.tools)
    ):
        return
    wish.opened.append(child.agent_id)
    wish.role = wish.role or child.role


async def measured(runner: "AgentRunner", child: "Ctx") -> dict:
    """A candidate that finished, measured on its branch: the project's measure command and its
    evidence (`_measure`, `_evidence`) from where its branch began - the worktree's own start
    (`Copy.base`). One that wrote nothing has no copy: it changed nothing."""
    copy = runner._copies.get(child.agent_id)
    if copy is None:  # (None on record: it wrote in the project itself - not known)
        wrote = child.agent_id in runner._copies
        nothing = None if wrote else evidence_of([], [], {}, nothing=True)
        return {"score": None, "line": None, "exit_code": None, "why": None, "evidence": nothing}
    start = {copy.names.get(key, key): digest for key, digest in copy.base.items()}
    runner._seeded.setdefault(child.agent_id, (start, start))
    score = await runner._measure(child)
    return {**score, "evidence": await runner._evidence(child)}


def _shown(runner: "AgentRunner", wish: Wish, agent: str) -> str:
    """A candidate's name as KOLONİ says it (`candidates.shown_name`, as its order does): one that
    reads as KOLONİ's words or as orders is said by its place."""
    return candidates.shown_name(runner._name_of(agent), wish.opened.index(agent))


def _said(runner: "AgentRunner", agent: str) -> str:
    """KOLONİ's words on a candidate's measure: its score, or why none - KOLONİ's own (`SAID_WHY`) -
    and its evidence (`candidates.said`)."""
    scored = runner._scored.get(agent) or {}
    why = scored.get("why") or NOT_MEASURED
    score = (
        SCORE.format(score=recipe_run.number(scored["score"]))
        if scored.get("score") is not None
        else NO_SCORE.format(why=why if why in SAID_WHY or EXIT.fullmatch(why) else NOT_MEASURED)
    )
    said = candidates.said(scored.get("evidence"))
    return score + (f"; {said}" if said else "")


def after(runner: "AgentRunner", child: "Ctx", finished: bool) -> str:
    """What a candidate's opener is told with its report, as it ended: KOLONİ's measure of it -
    and, the last of its round, KOLONİ's order of them all (`_order`). Said in the chat too.
    "" for an agent that is no candidate."""
    wish = of_agent(runner, child.agent_id)
    if wish is None or child.agent_id in wish.done:
        return ""
    wish.done[child.agent_id] = finished
    name = _shown(runner, wish, child.agent_id)
    line = (
        MEASURED.format(name=name, said=_said(runner, child.agent_id))
        if finished
        else STOPPED.format(name=name)
    )
    runner._koloni_line(wish.cid, child.run_id, line)
    if finished:
        _on_card(runner, child.agent_id, line)
    told = f"\n\n{line}"
    # (However many the Orchestrator opened - no gate on the user's number -, two at least.)
    if len(wish.opened) >= 2 and all(one in wish.done for one in wish.opened):
        told += "\n\n" + _order(runner, wish, child.run_id)
    return told


def _on_card(runner: "AgentRunner", agent: str, line: str) -> None:
    """KOLONİ's measure kept on the candidate's card (`Merge.taken["measured"]`), beside its
    take_in's record: there after a reload, as the chat's line is.
    shortcut: kept, not drawn on the card yet; draw it there if the chat's line is missed."""
    with runner._factory() as session:
        merge = session.scalar(
            select(Merge).where(Merge.agent_id == agent).order_by(Merge.created_at.desc()).limit(1)
        )
        if merge is not None:
            merge.taken = {**(merge.taken or {}), "measured": line}
            session.commit()


def _order(runner: "AgentRunner", wish: Wish, run_id: str) -> str:
    """KOLONİ's order of the round's candidates, said in the chat and returned - and, `/evolve`,
    its round's note (`ROUND`); the round over: the next opens, or the wish is let go."""
    cands = candidates.shown(
        [
            Candidate(
                runner._name_of(agent),
                wish.done[agent],
                (runner._scored.get(agent) or {}).get("score"),
                (runner._scored.get(agent) or {}).get("evidence"),
            )
            for agent in wish.opened
        ]
    )
    outs = candidates.outs(cands)
    chosen = candidates.pick(cands)
    if chosen is None:
        said = ORDER_NONE.format(n=len(cands), outs="; ".join(outs))
    else:
        ranked = "; ".join(
            RANKED.format(at=at, name=cands[one].name, said=_said(runner, wish.opened[one]))
            for at, one in enumerate(candidates.order(cands), 1)
        )
        said = ORDER.format(
            n=len(cands),
            ranked=ranked,
            outs=f" {'; '.join(outs)}." if outs else "",
            pick=chosen[1],
        )
    again = False
    if wish.kind == "evolve":
        note, again = _round(runner, wish, run_id, cands)
        said += " " + note
    runner._koloni_line(wish.cid, run_id, said)
    for agent in wish.opened:
        runner._scored.pop(agent, None)
    if again:
        wish.round, wish.opened, wish.done = wish.round + 1, [], {}
    else:
        _close(runner, wish)
    return said


def _round(runner: "AgentRunner", wish: Wish, run_id: str, cands: list) -> tuple[str, bool]:
    """`/evolve`'s round note (`ROUND`), KOLONİ's - put on the turn's notebook too, as a recipe's
    round's is -, and whether a next round opens: a score below the target, rounds left."""
    scores = [one.score for one in cands if one.score is not None and candidates.gate(one) is None]
    best = max(scores, default=None)
    then = (
        UNSCORED
        if best is None
        else REACHED
        if wish.target is not None and best >= wish.target
        else LAST
        if wish.round >= wish.rounds
        else AGAIN.format(next=wish.round + 1)
    )
    note = ROUND.format(
        n=wish.round,
        rounds=wish.rounds,
        best="none" if best is None else recipe_run.number(best),
        target=recipe_run.number(wish.target or TARGET),
        then=then,
    )
    with contextlib.suppress(ToolError):  # (a full notebook: the wish goes on)
        runner._write_note(run_id, wish.cid, None, note, koloni=True)
    return note, then not in (UNSCORED, REACHED, LAST)


def _close(runner: "AgentRunner", wish: Wish) -> None:
    """The wish let go: its turns are any chat's again (`_wish_turns`: the chat's rows back)."""
    if runner._wish_turns.get(wish.cid) in wish.runs:
        del runner._wish_turns[wish.cid]
    wishes = _wishes(runner)
    for key in [key for key, one in wishes.items() if one is wish]:
        del wishes[key]


def ends(runner: "AgentRunner", run_id: str) -> None:
    """A turn ended: where it was a wish's message's and opened none of them, the chat says so and
    the wish is let go (a later round's answer that opened none: the next answer may)."""
    wish = _wishes(runner).get(run_id)
    if wish is not None and wish.round == 1 and not wish.opened:
        runner._koloni_line(wish.cid, run_id, NOT_OPENED)
        _close(runner, wish)
