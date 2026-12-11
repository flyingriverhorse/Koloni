"""The pick of a step's candidates (`CandidatesMixin._pick_card`): its card - each one's score and
KOLONİ's evidence, who is out of the pick and why, KOLONİ's pick and why (`candidates.pick`), a
recommendation - and at Full auto that pick with no card only where a score separates it and it is
flagless (`candidates.silent`). Where none passes the gate (`candidates.gate`) the step goes on
unpicked to a next round or the work kept (`settle`, once the row is saved), else the card asks
(`NOTHING_IN` or Stop; at Full auto KOLONİ's word): nothing goes in, the one with the fewest new
failures is held for the user (`hold`). Every name in these sentences is `candidates.shown_name`."""

import contextlib
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent import candidates_judged as judged
from app.agent import candidates_review
from app.checked import proof
from app.checked.proof import Row
from app.db.models import FileChange, Question, Run
from app.shapes.schemas import RecipeStep
from app.teams import candidates, candidates_apart, evolve, recipe_run
from app.toolbox.tools import ToolError
from app.workspace import copies
from app.workspace.changes import DELETED_SHA

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

PICK_CARD = "{team}: {step}: {table}. {pick}Which candidate's work goes on?"
JUDGE_DUE = "(the Judge first)"  # (the card's one option while the Judge is due: `_step_over`)
# The best is kept - a later round's pick goes on only where it beats it.
BEST_SO_FAR = "Best so far: {score}, {name}'s work - it stays unless the one picked scores higher."
# ...its score the one it was kept with; where the Judge read it again beside the round, that
# reading is the one a pick is set against (`candidates.beats`), said as such (F605).
READ_AGAIN = (
    "Best so far: {score}, {name}'s work - read again beside this round: {again}; it stays unless "
    "the one picked scores higher in that reading."
)
KINDS_APART = (
    "Best so far: {score}, {name}'s work - a measure's number and the Judge's are never set "
    "against each other: it stays."
)
# Where the Judge scored the round (`candidates_judged.by_judge`): what its numbers are.
JUDGE_TWICE = (
    "The scores are the Judge's - a small model's reading of the diffs against the request, not "
    "a test: two readings, both shown where they differ; the lower is the score."
)
JUDGE_ONCE = (
    "The scores are the Judge's - a small model's reading of the diffs against the request, not "
    "a test: one reading, a recommendation."
)
# Where the Judge scores the round but every candidate that passed the gate has a flag: it was
# shown none of them (`_whom`) - why there is no score, and whether a next round still runs
# (`_rounds_said`: as `recipe_run.goes_again` will decide).
ALL_FLAGGED = (
    "Every candidate that passed has a flag, and the Judge is shown only work with no flag: no "
    "score this round{then}."
)
FLAGGED_ON = "; a next round starts from the work kept"
FLAGGED_LAST = ", and no more rounds run"
NONE_PASSED = "None of them passed KOLONİ's gate, and none is taken in blind. "
# `state["picked"]` where the step goes on with none of the round picked (`advance` reads it).
NO_PICK = "(none passed)"
# The word where none passed and nothing is left to go on with: KOLONİ's at Full auto, the user's
# below it (beside Stop) - nothing goes in, the closest is held (`hold`).
NOTHING_IN = "Take nothing in, hold the closest"
ROUND_ON = (
    "None of the round passed KOLONİ's gate ({outs}): the copies of those that finished are gone, "
    "and the work goes on as the recipe's copy holds it."
)
ROUND_NOTE = (
    "{head}{n} of {recipe}: none passed KOLONİ's gate ({outs}); the next round starts from the "
    "work as the recipe's copy holds it."
)
HELD = "None passed KOLONİ's gate ({outs}): nothing of theirs went into the project{held}"
HELD_ONE = " - {name}'s work, with the fewest new failures, is kept for the user at Ready for you"
# (One that did not finish keeps its own copy, as after any pick: `_set_aside` at the turn's end.)
HELD_STOPPED = "; one that did not finish keeps its own copy there, where it changed something"
# The turn's Checked row where KOLONİ decided with no card (`checked_rows`; names plain).
CHECKED_PICK = "{step}: {pick} - with no card, at Full auto"
CHECKED_HELD = "{step}: {held} - with no card, at Full auto"
CHECKED_KEPT = (
    "{step}: KOLONİ's pick did not beat the work kept - {kept} (with no card, at Full auto)"
)
KEPT_HEAD = "No one beat "  # (how `KEPT_WORK` starts: the pick did not go on)
# A Judge-scored round none of whose candidates beat the work kept (Q9, F605: "92 · 86 … Which
# goes on?" while the work kept had 93): no card at any level - its Checked row.
CHECKED_UNBEATEN = "{step}: the round did not beat the work kept - {kept} (with no card)"
# The recipe's copy changed while the round's candidates worked (`_recipe_moved`): the card, always.
RECIPE_MOVED = (
    "The recipe's copy changed while the candidates worked ({files}): not KOLONİ's, nor the "
    "picked candidate's - look before you pick."
)
FILES_SAID = 3
# Whose word a pick was (`ChatTeamState.pick_rounds`), as Decided for you says who decided - and
# the Judge's own (`recipe_run.JUDGE`) where its two orders made it.
USER, ORCHESTRATOR, KOLONI = "user", "orchestrator", "koloni"


