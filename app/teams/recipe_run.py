"""A chat team's row run by its recipe: where it is and what comes next.
The Lead - or the team's lead, beside another team - opens each step's roles itself; the
server keeps it to the step (`allowed`) and moves the row on as the step's agents finish (the
runner's `ended`, `complete`, `advance`). Nothing here reads the record: the row's state is a
dict kept on the row (`ConversationTeam.state`), and a step's roles come from the caller
(`Slots`).

A part is what the arrows join: a step outside a group, or a group (its steps at once). It is done
when each of its slots has an agent that finished: a step whose Who is a role has one slot, "the
Lead picks" one of the team's roles, a team one for each of its stages. A part opens as many agents
as it draws (`size`). A role's step that draws more than one (`WhoRole.most`) is done
with fewer: once every agent it opened finished - those its lead asks for in one reply all open
before any starts (`AgentRunner._run_tools`); one asked for in a later reply, after those finished,
comes too late: the part has gone on.
shortcut: a team's stages are slots of one part, not run one after another; sequence them if
that is felt.
A part with more than one arrow on forks - its ways run at once, as one part (`forks`,
by the id `P+`), much as a group's branches: each way one group or a line of steps, and where
they meet again waits for all of them. A step that runs only if the part before found a problem
(`when`, `_ahead`) is no fork: it is passed in place of one."""

import json
from collections.abc import Callable
from datetime import UTC, datetime

from app.shapes.schemas import (
    RecipeGraph,
    RecipeStep,
    WhoCandidates,
    WhoExperts,
    WhoLead,
    WhoRole,
)
from app.teams.recipes import START

RUNNING = "running"  # its step's roles are opened, or are to be
# At an "in" end - or a loop's rounds over with findings left: waits for the user's word
# (Ready for you).
READY = "ready"
DONE = "done"  # at a "report" end: nothing to take in
IN = "in"  # the user took it in
FAILED = "failed"
STOPPED = "stopped"
INTERRUPTED = "interrupted"
# Picked, and not started in a turn another row of its chat started in: kept only to be
# shown - a run of its own begins over it (`begin`).
WAITING = "waiting"
# Its turn's agents still work on it.
OPEN = (RUNNING, READY)
RESTARTED = "Interrupted by a server restart"
BY_YOU = "Stopped by you"  # (the user reads it so; a model is told `told(why)`)
FINISHED_BY_YOU = "finished by you at its {at} step: what was found so far is left to you"
# Why a step that runs only if a problem was found (`when`) is passed: the strip's word - or,
# where the user skipped the check before it (Skip, on its failure card), that none was made.
NO_PROBLEM = "no problem found"
NOT_CHECKED = "nothing was checked"
# Why a candidate has no score where the project has no measure command. An Evolve step's round
# then is scored by the Judge (`candidates_judged.by_judge`); where the Judge gave it no score
# either, the step runs no more rounds: nothing reaches a target, and no later round beats the
# pick with no score to compare (`advance`), up to its loop's rounds of agents spent for nothing.
NO_MEASURE = "no measure command"
ONE_ROUND = (
    "No measure command, and the Judge gave the round no score: one round only - set a measure "
    "command on the Project page, under Tests and git, or let the Judge be asked (its role on, a "
    "model for it), to let the candidates try again until the target."
)
# Where the measure command was taken away between rounds and the work kept holds a measure's
# number: the Judge does not score the round (no number of its is set against a measure's), nothing
# of it can beat that work - and so no more rounds run (`one_round`).
KEPT_MEASURED = (
    "No measure command now, but the work kept was scored by one: the Judge does not score this "
    "round, nothing of it can beat that work, and no more rounds run - set the measure command "
    "again to let the candidates try on."
)
# A score's source where it is not a measure's: the Judge's reading of the diffs (`state["scores"]`
# rows and `kept_best`: "by"), said after its number wherever it is shown or told (`number`).
JUDGE = "judge"
BY_JUDGE = " by the Judge"
# A Judge's Evolve stops after so many rounds in a row in which nothing beat the work kept (`flat`;
# a measured one runs its rounds, as before).
FLAT_ROUNDS = 2
# Why a Judge's Evolve stopped before its rounds were used up (`advance`).
FLAT_STOP = (
    " Two rounds in a row did not beat the work kept: no more rounds - the work kept goes on."
)
FULL_MARKS = " The Judge gave the work kept 100 and the step has no target: no more rounds."
# With no measure command the checks passing is the goal too: the work kept's tests passed whole in
# its copy and the Reviewer let it go on before the pick (`candidates_review`, `standing`).
CHECKS_PASS = (
    " The work kept's tests pass and the Reviewer said MERGE before the pick: no more rounds."
)
# Both of the Judge's readings said the work kept misses nothing (`candidates_judged.score`).
NOTHING_MISSING = (
    " The Judge found nothing missing in the work kept in two readings: no more rounds."
)


def one_round(kept: dict | None, state: dict | None = None, at: str = "") -> str:
    """Why a round with no score is the step's last (`ONE_ROUND`), in the words true of it: one
    kept on a measure's number is `KEPT_MEASURED`; all flagged, its card's own (`flagged`, read)."""
    measured = kept is not None and kept.get("score") is not None and kept.get("by") != JUDGE
    return (state or {}).pop("flagged", {}).get(at) or (KEPT_MEASURED if measured else ONE_ROUND)


def number(score: float | None, by: str | None = None) -> str:
    """A score as KOLONİ says it: "62", "62 by the Judge" (`by`: `JUDGE`), or "no score"."""
    if score is None:
        return "no score"
    return f"{score:g}{BY_JUDGE if by == JUDGE else ''}"


# Why the team's experts' step is passed, nobody there to fill it (`_ahead`): by which it takes.
NO_EXPERT = {
    "learned": "no expert has learned yet",
    "stale": "no expert's guide is to be learned",
    "all": "the team has no expert",
}

# The roles that may fill a step's slots, one tuple a slot, from the step (the caller reads them).
Slots = Callable[[RecipeStep], list[tuple[str, ...]]]


def slot_map(graph: RecipeGraph, who: Slots) -> dict[str, list[list]]:
    """Each part's slots, as [the step it is of, its roles], from the roles there are now."""
    parts = {part_of(graph, step.id) for step in graph.steps}
    return {
        part: [[step.id, list(roles)] for step in steps_of(graph, part) for roles in who(step)]
        for part in parts
    }


def begin(graph: RecipeGraph, run_id: str, name: str, who: Slots) -> dict:
    """A row's run, at its first part. The recipe and who fills its steps are kept with it as
    it starts: a recipe changed or deleted since, or a role switched off, does not change a
    run under way."""
    slots = slot_map(graph, who)
    passed, at = _ahead(graph, slots, START)
    end = next((e for e in graph.ends if e.id == at), None)
    return {
        "run_id": run_id,
        "recipe": name,
        "graph": graph.model_dump(mode="json", by_alias=True),
        "slots": slots,
        "at": at,
        "done": passed,
        "rounds": {},
        "agents": [],
        "here": [],
        "unmet": {part: _skipped(graph, slots, part, NO_PROBLEM) for part in passed},
        "status": RUNNING if end is None else READY if end.then == "in" else DONE,
        "why": None,
        "ended_ready": False,
    }


def graph_of(state: dict) -> RecipeGraph:
    """The recipe drawing kept on a run's state."""
    return RecipeGraph.model_validate(state["graph"])


def _next(graph: RecipeGraph, at: str) -> str:
    """The part after `at`.
    For a fork (`at` is `P+`) it is the part its ways meet at; for a part that forks, `P+`; else
    where the part's arrow goes."""
    if (fork := _fork(graph, at)) is not None:
        return fork[1]
    return (
        f"{at}+"
        if at in forks(graph)
        else next(arrow.to for arrow in graph.arrows if arrow.from_ == at)
    )


