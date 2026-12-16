"""The pick of a step's candidates (`CandidatesMixin._pick_card`), with no card at any level, as a
session that tried a job several ways reads the results and the numbers and picks: of those that
pass KOLONİ's gate (`candidates.gate`: finished, changed something, no new failures against the
start), the one alone goes on; else the measured fact - the one whose score is the highest, its
own and with no flag; else (no score, a tie, the top one flagged) the Judge reads them once
(`candidates_judged`), shown each one's flags as facts, and the one it scores highest goes on; the
Judge not had or level, KOLONİ's order picks (`candidates.pick`). KOLONİ's line of it - "KOLONİ's
pick: … because …" - is told its opener (the lead) in the step's tool result, with the round's
scores; a pick on the Judge's word is kept for Decided for you too. Where none passes, the step
goes on unpicked to a next round or the work kept (`settle`), else nothing goes in (`hold`). A
candidate no pick took in keeps its copy on disk, where it is said (`left`). Every name in these
sentences is `candidates.shown_name`."""

import contextlib
from typing import TYPE_CHECKING

from sqlalchemy import literal_column, select

from app.agent import candidates_judged as judged
from app.db.models import FileChange, Run
from app.shapes.schemas import RecipeGraph, RecipeStep, WhoCandidates
from app.teams import candidates, candidates_apart, evolve, recipe_run
from app.toolbox.tools import ToolError
from app.workspace import copies
from app.workspace.changes import DELETED_SHA

if TYPE_CHECKING:
    from app.agent import AgentRunner
    from app.agent.ctx import Ctx

# KOLONİ's line of a step's pick, told its opener (the tool result): the round's scores, the pick.
PICK_LINE = "{team}: {step}: {table}. {pick}"
JUDGE_DUE = "(the Judge first)"  # (the pick's one word while the Judge is due: `_step_over`)
# The best is kept - a later round's pick goes on only where it beats it.
BEST_SO_FAR = "Best so far: {score}, {name}'s work - it stays unless the one picked scores higher."
NONE_PASSED = "None of them passed KOLONİ's gate, and none is taken in blind. "
# Where only the size or the order opened tells them apart, and no Judge's word counted.
FIRST_IN_ORDER = (
    "KOLONİ's pick: {name}, the first in its order - neither a score nor the tests tell them apart"
)
# `state["picked"]` where the step goes on with none of the round picked (`advance` reads it).
NO_PICK = "(none passed)"
# KOLONİ's word where none passed and nothing is left to go on with: nothing goes in (`hold`).
NOTHING_IN = "Take nothing in"
ROUND_ON = (
    "None of the round passed KOLONİ's gate ({outs}), and the work goes on as the lead's worktree "
    "holds it."
)
ROUND_NOTE = (
    "{head}{n} of {recipe}: none passed KOLONİ's gate ({outs}); the next round starts from the "
    "work as the lead's worktree holds it."
)
HELD = "None passed KOLONİ's gate ({outs}): nothing of theirs went into the work"
# A candidate's copy no pick took in: left on disk (`CandidatesMixin._leave_copy`), said where.
LEFT = " {name}'s copy stays at {path}: nothing takes it in."
# The picked one's copy where its lead works in the project itself, git holding no branch for it
# (K3b-1): left as the others are, never written in - a write there could not be taken back.
NO_GIT_TAKES_NONE = (
    "A project without a git branch takes no candidate's work in by itself: copy what you want "
    "from the picked one's folder by hand."
)
# The lead's worktree changed while the round's candidates worked (`_recipe_moved`): a fact said.
RECIPE_MOVED = (
    "The lead's worktree changed while the candidates worked ({files}): not KOLONİ's, nor the "
    "picked candidate's."
)
FILES_SAID = 3
# The Judge's first whose work changed after it read it (`candidates_judged.fresh`): no reader of
# its work as it is now - out of the pick, by KOLONİ's order too.
CHANGED_OUT = "{name}'s work changed after the Judge read it: it is out of the pick"
# Whose word a pick was (`ChatTeamState.pick_rounds`): KOLONİ's by a measured fact or its next
# rule, or the Judge's (`recipe_run.JUDGE`).
KOLONI = "koloni"
# What a step of candidates can cost at most, in KOLONİ's words (`cost`): the recipe's numbers,
# each time the recipe comes to it - Ask for changes and a fix round open them again.
COST = (
    "At most, each time the recipe comes to it: {agents} agent runs ({most} candidates × {rounds} "
    "round{s}), {rounds} Judge request{s} and each test command runs up to {tests} times: once for "
    "each candidate and once on the starting code, every round."
)