def _unopened(line: str, users: tuple[str, ...]) -> str:
    """A refused candidate's line as the card says it: one written for the user (`users`: how
    such a reason starts) as it is, any other "Coder 3 was not opened" - no inner refusal."""
    name, _, why = line.partition(" was not opened: ")
    name = " ".join(name.split())
    name = name if candidates.shown_name(name, 0, (NOTHING_IN,)) == name else "a candidate"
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
    """`_pick_card`: the card, and its options - those that pass the gate, KOLONİ's pick first
    (no pick: those level in the order opened, `candidates.options`), then Stop; at Full auto
    KOLONİ's pick alone where `candidates.silent` (its word, no card), else the card, which the
    Orchestrator answers (kind "card"). None: none passed, and the step goes on
    (`state["picked"]` set: the work kept, or `NO_PICK` to a next round)."""
    here = [e["agent"] for e in recipe_run.at_work(state) if e["step"] == step.id]
    # (built again: no card only where this build says so, `_unbeaten`)
    runner.__dict__.setdefault("_pick_unbeaten", set()).discard(run_id)
    # (One name an agent for the whole row - an Evolve's rounds too: a stand-in is numbered
    # across them, kept on the row, so "candidate 2" is never two agents.)
    shown = state.setdefault("shown", {})
    for agent in here:
        if agent not in shown:
            shown[agent] = candidates.shown_name(runner._name_of(agent), len(shown), (NOTHING_IN,))
    names = {agent: shown[agent] for agent in here}
    # (The gate and the order read each one's measure alone - never the Judge's score
    # (`candidates_judged.score`): no pick goes on with no card by it but on the Judge's terms.)
    own = {a: judged.base_of(state, a) for a in here}
    cands = [
        candidates.Candidate(
            names[a],
            bool((e := recipe_run.entry_of(state, a)) and e["ok"]),
            own[a].get("score"),
            own[a].get("evidence"),
        )
        for a in here
    ]
    moved = _recipe_moved(runner, run_id, here)
    scoring, flagless, level = _whom(state, here, cands, moved)
    # (The step's start, kept while its first round is at its card - measured or the Judge's: its
    # letters, and the start a later round's test files are old against.)
    judged.remember(runner, run_id, state, here)
    verdict = _counted(runner, run_id, state, [here[at] for at in level])
    if level and verdict is None:  # (before anything is kept for the card: it is built again)
        lines = [(here[at], candidates.said(cands[at].evidence)) for at in level]
        runner.__dict__.setdefault("_judge_due", {})[judged.due_key(run_id, state)] = (
            judged.round_key(state),
            lines,
            full,
        )
        return "", [JUDGE_DUE]
    if scoring:  # (the Judge's scores on the row - or none, again at each build)
        judged.score(state, here, verdict, bool(flagless))
    top = state.get("kept_best", {}).get(state["at"])
    held = {names[a]: state.get("scores", {}).get(a) or {} for a in here}
    scores = {name: one.get("score") for name, one in held.items()}
    why = {name: one.get("why") for name, one in held.items()}
    models = {name: one.get("model") for name, one in held.items()}
    evidence = {name: one.get("evidence") for name, one in held.items()}
    ranks, because = judged.ranks(verdict, here, level)
    cands = candidates_review.marked(state, here, cands)  # (a HOLD before the pick: a demotion)
    chosen = candidates.pick(cands, ranks, because)
    # (The Judge's words after KOLONİ's pick: its own sentence, quoted - or why it was not had.)
    words = judged.said(verdict, dict(zip(here, (one.name for one in cands), strict=True)))
    words = words if not words or words.endswith('"') else words.rstrip(".") + "."
    unopened = [_unopened(one, users) for one in state.get("unopened", {}).get(step.id, [])]
    if recipe_run.all_candidates(state, step):
        unopened = []  # (refused before the step filled, then asked again: no candidate lost)
    round_no = state["rounds"].get(state["at"], 0) + 1
    # (For `_pick`: the scores and why each has none, by name - KOLONİ's round note -, the round,
    # the recipe, the work kept a pick has to beat, each one's model and score row (`beats`), and
    # those not opened.)
    runner._round_scores[run_id] = (
        scores,
        why,
        round_no,
        state["recipe"],
        top,
        models,
        held,
        unopened,
    )
    lines = [*unopened, *candidates.outs(cands)]
    by = {name: one.get("by") for name, one in held.items()}
    read = {name: one.get("readings") for name, one in held.items()}
    text = PICK_CARD.format(
        team=team,
        step=step.name,
        table=evolve.table(
            scores, why, models, evidence, by, candidates.listed(cands, ranks, chosen), read
        )
        + "".join(f". {one.rstrip('.')}" for one in lines),
        pick=f"{chosen[1]}. {words + ' ' if words else ''}" if chosen else NONE_PASSED,
    )
    text += _kept_said(top, held, scoring)
    # (No score to go round on: the Judge's to give that it did not give; else, with none to give
    # it - none passed with no flag -, no measure command.)
    if judged.kept_measured(state, here):  # (its last round: as the card says)
        state["unscored"] = state["at"]
    unmeasured = (
        state.get("unscored") == state["at"]
        if scoring and flagless
        else recipe_run.NO_MEASURE in (own[a].get("why") for a in here)
    )
    text += _rounds_said(state, cands, scoring, unmeasured, top)
    if moved:  # (never with no card: what changed it is no candidate's the pick vouches for)
        text += " " + RECIPE_MOVED.format(files=_files(moved))
    if chosen is None:
        return _none_passed(runner, run_id, state, cands, here, text, full, unmeasured, step.name)
    _pending(runner).pop(run_id, None)
    # (Every one that finished: a word is taken only where it is an option, and `_pick` drops the
    # others' copies - one out of the pick too.)
    runner._pick_names[run_id] = {
        one.name: a for a, one in zip(here, cands, strict=True) if one.finished
    }
    won, agent = cands[chosen[0]].name, here[chosen[0]]
    if not moved and _unbeaten(scoring, top, cands, held):  # (no card at any level: `no_card`)
        _pending(runner)[run_id] = (won, step.name, chosen[1], None, True)
        runner.__dict__.setdefault("_pick_unbeaten", set()).add(run_id)
        return text, [won]
    # (The Judge's two orders, where its word made the pick: `candidates_judged.alone`.)
    alone = judged.alone(verdict, agent, bool(because) and because in chosen[1])
    # (The Reviewer's one requirement: its candidate looked at and MERGE, or "No review: …".)
    cleared = candidates_review.cleared(runner, run_id, state, step, agent)
    if full and not moved and (alone or candidates.silent(cands, chosen[0])) and cleared:
        # (Its Checked row is written once `_pick` said whether it went on: `picked_row`.)
        decided = (agent, verdict["why"], verdict["model"]) if alone and verdict else None
        _pending(runner)[run_id] = (won, step.name, chosen[1], decided, False)
        return text, [won]
    return text, [*candidates.options(cands, ranks, chosen), "Stop"]