def ways(graph: RecipeGraph) -> dict[str, list[tuple[list[str], str]]]:
    """Each part with more than one arrow on, and each of its ways.
    A way is the parts along it while each has one arrow in and one on, and the part it stops at -
    where it meets others (more than one arrow in), forks again, or ends."""
    group = {s.id: s.group for s in graph.steps if s.group}
    outs: dict[str, list[str]] = {}
    ins: dict[str, int] = {}
    for a in graph.arrows:
        if not (a.from_ in group and group[a.from_] == group.get(a.to)):  # (not a branch's)
            outs.setdefault(a.from_, []).append(a.to)
            ins[a.to] = ins.get(a.to, 0) + 1
    found: dict[str, list[tuple[list[str], str]]] = {}
    for at, tos in outs.items():
        for one in tos if len(tos) > 1 else ():
            line: list[str] = []
            while ins.get(one) == 1 and len(outs.get(one, ())) == 1 and one not in line:
                line.append(one)
                one = outs[one][0]
            found.setdefault(at, []).append((line, one))
    return found


def forks(graph: RecipeGraph) -> dict[str, tuple[list[list[str]], str]]:
    """The forks that run (`ways`; `problems` refuses the others): {the part they fork from:
    (its ways, each one group or a line of steps in none, and the one part they all meet at -
    which no other arrow comes to)}.
    shortcut: worked out again at each call (a drawing is at most 60 steps, 200 arrows); keep
    it on the state if runs are seen to slow."""
    groups, plain = {g.id for g in graph.groups}, {s.id for s in graph.steps if not s.group}
    found = {}
    for at, lines in ways(graph).items():
        join = lines[0][1]
        if all(
            stop == join and line and (line[0] in groups and len(line) == 1 or set(line) <= plain)
            for line, stop in lines
        ) and sum(a.to == join for a in graph.arrows) == len(lines):
            found[at] = ([line for line, _stop in lines], join)
    return found


def _fork(graph: RecipeGraph, part: str) -> tuple[list[list[str]], str] | None:
    """The fork a part stands for, else None: the part id `P+` names the fork of part `P`."""
    return forks(graph).get(part[:-1]) if part.endswith("+") else None


def is_group(graph: RecipeGraph, part: str) -> bool:
    """Whether a part runs steps at once: a group, or a fork's ways."""
    return any(g.id == part for g in graph.groups) or _fork(graph, part) is not None


def races(graph: RecipeGraph, part: str) -> list[str]:
    """The "first" groups a part runs: itself, or a way of its fork."""
    return [g.id for g in graph.groups if g.wait == "first" and part_of(graph, g.id) == part]


def unfilled(graph: RecipeGraph, part: str) -> str:
    """Why a part with no slot at all is passed: its experts' none to fill it."""
    who = steps_of(graph, part)[0].who
    return NO_EXPERT[who.experts] if isinstance(who, WhoExperts) else "nobody here can do it"


def _skipped(graph: RecipeGraph, slots: dict[str, list[list]], part: str, why: str) -> str:
    """Why a part `_ahead` passed is: nobody to fill it, else `why` - it runs only on a problem."""
    return unfilled(graph, part) if slots.get(part) == [] else why


def _if_found(graph: RecipeGraph, part: str) -> bool:
    """Whether a part runs only if the part before it found a problem (`RecipeStep.when`).
    Such a step is in no group (`conditions`).
    A problem is what the review's report says - its findings, `Already failing before:` lines,
    no Findings section, or "none" with nothing checked - or a test command whose last run
    failed (`app.checked.ledger.failed_tests`: a test tool's run as `app.checked.ledger.read_test`
    reads the line, so a grep with no match is none), whatever its report says
    (`AgentRunner._found`).
    shortcut: a test run not on record (a CLI's command KOLONİ does not see) counts by the report
    alone, and a `Checked:` line saying it failed under `Findings: none` is no problem; read that
    line too if a Tester is seen to pass failing tests so."""
    return any(s.when == "problem" for s in steps_of(graph, part))


def fixed_next(state: dict) -> bool:
    """Whether its part goes on to one that runs only if a problem was found: its review is
    told every failing test is a finding (`AgentRunner._found`)."""
    graph = graph_of(state)
    to = (
        _next(graph, state["at"])
        if _fork(graph, state["at"])
        else next((a.to for a in graph.arrows if a.from_ == state["at"]), None)
    )
    return to is not None and _if_found(graph, to)


def _ahead(
    graph: RecipeGraph, slots: dict[str, list[list]], at: str, found: bool = False
) -> tuple[list[str], str]:
    """The parts after `at` passed, and the part the run goes on to.
    A part is passed for having no slot at all (an experts' step, where the team has none or none
    is to learn), or as one that runs only if the part before it found a problem where it found
    none (`found`: `at` did; a part passed found none). Either is drawn skipped, with why
    (`_skipped`)."""
    passed, to = [], _next(graph, at)
    while to not in passed and (slots.get(to) == [] or _if_found(graph, to) and not found):
        passed.append(to)
        found = False
        to = _next(graph, to)
    return passed, to


def part_of(graph: RecipeGraph, at: str) -> str:
    """The part a step (or a group) is drawn on the way as: its group, or itself - or the fork
    it is on a way of."""
    step = next((s for s in graph.steps if s.id == at), None)
    part = step.group if step is not None and step.group else at
    return next(
        (
            f"{fork}+"
            for fork, (lines, _join) in forks(graph).items()
            if any(part in line for line in lines)
        ),
        part,
    )


def goes_round(state: dict) -> bool:
    """Whether the part at work loops back to itself (a step of candidates' rounds)."""
    graph, at = graph_of(state), state["at"]
    return any(
        part_of(graph, one.from_) == at and part_of(graph, one.to) == at for one in graph.loops
    )


def goes_again(state: dict, picked: dict) -> bool:
    """Whether the part at work, a step of candidates, goes round again once picked (`advance`):
    its loop to itself has a round left; the round was scored - by a measure, or by the Judge
    (`state["unscored"]`: it gave none); fewer than `FLAT_ROUNDS` rounds in a row left the work
    kept unbeaten (`state["flat"]`, `candidates.keep`); and the work kept - `picked`, its row
    (`standing`) - is below the step's target. With no target a measure's rounds all run, a
    Judge's stop at 100. A Judge's score is the lower of its readings: a target is reached only
    where every reading reaches it (`candidates_judged.score`). A Judge's - no measure command -
    stops too where the work kept's checks pass (`CHECKS_PASS`), or both readings said it misses
    nothing (`clear`, `NOTHING_MISSING`)."""
    graph, at = graph_of(state), state["at"]
    loop = next((one for one in graph.loops if part_of(graph, one.from_) == at), None)
    who = next((s.who for s in steps_of(graph, at) if isinstance(s.who, WhoCandidates)), None)
    won = picked.get("score")
    target = who.target if who is not None else None
    target = 100 if target is None and picked.get("by") == JUDGE else target
    return (
        who is not None
        and loop is not None
        and part_of(graph, loop.to) == at
        and state["rounds"].get(at, 0) < (loop.rounds or 0)
        and picked.get("why") != NO_MEASURE
        and state.get("unscored") != at
        and (picked.get("by") != JUDGE or state.get("flat", {}).get(at, 0) < FLAT_ROUNDS)
        and (picked.get("by") != JUDGE or not picked.get("checks"))
        and not picked.get("clear")
        and (target is None or won is None or won < target)
    )


def _stopped(state: dict, at: str, picked: dict, who, rounds: bool) -> str:
    """Why a Judge's Evolve stopped before its rounds were used up, in its own sentence; "" for
    any other end (`goes_again`)."""
    if not rounds or picked.get("by") != JUDGE:
        return ""
    if state.get("flat", {}).get(at, 0) >= FLAT_ROUNDS:
        return FLAT_STOP
    if picked.get("checks"):
        return CHECKS_PASS
    if picked.get("clear"):
        return NOTHING_MISSING
    return FULL_MARKS if who.target is None and picked.get("score") == 100 else ""


