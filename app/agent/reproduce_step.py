"""A recipe's step with the id "reproduce" (the ready Bugfix's first): whether it showed the bug -
a measured fact, a failing run on record - and what the user and the step after it are told.
shortcut: keyed by the ready recipes' step ids, as `AgentRunner._step_says` is."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.agent.words import FIX_IN, NONE_KEPT, NOT_REPRODUCED, NOT_SHOWN_CARD, TESTS_CHANGED
from app.checked import ledger, proof
from app.db.models import Command, FileChange
from app.teams import handoff, recipe_run
from app.workspace import copies

if TYPE_CHECKING:
    from app.agent import AgentRunner, Ctx
    from app.workspace.copies import Copy


def tests_of(place: "Copy | Path") -> dict[str, str]:
    """The test files (`proof.is_test`, by name) of where an agent works (`_place`), each with the
    sha256 of its bytes: of its copy, those that differ from the project - changed, new or deleted
    (`Copy.changes`; "" where it is deleted); of the project itself, every one as it is now.
    shortcut: `Copy.changes` reads every file of the copy, as Ready for you does, and the project's
    are all listed (the files a copy of it would hold) - here at a reproduce step's failing test run
    and at its end, each in a thread (`ran`, `at_end`). In the project a test another chat's agent
    changes meanwhile counts as changed: the card asks; keep such a one apart if that is met. And
    the project's every test file is kept with each red run (`state["reds"]`), not only those it
    changed: keep only the red's own if a big suite's row is seen to grow. A project past a copy's
    own limit (`copies.TooBig`), or a folder of it gone while it is walked (another chat's build),
    keeps no record (`_kept`): the card asks, as `NONE_KEPT` says - never held to its red; read
    only the red's own files if such a project is met."""
    if isinstance(place, Path):
        files, _links, _size = copies._scan(place, stop=True)
        return {path: copies.digest(place / path) or "" for path in files if proof.is_test(path)}
    return {
        path: "" if kind == "deleted" else place.sides(path)[1] or ""
        for path, kind, _state in place.changes()
        if proof.is_test(path)
    }


async def _kept(place: "Copy | Path") -> dict[str, str] | None:
    """`tests_of`, in a thread; None - no record - where it cannot be read whole: too big to walk
    (`copies.TooBig`), or a folder gone while it was walked (`OSError`)."""
    try:
        return await asyncio.to_thread(tests_of, place)
    except (OSError, copies.TooBig):
        return None


def _place(runner: "AgentRunner", ctx: "Ctx") -> "Copy | Path | None":
    """Where this agent's files are: its line's working copy (`_works_in`), or the project itself
    where git holds no branch for it (`_branch_refused`). None: a copy not made yet."""
    owner = runner._works_in(ctx)
    if owner is None:
        return Path(ctx.root) if ctx.root else None
    return runner._copies.get(owner)


async def ran(runner: "AgentRunner", call_id: str) -> None:
    """A tool call ended - one of KOLONİ's, before its answer goes back to its agent
    (`AgentRunner._run_call`: KOLONİ's own loop, a CLI session's call, a native CLI's), or a CLI's
    own command as it is recorded (`ObserveMixin._observe_command`): where it ran a test run that
    failed (`ledger.failed_runs`: one that ran tests) for an agent at a reproduce step, the copy's
    test files then (`tests_of`, in a thread) are kept on the row by the command's id
    (`state["reds"]`) - what `held` holds that run to.
    shortcut: a CLI's own next call is not held for it - one it makes in that moment is seen as the
    red's; hold its next request (`_approve`) if that is met."""
    with runner._factory() as session:
        command, agent = session.execute(
            select(Command.id, Command.agent_id).where(Command.tool_call_id == call_id)
        ).first() or (None, None)
        ctx = runner._ctxs.get(agent or "")
        if ctx is None or not runner._in_step(session, ctx, "reproduce"):
            return
        if (place := _place(runner, ctx)) is None or command not in {
            one.id for one in ledger.failed_runs(session, ctx.agent_id)
        }:
            return
    if (then := await _kept(place)) is None:
        return

    def keep(_row, _team, _lead, state: dict) -> bool:
        if not any(e["step"] == "reproduce" for e in state["here"]):
            return False
        state.setdefault("reds", {})[command] = then
        return True

    runner._change_rows(ctx.cid, ctx.run_id, keep)


async def at_end(runner: "AgentRunner", child: "Ctx") -> None:
    """Before its findings are read (`_found`), the copy's test files as a reproduce step's agent
    leaves them (`tests_of`, in a thread) - where a red of the turn's is kept to hold them to."""
    with runner._factory() as session:
        if not runner._in_step(session, child, "reproduce") or not any(
            (state := runner._live_state(row, child.run_id)) and state.get("reds")
            for row, _team, _lead in runner._rows(session, child.cid)
        ):
            return
    place = _place(runner, child)
    now = await _kept(place) if place is not None else None
    ends = runner.__dict__.setdefault("_tests_at_end", {})
    if now is None:  # (no record now: never an earlier end's, held as this one's)
        ends.pop(child.agent_id, None)
    else:
        ends[child.agent_id] = now


def held(runner: "AgentRunner", session, child: "Ctx") -> list[dict]:
    """The agent of a recipe's reproduce step must leave on record a test run of its own that
    failed (`ledger.failed_runs`: one that ran tests - where its runner said none ran, none) with
    the copy's test files at its end (`at_end`) exactly as they were when that run ended
    (`tests_of`, kept by `ran`).
    Else it did not show the bug - a test changed, added or removed since, by whatever hand: held,
    its card naming them, and asking before the step after it (`card`). A failing run with no such
    record (one before 0.1.13) is none. Not where its CLI's work is not seen
    (`handoff.counted_on`)."""
    if not runner._in_step(session, child, "reproduce") or not handoff.counted_on(child.model):
        return []
    reds = ledger.failed_runs(session, child.agent_id)
    kept = {
        command: then
        for row, _team, _lead in runner._rows(session, child.cid)
        if (state := runner._live_state(row, child.run_id))
        for command, then in state.get("reds", {}).items()
    }
    then = next((kept[red.id] for red in reds if red.id in kept), None)  # (its latest)
    now = runner.__dict__.get("_tests_at_end", {}).get(child.agent_id)  # (`at_end`)
    if now is not None and any(kept.get(red.id) == now for red in reds):
        return []
    what = (
        NOT_REPRODUCED["what"]
        if not reds
        else NONE_KEPT
        if then is None or now is None
        else TESTS_CHANGED.format(
            files=", ".join(
                sorted(p for p in then.keys() | now.keys() if then.get(p) != now.get(p))
            )
        )
    )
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
    already (`FIX_IN`); "" elsewhere - and once the run came back to it (a loop's round; an old
    row's Ask for changes, `asked`), where the fix is its own.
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