def _unbeaten(
    scoring: bool, top: dict | None, cands: list[candidates.Candidate], held: dict[str, dict]
) -> bool:
    """Whether a round the Judge scored cannot change the work kept: every candidate that passed
    the gate has the Judge's score and none beats it (`candidates.beats`) - "which goes on?" would
    change nothing (Q9). One with no score of the Judge's (flagged, not read) is still the card's:
    a pick of it keeps its copy for the user; so is a work kept not read again in this round's
    request (not shown whole): nothing was set against it, "no one beat 70" beside a 95 of another
    request would say what was not compared."""
    passed = [one.name for one in cands if candidates.gate(one) is None]
    rows = [held.get(name) or {} for name in passed]
    return (
        scoring
        and top is not None
        and bool(rows)
        and all(row.get("by") == recipe_run.JUDGE for row in rows)
        and bool(top.get("readings"))
        and top.get("asked") in {row.get("asked") for row in rows}
        and not any(candidates.beats(row, top) for row in rows)
    )


def unbeaten(runner: "AgentRunner", run_id: str) -> bool:
    """Whether the turn's pick card, as `card` last built it, asks nothing (`_unbeaten`): KOLONİ's
    word at every level - its row and the work kept's note as any pick that did not beat it."""
    return run_id in runner.__dict__.get("_pick_unbeaten", set())