def standing(state: dict, agent: str) -> dict:
    """`agent`'s row of `state["scores"]`, with the score of the work kept where `agent`'s is that
    work (`kept_best`): the one it was kept with - the Judge's reading of it beside a later round
    is for comparing within that round alone (`candidates_judged.score`). `checks`: its tests
    passed whole in its copy and the Reviewer said MERGE of it before a pick of this part
    (`state["looked"]`)."""
    row = state.get("scores", {}).get(agent) or {}
    row = row | ({"checks": True} if checks_pass(state, agent) else {})
    row = row | ({"clear": True} if agent and agent in state.get("clear", ()) else {})
    top = state.get("kept_best", {}).get(state["at"]) or {}
    if not agent or top.get("agent") != agent:
        return row
    return row | {key: top[key] for key in ("score", "by", "why") if key in top}


def checks_pass(state: dict, agent: str) -> bool:
    """Whether `agent`'s work passed the checks before a pick of the part at work: looked at by
    the Reviewer (`candidates_review`), MERGE, its tests passed whole in its copy."""
    return any(
        (one.get(agent) or {}).get("checks") is True
        for key, one in state.get("looked", {}).items()
        if key.rsplit(" ", 1)[0] == state["at"]
    )


def all_candidates(state: dict, step: RecipeStep) -> bool:
    """Whether a step of candidates has all it takes at work: one that failed gives its place
    back, as where one more is asked for (`AgentRunner._recipe_count`)."""
    return isinstance(step.who, WhoCandidates) and step.who.most <= sum(
        e["step"] == step.id and e["ok"] is not False for e in at_work(state)
    )


def steps_of(graph: RecipeGraph, part: str) -> list[RecipeStep]:
    """The steps of a part: its own step, the steps of a group, or those on the ways of a fork."""
    if (fork := _fork(graph, part)) is not None:
        return [s for line in fork[0] for one in line for s in steps_of(graph, one)]
    return [s for s in graph.steps if s.id == part or (s.group == part and s.group)]


def _inner(graph: RecipeGraph) -> dict[str, str]:
    """A group's arrows between its own steps, each step to the next of its branch.
    A fork's arrows between the steps of a way are in it too."""
    group = {s.id: s.group for s in graph.steps if s.group}
    return {
        a.from_: a.to
        for a in graph.arrows
        if a.from_ in group and group[a.from_] == group.get(a.to)
    } | {
        one: after
        for lines, _join in forks(graph).values()
        for line in lines
        for one, after in zip(line, line[1:], strict=False)
    }


def branches(graph: RecipeGraph, part: str) -> list[list[str]]:
    """A group's branches, each its steps in order: one starts at a step no arrow inside the
    group comes to (a group with none: each step a branch of its own) - a fork's, its groups'
    and its lines of steps. [] for no group."""
    after = _inner(graph)
    lines = [[s.id] for s in steps_of(graph, part) if s.id != part and s.id not in after.values()]
    for line in lines:
        while line[-1] in after and after[line[-1]] not in line:
            line.append(after[line[-1]])
    return lines


def _filled(state: dict, step_id: str) -> bool:
    """Each of a step's slots in its part - but those the user left out - has an agent that
    finished, and none of its agents still works."""
    out = state.get("left_out", {}).get(state["at"], ())
    here = [e for e in at_work(state) if e["step"] == step_id]
    return all(e["ok"] is not None for e in here) and all(
        any(e["slot"] == i and e["ok"] for e in here)
        for i, (step, _roles) in enumerate(state["slots"].get(state["at"], []))
        if step == step_id and i not in out
    )


def _done(
    state: dict, graph: RecipeGraph, step_id: str, seen: frozenset[str] = frozenset()
) -> bool:
    """Whether a step of its part is done.
    It is filled, its candidates (if any) are picked, and the step before it in its branch is done.
    (Arrows that go round, which `problems` refuses, are done never.)"""
    before = next((a for a, b in _inner(graph).items() if b == step_id), None)
    who = next(s.who for s in graph.steps if s.id == step_id)
    return (
        step_id not in seen
        and (before is None or _done(state, graph, before, seen | {step_id}))
        and _filled(state, step_id)
        and (not isinstance(who, WhoCandidates) or bool(state.get("picked")))
    )


def _open(state: dict, graph: RecipeGraph) -> set[int]:
    """Its part's slots whose step may start now: the first of its branch, or after one done -
    not one of a branch another was done before ("first": `lost`).
    (KOLONİ's own Lead hears back once all of a reply's agents ended: a branch's next step is
    opened by KOLONİ as the one before ends - `follows` - so a branch never waits for the step
    beside it. A CLI's Lead hears each as it ends, and opens it itself.)"""
    before, gone = {b: a for a, b in _inner(graph).items()}, lost(state)
    return {
        i
        for i, (step, _roles) in enumerate(state["slots"].get(state["at"], []))
        if step not in gone and (step not in before or _done(state, graph, before[step]))
    }


def follows(state: dict, step_id: str) -> list[tuple[str, str, int]]:
    """The step after `step_id` in its branch, once it may start, as places to open.
    Each of its places still empty that one role fills - not one the user's choice left out - is
    (that role, its step's name, how many to open: a step of candidates all of them at once, else
    one). KOLONİ opens them (`AgentRunner._spawn_on`). [] where none such.
    shortcut: a place a choice of roles fills ("the Lead picks", a team's stage of two) is left
    to the Lead's next reply; open its first role if that is felt."""
    if state["status"] != RUNNING:
        return []
    graph = graph_of(state)
    to = _inner(graph).get(step_id)
    if to is None or part_of(graph, to) != state["at"] or to in lost(state):
        return []
    at, now, step = state["at"], _open(state, graph), next(s for s in graph.steps if s.id == to)
    off, out = _kept_off(state, graph, at), state.get("left_out", {}).get(at, ())
    held = {e["slot"] for e in at_work(state) if e["ok"] is not False}
    return [
        (
            roles[0],
            step.name,
            _draws(graph, to, roles) if isinstance(step.who, WhoCandidates) else 1,
        )
        for i, (one, roles) in enumerate(state["slots"].get(at, []))
        if one == to
        and i in now
        and i not in held
        and i not in out
        and len(roles) == 1
        and _fits(off, [one, roles], roles[0])
    ]


def still_follows(state: dict, step_id: str, role: str) -> bool:
    """Whether the step after `step_id` in its branch, which KOLONİ is opening (`follows`), still
    has a place `role` may fill now: the run at work at its part, the step open (not lost), the
    place free - room left for more of a step of candidates - and not one the user left out."""
    graph = graph_of(state)
    to = _inner(graph).get(step_id)
    if state["status"] != RUNNING or to is None or part_of(graph, to) != state["at"]:
        return False
    held, out = state["slots"][state["at"]], state.get("left_out", {}).get(state["at"], ())
    return any(held[i][0] == to and i not in out for i in _free(state, role)[1])


def lead_picks(state: dict) -> list[str]:
    """Its part's steps "the Lead picks" that may start now and have nobody yet.
    KOLONİ opens none of them (`follows`, `beside`), so its runner is told to open them at once,
    beside the rest; they are given by their step's name, with its group's ("All at once: Plan")."""
    graph, at = graph_of(state), state["at"]
    if state["status"] != RUNNING or not is_group(graph, at):
        return []
    now, out = _open(state, graph), state.get("left_out", {}).get(at, ())
    held = {e["slot"] for e in at_work(state) if e["ok"] is not False}
    groups = {g.id: f"{g.name}: " for g in graph.groups}
    names = {
        s.id: groups.get(s.group or "", "") + s.name
        for s in graph.steps
        if isinstance(s.who, WhoLead)
    }
    return [
        names[one]
        for i, (one, _roles) in enumerate(state["slots"].get(at, []))
        if one in names and i in now and i not in held and i not in out
    ]


