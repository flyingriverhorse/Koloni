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
    """The agent of a recipe's reproduce step must leave on record a test run that failed (one that
    really ran tests) of a test file it wrote - any failing run of its own only where it wrote none:
    one that still stands (`ledger.failed_tests`), or one a later pass cleared
    (`ledger.cleared_runs`) where, between the two, the step changed a file that is no test
    (`proof.is_test`): the bug shown, then fixed. A test rewritten to pass shows none. Else it did
    not show the bug: held, and its step's card asks before the step after it (`card`). Not where
    its CLI's work is not seen (`handoff.counted_on`).
    shortcut: "between" by the records' times, a tie counted in; order them by the tool calls if a
    change at the very moment of a run is ever met."""
    if not runner._in_step(session, child, "reproduce") or not handoff.counted_on(child.model):
        return []
    changes = (
        session.execute(
            select(FileChange.path, FileChange.after_content, FileChange.created_at)
            .where(FileChange.agent_id == child.agent_id)
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        )
        .tuples()
        .all()
    )
    texts = {path: after for path, after, _at in changes}
    wrote = proof_before.new_tests(texts)
    tests = {path: texts[path] or "" for path in wrote}
    fixed = [at for path, _after, at in changes if not proof.is_test(path)]

    def shows(one) -> bool:  # (a failing TEST of a file it wrote - not a command that names it)
        return not wrote or proof_before.reproduces(one.output or "", tests)

    standing = ledger.failed_tests(session, child.agent_id)
    if (standing is not None and shows(standing)) or any(
        shows(red) and any(red.created_at <= at <= green.created_at for at in fixed)
        for red, green in ledger.cleared_runs(session, child.agent_id)
    ):
        return []
    what = NOT_ITS_TEST.format(files=", ".join(wrote)) if wrote else NOT_REPRODUCED["what"]
    runner._not_checked[child.agent_id] = f"Not checked: {what}"  # (`recipe_run.not_checked`)
    return [{**NOT_REPRODUCED, "what": what}]


def unshown(state: dict) -> str | None:
    """Why an agent of its part now showed no bug (`held`, kept on its entry by
    `recipe_run.not_checked`) - any of them, not only the last back; None: none."""
    return next((e["unshown"] for e in state["here"] if e.get("unshown")), None)


def card(team: str, state: dict, why: str) -> str:
    """The question of the card a step whose agent showed no failing test leaves (`why`,
    `unshown`), before the step after it - Go on opens that, Ask for changes has the step
    again, Stop ends the run (`AgentRunner._row_on`)."""
    graph = recipe_run.graph_of(state)
    return NOT_SHOWN_CARD.format(
        team=team,
        step=recipe_run.name_of(graph, state["at"]),
        why=why.removeprefix("Not checked: "),
        next=recipe_run.name_of(graph, recipe_run.ahead(state)["at"]),
        recipe=state["recipe"],
    )


def fixed_before(session, state: dict, step: str) -> str:
    """What the agent of the Fix it step (`step`: its id "fix", which a reproduce step hands on to)
    is told at its first round where that step's agents changed more than tests: the fix may be in
    already (`FIX_IN`); "" elsewhere - and once the run came back to it (a loop's round, Ask for
    changes or KOLONİ's fix round: `recipe_run.back_to`), where the fix is its own.
    shortcut: by the change records of the step's agents themselves - a helper's, or a CLI's change
    found in its copy with no maker known, is on none; widen it if a fix there is missed."""
    graph = recipe_run.graph_of(state)
    if (
        step != "fix"
        or state.get("asked")
        or state["rounds"].get(state["at"])
        or not any(one.id == "reproduce" for one in graph.steps)
    ):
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
