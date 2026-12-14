"""What the canvas is given of a step's candidates (0.1.12, the Judge on the canvas): on the row's
state, where the Judge was due at a pick - whom it read, how many readings, the scores KOLONİ kept,
KOLONİ's line where they did not count or why it was not asked (`judge_rounds`) - and each pick,
whose word it was and the work that went on (`pick_rounds`). All of it read from what the pick
already keeps; a row from before has neither."""

import json

import pytest
from sqlalchemy import select

from app.db.models import ConversationTeam
from app.shapes.schemas import ChatTeamState
from app.teams.roles import judge_role
from tests.conftest import over
from tests.test_candidates_judge_asked import (  # noqa: F401 (the fixture)
    EVIL,
    Judge,
    by,
    card_of,
    go,
    level,
    make,
    stop,
    two,
)
from tests.test_chat_flow import text
from tests.test_evolve_judged import coders, lead, scored
from tests.test_parallel import until
from tests.test_recipe_evolve_rounds import rounds
from tests.test_recipe_evolve_scenarios import MEASURE
from tests.test_recipe_run_scenarios import answer, asked, row
from tests.test_spawn import led_by, under

LEAD_OF_WEB = "Web app lead"


@pytest.fixture
def make_client(make_client):
    """The suite's `make_client`, a recipe's "Lead" steps its team's lead's (T1, T2)."""
    return led_by(make_client, LEAD_OF_WEB)


pytestmark = pytest.mark.no_po  # (the Scout's own request would ask the Fast model too)


def named(snap) -> dict[str, str]:
    return {a["id"]: a["name"] for a in snap["agents"]}


def readings(snap, judged) -> list[dict[str, int]]:
    """A Judge round's readings by the candidates' names."""
    names = named(snap)
    return [{names[a]: n for a, n in one.items()} for one in judged["readings"]]


def picks(snap) -> list[tuple[str, str, str]]:
    names = named(snap)
    return [(names[p["agent"]], p["by"], names[p["goes_on"]]) for p in row(snap)["pick_rounds"]]


def taken_in(client, cid, run_id, wait_run):
    until(client, cid, over, 60)
    return wait_run(client, cid, run_id, timeout=60)


def test_a_pick_a_number_made_is_koloni_s_and_no_judge_is_on_record(make, wait_run, project_dir):
    judge = Judge()
    client = make(two(), judge)
    cid, run_id = go(client, project_dir, measure=MEASURE)
    snap = wait_run(client, cid, run_id, timeout=120)
    assert row(snap)["status"] == "done", row(snap)
    assert picks(snap) == [("Coder 2", "koloni", "Coder 2")]  # (the longer a.py scores higher)
    assert row(snap)["judge_rounds"] == [] and judge.briefs == []
    step = row(snap)["steps"][0]  # (a measure's best: the number alone)
    assert step["best"] is not None and step["best_said"] == f"{step['best']:g}", step
    # A row from before: none of it on record - the page still opens it, with neither.
    with client.app.state.runner._factory() as session:
        (saved,) = session.scalars(
            select(ConversationTeam).where(ConversationTeam.state.is_not(None))
        )
        saved.state = {
            k: v for k, v in saved.state.items() if k not in ("judge_rounds", "pick_rounds")
        }
        session.commit()
    old = row(client.get(f"/api/conversations/{cid}").json())
    assert (old["judge_rounds"], old["pick_rounds"]) == ([], [])


def test_one_reading_below_full_auto_and_the_user_s_pick_on_the_card(make, wait_run, project_dir):
    judge = Judge(by("xs[0:1]"))
    client = make(two(), judge)
    cid, run_id = go(client, project_dir, "auto_edit")
    answer(client, card_of(client, cid), "Coder")  # (the user's word, not the recommendation)
    snap = taken_in(client, cid, run_id, wait_run)
    (judged,) = row(snap)["judge_rounds"]
    names = named(snap)
    assert sorted(names[a] for a in judged["read"]) == ["Coder", "Coder 2"]
    assert judged["names"] == {a: names[a] for a in judged["read"]}
    assert (judged["asked"], judged["kept"], judged["line"]) == (True, None, None)
    assert judged["model"].endswith("quick"), judged
    assert readings(snap, judged) == [{"Coder": 40, "Coder 2": 90}]
    assert picks(snap) == [("Coder", "user", "Coder")]