def no_card(runner: "AgentRunner", run_id: str, full: bool, options: list[str]) -> bool:
    """Whether a row's card of one option is KOLONİ's word, asked of nobody (`_step_over`): at Full
    auto (but a plans' pick only the user makes: `candidates_plans.users_only`), and at every level
    where no candidate of a Judge-scored round beat the work kept (`unbeaten`) - read once, and
    only for that pick's own card (its one option the pick: `_pending`)."""
    from app.agent import candidates_plans  # (it reads this module)

    marks = runner.__dict__.setdefault("_pick_unbeaten", set())
    took = run_id in marks
    marks.discard(run_id)  # (read here: never a later card's, should `_pick` raise)
    pick = (_pending(runner).get(run_id) or ("",))[0]
    return len(options) == 1 and (
        full and not candidates_plans.users_only(runner, run_id) or took and options == [pick]
    )


def _counted(runner: "AgentRunner", run_id: str, state: dict, agents: list[str]) -> dict | None:
    """The verdict the card counts (`candidates_judged.fresh` of the one kept for these level
    candidates); one let go is kept so on the row, as the canvas says it (`on_canvas`)."""
    stored = judged.kept(state, agents)
    verdict = judged.fresh(runner, run_id, stored)
    if stored is not None and verdict is not stored:  # (let go: so it stays, as the canvas says)
        state["judged"][judged.round_key(state)] = verdict
    return verdict


def _whom(
    state: dict, here: list[str], cands: list[candidates.Candidate], moved: list[str]
) -> tuple[bool, list[int], list[int]]:
    """Whom the Judge is shown (`candidates_judged`), by position: where it scores the round
    (`by_judge`), each flagless one that passed - one alone too -; else those level before its
    rule (`candidates.tied`), unless their score cannot beat the work kept. None where the
    recipe's copy moved. With whether it scores the round, and the flagless that passed."""
    scoring = judged.by_judge(state, here)
    flagless = [at for at in candidates.order(cands) if candidates.flagless(cands[at])]
    level = [] if moved else flagless if scoring else candidates.tied(cands)
    top = state.get("kept_best", {}).get(state["at"])
    if level and not scoring and top and not candidates.beats(cands[level[0]].score, top):
        level = []  # (a measured round whose tie cannot beat the work kept: nothing to ask)
    return scoring, flagless, level