def cost(step: RecipeStep, graph: RecipeGraph) -> str:
    """`COST` of a step of candidates, from the drawing (`recipe_run.rounds_of`); "" for any other
    step."""
    if not isinstance(step.who, WhoCandidates):
        return ""
    rounds, most = recipe_run.rounds_of(step, graph), step.who.most
    return COST.format(
        agents=most * rounds,
        most=most,
        rounds=rounds,
        s="" if rounds == 1 else "s",
        tests=(most + 1) * rounds,
    )


def _unopened(line: str, users: tuple[str, ...]) -> str:
    """A refused candidate's line as the record says it: one written for the user (`users`: how
    such a reason starts) as it is, any other "Coder 3 was not opened" - no inner refusal."""
    name, _, why = line.partition(" was not opened: ")
    name = " ".join(name.split())
    name = name if candidates.shown_name(name, 0, (NOTHING_IN,)) == name else "a candidate"
    return f"{name} was not opened" + (f": {why}" if why.startswith(users) else "")


def _settling(runner: "AgentRunner") -> dict[str, tuple[dict[str, str], str, str]]:
    """What `settle` does once the row is saved, by turn: the copies left (by agent, its name),
    what is said, and a round's note ("": none)."""
    return runner.__dict__.setdefault("_pick_settling", {})


def _for_judge(cands: list[candidates.Candidate], passed: list[int]) -> list[int]:
    """Whom the Judge reads, by position: none where one passed alone, or where one score - its
    own, the highest - with no flag decides; else those level at the highest score, or every one
    that passed (none scored, or the top one flagged)."""
    if len(passed) < 2:
        return []
    scored = [score for at in passed if (score := cands[at].score) is not None]
    top = max(scored, default=None)
    first = [at for at in passed if top is not None and cands[at].score == top]
    if len(first) == 1 and candidates.flagless(cands[first[0]]):
        return []
    return first if len(first) > 1 else passed


def _chosen(
    cands: list[candidates.Candidate], passed: list[int], verdict: dict | None
) -> tuple[int, str] | None:
    """The pick - its position - and KOLONİ's line of it (`candidates.PICKED`): the Judge's first
    where it was counted (`verdict`), else KOLONİ's order's first (`candidates.pick`, the order
    the chat's candidates are told: one alone, the score, tests that passed, no flag, the smaller
    change, the first opened). None: none passed."""
    if verdict and verdict["first"] is not None:
        at = verdict["at"]
        return at, candidates.PICKED.format(name=cands[at].name, because=judged.because(verdict))
    chosen = candidates.pick([cands[at] for at in passed]) if passed else None
    if chosen is None:
        return None
    at = passed[chosen[0]]  # (of those that passed: one let go after the Judge read it is not)
    if chosen[1] == candidates.NO_PICK_SAID:
        return at, FIRST_IN_ORDER.format(name=cands[at].name)
    return at, chosen[1]


