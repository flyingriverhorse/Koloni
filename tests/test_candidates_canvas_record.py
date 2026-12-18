"""What the canvas is given of a step's candidates (0.1.12, the Judge on the canvas; T4: one
reading, no card): on the row's state, where the Judge was due at a pick - whom it read, its
reading's scores as KOLONİ kept them, KOLONİ's line where they did not count or why it was not asked
(`judge_rounds`) - and each pick, whose word it was and the work that went on (`pick_rounds`). All
of it read from what the pick already keeps; a row from before has neither."""

import pytest
from sqlalchemy import select

from app.db.models import ConversationTeam
from app.shapes.schemas import ChatTeamState
from app.teams.roles import judge_role
from tests.test_candidates_judge_asked import (  # noqa: F401 (the fixture)
    Judge,
    by,
    go,
    level,
    make,
    two,
)
from tests.test_recipe_evolve_scenarios import MEASURE
from tests.test_recipe_run_scenarios import row
from tests.test_spawn import led_by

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


@pytest.mark.usefixtures("this_python_first")  # (its python runs unasked at Full auto)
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


@pytest.mark.parametrize("mode", ["full_auto"])
def test_one_reading_at_every_level_the_judge_s_word(make, wait_run, project_dir, mode):
    judge = Judge(by("xs[0:1]"))
    client = make(two(), judge)
    cid, run_id = go(client, project_dir, mode)
    snap = wait_run(client, cid, run_id, timeout=120)
    (judged,) = row(snap)["judge_rounds"]
    names = named(snap)
    assert sorted(names[a] for a in judged["read"]) == ["Coder", "Coder 2"]
    assert judged["names"] == {a: names[a] for a in judged["read"]}
    assert (judged["asked"], judged["kept"], judged["line"]) == (True, None, None)
    assert judged["model"].endswith("quick"), judged
    assert readings(snap, judged) == [{"Coder": 40, "Coder 2": 90}]
    assert picks(snap) == [("Coder 2", "judge", "Coder 2")]


def test_level_readings_say_so_keep_no_scores_and_koloni_picks(make, wait_run, project_dir):
    judge = Judge(level)
    client = make(two(), judge)
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    (judged,) = row(snap)["judge_rounds"]
    assert judged["line"] == "Judge not counted: it scored them level"
    assert judged["asked"] and judged["model"] and judged["readings"] == []
    assert picks(snap) == [("Coder", "koloni", "Coder")]  # (the first opened)


def test_due_but_not_asked_is_on_record_with_koloni_s_reason(make, wait_run, project_dir):
    judge = Judge()
    client = make(two(), judge)
    with client.app.state.runner._factory() as session:
        judge_role(session).enabled = False
        session.commit()
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    (judged,) = row(snap)["judge_rounds"]
    assert (judged["asked"], judged["model"], judged["readings"]) == (False, None, [])
    assert judged["line"] == "Judge not asked: the Judge role is off"
    assert picks(snap) == [("Coder", "koloni", "Coder")]


def test_a_row_from_before_opens_with_neither():
    old = ChatTeamState.model_validate({"run_id": "r1", "status": "in", "judged": {"build 0": {}}})
    assert (old.judge_rounds, old.pick_rounds) == ([], [])


def test_a_verdict_let_go_shows_as_not_counted_and_the_judge_is_not_asked_again(
    make, wait_run, project_dir
):
    """The work changed after the Judge read it: the pick lets its verdict go (`fresh`) - kept so
    on the row, the node shows what the pick counted: its line, no scores, no readings."""
    held = {}

    def rewrites(parts):
        runner = held["client"].app.state.runner
        copy = next(c for a, c in runner._copies.items() if runner._name_of(a) == "Coder 2")
        path = copy.here("a.py")
        path.write_text(path.read_text(encoding="utf-8") + "# later\n", encoding="utf-8")
        return by("xs[0:1]")(parts)

    judge = Judge(rewrites)
    client = held["client"] = make(two(), judge)
    cid, run_id = go(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=120)
    (judged,) = row(snap)["judge_rounds"]
    assert judged["line"] == "Judge not counted: the work changed after it was read"
    assert (judged["asked"], judged["readings"]) == (True, [])
    assert picks(snap) == [("Coder", "koloni", "Coder")]
    assert len(judge.briefs) == 1  # (let go, it is not asked again)