def _won(state: dict, graph: RecipeGraph, race: str) -> list[str] | None:
    """A "first" group's (`races`) branch done first (one with a slot the user did not leave
    out), kept on the state the first time it is seen - a stopped branch that ends well after
    does not take its place; None: none yet."""
    # (Not one whose work went again since: Ask for changes empties the part's agents.)
    if (kept := state.get("won", {}).get(race)) and _done(state, graph, kept[-1]):
        return kept
    out, held = state.get("left_out", {}).get(state["at"], ()), state["slots"].get(state["at"], [])
    line = next(
        (
            line
            for line in branches(graph, race)
            if _done(state, graph, line[-1])
            and any(step in line and i not in out for i, (step, _r) in enumerate(held))
        ),
        None,
    )
    if line is not None:
        state.setdefault("won", {})[race] = line
    return line


def gives_up(state: dict, step_id: str) -> bool:
    """A "first" group's step failed while another of its branches may still be done first: its
    branch is only out of the race, nobody asked. Once none is left, its If it fails holds."""
    graph = graph_of(state)
    race = next(
        (
            one
            for one in races(graph, state["at"])
            if any(s.id == step_id for s in steps_of(graph, one))
        ),
        None,
    )
    if race is None:
        return False
    here, held = at_work(state), state["slots"].get(state["at"], [])
    left = state.get("left_out", {}).get(state["at"], ())

    def out(line: list[str]) -> bool:  # (a step of it failed, its place filled by none)
        return any(
            e["ok"] is False
            and e["step"] in line
            and not any(o["ok"] and o["slot"] == e["slot"] for o in here)
            for e in here
        )

    lines = branches(graph, race)
    return any(step_id in line and out(line) for line in lines) and any(
        step_id not in line
        and not out(line)
        and any(step in line and i not in left for i, (step, _r) in enumerate(held))
        for line in lines
    )


def lost(state: dict) -> set[str]:
    """The steps of its part another branch of a "first" group was done before: their agents are
    stopped, and what they report counts for nothing."""
    graph = graph_of(state)
    return {
        s.id
        for race in races(graph, state["at"])
        if (won := _won(state, graph, race))
        for s in steps_of(graph, race)
        if s.id not in won
    }


def outrun(state: dict) -> list[str]:
    """The agents still at work on those steps (`lost`): KOLONİ stops them."""
    gone = lost(state)
    return [e["agent"] for e in at_work(state) if e["ok"] is None and e["step"] in gone]


def branch_strip(state: dict, graph: RecipeGraph, part: str, shown: str) -> list[list[dict]] | None:
    """A group's branches as the canvas's strip shows them, at work - or done with some stopped
    (`shown`: the part's own state there): each step done, now (it may start, or works), next
    or stopped. None: no group, or none of that."""
    if shown not in ("now", "done") or not is_group(graph, part):
        return None
    names, stopped = {s.id: s.name for s in graph.steps}, state.get("outrun", {}).get(part, ())
    if shown == "done":
        if not stopped:
            return None  # ("Checks ✓" says it all)
        return [
            [{"name": names[s], "state": "stopped" if s in stopped else "done"} for s in line]
            for line in branches(graph, part)
        ]
    gone, held = lost(state), state["slots"].get(part, [])
    now = {held[i][0] for i in _open(state, graph)}
    return [
        [
            {
                "name": names[s],
                "state": "done"
                if _done(state, graph, s)
                else "stopped"
                if s in gone
                else "now"
                if s in now
                else "next",
            }
            for s in line
        ]
        for line in branches(graph, part)
    ]


def name_of(graph: RecipeGraph, part: str) -> str:
    """A part's name as the strip says it.
    An end is "You" or "Report", a fork its ways joined with " + " (the steps of a way with " → "),
    any other part its group's or step's name."""
    end = next((e for e in graph.ends if e.id == part), None)
    if end is not None:
        return "You" if end.then == "in" else "Report"
    if (fork := _fork(graph, part)) is not None:
        return " + ".join(" → ".join(name_of(graph, one) for one in line) for line in fork[0])
    group = next((g for g in graph.groups if g.id == part), None)
    return group.name if group is not None else steps_of(graph, part)[0].name


def roles_at(state: dict, part: str) -> list[str]:
    """A part's roles, by name, once each."""
    return sorted({role for _step, roles in state["slots"].get(part, []) for role in roles})


def _reviews(graph: RecipeGraph, part: str) -> set[str]:
    """The ids of a part's review steps (those done when no findings are left)."""
    return {s.id for s in steps_of(graph, part) if s.done_when == "no_findings"}


def _before(graph: RecipeGraph, part: str) -> list[str]:
    """The parts on the way (`strip`) strictly before this one."""
    way = strip(graph)
    return way[: way.index(part)] if part in way else []


def _kept_off(state: dict, graph: RecipeGraph, part: str) -> tuple[set[str], set[str]]:
    """What keeps a writer from passing its own check in a part.
    Its review steps - not one the user let its writer check (`checks`) - and the roles
    (casefolded) that did a part before it on the way."""
    wrote, own = state.get("wrote", {}), state.get("own", ())
    return (
        {s.id for s in steps_of(graph, part) if s.done_when == "no_findings" and s.id not in own},
        {role for one in _before(graph, part) for role in wrote.get(one, ())},
    )


def _fits(off: tuple[set[str], set[str]], slot: list, role: str) -> bool:
    """Whether `role` may fill a slot: one of its roles, and - a review's - not one that did
    the work before it (`_kept_off`)."""
    (step, roles), (reviews, wrote) = slot, off
    return role.casefold() in {r.casefold() for r in roles} and not (
        step in reviews and role.casefold() in wrote
    )


def ahead(state: dict) -> dict:
    """Where its part, done, takes it (`advance`), its own state left as it is."""
    state = json.loads(json.dumps(state))
    advance(state)
    return state


def writers(state: dict) -> set[str]:
    """The roles (casefolded) that did the work before its part."""
    return _kept_off(state, graph_of(state), state["at"])[1]


def unchecked(state: dict) -> list[tuple[int, str, list[str]]]:
    """Its part's review slots only roles that did the work could fill (`_fits`): who checks
    is the user's ("Who checks?", `checks`). Each its index, its step and those roles."""
    at = state["at"]
    if state["status"] != RUNNING:
        return []
    off = _kept_off(state, graph_of(state), at)
    return [
        (i, step, roles)
        for i, (step, roles) in enumerate(state["slots"].get(at, []))
        if step in off[0] and roles and not any(_fits(off, [step, roles], r) for r in roles)
    ]


def checks(state: dict, part: str, slot: int, role: str | None) -> None:
    """The user's word on who checks a slot `unchecked` found: `role` in place of its roles;
    None, the role that did the work - its step on record (`own`), the node says so."""
    if role is not None:
        state["slots"][part][slot][1] = [role]
    else:
        state["own"] = sorted({*state.get("own", ()), state["slots"][part][slot][0]})


def own_checks(graph: RecipeGraph) -> list[tuple[str, str]]:
    """The review steps of one role that a step of that role before them on the way did the
    work for, each (its id, what is said): drawn so, the writer would pass its own check. (A
    step the Lead or a team fills is known only as it runs: `_fits`.)"""
    found = []
    for part in strip(graph):
        before = [step for one in _before(graph, part) for step in steps_of(graph, one)]
        # And the steps before it in its branch.
        # shortcut: at work (`_kept_off`) only the parts before are kept off its check - a step
        # the Lead or a team fills there is not; count a branch's writers there if that is met.
        earlier = {line[i]: line[:i] for line in branches(graph, part) for i in range(len(line))}
        for step in steps_of(graph, part):
            writers = {
                role.casefold(): one.name
                for one in before + [s for s in graph.steps if s.id in earlier.get(step.id, ())]
                if one.done_when != "no_findings" and (role := role_of(one))
            }
            if (
                step.done_when == "no_findings"
                and isinstance(step.who, WhoRole)
                and (step.who.role.casefold() in writers)
            ):
                found.append(
                    (
                        step.id,
                        f"{step.name}: {step.who.role} would check its own work "
                        f"({writers[step.who.role.casefold()]})",
                    )
                )
    return found