def test_two_readings_at_full_auto_the_judge_s_word(make, wait_run, project_dir):
    judge = Judge(by("xs[0:1]"), by("xs[0:1]"))
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    (judged,) = row(snap)["judge_rounds"]
    assert readings(snap, judged) == [{"Coder": 40, "Coder 2": 90}] * 2
    assert judged["line"] is None and judged["asked"]
    assert picks(snap) == [("Coder 2", "judge", "Coder 2")]


def test_level_readings_say_so_and_keep_no_scores(make, wait_run, project_dir):
    judge = Judge(level, level)
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    answer(client, card_of(client, cid), "Coder 2")
    snap = wait_run(client, cid, run_id, timeout=60)  # (at Full auto: taken in)
    (judged,) = row(snap)["judge_rounds"]
    assert judged["line"] == "Judge not counted: it scored them level"
    assert judged["asked"] and judged["model"] and judged["readings"] == []
    assert picks(snap) == [("Coder 2", "user", "Coder 2")]


def test_due_but_not_asked_is_on_record_with_koloni_s_reason(make, wait_run, project_dir):
    judge = Judge()
    client = make(two(), judge)
    with client.app.state.runner._factory() as session:
        judge_role(session).enabled = False
        session.commit()
    cid, run_id = go(client, project_dir)
    snap = stop(client, cid, run_id, card_of(client, cid), wait_run)
    (judged,) = row(snap)["judge_rounds"]
    assert (judged["asked"], judged["model"], judged["readings"]) == (False, None, [])
    assert judged["line"] == "Judge not asked: the Judge role is off"
    assert row(snap)["pick_rounds"] == []  # (Stop: no pick)


def test_an_evolve_of_two_rounds_each_round_its_judge_and_its_pick(make, wait_run, project_dir):
    judge = Judge(*[scored({"y" * 10: 70, "w" * 20: 90})] * 4)
    client = make({**lead(2), **coders("x" * 10, "y" * 10, "z" * 20, "w" * 20)}, judge)
    cid, run_id = go(client, project_dir, drawn=rounds(most=1))
    snap = wait_run(client, cid, run_id, timeout=180)
    assert row(snap)["status"] == "done", row(snap)
    names = named(snap)
    first, second = sorted(row(snap)["judge_rounds"], key=lambda one: len(one["read"]))
    assert sorted(names[a] for a in first["read"]) == ["Coder", "Coder 2"] and first["kept"] is None
    assert readings(snap, first) == [{"Coder": 40, "Coder 2": 70}] * 2
    # Round 2: its candidates, and the work kept read again beside them - last, named.
    assert names[second["read"][-1]] == "Coder 2" and second["kept"] == second["read"][-1]
    assert sorted(names[a] for a in second["read"][:-1]) == ["Coder 3", "Coder 4"]
    assert readings(snap, second) == [{"Coder 2": 70, "Coder 3": 40, "Coder 4": 90}] * 2
    assert second["names"][second["kept"]] == "Coder 2"
    made = picks(snap)
    assert [(one, goes) for one, _by, goes in made] == [
        ("Coder 2", "Coder 2"),
        ("Coder 4", "Coder 4"),
    ]
    assert [whose for _one, whose, _goes in made] == ["judge", "judge"], made
    step = row(snap)["steps"][0]  # (the Judge's best says so, in the server's words)
    assert (step["best"], step["best_said"]) == (90, "90 by the Judge"), step


def test_a_row_from_before_opens_with_neither():
    old = ChatTeamState.model_validate({"run_id": "r1", "status": "in", "judged": {"build 0": {}}})
    assert (old.judge_rounds, old.pick_rounds) == ([], [])


