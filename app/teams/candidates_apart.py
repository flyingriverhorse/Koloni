"""Candidates work apart: a step's candidates each try the task on their own, so none - nor a
helper one of them opened - is given what another candidate of the same step, or a helper of that
one, wrote for others: its notes, its messages, a discussion with it. Every round of the step
counts as one: what a round passes on to the next is KOLONİ's round note (`evolve.lessons`) and
the work kept, never a candidate's own notes. Read off the record of the turn's rows (`passes`,
`here`); everything here is pure."""

from app.shapes.schemas import WhoCandidates
from app.teams import recipe_run

# What an agent is told where it reaches for a candidate beside it.
NOT_TO_A_SIBLING = (
    "{name} cannot be messaged by you: it is another candidate of your step, and candidates work "
    "apart - none is given another's notes, messages or result. Report to the agent that opened "
    "you instead"
)
NOT_WITH_A_SIBLING = (
    "{name} cannot join: it is another candidate of your step, and candidates work apart"
)
NO_SHARED_FILE = (
    "a candidate writes no shared file: the other candidates of your step would read it, and "
    "candidates work apart - post_note reaches the agent that opened you and the steps after yours"
)
# What a candidate is told of its note (`_post_note`), in place of who else reads it.
NOTED_APART = "The other candidates of your step never see it: each works apart."
NOTED_NONE_APART = (
    "noted: no other agent at work reads it now - the other candidates of your step never do, "
    "each works apart; the agent that opened you, and the steps after yours, see it if they take "
    "a step."
)


def steps(states: list[dict], run_id: str) -> list[set[str]]:
    """The agents of each step of candidates in the rows that ran in turn `run_id`, every round of
    the step together. A part whose one step is of candidates: all its passes' agents. A group or a
    fork with a step of candidates beside other steps: only those its entries (`here`) put at that
    step - a loop to itself is never in a group (`recipes.problems`), so such a step has one round.
    shortcut: a group's earlier pass, its entries gone, holds no candidates; read the step from
    `passes` if a candidate of one is seen going on after its group."""
    found: dict[tuple[int, str], set[str]] = {}
    for at, state in enumerate(states):
        if state.get("run_id") != run_id or not state.get("graph"):
            continue
        graph = recipe_run.graph_of(state)
        step_of = {e["agent"]: e["step"] for e in state.get("here", [])}
        for one in state.get("passes", []):
            drawn = recipe_run.steps_of(graph, one["part"])
            tries = {s.id for s in drawn if isinstance(s.who, WhoCandidates)}
            if tries:
                found.setdefault((at, one["part"]), set()).update(
                    a for a in one["agents"] if len(drawn) == 1 or step_of.get(a) in tries
                )
    return [one for one in found.values() if one]


def candidate_of(agent_id: str, held: set[str], parents: dict[str, str | None]) -> str | None:
    """The candidate an agent works as or for: itself, or the nearest above it that opened it -
    one of `held`; None where it is none's."""
    walk, seen = agent_id, set()
    while walk and walk not in seen:
        if walk in held:
            return walk
        seen.add(walk)
        walk = parents.get(walk)
    return None


def kept_from(agent_id: str, groups: list[set[str]], parents: dict[str, str | None]) -> set[str]:
    """The agents of the turn (`parents`: each by its id, with the agent that opened it) whose
    words never reach `agent_id`: the other candidates of its step, and their helpers - where it is
    a candidate or a helper of one. Each way alike: what one is kept from, it is kept apart from."""
    held = set().union(*groups) if groups else set()
    mine = candidate_of(agent_id, held, parents)
    group = next((one for one in groups if mine in one), None)
    if mine is None or group is None:
        return set()
    return {
        other
        for other in parents
        if (theirs := candidate_of(other, held, parents)) is not None
        and theirs != mine
        and theirs in group
    }