def conditions(graph: RecipeGraph) -> list[tuple[str, str]]:
    """The steps that run only if the part before found a problem (`when`) that could never
    tell: in a group (a part runs or not as a whole), after a part that is no review (only a
    review's findings are read), or after a review whose own loop takes its findings back
    first; each (its id, what is said)."""
    found = []
    for step in graph.steps:
        if step.when != "problem":
            continue
        before = _before(graph, step.id)[-1:]
        if part_of(graph, step.id) != step.id:  # (in a group, or on a fork's way)
            found.append(
                (
                    step.id,
                    f"{step.name}: a step that runs only if a problem was found "
                    "is on its own, not at once with other steps",
                )
            )
        elif not before or not _reviews(graph, before[0]):
            found.append(
                (
                    step.id,
                    f"{step.name} runs only if the step before found a problem, "
                    "but that is no review (Done when: no finding is left)",
                )
            )
        elif any(part_of(graph, loop.from_) == before[0] for loop in graph.loops):
            found.append(
                (
                    step.id,
                    f"{step.name} runs only if the step before found a problem, "
                    f"but {name_of(graph, before[0])} loops back with what it "
                    "finds; keep the loop or the condition",
                )
            )
    return found


def open_to(state: dict) -> list[str]:
    """Its part's roles, by name, that its agents may be opened in now (`_fits`)."""
    off = _kept_off(state, graph_of(state), state["at"])
    held, now = state["slots"].get(state["at"], []), _open(state, graph_of(state))
    return [
        role
        for role in roles_at(state, state["at"])
        if any(_fits(off, slot, role) for i, slot in enumerate(held) if i in now)
    ]


def allowed(state: dict) -> set[str]:
    """The roles (casefolded) its agents may be opened in now: its part's, while it runs."""
    if state["status"] != RUNNING:
        return set()
    return {role.casefold() for role in open_to(state)}


def _free(state: dict, role: str) -> tuple[list[int], list[int]]:
    """The slots of its part `role` fits, and those of them with room: as many agents as the
    slot draws (`size`) - one that failed is no longer one of them."""
    graph, at = graph_of(state), state["at"]
    held, off, now = state["slots"][at], _kept_off(state, graph, at), _open(state, graph)
    mine = [i for i, slot in enumerate(held) if i in now and _fits(off, slot, role)]
    return mine, [
        i
        for i in mine
        if sum(e["slot"] == i and e["ok"] is not False for e in at_work(state))
        < _draws(graph, *held[i])
    ]


def _draws(graph: RecipeGraph, step_id: str, roles: list[str]) -> int:
    """How many agents a slot draws.
    "The Lead picks" draws one. A role's step and a step of candidates draw their `most` (1 if
    unset) for each of `roles`, so none if the role is off. Any other slot draws one agent for
    each of its roles."""
    who = next(s.who for s in graph.steps if s.id == step_id)
    return (
        1
        if isinstance(who, WhoLead)
        else len(roles) * ((who.most or 1) if isinstance(who, WhoRole | WhoCandidates) else 1)
    )


def role_of(step: RecipeStep) -> str | None:
    """The one role a step names: a role's step's, or its candidates'."""
    who = step.who
    return (
        who.role
        if isinstance(who, WhoRole)
        else who.candidates
        if isinstance(who, WhoCandidates)
        else None
    )


def pick_due(state: dict) -> RecipeStep | None:
    """Its part's step of candidates whose agents all ended and that is not picked yet; else None.
    There is one such step a part at most (`problems`). In a branch, it is picked before the step
    after it opens."""
    step = next(
        (s for s in steps_of(graph_of(state), state["at"]) if isinstance(s.who, WhoCandidates)),
        None,
    )
    return (
        step
        if step is not None
        and not state.get("picked")
        and step.id not in lost(state)
        and _filled(state, step.id)
        else None
    )


def has_room(state: dict, role: str) -> bool:
    """Whether an agent of `role` fills a place of its part still empty (one more Reviewer is
    not the group's missing Tester)."""
    return bool(_free(state, role)[1])


def beside(state: dict, role: str) -> list[tuple[str, str]]:
    """In an "all at once" group, the places an agent of `role` leaves empty that one role
    fills, each (that role, its step's name): opened with it, at the same time. [] where
    it is no group, or `role` has no place in it."""
    graph, at = graph_of(state), state["at"]
    if state["status"] != RUNNING or not is_group(graph, at):
        return []
    _mine, free = _free(state, role)
    if not free:
        return []
    off, names = _kept_off(state, graph, at), {s.id: s.name for s in graph.steps}
    held = {e["slot"] for e in at_work(state) if e["ok"] is not False}
    now = _open(state, graph)
    return [
        (roles[0], names[step])
        for i, (step, roles) in enumerate(state["slots"][at])
        if i != free[0]
        and i not in held
        and i in now
        and len(roles) == 1
        and _fits(off, [step, roles], roles[0])
    ]


def fills(state: dict, role: str) -> str | None:
    """The step whose place an agent of `role` opened now takes (`opened`); None: none."""
    if state["status"] != RUNNING:
        return None
    mine, free = _free(state, role)
    return state["slots"][state["at"]][(free or mine)[0]][0] if mine else None


def fills_review(state: dict, role: str) -> bool:
    """Whether an agent of `role` opened now takes a review's place (`opened`)."""
    return fills(state, role) in _reviews(graph_of(state), state["at"])


def not_checked(state: dict, why: str | None, entry: dict | None = None) -> None:
    """Stop the run at Ready for you where the user declined a check's command.
    Such a check checked nothing, and nothing a fixer could act on. Given `why` while the run is
    at work, it sets the status to ready, `unchecked` and `why`, as a check that failed does at
    Full auto (`unchecked` keeps Full auto from taking it in). At a step with the id "reproduce"
    (`entry`'s) it is kept on the entry instead: its card asks first, its next step to come."""
    if why and entry is not None and entry["step"] == "reproduce":
        entry["unshown"] = why
    elif why and state["status"] == RUNNING:
        state["status"], state["unchecked"], state["why"] = READY, True, why


def opened(state: dict, agent_id: str, role: str) -> dict:
    """An agent of `role` was opened for its part: it takes the first slot it fits with room
    (`_free`), else the first it fits. Returns its entry in the part."""
    held = state["slots"][state["at"]]
    mine, free = _free(state, role)
    at = (free or mine)[0]
    state["agents"].append(agent_id)
    state["here"].append(
        entry := {
            "agent": agent_id,
            "slot": at,
            "step": held[at][0],
            "role": role,
            "ok": None,
            "found": False,
        }
    )
    # The canvas draws its work line by these: each time the run came to a part, who it opened -
    # a round of a loop to itself (a step of candidates) a pass of its own, to fold.
    # shortcut: a part run again right after itself (Ask for changes) adds to its last pass - but
    # after a loop went round (`back_to` resets `rounds`) it opens a new one, drawn as a round;
    # KOLONİ's fix round keeps them, so a loop to itself run again adds to its last pass - give
    # `back_to` a pass mark if Evolve's canvas is seen to fold two rounds into one.
    passes, round_ = state.setdefault("passes", []), state["rounds"].get(state["at"], 0)
    if not passes or passes[-1]["part"] != state["at"] or passes[-1].get("round", 0) != round_:
        passes.append({"part": state["at"], "agents": [], "round": round_})
    passes[-1]["agents"].append(agent_id)
    return entry