def card(
    runner: "AgentRunner",
    run_id: str,
    team: str,
    step: RecipeStep,
    state: dict,
    users: tuple[str, ...],
) -> tuple[str, list[str]] | None:
    """`_pick_card`: KOLONİ's line of the pick, and its one word - the candidate picked, or
    `NOTHING_IN` where none passed and nothing is left to go on with; `JUDGE_DUE` while the Judge
    is due (`_judge_now`, then built again). None: none passed, and the step goes on
    (`state["picked"]` set: the work kept, or `NO_PICK` to a next round)."""
    here = [e["agent"] for e in recipe_run.at_work(state) if e["step"] == step.id]
    # (One name an agent for the whole row - an Evolve's rounds too: a stand-in is numbered
    # across them, kept on the row, so "candidate 2" is never two agents.)
    shown = state.setdefault("shown", {})
    for agent in here:
        if agent not in shown:
            shown[agent] = candidates.shown_name(runner._name_of(agent), len(shown), (NOTHING_IN,))
    names = {agent: shown[agent] for agent in here}
    rows = {a: judged.base_of(state, a) for a in here}
    cands = [
        candidates.Candidate(
            names[a],
            bool((e := recipe_run.entry_of(state, a)) and e["ok"]),
            rows[a].get("score"),
            rows[a].get("evidence"),
        )
        for a in here
    ]
    # (The step's start, kept while its first round is at its pick: the start a later round's
    # test files are old against.)
    judged.remember(runner, run_id, state, here)
    passed = [at for at, one in enumerate(cands) if candidates.gate(one) is None]
    asked = _for_judge(cands, passed)
    verdict = _counted(runner, state, [here[at] for at in asked]) if asked else None
    if asked and verdict is None:
        lines = [(here[at], candidates.said(cands[at].evidence)) for at in asked]
        due = runner.__dict__.setdefault("_judge_due", {})
        due[judged.due_key(run_id, state)] = (judged.round_key(state), lines)
        return "", [JUDGE_DUE]
    if verdict and verdict["first"] is not None:
        verdict = {**verdict, "at": here.index(verdict["first"])}
    changed = [here.index(one) for one in [(verdict or {}).get("changed")] if one in here]
    passed = [at for at in passed if at not in changed]
    top = state.get("kept_best", {}).get(state["at"])
    held = {names[a]: rows[a] for a in here}
    scores = {name: one.get("score") for name, one in held.items()}
    why = {name: one.get("why") for name, one in held.items()}
    models = {name: one.get("model") for name, one in held.items()}
    unopened = [_unopened(one, users) for one in state.get("unopened", {}).get(step.id, [])]
    if recipe_run.all_candidates(state, step):
        unopened = []  # (refused before the step filled, then asked again: no candidate lost)
    # (For `_pick`: the scores and why each has none, by name, the round, the recipe, the work
    # kept a pick has to beat, each one's model and score row (`beats`), and those not opened.)
    runner._round_scores[run_id] = (
        scores,
        why,
        state["rounds"].get(state["at"], 0) + 1,
        state["recipe"],
        top,
        models,
        held,
        unopened,
    )
    chosen = _chosen(cands, passed, verdict)
    words = judged.said(verdict, names)
    evidence = {name: one.get("evidence") for name, one in held.items()}
    text = PICK_LINE.format(
        team=team,
        step=step.name,
        table=evolve.table(scores, why, models, evidence)
        + "".join(
            f". {one.rstrip('.')}"
            for one in [
                *unopened,
                *candidates.outs(cands),
                *(CHANGED_OUT.format(name=cands[at].name) for at in changed),
            ]
        ),
        pick=f"{chosen[1]}." if chosen else NONE_PASSED,
    )
    text += f" {words.rstrip('.')}." if words else ""
    if top is not None:
        score = recipe_run.number(top["score"], top.get("by"))
        text += " " + BEST_SO_FAR.format(score=score, name=top["name"])
    # (No score to go round on - no measure command: an Evolve's one round, as is said.)
    unmeasured = all(one.get("why") == recipe_run.NO_MEASURE for one in rows.values())
    if unmeasured and recipe_run.goes_round(state):
        state["unscored"] = state["at"]
        text += f" {recipe_run.ONE_ROUND}"
    if moved := _recipe_moved(runner, run_id, here):
        text += " " + RECIPE_MOVED.format(files=_files(moved))
    if chosen is None:
        return _none_passed(runner, run_id, state, cands, here, text, unmeasured)
    # (Every one that finished: `_pick` leaves the others' copies on disk.)
    runner._pick_names[run_id] = {
        one.name: a for a, one in zip(here, cands, strict=True) if one.finished
    }
    won, agent = cands[chosen[0]].name, here[chosen[0]]
    on_word = verdict is not None and verdict.get("first") == agent
    decided = (agent, verdict["why"], verdict["model"]) if on_word and verdict else None
    # (The pick's own record - the canvas, Decided for you - says too what the Judge was not shown.)
    line = ". ".join([chosen[1], *judged.facts(verdict if on_word else None, names)])
    _pending(runner)[run_id] = (won, line, decided)
    return text, [won]


def no_card(runner: "AgentRunner", run_id: str, full: bool, options: list[str]) -> bool:
    """Whether a row's card of one option is KOLONİ's word, asked of nobody (`_step_over`): a
    pick's, at every level (`card` kept its names), and any at Full auto."""
    return len(options) == 1 and (full or run_id in runner._pick_names)


def _counted(runner: "AgentRunner", state: dict, agents: list[str]) -> dict | None:
    """The verdict the pick counts (`candidates_judged.fresh` of the one kept for these
    candidates); one let go is kept so on the row, as the canvas says it (`on_canvas`)."""
    stored = judged.kept(state, agents)
    verdict = judged.fresh(runner, stored)
    if stored is not None and verdict is not stored:  # (let go: so it stays, as the canvas says)
        state["judged"][judged.round_key(state)] = verdict
    return verdict


