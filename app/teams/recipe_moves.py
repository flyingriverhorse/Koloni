"""k-tarif-3: a recipe's row follows its runner. An agent of a later step's role moves the row on
to that step (`moves`), the steps passed over skipped - undone if the user declines the agent
(`unmoved`); one of its own step's role, of an earlier step's or of none is the row's agent in no
step (`off_step`), said where its part is skipped (`recipe_run.not_run`). What its opener is told
and held to before an agent opens reads the row as that agent will find it (`toward`)."""

import json
from itertools import takewhile

from app.shapes.schemas import WhoExperts
from app.teams.recipe_run import (
    RUNNING,
    _reached,
    allowed,
    at_work,
    graph_of,
    roles_at,
    steps_of,
    strip,
    worked,
)


def ran(state: dict) -> bool:
    """Whether an agent was opened for a step of the run (one the user declined is taken off its
    pass: `unmoved`, `AgentRunner._declined`)."""
    return any(one["agents"] for one in state.get("passes", ()))


def off_step(state: dict, agent: str, role: str, name: str) -> None:
    """An agent of the row in no step its runner opened: kept by its role and name, said where a
    part of that role is skipped (`not_run`: it worked outside it)."""
    state.setdefault("off", []).append({"agent": agent, "role": role, "name": name})


def later(state: dict, role: str) -> str | None:
    """The part an agent of `role` its runner opens now moves the run on to (`moves`): the nearest
    after its part along the way with a place `role` may take, where its part's steps do not name
    `role` (`_named_here`: one there, its place full or kept off, stays) and its part was not
    worked since the run came to it (`worked`). None: it stays - an earlier part's role (a drawn
    loop alone goes back, on a review's findings: `advance`) or one of no part is the row's agent
    in no step, said where its part is skipped (`not_run`).
    shortcut: two parts' roles asked in one reply (Spec writer and Coder) move it by the first
    alone - the other is in no step, said so (`not_run`, `advance`'s Next); give it the later
    step's place as the run comes there if that is felt."""
    if state["status"] != RUNNING or role.casefold() in _named_here(state) or worked(state):
        return None
    graph = graph_of(state)
    way, ends = strip(graph), {end.id for end in graph.ends}
    for part in way[way.index(state["at"]) + 1 :] if state["at"] in way else []:
        if part in ends:
            continue
        _move(moved := _copy(state), part)
        if role.casefold() in allowed(moved):
            return part
    return None


def _named_here(state: dict) -> set[str]:
    """The roles (casefolded) its part's steps name as drawn, whether a place is free or not: its
    slots' - and at a step of the team's experts, or right after one passed with nobody to fill it
    (`_ahead`), every expert of the team the run knows: an expert opened to learn there is still
    Learn's kind of work, not the later Check's."""
    graph = graph_of(state)
    experts = {s.id for s in graph.steps if isinstance(s.who, WhoExperts)}
    way, unmet = strip(graph), state.get("unmet", {})
    back = way[: way.index(state["at"])] if state["at"] in way else []
    passed = list(takewhile(lambda part: part in unmet, reversed(back)))
    here = state["slots"].get(state["at"], [])
    every = (
        [roles for held in state["slots"].values() for step, roles in held if step in experts]
        if any(s.id in experts for part in [state["at"], *passed] for s in steps_of(graph, part))
        else []
    )
    return {role.casefold() for roles in [*(r for _s, r in here), *every] for role in roles}


def passed_roles(state: dict) -> set[str]:
    """The roles (casefolded) of the parts it was moved past (`_move`): opened since, they work as
    the row's agents in no step - not refused at the chat's door (`AgentRunner._door`)."""
    return {role.casefold() for part in state.get("skipped", ()) for role in roles_at(state, part)}


def asked_roles(state: dict) -> set[str]:
    """The roles (casefolded) of the part whose approval its runner asks the Orchestrator for
    (`state["asks"]`, a step marked Ask the Orchestrator): open till the next part's roles open, so
    the step can be done again as the Orchestrator answers - as the row's agents in no step."""
    asks = state.get("asks")
    return {role.casefold() for role in roles_at(state, asks)} if asks else set()


def toward(state: dict | None, role: str) -> dict | None:
    """`state` as an agent of `role` opened now finds it: a copy moved on to its part (`later`),
    else itself - what its opener is told and held to before it opens (`AgentRunner._in_run`)."""
    if state is None or (part := later(state, role)) is None:
        return state
    _move(moved := _copy(state), part)
    return moved


def moves(state: dict, role: str) -> dict:
    """An agent of `role` is opened (`AgentRunner._in_run`): the run moves on to its part, if it is
    a later one (`later`) - kept to be undone if the user declines it (`opened`, `unmoved`).
    Returns `state`."""
    if (part := later(state, role)) is not None:
        _move(state, part)
    return state


def _copy(state: dict) -> dict:
    """A run's state to change, its own left as it is."""
    return json.loads(json.dumps(state))


def _move(state: dict, part: str) -> None:
    """The run moves on to `part`, a later one: the parts from its own to there are skipped - not
    run as steps (`not_run`) - and the run comes to it. Where it came from is kept for the agent
    opened now (`opened`: `moved`), to be undone. (Its part was not worked: no words of the user
    held for it - `later`.)"""
    way = strip(graph_of(state))
    passed = way[way.index(state["at"]) : way.index(part)]
    skipped = state.get("skipped", [])
    added = [p for p in passed if p not in state["done"] and p not in skipped]
    state["moving"] = {"from": state["at"], "skipped": added, "reached": state.get("reached")}
    state["skipped"] = [*skipped, *added]
    state["here"] = []
    state.pop("picked", None)
    state["at"] = part
    _reached(state)


def unmoved(state: dict, entry: dict) -> None:
    """The user declined the agent that moved the run on (`moves`): where nobody else was opened
    at that part, the run goes back to where it was, the parts it passed no longer skipped, the
    agent off its pass."""
    moved, passes = entry.pop("moved", None), state.get("passes", [])
    if moved is None or state["status"] != RUNNING or at_work(state):
        return
    if not passes or passes[-1]["part"] != state["at"] or passes[-1]["agents"] != [entry["agent"]]:
        return
    passes.pop()
    state["here"] = [e for e in state["here"] if e is not entry]
    state["skipped"] = [p for p in state.get("skipped", []) if p not in moved["skipped"]]
    state["at"], state["reached"] = moved["from"], moved["reached"]