def _rounds_said(
    state: dict,
    cands: list[candidates.Candidate],
    scoring: bool,
    unmeasured: bool,
    top: dict | None,
) -> str:
    """What the card of an Evolve round says where the round has no score: where the Judge scores
    it (`scoring`) and every candidate that passed the gate has a flag, that (`ALL_FLAGGED`); else,
    with no score to go round on (`unmeasured`), `recipe_run.one_round`'s sentence - each saying
    "one round only" or "no more rounds" only where none will run: the step's own decision,
    `_again`. "" for neither (not an Evolve)."""
    if not recipe_run.goes_round(state):
        return ""
    again = _again(state, top)
    passed = [one for one in cands if candidates.gate(one) is None]
    if scoring and passed and all(one.evidence and one.evidence["flags"] for one in passed):
        said = ALL_FLAGGED.format(then=FLAGGED_ON if again else FLAGGED_LAST)
        state["flagged"] = {} if again else {state["at"]: said}  # (`recipe_run.advance` says it)
        return f" {said}"
    state.pop("flagged", None)
    return f" {recipe_run.one_round(top)}" if unmeasured and not again else ""


def _again(state: dict, top: dict | None) -> bool:
    """Whether a next round runs after a round with no score: nothing of it beats the work kept
    (`top`; `candidates.beats`), so the pick leaves that work picked and one more round without
    better (`candidates.keep`) - `recipe_run.goes_again` of the row so left, as `advance` reads it
    and the round's note asks it (`CandidatesMixin._pick`). No work kept: the pick has no score,
    and no round follows it."""
    if top is None:
        return False
    ahead = {**state, "flat": dict(state.get("flat", {}))}
    candidates.no_better(ahead)
    return recipe_run.goes_again(ahead, recipe_run.standing(state, top["agent"]))


def _kept_said(top: dict | None, held: dict[str, dict], scoring: bool) -> str:
    """What the card says of the work kept (`BEST_SO_FAR`: a pick that does not beat it is not
    taken; `KINDS_APART` where its score and the round's are of two kinds - kept on the Judge's
    in a measured round, on a measure's in a round with none -: it stays) and of the Judge's
    scores where they are the round's; "" for neither."""
    said = ""
    if top is not None:
        score = recipe_run.number(top["score"], top.get("by"))
        judge = top.get("by") == recipe_run.JUDGE
        measured = top["score"] is not None and not judge
        unmeasured = all(one.get("why") == recipe_run.NO_MEASURE for one in held.values())
        apart = not scoring and (judge or measured and unmeasured)
        again = _read_again(top, held) if scoring and judge else ""
        shown = KINDS_APART if apart else READ_AGAIN if again else BEST_SO_FAR
        said += " " + shown.format(score=score, name=top["name"], again=again)
    if readings := next((one["readings"] for one in held.values() if "readings" in one), None):
        said += " " + (JUDGE_TWICE if len(readings) == 2 else JUDGE_ONCE)
    return said


def _read_again(top: dict, held: dict[str, dict]) -> str:
    """The work kept's readings in this round's request ("84 · 86"), where the Judge read it again
    beside the round and they are not the score it was kept with; "" else."""
    readings = top.get("readings") or []
    asked = {one.get("asked") for one in held.values()} - {None}
    if top.get("asked") not in asked or not readings or set(readings) == {top["score"]}:
        return ""
    return evolve.readings_said(readings)


