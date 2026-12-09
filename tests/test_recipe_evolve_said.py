"""What a step of candidates says to the user: its pick card and KOLONİ's round note hold the
candidates and their scores - never a refusal written for the model of a call that opened nobody -
and the note speaks of a next round only where one will run."""

import pytest
from sqlalchemy import select

from app.db.models import BoardPost
from app.teams import recipe_run
from app.teams.evolve import ROUND_RESULT, lessons
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_recipe_checks_scenarios import run_of
from tests.test_recipe_evolve_rounds import picked, rounds, writes
from tests.test_recipe_evolve_scenarios import ONE, TWO, approve_measures, scripts, started
from tests.test_recipe_run_scenarios import answer, asked, row
from tests.test_spawn import call, step

# What the model is told when it asks for one candidate too many - none of it is the user's.
REFUSAL = ("was not opened", "message_agent", "do not open", "draws 2 agents")


def notes(client) -> dict[str, str]:
    """KOLONİ's round notes, by their round's number."""
    with client.app.state.runner._factory() as session:
        said = session.scalars(
            select(BoardPost.content).where(
                BoardPost.koloni, BoardPost.content.startswith(ROUND_RESULT)
            )
        ).all()
    return {one.removeprefix(ROUND_RESULT).split(" ")[0]: one for one in said}


@pytest.mark.parametrize(
    ("target", "done", "score", "why", "again"),
    [
        (None, 0, 50.0, None, True),
        (90, 0, 50.0, None, True),
        (90, 0, None, None, True),
        (90, 0, 95.0, None, False),  # (its target met, a round left)
        (None, 1, 50.0, None, False),  # (its rounds used up)
        (None, 0, None, recipe_run.NO_MEASURE, False),
    ],
)
def test_a_next_round_is_one_its_loop_has_left_below_its_target(target, done, score, why, again):
    state = run_of(rounds(target, most=1))
    state["rounds"] = {"build": done} if done else {}
    picked(state, score)
    state["scores"]["a1"]["why"] = why
    assert recipe_run.goes_again(state, state["scores"]["a1"]) is again
    # (As the run goes on: the same word.)
    assert recipe_run.advance(state).startswith("Round") is again
    one = run_of(ONE)
    picked(one, 50.0)
    assert not recipe_run.goes_again(one, one["scores"]["a1"])


def test_the_round_note_with_no_next_round_says_the_work_goes_on():
    went = lessons({"Coder": 2.0, "Coder 2": 13.0}, {}, "Coder 2", {}, 1, "Tries", again=False)
    assert went.startswith(
        f"{ROUND_RESULT}1 of Tries: Coder 2 went on (13); no next round - its work goes on. "
        "Lessons, in each one's own words:"
    )
    kept = {"agent": "a1", "name": "Coder", "score": 55.0}
    stays = lessons({"Coder 3": 25.0}, {}, "Coder 3", {}, 2, "Tries", kept, again=False)
    assert stays.startswith(
        f"{ROUND_RESULT}2 of Tries: no one beat 55; Coder's work stays - no next round: it "
        "goes on. Lessons"
    )
    assert "a next round" not in went + stays


def test_a_call_for_one_candidate_too_many_is_not_on_the_card_nor_in_the_note(
    make_client, wait_run, project_dir
):
    # The Lead asks for three of a step's two Coders: the third is refused, to the Lead alone.
    three = step(
        *(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, f"c{n}") for n in (1, 2, 3))
    )
    client, _model = make_client({**scripts("x", "ab\n"), "Lead": [three, text("done")]})
    cid, run_id = started(client, project_dir, "auto_edit")
    approve_measures(client, cid, 1)
    snap = until(
        client, cid, lambda s: asked(s) and "Which candidate" in asked(s)["question"], timeout=30
    )
    refused = [
        t["result"]
        for t in snap["tool_calls"]
        if t["name"] == "spawn_agent" and t["status"] == "failed"
    ]
    assert len(refused) == 1 and "draws 2 agents" in refused[0], [
        (t["status"], t["result"]) for t in snap["tool_calls"]
    ]
    question = asked(snap)["question"]
    assert "Coder 2 (Local): 3 · Coder (Local): 1. Which candidate's work goes on?" in question
    assert not [one for one in REFUSAL if one in question], question
    answer(client, asked(snap), "Coder 2")
    snap = until(
        client, cid, lambda s: asked(s) and "Ready for you" in asked(s)["question"], timeout=30
    )
    # A step with no loop has one round: no next round is said to start.
    note = notes(client)["1"]
    assert note.startswith(
        f"{ROUND_RESULT}1 of Tries: Coder 2 on Local went on (3); no next round - its work goes on."
    ), note
    assert "a next round" not in note and not [one for one in REFUSAL if one in note], note
    answer(client, asked(snap), "Take in")
    assert row(wait_run(client, cid, run_id, timeout=30))["status"] == "in"


def test_an_evolves_note_says_a_next_round_while_one_is_left_and_not_after_its_last(
    make_client, wait_run, project_dir
):
    # Two rounds: 40 goes on; the last round's best, 30, beats it not - and nothing follows.
    client, _model = make_client({**writes(40, 10, 30, 5), "Lead": [TWO, TWO, text("done")]})
    cid, run_id = started(client, project_dir, "full_auto", drawn=rounds(most=1))
    snap = wait_run(client, cid, run_id, timeout=90)
    assert row(snap)["status"] == "in", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 40
    said = notes(client)
    assert said["1"].startswith(
        f"{ROUND_RESULT}1 of Tries: Coder on Local went on (40); a next round starts from its "
        "copy - beat its score"
    ), said
    assert said["2"].startswith(
        f"{ROUND_RESULT}2 of Tries: no one beat 40; Coder's work stays - no next round: it goes on."
    ), said
    assert "a next round" not in said["2"]
