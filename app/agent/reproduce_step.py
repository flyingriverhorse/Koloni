"""A recipe's step with the id "reproduce" (the ready Bugfix's first): whether it showed the bug -
a measured fact, a failing run on record - and what the user and the step after it are told.
shortcut: keyed by the ready recipes' step ids, as `AgentRunner._step_says` is."""

from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent.words import FIX_IN, NOT_ITS_TEST, NOT_REPRODUCED, NOT_SHOWN_CARD
from app.checked import ledger, proof, proof_before
from app.db.models import FileChange, ToolCall
from app.teams import handoff, recipe_run
from app.workspace import WorkspaceError

if TYPE_CHECKING:
    from app.agent import AgentRunner, Ctx


def held(runner: "AgentRunner", session, child: "Ctx") -> list[dict]:
    """The agent of a recipe's reproduce step must leave on record a test run that failed (one that
    really ran tests: `ledger.failed_runs`, a later pass of the fix clearing none) naming a failing
    test of a test file it wrote, where that file in its copy now is the text its write recorded
    before the run - any failing run of its own that names a failing test (`ledger.failing_named`)
    only where it wrote none. A test changed after its red run - by a write or through the shell,
    to pass or to an older text, or gone - shows no bug; nor does a run in which no test failed by
    name (a file that did not load). Else it did not show the bug: held, and its step's card asks
    before the step after it (`card`). Not where its CLI's work is not seen (`handoff.counted_on`).
    shortcut: a runner whose failing tests `ledger.failing_named` does not read (unittest, mocha)
    never shows one, as in `proof_before.reproduces`."""
    if not runner._in_step(session, child, "reproduce") or not handoff.counted_on(child.model):
        return []
    changes = (
        session.execute(
            select(
                FileChange.path,
                FileChange.after_content,
                FileChange.created_at,
                literal_column("tool_calls.rowid"),
            )
            .outerjoin(ToolCall, ToolCall.id == FileChange.tool_call_id)
            .where(FileChange.agent_id == child.agent_id)
            .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
        )
        .tuples()
        .all()
    )
    wrote = proof_before.new_tests({path: None for path, _after, _at, _call in changes})
    reds = ledger.failed_runs(session, child.agent_id)
    calls = dict(
        session.execute(
            select(ToolCall.id, literal_column("tool_calls.rowid")).where(
                ToolCall.id.in_([red.tool_call_id for red in reds if red.tool_call_id])
            )
        )
        .tuples()
        .all()
    )
    ws = runner._ws(child)

    def now(path: str) -> str | None:  # (gone, or unreadable: not what was recorded)
        try:
            return ws.read_text_or_none(path)
        except WorkspaceError:
            return None

    def then(red) -> dict[str, str]:
        """Each test file it wrote as its write recorded it before `red` ran - by the order of
        the tool calls; with none to order by, by the time, a tie counted as after."""
        at = calls.get(red.tool_call_id or "")
        return {
            path: after or ""
            for path, after, when, call in changes
            if path in wrote and (call < at if call and at else when < red.created_at)
        }

    def shows(red) -> bool:
        if not wrote:
            return bool(ledger.failing_named(ledger.tail(red.output or "")))
        texts = then(red)
        named = [p for p in texts if proof_before.reproduces(red.output or "", {p: texts[p]})]
        return bool(named) and all(now(path) == texts[path] for path in named)

    if any(shows(red) for red in reds):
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
        or any(state["rounds"].values())  # (keyed by the step a loop goes back from)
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
