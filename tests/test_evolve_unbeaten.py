"""T1 (F605): a Judge-scored Evolve round none of whose candidates beat the work kept asks nothing
- "Coder 5: 92 · Coder 6: 86 … Which goes on?" while the work kept had 93 (Q9) -; the number
shown beside a candidate is its readings where they differ, and "level" is said of a reading that
has them equal (Q7); the work kept keeps the score it was kept with, its new reading said as one
(Q8)."""

import pytest

from app.agent import candidates_judged, candidates_pick
from app.teams import candidates, evolve, recipe_run
from app.teams.candidates import beats
from app.teams.candidates_judge import Judged
from tests.conftest import over
from tests.test_candidates_gate import picked_rows
from tests.test_candidates_judge_asked import (  # noqa: F401 (the fixture)
    Judge,
    blocks,
    card_of,
    go,
    make,
)
from tests.test_evolve_judged import brought, coders, evolve_state, lead, read, scored, state_of
from tests.test_parallel import until
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_run_scenarios import answer
from tests.test_spawn import led_by

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


pytestmark = pytest.mark.no_po


def judged_row(score, readings, asked="r2"):
    return {"score": score, "by": "judge", "readings": readings, "asked": asked}


def cand(name, ok=True):
    return candidates.Candidate(name, ok, None, None)


KEPT = {"agent": "a2", "name": "Coder 2", "score": 93, "by": "judge", "readings": [93, 95]}


@pytest.mark.parametrize(
    ("rows", "top", "scoring", "unbeaten"),
    [
        # (F605: 92 and 86 against 93, read again in the same request)
        ({"C5": judged_row(92, [92, 94]), "C6": judged_row(86, [86, 90])}, KEPT, True, True),
        ({"C5": judged_row(94, [94, 96])}, KEPT, True, False),  # (above it in both: a card)
        ({"C5": judged_row(94, [94, 90])}, KEPT, True, True),  # (above in one reading alone)
        # (T1 review F6: the work kept not read in this round's request - nothing compared: a card)
        ({"C5": judged_row(99, [99, 99], "r1")}, KEPT, True, False),
        ({"C5": judged_row(10, [10, 10], "r1")}, KEPT, True, False),
        ({"C5": {"score": None}}, KEPT, True, False),  # (no score of the Judge's: the card's)
        ({"C5": judged_row(10, [10, 10])}, None, True, False),  # (no work kept: round 1)
        ({"C5": judged_row(10, [10, 10])}, KEPT, False, False),  # (a measured round: as before)
    ],
)
def test_a_round_that_cannot_change_the_work_kept_asks_nothing(rows, top, scoring, unbeaten):
    top = top and {**top, "asked": "r2", "readings": [93, 95]}
    cands = [cand(name) for name in rows]
    assert candidates_pick._unbeaten(scoring, top, cands, rows) is unbeaten
    if unbeaten:
        assert not any(beats(row, top) for row in rows.values())


def test_a_candidate_out_of_the_gate_does_not_hold_the_card():
    rows = {"C5": judged_row(92, [92, 94]), "C6": {"score": None}}
    cands = [cand("C5"), cand("C6", ok=False)]  # (C6 did not finish: out)
    top = {**KEPT, "asked": "r2"}
    assert candidates_pick._unbeaten(True, top, cands, rows)


@pytest.mark.parametrize(
    ("readings", "line"),
    [
        (({"A": 92, "B": 86}, {"A": 95, "B": 95}), candidates_judged.LEVEL_ONE),
        (({"A": 90, "B": 90}, {"A": 70, "B": 70}), candidates_judged.LEVEL),
        (({"A": 90, "B": 80}, {"A": 70, "B": 80}), candidates_judged.APART),
    ],
)
def test_level_is_said_of_a_reading_that_has_them_equal(readings, line):
    got = candidates_judged._counted(["a", "b"], [Judged(one, {}, {}) for one in readings], "m")
    assert got["line"] == candidates_judged.NOT_COUNTED.format(why=line)


def test_the_card_shows_both_readings_where_they_differ_as_the_canvas_does():
    table = evolve.table(
        {"Coder 5": 86, "Coder 6": 90},
        {},
        by={"Coder 5": "judge", "Coder 6": "judge"},
        readings={"Coder 5": [92, 86], "Coder 6": [90, 90]},
    )
    assert table == "Coder 6: 90 by the Judge · Coder 5: 92 · 86 by the Judge"