def feeds(state: dict, agent_id: str) -> bool:
    """Whether `agent_id` worked at a part with an arrow on to the part that runs now.
    That is the recipe's handoff (Reproduce it → Fix it). A loop back is no arrow: a review's
    findings go back by their own way. (`passes`: where each agent worked, `opened`.)
    shortcut: plain arrows only - a fork's way (`x+`) is not followed, so a step past one hands on
    its blocking findings alone; follow `ways` if a handoff over a fork is missed."""
    parts = {one["part"] for one in state.get("passes", []) if agent_id in one["agents"]}
    return any(a.from_ in parts and a.to == state["at"] for a in graph_of(state).arrows)


def at_work(state: dict) -> list[dict]:
    """Its part's entries, less an agent the user declined (kept, marked `gone`: a card put in
    its call is still heard)."""
    return [e for e in state["here"] if not e.get("gone")]


def entry_of(state: dict, agent_id: str) -> dict | None:
    """The entry of an agent in its part, or None."""
    return next((e for e in state["here"] if e["agent"] == agent_id), None)


def complete(state: dict) -> bool:
    """Every slot of its part - but those the user left out (`narrow`) - has an agent that
    finished, and none of its agents still works."""
    graph, held, here = graph_of(state), state["slots"][state["at"]], at_work(state)
    out = state.get("left_out", {}).get(state["at"], ())
    # A "first" group, by its branch done first - once the others stopped; and not
    # while its candidates wait for their pick.
    raced = {
        s.id
        for race in races(graph, state["at"])
        if _won(state, graph, race) is not None
        for s in steps_of(graph, race)
    }
    return (
        all(e["ok"] is not None for e in here)
        and pick_due(state) is None
        and all(
            held[i][0] in raced or any(e["slot"] == i and e["ok"] for e in here)
            for i in range(len(held))
            if i not in out
        )
    )


def in_group(state: dict) -> bool:
    """Whether its part now is an "all at once" group: one the user's choice may narrow."""
    return is_group(graph_of(state), state["at"])


def narrow(state: dict, chosen: frozenset[str]) -> None:
    """Leave out the places of an "all at once" part that the user's choice did not name.
    The user chose some of its roles (`chosen`, casefolded, as their answer on a card named them):
    its other places are left out - the part is done without them, which is said (`left_out_of`).
    Nothing chosen of its roles, or no group: as drawn."""
    at = state["at"]
    if not chosen or not in_group(state):
        return
    held = state["slots"][at]
    out = [
        i for i, (_step, roles) in enumerate(held) if not any(r.casefold() in chosen for r in roles)
    ]
    if len(out) < len(held):
        state.setdefault("left_out", {})[at] = out


def left_out_of(state: dict, part: str) -> list[str]:
    """The names of a part's steps the user's choice left out (`narrow`)."""
    names = {s.id: s.name for s in graph_of(state).steps}
    held = state["slots"].get(part, [])
    return [names[held[i][0]] for i in state.get("left_out", {}).get(part, ()) if i < len(held)]


def _reached(state: dict) -> None:
    """Mark that the run came to its part - again too.
    From now on the user's choices are for it, and none made for it before stands."""
    state["reached"] = datetime.now(UTC).isoformat()
    state.get("left_out", {}).pop(state["at"], None)
    state.get("unmet", {}).pop(state["at"], None)  # (passed before, it runs now)
    for race in races(graph_of(state), state["at"]):  # (a "first" group races anew)
        state.get("won", {}).pop(race, None)


def advance(state: dict) -> str:
    """Its part is done: move the run on, and return what its runner is told.
    It goes back along its loop where a review in it left findings and rounds are left, else on to
    the next part - or to its end. Findings left with no round to go back (or no loop) stop the run
    before a next step, at Ready for you.
    shortcut: rounds are counted for the run - a loop round an outer one does not give a
    loop its rounds again (Ask for changes does: `back_to`)."""
    graph, at = graph_of(state), state["at"]
    # What a "first" group's stopped branches did or found counts for nothing.
    gone = lost(state)
    reviews = _reviews(graph, at) - gone
    # (A review that failed found nothing - its slot filled by another, it sends none back.)
    found = any(e["found"] and e["ok"] is not False for e in state["here"] if e["step"] in reviews)
    # (`ended`: a report with findings to hand on; Skip on a failed check's card: none was made.)
    handed = any(e.get("findings") for e in state["here"] if e["step"] in reviews)
    unchecked = any(e.get("unchecked") for e in state["here"] if e["step"] in reviews)
    if gone or at in state.get("outrun", {}):  # (the strip says them stopped)
        state.setdefault("outrun", {})[at] = sorted(s for s in gone if not _done(state, graph, s))
    loop = next((one for one in graph.loops if part_of(graph, one.from_) == at), None)
    # A step of candidates goes round again from its pick (its loop to itself) while
    # the picked one's score is below the step's target - every round its loop has, with none;
    # but one round where neither a measure nor the Judge scored it (`ONE_ROUND`).
    who = next((s.who for s in steps_of(graph, at) if isinstance(s.who, WhoCandidates)), None)
    picked = standing(state, state.pop("picked", None) or "")
    won = picked.get("score")
    unmeasured = picked.get("why") == NO_MEASURE or state.get("unscored") == at
    rounds = who is not None and loop is not None and part_of(graph, loop.to) == at
    again = goes_again(state, picked)
    state.pop("unscored", None)  # (the round's: read)
    state.pop("clear", None)
    wrote = state.setdefault("wrote", {})
    # (An expert changes nothing: having learned keeps it from no check of the work.)
    experts = {s.id for s in graph.steps if isinstance(s.who, WhoExperts)}
    wrote[at] = sorted(
        set(wrote.get(at, ()))
        | {
            e["role"].casefold()
            for e in at_work(state)
            if e["ok"] and e.get("role") and e["step"] not in reviews and e["step"] not in experts
        }
    )
    # A step's agent changed a file (`AgentRunner._after_step`): the end is Take in.
    state["changed"] = state.get("changed", False) or any(e.get("changed") for e in at_work(state))
    state["here"] = []
    # A step that ran as the part before found a problem fixed it: its loop goes back to check.
    # (One that is a review and found nothing goes on.)
    fixed = not found and _if_found(graph, at) and not reviews
    if (
        (found or fixed or again)
        and loop is not None
        and state["rounds"].get(at, 0) < (loop.rounds or 0)
    ):
        back = part_of(graph, loop.to)
        state["rounds"][at] = state["rounds"].get(at, 0) + 1
        if found:
            state["sent_back"] = at  # (the loop that did: `found_left`)
        if back in state["done"]:
            state["done"] = state["done"][: state["done"].index(back)]
        _anew(state, back != at)
        state["at"] = back
        _reached(state)
        if fixed:
            return (
                f"Fixed: back to {name_of(graph, back)}, round {state['rounds'][at]} of "
                f"{loop.rounds}, to check it again - open {' or '.join(open_to(state))}."
            )
        if again and who is not None:
            below = (
                "no target"
                if who.target is None
                else "no score"
                if won is None
                else f"{number(won, picked.get('by'))} below {who.target}"
            )
            return (
                f"Round {state['rounds'][at] + 1} of {(loop.rounds or 0) + 1} ({below}): open "
                f"{who.candidates} ×{who.most} again - they start from the picked one's "
                "copy and read KOLONİ's round note."
            )
        # (A role the step does not name, one a finding names, is refused there.)
        return (
            f"Findings are left: back to {name_of(graph, back)}, round "
            f"{state['rounds'][at]} of {loop.rounds}. Hand them to "
            f"{' or '.join(open_to(state))} with findings_from - the step's roles take "
            "them, whatever role a finding names."
        )
    passed, to = _ahead(graph, state["slots"], at, found)
    end = next((e for e in graph.ends if e.id == to), None)
    # Findings left, and the next part is one that runs on them: it does - but not once its own
    # loop's rounds are spent, so that what it fixed last is checked ("No round left", below).
    spent = (
        next(
            (
                one
                for one in graph.loops
                if part_of(graph, one.from_) == to
                and state["rounds"].get(to, 0) >= (one.rounds or 0)
            ),
            None,
        )
        if _if_found(graph, to)
        else None
    )
    fixes = found and _if_found(graph, to) and spent is None
    stop, by = (spent, to) if spent else (loop, at)
    left_why = (
        f"findings are left after {stop.rounds} round"
        f"{'' if stop.rounds == 1 else 's'} of {name_of(graph, by)}"
        if stop
        else f"findings are left after {name_of(graph, at)}"
    )
    # (A why the user said Go on past - no bug shown, `not_checked` - is not lost to it.)
    kept_why = "; ".join(filter(None, [state.get("unchecked") and state.get("why"), left_why]))
    if found and end is None and not fixes:
        # No round left (or no loop) with findings left - the work does not go on.
        state["status"] = READY
        state["why"] = kept_why
        return (
            f"The recipe stops here: {left_why}. The user is asked what to do with "
            "the work (Ready for you)."
        )
    state["done"] += [at, *passed]
    why = NOT_CHECKED if unchecked else NO_PROBLEM
    # One that ran in a round of this pass (its loop came back from it) is done, not
    # skipped - the Debugger that fixed the tests is not "no problem found" once they pass.
    skipped = {
        part: _skipped(graph, state["slots"], part, why)
        for part in passed
        if not state["rounds"].get(part)
    }
    state["unmet"] = {**state.get("unmet", {}), **skipped}
    state["at"] = to
    out = left_out_of(state, at)
    _reached(state)
    left = (
        (" Findings are left: the user sees them." if found and not fixes else "")
        + (
            # (Its rounds over, the target not reached - the picked one's work goes on.)
            f" Target {who.target} not reached ({number(won, picked.get('by'))}): the picked one's "
            "work goes on."
            if who is not None and who.target is not None and won is not None and won < who.target
            else ""
        )
        + _stopped(state, at, picked, who, rounds)
        + (f" {one_round(picked, state, at)}" if rounds and unmeasured else "")
        + (f" Left out by the user's choice: {', '.join(out)}." if out else "")
        + "".join(
            f" Skipped, {why}: "
            f"{', '.join(name_of(graph, p) for p in skipped if skipped[p] == why)}."
            for why in dict.fromkeys(skipped.values())
        )
    )
    if fixes:
        hand = (
            f"Hand its findings to {' or '.join(open_to(state))} with findings_from."
            if handed
            else f"Its report has no findings to hand on: give "
            f"{' or '.join(open_to(state))} what it said in its task."
        )
        return f"Next: {name_of(graph, to)}, as {name_of(graph, at)} found a problem. {hand}{left}"
    if end is None:
        # (By its roles - else the Lead guessed the Coder, then asked the user.)
        # (An "all at once" group opens each of its roles. shortcut: one of its steps that
        # takes a choice of roles is said with "and" too.)
        roles = (" and " if is_group(graph, state["at"]) else " or ").join(open_to(state))
        return (
            f"Next: {name_of(graph, state['at'])}"
            + (f" - open {roles}" if roles else "")
            + f".{left}"
        )
    # At a "report" end too, where a step that runs on a problem (Quality check's
    # Debugger) did work: its fix is the user's to take in, not a copy kept at the turn's end.
    # And where any step's agent changed a file (a Spec writer's docs/spec.md).
    # shortcut: a fix that changed no file is asked about all the same.
    ready = (
        end.then == "in"
        or state["changed"]
        or any(roles and _if_found(graph, part) for part, roles in wrote.items())
    )
    state["status"] = READY if ready else DONE
    if ready and found:
        # (a last review's findings with no round left are said as above - its card names
        # them and offers Fix the findings.)
        state["why"] = kept_why
    return (
        "The recipe is at its end: the user is asked to take the work in."
        if ready
        else "The recipe is at its end: tell the user what was found."
    ) + left