def _none_passed(
    runner: "AgentRunner",
    run_id: str,
    state: dict,
    cands: list[candidates.Candidate],
    here: list[str],
    text: str,
    full: bool,
    unmeasured: bool,
    step: str,
) -> tuple[str, list[str]] | None:
    """None passed the gate: the work kept from a round before goes on, or a next round starts
    from the recipe's copy as it is (no card at any level; the round's copies go: `settle`); else
    a card: nothing is taken in blind - `NOTHING_IN` (KOLONİ's word at Full auto, no card),
    or Stop (`hold`)."""
    top = state.get("kept_best", {}).get(state["at"])
    outs = "; ".join(candidates.outs(cands))
    # (One that broke before its end keeps its copy for the user, as a pick always left it.)
    done = [a for a, one in zip(here, cands, strict=True) if one.finished]
    if top is not None or (not unmeasured and recipe_run.goes_again(state, {})):
        state["picked"] = top["agent"] if top else NO_PICK
        if top is not None:
            candidates.no_better(state)  # (nothing beat it: `recipe_run.FLAT_ROUNDS`)
        state.pop("unopened", None)  # (said: the next round's are its own)
        n, recipe = state["rounds"].get(state["at"], 0) + 1, state["recipe"]
        note = ROUND_NOTE.format(head=evolve.ROUND_RESULT, n=n, recipe=recipe, outs=outs)
        _settling(runner)[run_id] = (done, None, ROUND_ON.format(outs=outs), "" if top else note)
        return None
    runner._pick_names[run_id] = {}
    kept = candidates.fewest(cands)
    agent = None if kept is None else here[kept]
    named = "" if kept is None else HELD_ONE.format(name=cands[kept].name)
    said = HELD.format(outs=outs, held=named)
    said += HELD_STOPPED if len(done) < len(here) else ""
    row = CHECKED_HELD.format(step=step, held=said) if full else ""
    runner.__dict__.setdefault("_pick_holding", {})[run_id] = (done, agent, said, row)
    return text, [NOTHING_IN] if full else [NOTHING_IN, "Stop"]


def settle(runner: "AgentRunner", child: "Ctx") -> str:
    """What `card` left for once its row is saved (`_on_row`): the round's copies dropped, the one
    held kept for the user (`_set_aside`), a round's note for the next round's candidates where
    one starts unpicked; what its opener is told ("" where nothing was left)."""
    drop, _hold, said, note = _settling(runner).pop(child.run_id, ([], None, "", ""))
    if not said:
        return ""
    runner._round_scores.pop(child.run_id, None)  # (no `_pick` reads it)
    for one in drop:
        runner._seeded.pop(one, None)
        runner._drop_copy(one)
    if note:
        with contextlib.suppress(ToolError):  # (a full notebook: the round goes on)
            runner._write_note(child.run_id, child.cid, None, note, koloni=True)
    return f" {said}"


async def hold(runner: "AgentRunner", child: "Ctx", word: str | None) -> str:
    """The word at a card where none passed (`_pick_taken`): at `NOTHING_IN` nothing goes in - the
    row stops, the one with the fewest new failures is held for the user (`_set_aside`) and the
    others' copies go; what its opener is told ("" at any other word: Stop keeps them all, as
    a stopped pick always did)."""
    held = runner.__dict__.get("_pick_holding", {}).pop(child.run_id, ([], None, "", ""))
    here, agent, said, row = held
    if word != NOTHING_IN or not said:
        return ""
    if row:  # (KOLONİ's word, no card: said in the turn's Checked section)
        _checked(runner, child.run_id, row)

    def stopped(_row, _team, _lead, state: dict) -> bool:
        if recipe_run.entry_of(state, child.agent_id) is None:
            return False
        state["status"], state["why"] = recipe_run.STOPPED, said
        return True

    runner._change_rows(child.cid, child.run_id, stopped)
    runner._round_scores.pop(child.run_id, None)  # (no `_pick` reads it)
    if agent is not None:
        runner._seeded.pop(agent, None)
        runner._set_aside(agent, said, await runner._look_aside(agent))  # (its walk: a thread)
    for one in here:
        if one != agent:
            runner._seeded.pop(one, None)
            runner._drop_copy(one)
    return f"\n\n{said}."