def test_the_work_kept_keeps_the_score_it_was_kept_with_and_its_new_reading_is_said_as_one():
    state = evolve_state(scores={"a3": None, "a4": None})
    state["kept_best"] = {"build": {"agent": "a2", "name": "Coder 2", "score": 88, "by": "judge"}}
    verdict = {"read": read({"a3": [86, 85], "a4": [80, 82], "a2": [84, 86]}, "r2", "a2")}
    candidates_judged.score(state, ["a3", "a4"], verdict, True)
    top = state["kept_best"]["build"]
    # (F605: "88 by the Judge", then "Best so far: 84" - the score stays 88; 84 · 86 compares)
    assert (top["score"], top["readings"], top["asked"]) == (88, [84, 86], "r2")
    assert beats(state["scores"]["a3"], top) is False and beats(state["scores"]["a4"], top) is False
    assert recipe_run.standing(state, "a2")["score"] == 88  # (the target reads the kept score)
    held = {"Coder 3": state["scores"]["a3"], "Coder 4": state["scores"]["a4"]}
    said = candidates_pick._kept_said(top, held, True)
    assert said.startswith(
        " Best so far: 88 by the Judge, Coder 2's work - read again beside this round: 84 · 86; it "
        "stays unless the one picked scores higher in that reading."
    ), said
    # (round after round: still the score it was kept with, never this reading's)
    candidates.keep(state, "a3", "Coder 3")
    assert state["kept_best"]["build"]["score"] == 88 and state["picked"] == "a2"
    verdict = {"read": read({"a5": [70, 70], "a2": [80, 80]}, "r3", "a2")}
    state["scores"]["a5"] = {"score": None, "why": recipe_run.NO_MEASURE, "part": "build"}
    candidates_judged.score(state, ["a5"], verdict, True)
    assert state["kept_best"]["build"]["score"] == 88


def test_below_full_auto_a_round_none_of_whose_candidates_beats_the_work_kept_has_no_card(
    make,  # noqa: F811
    wait_run,
    project_dir,
):
    """Round 1 asks (Auto-edit); round 2 scores 60 and 50 against the work kept's 80, read again in
    the same request: no "which goes on?" - the work kept goes on, said as KOLONİ's word."""
    judge = Judge(scored({"y" * 10: 80}), scored({"y" * 10: 80, "w" * 20: 60}, 50))
    client = make({**lead(2), **coders("x" * 10, "y" * 10, "z" * 20, "w" * 20)}, judge)
    cid, run_id = go(client, project_dir, "auto_edit", drawn=rounds(most=1))
    card = card_of(client, cid, 120)
    assert "Coder 2 (Local): 80 by the Judge" in card["question"], card
    answer(client, card, "Coder 2")
    snap = until(client, cid, over, 120)
    assert len(judge.briefs) == 2 and len(blocks(judge.briefs[1])) == 3  # (the kept work rode)
    assert not any("Coder 4" in (q["question"] or "") for q in snap["questions"])  # (no card)
    snap = wait_run(client, cid, run_id, timeout=60)
    assert brought(project_dir) == "y" * 10
    rows = [one for one in picked_rows(snap) if "did not beat the work kept" in one]
    assert rows and "No one beat 80 by the Judge: Coder 2's work stays" in rows[0], rows
    assert "(with no card)" in rows[0] and "Full auto" not in rows[0], rows
    pick = state_of(client)["pick_rounds"][-1]
    assert (pick["by"], pick["goes_on"]) == (
        "koloni",
        state_of(client)["kept_best"]["build"]["agent"],
    )


def test_no_card_is_read_once_and_only_for_the_picks_own_card():
    """T1 review F5: the mark outlived its card where `_pick` raised, and a later one-option card of
    the run went with no card below Full auto. It is read once, and only for the pick's word."""

    class Runner:
        pass

    runner = Runner()
    candidates_pick._pending(runner)["r"] = ("Coder 4", "Build it", "x", None, True)
    runner.__dict__["_pick_unbeaten"] = {"r"}
    assert not candidates_pick.no_card(runner, "r", False, ["Try again"])  # (not the pick's word)
    assert not candidates_pick.no_card(runner, "r", False, ["Coder 4"])  # (read once: gone)
    runner.__dict__["_pick_unbeaten"] = {"r"}
    assert candidates_pick.no_card(runner, "r", False, ["Coder 4"])
