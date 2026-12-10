"""A recipe's step with the id "reproduce" (the ready Bugfix's first): whether it showed the bug -
a measured fact, a failing run on record - and what the user and the step after it are told.
shortcut: keyed by the ready recipes' step ids, as `AgentRunner._step_says` is."""

from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.words import FIX_IN, NOT_ITS_TEST, NOT_REPRODUCED, NOT_SHOWN_CARD
from app.checked import ledger, proof, proof_before
from app.db.models import FileChange
from app.teams import handoff, recipe_run

if TYPE_CHECKING:
    from app.agent import AgentRunner, Ctx


def held(runner: "AgentRunner", session, child: "Ctx") -> list[dict]:
    """The agent of a recipe's reproduce step must leave on record a test run that failed
    (`ledger.failed_runs`: one that really ran tests - a later pass, the fix it made too, clears
    none) of a test file it wrote - any failing run of its own only where it wrote none. Else it
    did not show the bug: held, and its step's card asks the user before the step after it
    (`card`). Not where its CLI's work is not seen (`handoff.counted_on`)."""
    if not runner._in_step(session, child, "reproduce") or not handoff.counted_on(child.model):
        return []
    ran = ledger.failed_runs(session, child.agent_id)
    texts = dict(
        session.execute(
            select(FileChange.path, FileChange.after_content)
            .where(FileChange.agent_id == child.agent_id)
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        )
        .tuples()
        .all()
    )
    wrote = proof_before.new_tests(texts)
    tests = {path: texts[path] or "" for path in wrote}
    # (A failing TEST of a file it wrote - not a failing command that names it.)
    if ran and (not wrote or any(proof_before.reproduces(one.output or "", tests) for one in ran)):
        return []
    what = NOT_ITS_TEST.format(files=", ".join(wrote)) if wrote else NOT_REPRODUCED["what"]
    runner._not_checked[child.agent_id] = f"Not checked: {what}"  # (`recipe_run.not_checked`)
    return [{**NOT_REPRODUCED, "what": what}]


def card(team: str, state: dict, entry: dict) -> str:
    """The question of the card its step's agent that showed no failing test leaves
    (`entry["unshown"]`), before the step after it - Go on opens that, Ask for changes has the step
    again, Stop ends the run (`AgentRunner._row_on`)."""
    graph = recipe_run.graph_of(state)
    return NOT_SHOWN_CARD.format(
        team=team,
        step=recipe_run.name_of(graph, state["at"]),
        why=entry["unshown"].removeprefix("Not checked: "),
        next=recipe_run.name_of(graph, recipe_run.ahead(state)["at"]),
        recipe=state["recipe"],
    )


def fixed_before(session, state: dict) -> str:
    """What the agent of the step a reproduce step hands on to (Fix it) is told where that step's
    agents changed more than tests: the fix may be in already (`FIX_IN`); "" elsewhere.
    shortcut: by the change records of the step's agents themselves - a helper's, or a CLI's change
    found in its copy with no maker known, is on none; widen it if a fix there is missed."""
    graph = recipe_run.graph_of(state)
    if not any(step.id == "reproduce" for step in graph.steps):
        return ""
    part = recipe_run.part_of(graph, "reproduce")
    agents = [
        agent
        for one in state.get("passes", [])
        if one["part"] == part
        for agent in one["agents"]
        if recipe_run.feeds(state, agent)
    ]
    files = sorted(
        {
            path
            for path in session.scalars(
                select(FileChange.path).where(FileChange.agent_id.in_(agents))
            )
            if not proof.is_test(path)
        }
    )
    return FIX_IN.format(files=", ".join(files)) if files else ""