def test_a_verdict_let_go_at_the_card_shows_as_not_counted_and_the_judge_is_not_asked_again(
    make, wait_run, project_dir
):
    """The work changed after the Judge read it: the card lets its verdict go (`fresh`) - kept so
    on the row, the node shows what the card counted: its line, no scores, no readings. The card,
    the pick and the requests are as before: two, never a third."""
    held = {}

    def rewrites(parts):
        runner = held["client"].app.state.runner
        copy = next(c for a, c in runner._copies.items() if runner._name_of(a) == "Coder 2")
        path = copy.here("a.py")
        path.write_text(path.read_text(encoding="utf-8") + EVIL, encoding="utf-8")
        return by("xs[0:1]")(parts)

    judge = Judge(rewrites, by("xs[0:1]"))
    client = held["client"] = make(two(), judge)
    cid, run_id = go(client, project_dir)
    card = card_of(client, cid)
    assert "Judge not counted: the work changed after it was read." in card["question"], card
    assert row(client.get(f"/api/conversations/{cid}").json())["pick_rounds"] == []
    answer(client, card, "Coder")
    snap = wait_run(client, cid, run_id, timeout=60)
    (judged,) = row(snap)["judge_rounds"]
    assert judged["line"] == "Judge not counted: the work changed after it was read"
    assert (judged["asked"], judged["readings"]) == (True, [])
    assert picks(snap) == [("Coder", "user", "Coder")]
    assert len(judge.briefs) == 2  # (let go, it is not asked again)


def test_the_work_kept_not_shown_whole_has_no_score_on_the_node_and_the_card_s_line(
    make, wait_run, project_dir
):
    odd = "y" * 10 + "\x0b\n"
    judge = Judge(*[scored({"changed, not shown as it is": 70, "w" * 20: 95})] * 2)
    client = make({**lead(2), **coders("x" * 10, odd, "z" * 20, "w" * 20)}, judge)
    cid, run_id = go(client, project_dir, "auto_edit", drawn=rounds(most=1))
    answer(client, card_of(client, cid, 120), "Coder 2")
    card = asked(until(client, cid, lambda s: asked(s) and "Coder 4" in asked(s)["question"], 120))
    answer(client, card, "Coder 4")
    snap = taken_in(client, cid, run_id, wait_run)
    second = next(one for one in row(snap)["judge_rounds"] if one["kept"])
    said = "The Judge was not shown all of the work kept: it stays, whatever this round scores"
    assert second["line"] == said, second
    assert readings(snap, second) == [{"Coder 3": 40, "Coder 4": 95}]  # (none of the work kept)
    # Coder 4 did not beat the work kept: its pick is on record with the work that went on.
    assert picks(snap) == [("Coder 2", "user", "Coder 2"), ("Coder 4", "user", "Coder 2")]
    assert len(judge.briefs) == 2


def test_a_card_the_orchestrator_answered_is_its_pick(make, wait_run, project_dir):
    # (the card is the Orchestrator's to answer at Full auto, its lead's call waiting: T1)
    plan = under(LEAD_OF_WEB, two())
    answered = text(json.dumps({"answer": "Coder 2", "why": "it reads better"}))
    plan["Lead"] = [plan["Lead"][0], answered, *plan["Lead"][1:]]
    client = make(plan, Judge(level, level))  # (level: the card, which it answers at Full auto)
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    assert row(snap)["status"] == "done", row(snap)
    assert picks(snap) == [("Coder 2", "orchestrator", "Coder 2")]


def test_a_row_from_before_has_no_looks_and_a_small_change_draws_none():
    from app.agent import candidates_review

    old = ChatTeamState.model_validate({"run_id": "r1", "status": "in", "looked": {"build 1": {}}})
    assert old.look_rounds == []
    state = {
        "shown": {"a1": "Coder"},
        "looked": {
            "build 1": {
                "a1": {"none": "No review: a small change (1 lines, 1 files)", "digest": "d"},
                "a2": {"verdict": None, "why": "the look did not end"},
            }
        },
    }
    assert candidates_review.on_canvas(state) == [
        {
            "agent": "a2",
            "round": "build 1",
            "name": "",
            "by": [],
            "verdict": None,
            "why": "the look did not end",
            "seen": "",
        }
    ]
