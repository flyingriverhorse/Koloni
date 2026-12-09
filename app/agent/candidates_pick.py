"""The pick of a step's candidates (`CandidatesMixin._pick_card`): its card - each one's score and
KOLONİ's evidence, who is out of the pick and why, KOLONİ's own pick and why (`candidates.pick`)
- and at Full auto that pick with no card, where it is flagless. Where none passes the gate
(`candidates.gate`) the step goes on unpicked to a next round or the work kept, the user is asked
(Stop alone), or at Full auto nothing goes in and the one with the fewest new failures is held
for the user (`settle`, once the row is saved)."""

import contextlib
from typing import TYPE_CHECKING

from app.shapes.schemas import RecipeStep
from app.teams import candidates, evolve, recipe_run
from app.toolbox.tools import ToolError

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

PICK_CARD = "{team}: {step}: {table}. {pick}Which candidate's work goes on?"
# The best is kept - a later round's pick goes on only where it beats it.
BEST_SO_FAR = "Best so far: {score}, {name}'s work - it stays unless the one picked scores higher."
NONE_PASSED = "None of them passed KOLONİ's gate, and none is taken in blind. "
# `state["picked"]` where the step goes on with none of the round picked (`advance` reads it).
NO_PICK = "(none passed)"
# KOLONİ's word at Full auto where none passed and nothing is left to go on with.
NOTHING_IN = "Nothing goes in"
ROUND_ON = (
    "None of the round passed KOLONİ's gate ({outs}): their copies are gone, and the work goes "
    "on as the recipe's copy holds it."
)
ROUND_NOTE = (
    "{head}{n} of {recipe}: none passed KOLONİ's gate ({outs}); the next round starts from the "
    "work as the recipe's copy holds it."
)
HELD = "None passed KOLONİ's gate ({outs}): nothing of theirs went into the project{held}"
HELD_ONE = " - {name}'s work, with the fewest new failures, is kept for the user at Ready for you"


def _unopened(line: str, users: tuple[str, ...]) -> str:
    """A refused candidate's line as the card says it: one written for the user (`users`: how
    such a reason starts) as it is, any other "Coder 3 was not opened" - no inner refusal."""
    name, _, why = line.partition(" was not opened: ")
    name = " ".join(name.split())
    return f"{name} was not opened" + (f": {why}" if why.startswith(users) else "")


def _settling(runner: "AgentRunner") -> dict[str, tuple[list[str], str | None, str, str]]:
    """What `settle` does once the row is saved, by turn: the copies to drop, the one to hold,
    what is said, and a round's note ("": none)."""
    return runner.__dict__.setdefault("_pick_settling", {})


