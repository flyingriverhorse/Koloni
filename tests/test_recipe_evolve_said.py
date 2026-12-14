"""What a step of candidates says to the user: its pick card and KOLONİ's round note hold the
candidates and their scores - never a refusal written for the model of a call that opened nobody -
and the note speaks of a next round only where one will run."""

import pytest
from sqlalchemy import select

from app.db.models import BoardPost
from app.teams import recipe_run
from app.teams.evolve import ROUND_RESULT, lessons
from tests.conftest import over
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_recipe_evolve_models import ORIGIN, WHY, coder, drawn
from tests.test_recipe_evolve_rounds import picked, rounds, writes
from tests.test_recipe_evolve_scenarios import ONE, TWO, approve_measures, scripts, started
from tests.test_recipe_run_scenarios import answer, asked, row, run_of
from tests.test_spawn import call, led_by, step, under
from tests.test_team import team  # noqa: F401  (a fixture)

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


# What the model is told when it asks for one candidate too many - none of it is the user's.
REFUSAL = ("was not opened", "message_agent", "do not open", "draws 2 agents")
# ... where a candidate's place is lost after it, and that loss alone is said.
TOO_MANY = ("message_agent", "do not open", "draws 2 agents", "approval of its card")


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


def test_the_round_note_with_no_next_round_says_the_recipe_goes_on_from_the_work():
    went = lessons({"Coder": 2.0, "Coder 2": 13.0}, {}, "Coder 2", {}, 1, "Tries", again=False)
    assert went.startswith(
        f"{ROUND_RESULT}1 of Tries: Coder 2 went on (13); the recipe goes on from its work. "
        "Lessons, in each one's own words:"
    )
    kept = {"agent": "a1", "name": "Coder", "score": 55.0}
    stays = lessons({"Coder 3": 25.0}, {}, "Coder 3", {}, 2, "Tries", kept, again=False)
    assert stays.startswith(
        f"{ROUND_RESULT}2 of Tries: no one beat 55; Coder's work stays - the recipe goes on "
        "from it. Lessons"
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
    assert (
        "Coder 2 (Local): 3 - 1 file, +1 −0 · Coder (Local): 1 - 1 file, +1 −0. KOLONİ's pick: "
        "Coder 2, because it has the highest score. Which candidate's work goes on?" in (question)
    )
    assert not [one for one in REFUSAL if one in question], question
    answer(client, asked(snap), "Coder 2")
    snap = until(client, cid, over, timeout=30)
    # A step with no loop of its own has one round: no next round is said to start.
    note = notes(client)["1"]
    assert note.startswith(
        f"{ROUND_RESULT}1 of Tries: Coder 2 on Local went on (3); the recipe goes on from its work."
    ), note
    assert "a next round" not in note and not [one for one in REFUSAL if one in note], note
    assert row(wait_run(client, cid, run_id, timeout=30))["status"] == "done"


def test_one_too_many_is_not_said_where_a_candidate_declined_after_it_is(
    team, wait_run, project_dir
):  # noqa: F811
    # The Lead asks for three of two: one on a paid model (its card), two on the role's own - the
    # last refused; then the user says no to the paid one. Its loss is said, the refusal not.
    paid = {"provider": "Fast", "model": "deep", "why": WHY}
    client, _local, fast_model = team(
        under(
            LEAD_OF_WEB,
            {
                "Lead": [
                    step(
                        call("spawn_agent", {"role": "Coder", "task": "write a.py", **paid}, "c1"),
                        call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c2"),
                        call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "c3"),
                    ),
                    text("done"),
                ],
                "Coder 2": coder("a longer one\n", "w2"),
            },
        )
    )
    client.headers.update(ORIGIN)
    cid, run_id = started(client, project_dir, "full_auto", approval="auto", drawn=drawn("auto"))
    snap = until(client, cid, lambda s: any(a["status"] == "proposed" for a in s["agents"]))
    proposed = next(a for a in snap["agents"] if a["status"] == "proposed")
    assert client.post(f"/api/agents/{proposed['id']}/reject").status_code == 200
    snap = wait_run(client, cid, run_id, timeout=60)
    assert not fast_model.calls
    cards = [
        t["result"]
        for t in snap["tool_calls"]
        if "Which candidate's work goes on?" in (t["result"] or "")
    ]
    assert cards and all(
        "Coder was not opened: it was declined. KOLONİ's pick: Coder 2, because no other passed "
        "KOLONİ's gate. Which candidate's work goes on?"
        in one
        and not [word for word in TOO_MANY if word in one]
        for one in cards
    ), [t["result"] for t in snap["tool_calls"]]
    note = notes(client)["1"]
    assert note.endswith("\n- Coder was not opened: it was declined"), note