def _anew(state: dict, other: bool) -> None:
    """Sent back along another part's loop (`other`), each step of candidates it runs again lets its
    work kept go, as `back_to` does: new candidates need not beat work a review found wanting."""
    for part in [p for p in state.get("kept_best", {}) if other and p not in state["done"]]:
        state["kept_best"].pop(part)
        state.get("flat", {}).pop(part, None)


def back_to(state: dict, anew: bool = True) -> str:
    """Where Ask for changes sends a run back to: the name of that part (a step, a group or a fork).
    It is the part its last loop goes back to, else its first - but past a first step with the id
    "reproduce" that is done (the ready Bugfix's: its failing test showed the bug and stays - the
    fix is what goes again), unless only its end is after it. Its loops have their rounds again
    (`anew`): the user's word is a new start - and a step of candidates' kept best goes either
    way: work changed as asked is not measured against work the user asked changes to. How many
    times it was sent back is kept (`asked`): its runner's steps grow with it. KOLONİ's own fix
    round sends a run back this way too, not `anew`: its loops keep the rounds they spent - a loop
    run out leaves its findings to the user, not one more round of its reviews."""
    graph, slots = graph_of(state), state["slots"]
    if graph.loops:
        back = part_of(graph, graph.loops[-1].to)
    else:
        back = _ahead(graph, slots, START)[1]
        if back == "reproduce" and back in state["done"]:
            after = _ahead(graph, slots, back)[1]
            back = back if any(end.id == after for end in graph.ends) else after
    if back in state["done"]:
        state["done"] = state["done"][: state["done"].index(back)]
    state.update(
        status=RUNNING,
        at=back,
        here=[],
        skipped=[],
        why=state.get("why") if state.get("unchecked") else None,  # (still the user's to hear)
        kept_best={},
        flat={},
        asked=state.get("asked", 0) + 1,
    )
    if anew:
        state["rounds"] = {}
    # (Sent back by a word, not along a loop: a turn that ends before the round says no loop's
    # findings are left - `found_left`.)
    state.pop("sent_back", None)
    _reached(state)
    return name_of(graph, back)


def carried(old: dict | None, recipe: tuple[str, RecipeGraph] | None) -> dict:
    """What a row's run of `recipe` keeps of its earlier state `old`, when begun anew.
    `recipe` is its name and drawing. What is kept is the user's words at a card (Ask for changes)
    for a part a turn ended before it ran again with them - {"carried": [the part, the words, its
    name]} - for that part when the new run is there (`words`); {} where the drawing has no such
    part by that name now (the recipe changed since: an id may be another part's)."""
    if (
        not recipe
        or not old
        or old.get("recipe") != recipe[0]
        or old.get("status") not in (STOPPED, WAITING)
    ):
        return {}  # (taken in, or another recipe: they were for that work)
    kept = (
        [old["at"], old["words"], name_of(graph_of(old), old["at"])]
        if old.get("words")
        else old.get("carried")
    )
    graph = recipe[1]
    there = (
        kept
        and kept[0] in {part_of(graph, step.id) for step in graph.steps}
        and (name_of(graph, kept[0]) == kept[2])
    )
    return {"carried": kept} if there else {}


def words(state: dict) -> str | None:
    """The user's words for its part now: given in this run, or carried to it (`carried`)."""
    kept = state.get("carried")
    return state.get("words") or (kept[1] if kept and kept[0] == state["at"] else None)


def found_left(state: dict) -> str | None:
    """What is said where the runner ended with the run sent back along a loop for findings.
    That holds only if nothing of the round was done yet. It is the end where findings are left,
    not a rule broken (`skip`). None where it is not so."""
    graph, at, found = graph_of(state), state["at"], state.get("sent_back")
    if (
        not found
        or not state["rounds"].get(found)
        or any(e["ok"] for e in state["here"])
        or (
            not any(
                part_of(graph, one.from_) == found and part_of(graph, one.to) == at
                for one in graph.loops
            )
        )
    ):
        return None
    rounds = state["rounds"][found]
    return (
        f"findings are left after {rounds} round{'' if rounds == 1 else 's'} of "
        f"{name_of(graph, found)}"
    )


