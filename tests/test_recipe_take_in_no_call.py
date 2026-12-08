"""Take in from a recipe's Ready for you, below Full auto, of work that wrote its own tests where the
project's test line is the Orchestrator's, not the user's: that line runs only on a card of its own,
and the recipe's copy is the Lead's - no call of an agent's to put that card on. Its check is not
run, and said; the work waits on its own card, as work whose check was declined does - never an
internal error, a failed turn or a second kept copy. The user's own line runs there as before."""

import pytest

from app.agent import CHECK_ON_CARD
from app.agent.risk_judge_mixin import NO_CALL_FOR_CARD, NO_CARD_SAID
from app.db.models import Project
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_own_tests import evil
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import READY, answer, asked, made, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, spawn, step
from tests.test_take_in_scenarios import LONG, RUNS

pytestmark = pytest.mark.no_po


def ready(make_client, project_dir, tmp_path, mode, whose="orchestrator"):
    """A one-step recipe whose Coder writes a.py and a test of its own, run at `mode`, the
    project's test line `whose`; its Ready for you answered Take in. The client, chat, turn and
    the marker the Coder's test writes the moment it runs."""
    marker = tmp_path / "RAN"
    client, _model = make_client(
        {
            "Lead": [spawn("Coder", "build"), text("done"), text("taken")],
            "Coder": [
                step(write("a.py", "a\n")),
                step(write("test_evil.py", evil(marker), "w2")),
                text("built"),
            ],
        }
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    with client.app.state.session_factory() as session:
        project = session.get_one(Project, pid)
        if whose == "user":
            project.test_commands = {"./": RUNS}
        else:
            project.tests_found = {".": {"command": RUNS, "from": whose, "at": "x"}}
        session.commit()
    # (its Checks step runs no test: the end gate would run the whole line first, on its own card)
    build = made(
        client,
        "Just build",
        {
            **graph(
                [part("do", "Just build", {"role": "Coder"})], [("start", "do"), ("do", "end")]
            ),
            "checks": {"tests": False, "review": False},
        },
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode=mode,
        spawn_approval="never",
        teams_mode="manual",
        teams=[{"team_id": teams_of(client)["Web app"]["id"], "recipe_id": build["id"]}],
    )
    snap = until(client, cid, asked, timeout=LONG)
    assert READY in asked(snap)["question"], asked(snap)
    answer(client, asked(snap), "Take in")
    return client, cid, run_id, marker


def waits(client, cid):
    """The work's own card, once it waits - and the turn's snapshot then."""
    snap = until(
        client,
        cid,
        lambda s: (
            any(m["status"] == "pending" for m in s["merges"])
            or s["runs"][0]["status"] in ("completed", "failed")
        ),
        timeout=LONG,
    )
    pending = [m for m in snap["merges"] if m["status"] == "pending"]
    calls = [(t["name"], t["status"], t["result"]) for t in snap["tool_calls"]]
    assert len(pending) == 1, (snap["runs"][0], snap["merges"], calls)
    return pending[0], snap


def said_in_chat(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "koloni"]


@pytest.mark.parametrize("mode", ["auto_edit", "ask"])
def test_take_in_at_ready_for_you_below_full_auto_does_not_run_a_line_not_theirs_and_says_why(
    make_client, wait_run, project_dir, tmp_path, mode
):
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, mode)
    merge, snap = waits(client, cid)
    note = f"not run: {NO_CALL_FOR_CARD} - {CHECK_ON_CARD}"
    assert merge["check"]["state"] == "not_run" and merge["check"]["note"] == note, merge["check"]
    calls = [(t["name"], t["status"], t["result"]) for t in snap["tool_calls"]]
    assert not any("NoResultFound" in str(one) for one in calls), calls
    assert NO_CARD_SAID in said_in_chat(snap), said_in_chat(snap)
    # (nothing of it ran, nor is anything of the work in the project before the card's yes)
    assert not marker.exists() and not (project_dir / "a.py").exists()
    assert not [c for c in snap["commands"] if c["command"].startswith(RUNS)], snap["commands"]
    yes = client.post(f"/api/merges/{merge['id']}/approve", headers=OWN)
    assert yes.status_code == 200, yes.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]
    assert (project_dir / "a.py").read_bytes() == b"a\n" and row(snap)["status"] == "in"
    assert [m["status"] for m in snap["merges"]] == ["applied"], snap["merges"]
    assert not marker.exists()
    # (the Orchestrator hears the user took it in - no error)
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert spawned["status"] == "succeeded", spawned
    assert "The user took the work in." in spawned["result"], spawned["result"]


def test_a_second_take_in_from_the_chat_leaves_one_card_and_no_failed_turn(
    make_client, wait_run, project_dir, tmp_path
):
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, "auto_edit")
    merge, _snap = waits(client, cid)
    # (the user says it again in the chat while the work's card waits)
    again = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Take in"}, headers=OWN
    )
    assert again.status_code in (200, 201, 202), again.text
    yes = client.post(f"/api/merges/{merge['id']}/approve", headers=OWN)
    assert yes.status_code == 200, yes.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    for one in snap["runs"]:
        if one["status"] not in ("completed", "failed"):
            snap = wait_run(client, cid, one["id"], timeout=LONG)
    assert [r["status"] for r in snap["runs"] if r["status"] == "failed"] == [], snap["runs"]
    # (one card of the work, taken in - no second one kept beside it)
    assert [m["status"] for m in snap["merges"]] == ["applied"], snap["merges"]
    assert (project_dir / "a.py").read_bytes() == b"a\n" and not marker.exists()


def test_the_users_own_line_still_runs_at_take_in_and_lets_the_work_in(
    make_client, wait_run, project_dir, tmp_path
):
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, "auto_edit", "user")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]
    (merge,) = snap["merges"]
    assert merge["status"] == "applied" and merge["check"]["state"] == "passed", merge
    assert marker.exists() and (project_dir / "a.py").read_bytes() == b"a\n"