def _recipe_moved(runner: "AgentRunner", run_id: str, here: list[str]) -> list[str]:
    """The files of the recipe's copy that changed since any of `here` was seeded from it
    (`_seeded`) in a way KOLONİ has no record of: the pick is then the card's (`card`), and a
    failure is not checked against a start made of that copy (`CandidatesMixin._at_start`).
    A path is on record - not moved - where the turn's last change of it on record
    (`FileChange`, by its time) is by an agent that is no candidate of the turn nor a helper of
    one (`candidates_apart.candidate_of`: another branch's agent, the Orchestrator, another team)
    and the file holds what that change wrote (its `after_sha`, or gone where it deleted it). A
    candidate's own code writing there is on no record (its tools write its own copy); one of
    its records there, or a recorded file altered again off the record, still counts as moved.
    The file is not taken out: what the card's answer brings in is as before.
    shortcut: a candidate's code runs as the user does, so it could reach KOLONİ's own database
    file and forge a record - as it could another candidate's copy - until candidates run kept
    apart. shortcut: the copy is walked once a seed, where it is called (`card`: on the event
    loop, as `_work_digest` does; `_at_start`: in a thread)."""
    recipe = runner._copies.get(runner._recipe_copy.get(run_id, ""))
    seeds = [runner._seeded[agent][1] for agent in here if agent in runner._seeded]
    if recipe is None or not seeds:
        return []
    moved = sorted({path for seed in seeds for path in recipe.moved_since(seed)})
    if not moved:
        return []
    with runner._factory() as session:
        run = session.get(Run, run_id)
        groups, parents = (
            runner._candidates_of_turn(session, run.conversation_id, run_id) if run else ([], {})
        )
        last = {
            path: (agent, sha)
            for path, agent, sha in session.execute(
                select(FileChange.path, FileChange.agent_id, FileChange.after_sha)
                .where(FileChange.run_id == run_id, FileChange.path.in_(moved))
                .order_by(FileChange.created_at, literal_column("file_changes.rowid"))
            ).tuples()
        }
    held = set(here).union(*groups)
    parents = parents or {}

    def on_record(path: str) -> bool:
        found = last.get(path)
        if found is None or candidates_apart.candidate_of(found[0], held, parents) is not None:
            return False
        place = recipe.here(path)
        now = copies.digest(place) if place is not None else None
        return now == found[1] or (now is None and found[1] == DELETED_SHA)

    return [path for path in moved if not on_record(path)]


def _files(paths: list[str]) -> str:
    """Changed files as the card says them: plain ones (`PLAIN_NAME`) as they are, a few, then how
    many more."""
    said = [
        path if candidates.PLAIN_NAME.fullmatch(path) else candidates.HELD_BACK
        for path in paths[:FILES_SAID]
    ]
    more = len(paths) - FILES_SAID
    return ", ".join(said) + (f" and {more} more" if more > 0 else "")


def _pending(runner: "AgentRunner") -> dict[str, tuple[str, str, str, tuple | None, bool]]:
    """A pick KOLONİ made with no card, by turn: its word, its step, its sentence, - where the
    Judge's two orders made it - the candidate, the Judge's sentence and model, and whether no
    candidate beat the work kept (`_unbeaten`); its Checked row is written once `_pick` said
    whether it went on (`picked_row`)."""
    return runner.__dict__.setdefault("_pick_pending", {})


def picked_row(
    runner: "AgentRunner", child: "Ctx", word: str | None, left: str, ids: list[str]
) -> None:
    """The Checked row of KOLONİ's pick with no card, once `_pick` said what came of it (`left`):
    where it did not beat the work kept from a round before, the row says that, in the words the
    tool result says it (`KEPT_WORK`). A pick on the Judge's word is kept for Decided for you
    too (`candidates_judged.note`). Whose word it was is kept for `heard` (`ids`: the card's
    question; none, no card was asked)."""
    found = _pending(runner).pop(child.run_id, None)
    mine = found if found is not None and found[0] == word else None
    whose = (KOLONI if mine[3] is None else recipe_run.JUDGE) if mine else _answered(runner, ids)
    runner.__dict__.setdefault("_pick_by", {})[(child.run_id, child.agent_id)] = whose
    if mine is None:
        return
    _won, step, pick, decided, unbeaten_ = mine
    kept = CHECKED_UNBEATEN if unbeaten_ else CHECKED_KEPT
    row = (
        kept.format(step=step, kept=left.strip())
        if left.startswith(KEPT_HEAD)
        else CHECKED_PICK.format(step=step, pick=pick)
    )
    _checked(runner, child.run_id, row)
    if decided and not left.startswith(KEPT_HEAD):  # (only a pick the Judge's word made)
        judged.note(runner, child.run_id, decided, row)