def _none_passed(
    runner: "AgentRunner",
    run_id: str,
    state: dict,
    cands: list[candidates.Candidate],
    here: list[str],
    text: str,
    unmeasured: bool,
) -> tuple[str, list[str]] | None:
    """None passed the gate: the work kept from a round before goes on, or a next round starts
    from the lead's worktree as it is (`settle`); else nothing goes in - KOLONİ's word
    (`NOTHING_IN`, `hold`). The copies of those that finished stay on disk either way."""
    top = state.get("kept_best", {}).get(state["at"])
    outs = "; ".join(candidates.outs(cands))
    done = {a: one.name for a, one in zip(here, cands, strict=True) if one.finished}
    if top is not None or (not unmeasured and recipe_run.goes_again(state, {})):
        state["picked"] = top["agent"] if top else NO_PICK
        state.pop("unopened", None)  # (said: the next round's are its own)
        n, recipe = state["rounds"].get(state["at"], 0) + 1, state["recipe"]
        note = ROUND_NOTE.format(head=evolve.ROUND_RESULT, n=n, recipe=recipe, outs=outs)
        _settling(runner)[run_id] = (done, ROUND_ON.format(outs=outs), "" if top else note)
        return None
    runner._pick_names[run_id] = {}
    runner.__dict__.setdefault("_pick_holding", {})[run_id] = (done, HELD.format(outs=outs))
    return text, [NOTHING_IN]


def left(runner: "AgentRunner", agents: dict[str, str], chat: "Ctx | None" = None) -> str:
    """Each of these candidates' copies (by agent, its name) left on disk, and where (`LEFT`) -
    with `chat`, said in its chat too, as the turn's end says one (`_set_aside`): its opener may be
    a team's lead, and the folder is listed nowhere else."""
    said = [
        LEFT.format(name=name, path=path)
        for agent, name in agents.items()
        if (path := runner._leave_copy(agent))
    ]
    if chat is not None:
        for one in said:
            runner._koloni_line(chat.cid, chat.run_id, one.strip())
    return "".join(said)


def settle(runner: "AgentRunner", child: "Ctx") -> str:
    """What `card` left for once its row is saved (`_on_row`): the round's copies left on disk, a
    round's note for the next round's candidates where one starts unpicked; what its opener is
    told ("" where nothing was left)."""
    done, said, note = _settling(runner).pop(child.run_id, ({}, "", ""))
    if not said:
        return ""
    runner._round_scores.pop(child.run_id, None)  # (no `_pick` reads it)
    for one in done:
        runner._seeded.pop(one, None)
    if note:
        with contextlib.suppress(ToolError):  # (a full notebook: the round goes on)
            runner._write_note(child.run_id, child.cid, None, note, koloni=True)
    return f" {said}{left(runner, done)}"


async def hold(runner: "AgentRunner", child: "Ctx", word: str | None) -> str:
    """KOLONİ's word where none passed (`_pick_taken`): at `NOTHING_IN` nothing goes in - the row
    stops, every copy stays on disk; what its opener is told ("" at any other word)."""
    done, said = runner.__dict__.get("_pick_holding", {}).pop(child.run_id, ({}, ""))
    if word != NOTHING_IN or not said:
        return ""

    def stopped(_row, _team, _lead, state: dict) -> bool:
        if recipe_run.entry_of(state, child.agent_id) is None:
            return False
        state["status"], state["why"] = recipe_run.STOPPED, said
        return True

    runner._change_rows(child.cid, child.run_id, stopped)
    runner._round_scores.pop(child.run_id, None)  # (no `_pick` reads it)
    for one in done:
        runner._seeded.pop(one, None)
    return f"\n\n{said}.{left(runner, done)}"


