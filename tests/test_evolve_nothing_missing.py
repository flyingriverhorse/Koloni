"""A Judge's Evolve stops where both of the Judge's readings of the work kept name nothing missing
(0.1.14, behind `candidates_judged.MEASURED_NOTHING_MISSING`: on only for a Judge model measured by
`scripts/measure_judge_misses.py`: Codex gpt-6-luna). Read strictly: only an explicit empty list is "nothing missing";
an absent key, an absent letter or `[""]` is not. Never where a reading is the only one, the work was
not shown whole, or KOLONİ noted orders in what the Judge read."""

import json

import pytest

from app.agent import candidates_judged
from app.teams import candidates_judge, recipe_run
from app.teams.candidates_judge import Judged
from tests.test_candidates_evidence import _this_python_first  # noqa: F401 (autouse)
from tests.test_candidates_judge_asked import Judge, go, make  # noqa: F401 (the fixture)
from tests.test_evolve_judged import (
    brought,
    coders,
    evolve_state,
    judged_row,
    lead,
    notes,
    read,
    scored,
)
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_run_scenarios import row

NOTHING = " The Judge found nothing missing in the work kept in two readings: no more rounds."


def test_only_an_explicit_empty_list_is_nothing_missing():
    letters = {"A": "x1", "B": "x2", "C": "x3"}
    scores = {"A": 80, "B": 70, "C": 60}
    got = candidates_judge.read(
        json.dumps({"scores": scores, "misses": {"A": [], "B": [""]}}), letters
    )
    assert got is not None and got.clear == {"x1"}  # (B's [""], C's none: not said)
    assert got.misses == {"x1": (), "x2": (), "x3": ()}  # (the tail as before)
    bare = candidates_judge.read(json.dumps({"scores": scores}), letters)
    assert bare is not None and bare.clear == set()


def judged(clear: set[str]) -> Judged:
    return Judged({"x1": 80, "x2": 70}, {}, {}, clear=clear)


@pytest.mark.parametrize(
    ("readings", "partial", "noted", "on", "want"),
    [
        ([{"x1"}, {"x1", "x2"}], set(), False, True, ["x1"]),  # both readings say it of x1
        ([{"x1"}], set(), False, True, []),  # one reading: a recommendation, no stop
        ([{"x1"}, set()], set(), False, True, []),  # one of two names a miss
        ([{"x1"}, {"x1"}], {"x1"}, False, True, []),  # not shown whole
        ([{"x1"}, {"x1"}], set(), True, True, []),  # KOLONİ noted orders in what it read
        ([{"x1"}, {"x1"}], set(), False, False, []),  # the Judge model not measured for it
    ],
)
def test_nothing_missing_needs_two_readings_whole_unnoted_and_measured(
    readings, partial, noted, on, want
):
    got = [judged(one) for one in readings]
    assert candidates_judged.nothing_missing(got, partial, noted, on) == want


def test_it_is_on_for_the_measured_model_alone():
    assert {("codex_cli", "gpt-6-luna")} == candidates_judged.MEASURED_NOTHING_MISSING


def test_score_keeps_the_request_s_word_and_a_verdict_let_go_leaves_none():
    state = evolve_state(scores={"a1": None})
    candidates_judged.score(
        state, ["a1"], {"read": read({"a1": [60, 70]}) | {"clear": ["a1"]}}, True
    )
    assert state["clear"] == ["a1"]
    candidates_judged.score(state, ["a1"], None, True)
    assert "clear" not in state


@pytest.mark.parametrize("clear", [True, False])
def test_a_judge_s_evolve_stops_where_both_readings_name_nothing_missing(clear):
    state = evolve_state(80, most=3, scores={"a1": None})
    state["scores"]["a1"] |= judged_row(50, [50, 60])
    state["kept_best"] = {"build": {"agent": "a1", "name": "Coder", **judged_row(50, [50, 60])}}
    state["picked"], state["flat"] = "a1", {"build": 0}
    if clear:
        state["clear"] = ["a1"]
    assert recipe_run.goes_again(state, recipe_run.standing(state, "a1")) is not clear
    told = recipe_run.advance(state)
    assert (NOTHING in told and state["at"] == "end") is clear, told
    assert told.startswith("Round 2") is not clear and "clear" not in state  # (the round's: read)
    assert recipe_run.FLAT_STOP not in told


def test_another_agent_s_word_stops_nothing():
    state = evolve_state(80, most=3, scores={"a1": None})
    state["scores"]["a1"] |= judged_row(50, [50, 60])
    state["clear"] = ["a2"]
    assert recipe_run.goes_again(state, recipe_run.standing(state, "a1"))


@pytest.mark.no_po  # (the Scout's own request would ask the Fast model too)
def test_full_auto_a_measured_judge_s_two_empty_misses_end_the_evolve_after_its_round(
    make, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(candidates_judged, "measured", lambda *_args: True)  # (as if measured)
    judge = Judge(*[scored({"y" * 10: 70})] * 4)  # (every letter: "misses": [])
    client = make({**lead(1), **coders("x" * 10, "y" * 10)}, judge)
    cid, run_id = go(client, project_dir, drawn=rounds(most=1))
    snap = wait_run(client, cid, run_id, timeout=180)
    assert row(snap)["status"] == "in", row(snap)
    assert brought(project_dir) == "y" * 10 and len(judge.briefs) == 2  # (one round, not two)
    assert NOTHING.strip() in " ".join(
        t["result"] or "" for t in snap["tool_calls"] if t["name"] == "spawn_agent"
    )
    (note,) = notes(client)  # (its round note promises no next round)
    assert "a next round starts" not in note, note