def test_an_evolves_note_says_a_next_round_while_one_is_left_and_not_after_its_last(
    make_client, wait_run, project_dir
):
    # Two rounds: 40 goes on; the last round's best, 30, beats it not - and nothing follows.
    client, _model = make_client({**writes(40, 10, 30, 5), "Lead": [TWO, TWO, text("done")]})
    cid, run_id = started(client, project_dir, "full_auto", drawn=rounds(most=1))
    snap = wait_run(client, cid, run_id, timeout=90)
    assert row(snap)["status"] == "done", row(snap)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 40
    said = notes(client)
    assert said["1"].startswith(
        f"{ROUND_RESULT}1 of Tries: Coder on Local went on (40); a next round starts from its "
        "copy - beat its score"
    ), said
    assert said["2"].startswith(
        f"{ROUND_RESULT}2 of Tries: no one beat 40; Coder's work stays - the recipe goes on from it."
    ), said
    assert "a next round" not in said["2"]


def test_a_candidate_that_failed_leaves_its_place_and_why_none_took_it_is_on_the_card(
    make_client,
):
    # Two of two opened, one failed - its place given back - and the call for one in its place
    # refused for a reason of the user's: that reason stays on the card.
    client, _model = make_client({})
    runner = client.app.state.runner
    state = run_of(ONE)
    for agent, ok in (("a1", True), ("a2", False)):
        recipe_run.opened(state, agent, "Coder")["ok"] = ok
    line = "Coder was not opened: the recipe's model for candidate 2 cannot be had now"
    state["unopened"] = {"build": [line]}
    runner._name_of = {"a1": "Coder", "a2": "Coder 2"}.get
    build = recipe_run.graph_of(state).steps[0]
    text_, _options = runner._pick_card("r", "Web app", build, state, False)
    # (0.1.12: the one that failed is out of the pick, and said so; a reason written for the user
    # stays whole - O3)
    assert (
        f". {line}. Coder 2 is out: it did not finish. KOLONİ's pick: Coder, because no other "
        "passed KOLONİ's gate. Which candidate's work goes on?" in text_
    ), text_


def test_a_refusal_before_the_step_filled_is_not_on_the_card_once_it_did(
    make_client, wait_run, project_dir
):
    # Of the Lead's three calls the middle one is refused for a wrong argument while one Coder
    # is at work; the third opens the other: no candidate was lost, the refusal is the Lead's.
    right = {"role": "Coder", "task": "write a.py"}
    client, _model = make_client(
        {
            **scripts("x\n", "a longer one\n"),
            "Lead": [
                step(
                    call("spawn_agent", right, "c1"),
                    call("spawn_agent", {**right, "tier": "huge"}, "b2"),
                    call("spawn_agent", right, "c3"),
                ),
                text("done"),
            ],
        }
    )
    cid, run_id = started(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert row(snap)["status"] == "done", row(snap)
    (refused,) = [t["result"] for t in snap["tool_calls"] if t["provider_call_id"] == "b2"]
    assert "tier is one of" in (refused or ""), refused
    cards = [
        t["result"]
        for t in snap["tool_calls"]
        if "Which candidate's work goes on?" in (t["result"] or "")
    ]
    assert cards and not [one for one in cards if "was not opened" in one], cards
    assert "was not opened" not in notes(client)["1"]