def card(
    runner: "AgentRunner",
    run_id: str,
    team: str,
    step: RecipeStep,
    state: dict,
    full: bool,
    users: tuple[str, ...],
) -> tuple[str, list[str]] | None:
    """`_pick_card`: the card, and its options - those that pass the gate, KOLONİ's pick first,
    then Stop; at Full auto KOLONİ's pick alone where it is flagless (its word, no card), else the
    card, which the Orchestrator answers (kind "card"). None: none passed, and the step goes on
    (`state["picked"]` set: the work kept, or `NO_PICK` to a next round)."""
    here = [e["agent"] for e in recipe_run.at_work(state) if e["step"] == step.id]
    names = {agent: runner._name_of(agent) for agent in here}
    held = {names[a]: state.get("scores", {}).get(a) or {} for a in here}
    scores = {name: one.get("score") for name, one in held.items()}
    why = {name: one.get("why") for name, one in held.items()}
    models = {name: one.get("model") for name, one in held.items()}
    evidence = {name: one.get("evidence") for name, one in held.items()}
    cands = [
        candidates.Candidate(
            name,
            bool((e := recipe_run.entry_of(state, a)) and e["ok"]),
            scores[name],
            evidence[name],
        )
        for a, name in names.items()
    ]
    ranked, chosen = candidates.order(cands), candidates.pick(cands)
    top = state.get("kept_best", {}).get(state["at"])
    unopened = [_unopened(one, users) for one in state.get("unopened", {}).pop(step.id, [])]
    if recipe_run.all_candidates(state, step):
        unopened = []  # (refused before the step filled, then asked again: no candidate lost)
    round_no = state["rounds"].get(state["at"], 0) + 1
    runner._round_scores[run_id] = (scores, why, round_no, state["recipe"], top, models, unopened)
    lines = [*unopened, *candidates.outs(cands)]
    text = PICK_CARD.format(
        team=team,
        step=step.name,
        table=evolve.table(scores, why, models, evidence)
        + "".join(f". {one.rstrip('.')}" for one in lines),
        pick=f"{chosen[1]}. " if chosen else NONE_PASSED,
    )
    if top is not None:  # (a pick that does not beat it is not taken - said here)
        text += " " + BEST_SO_FAR.format(
            score="no score" if top["score"] is None else f"{top['score']:g}", name=top["name"]
        )
    unmeasured = recipe_run.NO_MEASURE in why.values()
    if unmeasured and recipe_run.goes_round(state):
        text += " " + recipe_run.ONE_ROUND
    if chosen is None:
        return _none_passed(runner, run_id, state, cands, here, text, full, unmeasured)
    # (Every one that finished: a word is taken only where it is an option, and `_pick` drops the
    # others' copies - one out of the pick too.)
    runner._pick_names[run_id] = {
        one.name: a for a, one in zip(here, cands, strict=True) if one.finished
    }
    won = chosen[0]
    if full and candidates.flagless(won):
        return text, [won.name]
    return text, [won.name, *(one.name for one in ranked if one is not won), "Stop"]


def _none_passed(
    runner: "AgentRunner",
    run_id: str,
    state: dict,
    cands: list[candidates.Candidate],
    here: list[str],
    text: str,
    full: bool,
    unmeasured: bool,
) -> tuple[str, list[str]] | None:
    """None passed the gate: the work kept from a round before goes on, or a next round starts
    from the recipe's copy as it is (no card at any level; the round's copies go: `settle`); else
    below Full auto the card with Stop alone - nothing is taken in blind -, and at Full auto
    nothing goes in: the row stops, and the one with the fewest new failures is held for the
    user (`NOTHING_IN`, KOLONİ's word)."""
    top = state.get("kept_best", {}).get(state["at"])
    outs = "; ".join(candidates.outs(cands))
    if top is not None or (not unmeasured and recipe_run.goes_again(state, {})):
        state["picked"] = top["agent"] if top else NO_PICK
        n, recipe = state["rounds"].get(state["at"], 0) + 1, state["recipe"]
        note = ROUND_NOTE.format(head=evolve.ROUND_RESULT, n=n, recipe=recipe, outs=outs)
        _settling(runner)[run_id] = (here, None, ROUND_ON.format(outs=outs), "" if top else note)
        return None
    runner._pick_names[run_id] = {}
    if not full:
        return text, ["Stop"]
    kept = candidates.fewest(cands)
    agent = here[cands.index(kept)] if kept else None
    said = HELD.format(outs=outs, held=HELD_ONE.format(name=kept.name) if kept else "")
    state["status"], state["why"] = recipe_run.STOPPED, said
    _settling(runner)[run_id] = ([one for one in here if one != agent], agent, said, "")
    return text, [NOTHING_IN]


def settle(runner: "AgentRunner", child: "Ctx") -> str:
    """What `card` left for once its row is saved (`_on_row`): the round's copies dropped, the one
    held kept for the user (`_set_aside`), a round's note for the next round's candidates where
    one starts unpicked; what its opener is told ("" where nothing was left)."""
    drop, hold, said, note = _settling(runner).pop(child.run_id, ([], None, "", ""))
    if not said:
        return ""
    runner._round_scores.pop(child.run_id, None)  # (no `_pick` reads it)
    if hold is not None:
        runner._seeded.pop(hold, None)
        runner._set_aside(hold, said)
    for one in drop:
        runner._seeded.pop(one, None)
        runner._drop_copy(one)
    if note:
        with contextlib.suppress(ToolError):  # (a full notebook: the round goes on)
            runner._write_note(child.run_id, child.cid, None, note, koloni=True)
    return f" {said}"