def _recipe_moved(runner: "AgentRunner", run_id: str, here: list[str]) -> list[str]:
    """The files of the lead's worktree the candidates were seeded from (`_lead_copy_of`) that
    changed since any of `here` was seeded from it (`_seeded`) in a way KOLONİ has no record of:
    said with the pick (`card`), and a failure is not checked against a start made of that
    worktree (`CandidatesMixin._at_start`). A path is on record - not moved - where the turn's last
    change of it on record (`FileChange`, by its time) is by an agent that is no candidate of the
    turn nor a helper of one (`candidates_apart.candidate_of`: another branch's agent, another
    team) and the file holds what that change wrote (its `after_sha`, or gone where it deleted
    it). A candidate's own code writing there is on no record (its tools write its own copy); one
    of its records there, or a recorded file altered again off the record, still counts as moved.
    The file is not taken out: what the pick brings in is as before.
    shortcut: a candidate's code runs as the user does, so it could reach KOLONİ's own database
    file and forge a record - as it could another candidate's copy - until candidates run kept
    apart. shortcut: the worktree is walked once a seed, where it is called (`card`: on the event
    loop, as `_work_digest` does; `_at_start`: in a thread)."""
    recipe = runner._copies.get(runner._lead_copy_of(here[0], run_id)) if here else None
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
    """Changed files as the record says them: plain ones (`PLAIN_NAME`) as they are, a few, then
    how many more."""
    said = [
        path if candidates.PLAIN_NAME.fullmatch(path) else candidates.HELD_BACK
        for path in paths[:FILES_SAID]
    ]
    more = len(paths) - FILES_SAID
    return ", ".join(said) + (f" and {more} more" if more > 0 else "")


def _pending(runner: "AgentRunner") -> dict[str, tuple[str, str, tuple | None]]:
    """A pick KOLONİ made, by turn: its word, its line and - where the Judge's word made it - the
    candidate, the Judge's sentence and model (`picked`)."""
    return runner.__dict__.setdefault("_pick_pending", {})


def mine(runner: "AgentRunner", run_id: str, word: str | None) -> tuple | None:
    """The pick `card` made for this turn where `word` is it (`_pending`, let go here)."""
    found = _pending(runner).pop(run_id, None)
    return found if found is not None and found[0] == word else None


def picked(runner: "AgentRunner", child: "Ctx", mine: tuple | None, kept: bool) -> None:
    """Once `_pick` said what came of the pick `mine` (`kept`: `KEPT_WORK` where it did not beat
    the work kept): whose word it was and why, kept for `heard`; a pick on the Judge's word that
    went on is kept for Decided for you too (`candidates_judged.note`)."""
    whose = recipe_run.JUDGE if mine and mine[2] else KOLONI
    why = mine[1].partition(", ")[2] if mine else ""  # (names hold no comma: `shown_name`)
    runner.__dict__.setdefault("_pick_by", {})[(child.run_id, child.agent_id)] = (whose, why)
    if mine and mine[2] and not kept:
        judged.note(runner, child.run_id, mine[2], mine[1])


def heard(
    runner: "AgentRunner", child: "Ctx", state: dict, word: str | None, options: list
) -> bool:
    """The word at a row's pick taken into its state (`_word_heard`) where it is one of a pick's
    names (`_pick_taken` kept them): the work kept goes on (`candidates.keep`). Whether nothing
    more is heard of it - that, or the row is not running."""
    picks = runner.__dict__.get("_picks_heard", {}).pop(child.agent_id, {})
    whose, why = runner.__dict__.get("_pick_by", {}).pop(
        (child.run_id, child.agent_id), (KOLONI, "")
    )
    if state["status"] != recipe_run.RUNNING:
        return True
    if word is not None and word in picks and word in options:
        candidates.keep(state, picks[word], word)
        # (The pick's own record, for the canvas: `advance` lets `picked` go.)
        made = {"agent": picks[word], "by": whose, "goes_on": state["picked"], "said": why}
        state.setdefault("pick_rounds", []).append(made)
        return True
    return False


def on_canvas(state: dict) -> list[dict]:
    """Where the Judge was due at a pick of this row (`state["judged"]`), as the canvas draws it
    (`ChatTeamState.judge_rounds`): whom it read by their names, whether it was asked, its model,
    its reading's scores, and KOLONİ's line where it did not count. The verdict the pick counted:
    one let go (`fresh`) is kept so there (`_counted`). Never its words, nor what it read."""
    names = state.get("shown", {})
    return [
        {
            "read": verdict["who"],
            "kept": None,
            "names": {one: names[one] for one in verdict["who"] if one in names},
            "asked": not (verdict.get("line") or "").startswith(judged.NOT_ASKED.split("{")[0]),
            "model": verdict.get("model") or None,
            "readings": verdict.get("scores") or [],
            "line": verdict.get("line") or None,
        }
        for verdict in state.get("judged", {}).values()
    ]


def forget(runner: "AgentRunner", run_id: str) -> None:
    """The turn's picks let go with it (`_forget_turn`): whose word each was, where none was
    heard."""
    whose = runner.__dict__.get("_pick_by", {})
    for key in [key for key in whose if key[0] == run_id]:
        del whose[key]