def skip(state: dict) -> str:
    """Its runner ended with the run at work, told what was left: skip the parts left.
    The parts from where it is to its end are skipped - kept on the state for the step strip. What
    is said of them: a rule broken."""
    graph = graph_of(state)
    way, ends = strip(graph), {end.id for end in graph.ends}
    left = way[way.index(state["at"]) :] if state["at"] in way else []
    state["skipped"] = [part for part in left if part not in ends and part not in state["done"]]
    names = [name_of(graph, part) for part in state["skipped"]]
    return f"rule broken: {' and '.join(names)} {'was' if len(names) == 1 else 'were'} not done"


def strip(graph: RecipeGraph) -> list[str]:
    """Its parts in order along the first arrows, to its end: the steps the canvas shows."""
    way, at = [], _next(graph, START)
    while at not in way:
        way.append(at)
        if any(e.id == at for e in graph.ends):
            break
        at = _next(graph, at)
    return way


def size(graph: RecipeGraph, slots: dict[str, list[list]], part: str) -> int:
    """How many agents a part draws, and so opens at most.
    A role's step draws its `most` (one unless drawn more), a team's a role of each stage; "the Lead
    picks" one."""
    return sum(_draws(graph, step, roles) for step, roles in slots.get(part, []))


def cap(graph: RecipeGraph, slots: dict[str, list[list]]) -> int:
    """The most agents a run's steps open, all told, as it is drawn: each part's (`size`), and
    again for each part a loop goes back over, once a round (its end draws none).
    shortcut: told, not counted against - the helpers a step's agents open themselves are
    bounded only by the chat's limit per agent and its depth limit; count them into a run's
    total if a recipe is seen to open too many."""
    way = strip(graph)
    sizes = [size(graph, slots, part) for part in way]
    total = sum(sizes)
    for loop in graph.loops:
        at, back = part_of(graph, loop.from_), part_of(graph, loop.to)
        if at in way and back in way:
            total += (loop.rounds or 0) * sum(sizes[way.index(back) : way.index(at) + 1])
    return total


def least(graph: RecipeGraph, slots: dict[str, list[list]]) -> int:
    """The fewest agents a run's steps open, as it is drawn: along its way where no review finds
    a problem - no loop goes back, a step that runs only on a problem is passed, and so is one
    with no slot (`_ahead`) - a role's step one agent each slot (its `most` is "up to"), any
    other as it draws (`size`).
    shortcut: a "first" group is counted whole, though its lost branches' later steps may never
    open; count its branches' first steps if such groups are drawn often."""
    who = {step.id: step.who for step in graph.steps}
    ends, seen, total = {end.id for end in graph.ends}, set(), 0
    at = _ahead(graph, slots, START)[1]
    while at not in ends and at not in seen:
        seen.add(at)
        total += sum(
            len(roles) if isinstance(who[step], WhoRole) else _draws(graph, step, roles)
            for step, roles in slots.get(at, [])
        )
        at = _ahead(graph, slots, at)[1]
    return total


def drawn(step: RecipeStep) -> list[tuple[str, ...]]:
    """A step's slots from the drawing alone, as no chat has picked its team yet.
    It is one slot holding the step's role ("" if it names none), for the recipes' list
    (`RecipeOut.agents`).
    shortcut: a role switched off is counted, and a team's experts or stages count one slot -
    read them as a run does (`AgentRunner._slots_of`) if the list's numbers are seen to mislead."""
    return [(role_of(step) or "",)]


REVIEWER_ROLES = ("reviewer", "security reviewer")  # (`review_mixin.REVIEWERS`, casefolded)


def reviewed_after(graph: RecipeGraph, part: str) -> bool:
    """Whether every way on from `part` (its arrows, to an end) passes a step of a Reviewer's role
    of the recipe's own. A way that reaches an end without one - or any doubt - is False."""
    ends = {end.id for end in graph.ends}

    def reviews(node: str) -> bool:
        return any((role_of(s) or "").casefold() in REVIEWER_ROLES for s in steps_of(graph, node))

    def on(node: str, seen: frozenset[str]) -> bool:
        nexts = [arrow.to for arrow in graph.arrows if arrow.from_ == node]
        return bool(nexts) and all(
            to not in ends and to not in seen and (reviews(to) or on(to, seen | {to}))
            for to in nexts
        )

    step = next((s for s in graph.steps if s.id == part or s.group == part), None)
    return step is not None and on(step.group or step.id, frozenset({part}))


def rounds_of(step: RecipeStep, graph: RecipeGraph) -> int:
    """How many rounds the step's part runs at most, from the drawing alone: its own loop's
    rounds and the first; 1 with none (`candidates_review.cost`)."""
    part = part_of(graph, step.id)
    loop = next(
        (one for one in graph.loops if part_of(graph, one.from_) == part_of(graph, one.to) == part),
        None,
    )
    return (loop.rounds or 0) + 1 if loop else 1


def round_at(state: dict, graph: RecipeGraph, part: str) -> int:
    """How many times its loops came back over this part.
    A loop counts if it goes back to the part, goes back from it (the review that sent the work
    back checks it again), or goes back between."""
    way = strip(graph)
    if part not in way:
        return 0
    return sum(
        state["rounds"].get(at, 0)
        for one in graph.loops
        if (at := part_of(graph, one.from_)) in way
        and (back := part_of(graph, one.to)) in way
        and way.index(back) <= way.index(part) <= way.index(at)
    )


def _opened_in(one: object) -> list | None:
    """The agents one turn entry (`Run.teams`) records as opened for a step - its run's `passes`,
    and `step_agents`, carried from that turn's earlier saves (`kept_on`); None where it cannot
    be read."""
    if not isinstance(one, dict):
        return None
    state = one.get("state")
    if not isinstance(state, dict) or not state.get("run_id"):
        return None
    done, carried = state.get("passes", []), one.get("step_agents", [])
    if not isinstance(done, list) or not isinstance(carried, list):
        return None
    if not all(isinstance(each, dict) and isinstance(each.get("agents"), list) for each in done):
        return None
    found = [*carried, *(agent for each in done for agent in each["agents"])]
    return found if all(isinstance(agent, str) for agent in found) else None


def kept_on(teams: list, kept: dict) -> list:
    """A turn's entries (`Run.teams`) with `kept` in its team's place (`merge.keep_turn`), never
    losing an agent an earlier save of that turn named for a step - a row begun anew in the turn
    (the teams picked or saved again, a "waiting" row) names none -: they are carried in
    `step_agents`, read by the kept-work card alone (`AgentRunner._kept_offerable`), where the
    page draws `passes` as the row ran. One it could not read stays unreadable (`step_agents`)."""
    gone = [one for one in teams if isinstance(one, dict) and one.get("team_id") == kept["team_id"]]
    found = [_opened_in(one) for one in [*gone, kept]]
    kept["step_agents"] = None if None in found else sorted({a for one in found for a in one or []})
    return [kept if any(one is old for old in gone) else one for one in teams]


def step_agents(teams: object) -> set[str] | None:
    """Every agent a turn opened for a recipe's step, by its record (`Run.teams`); None where
    that record is missing, empty or cannot be read in any entry."""
    if not isinstance(teams, list) or not teams:
        return None
    found = [_opened_in(one) for one in teams]
    return None if any(one is None for one in found) else {a for one in found for a in one or []}


def told(why: str) -> str:
    """A row's `why` as an agent reads it: "you" there is the user, whom it does not know."""
    why = why.replace(BY_YOU, "Stopped by the user")
    head, tail = FINISHED_BY_YOU.split("{at}")  # (what was found is left to the user's Take in)
    return why.replace(head, head.replace("you", "the user")).replace(
        tail, tail.replace("you", "the user")
    )