def heard(
    runner: "AgentRunner", child: "Ctx", state: dict, word: str | None, options: list
) -> bool:
    """The word at a row's card taken into its state (`_word_heard`) where it is one of a pick's
    names (`_pick_taken` kept them): the work kept goes on (`candidates.keep`). Whether nothing
    more is heard of it - that, or the row is not running."""
    picks = runner.__dict__.get("_picks_heard", {}).pop(child.agent_id, {})
    whose = runner.__dict__.get("_pick_by", {}).pop((child.run_id, child.agent_id), USER)
    if state["status"] != recipe_run.RUNNING:
        return True
    if word is not None and word in picks and word in options:
        candidates.keep(state, picks[word], word)
        # (On record for the canvas: `advance` lets `picked` go.)
        made = {"agent": picks[word], "by": whose, "goes_on": state["picked"]}
        state.setdefault("pick_rounds", []).append(made)
        return True
    return False


def _answered(runner: "AgentRunner", ids: list[str]) -> str:
    """Whose word a pick's card had (`AgentRunner._who_answered`): the Orchestrator's, for the
    user, or the user's; no card asked, KOLONİ's."""
    if not ids:
        return KOLONI
    with runner._factory() as session:
        by_lead = session.get_one(Question, ids[0]).lead_why is not None
    return ORCHESTRATOR if by_lead else USER


def on_canvas(state: dict) -> list[dict]:
    """Where the Judge was due at a pick of this row (`state["judged"]`), as the canvas draws it
    (`ChatTeamState.judge_rounds`): whom it read - the work kept too, read again beside an Evolve
    round's - by their names, whether it was asked, its model, each reading's scores as KOLONİ
    kept them, and KOLONİ's line where they did not count. The verdict the card counted: one let go
    at the card (`fresh`) is kept so there (`card`); the work kept not shown whole has no score of
    this request, and the card's line for it (`KEPT_UNSEEN`). Never its words, nor what it read."""
    names = state.get("shown", {})
    said = []
    for verdict in state.get("judged", {}).values():
        read = verdict.get("read") or {}
        scores = read.get("scores") or {}
        kept = read.get("kept") if read.get("kept") in scores else None
        who = [*verdict["who"], *([kept] if kept else [])]
        unseen = kept in verdict.get("partial", ())
        scores = {a: n for a, n in scores.items() if not (unseen and a == kept)}
        count = len(next(iter(scores.values()), []))
        line = (
            ". ".join(
                [
                    *([verdict["line"]] if verdict.get("line") else []),
                    *([judged.KEPT_UNSEEN] if unseen else []),
                ]
            )
            or None
        )
        said.append(
            {
                "read": who,
                "kept": kept,
                "names": {one: names[one] for one in who if one in names},
                "asked": not (line or "").startswith(judged.NOT_ASKED.split("{")[0]),
                "model": verdict.get("model") or None,
                "readings": [{a: n[at] for a, n in scores.items()} for at in range(count)]
                if scores
                else verdict.get("scores") or [],
                "line": line,
            }
        )
    return said


def _checked(runner: "AgentRunner", run_id: str, text: str) -> None:
    """A row for the turn's Checked section, kept for the run until it is said (`checked_rows`)."""
    runner.__dict__.setdefault("_pick_checked", {}).setdefault(run_id, []).append(
        proof.row("candidates", "note", text)
    )


def checked_rows(runner: "AgentRunner", run_id: str, drop: bool = False) -> list[Row]:
    """The rows `card` and `hold` kept for the turn's Checked section: read each time the section
    is written (`_say_checked`, again where it is written again), let go with the turn (`drop`:
    `_forget_turn`) - and with it whose word a pick was (`picked_row`), where none was heard."""
    held = runner.__dict__.get("_pick_checked", {})
    if drop:
        whose = runner.__dict__.get("_pick_by", {})
        for key in [key for key in whose if key[0] == run_id]:
            del whose[key]
    return held.pop(run_id, []) if drop else list(held.get(run_id, []))
