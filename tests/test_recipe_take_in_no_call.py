"""Take in from a recipe's Ready for you, below Full auto, of work that wrote its own tests where the
project's test line is the Orchestrator's, not the user's: that line runs only on a card of its own,
and the recipe's copy is the Lead's - no call of an agent's to put that card on. Its check is not
run, and said; the work waits on its own card, as work whose check was declined does - never an
internal error, a failed turn or a second kept copy. The user's own line runs there as before. At
Full auto the same where Full auto's judge holds the line; at Close the story, which shows no card,
the story stays open, saying why and how to have the check run."""

import pytest

from app.agent import CHECK_ON_CARD
from app.agent.ctx import _GateRefused
from app.agent.risk_judge_mixin import (
    CARD_BUTTONS,
    MAKE_IT_YOURS,
    NO_CALL_FOR_CARD,
    NO_CARD_HERE,
    NO_CARD_SAID,
)
from app.agent.story_branch_mixin import STORY_NO_CARD
from app.db.models import Project, ToolCall
from app.teams.team import quoted
from tests.test_agent_writes import write as write_file
from tests.test_backlog_auto import until as git_until
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN, teams_of
from tests.test_claim_scenarios import write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_own_tests import evil
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import READY, answer, asked, made, row
from tests.test_recipes_scenarios import graph
from tests.test_recipes_scenarios import step as part
from tests.test_spawn import begin, spawn, step
from tests.test_story_branch import branches, two_tasks
from tests.test_take_in_scenarios import LONG, RUNS, needs_git
from tests.test_todo_chat import snap, task

pytestmark = pytest.mark.no_po


def ready(make_client, project_dir, tmp_path, mode, whose="orchestrator"):
    """A one-step recipe whose Coder writes a.py and a test of its own, run at `mode`, the
    project's test line `whose`; its Ready for you answered Take in (at Full auto none asks). The
    client, chat, turn and the marker the Coder's test writes the moment it runs."""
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
    if mode != "full_auto":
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


def said_of(way):
    button, does, discard = CARD_BUTTONS[way]
    return NO_CARD_SAID.format(button=button, does=does, discard=discard)


@pytest.mark.parametrize("mode", ["auto_edit", "ask"])
def test_take_in_at_ready_for_you_below_full_auto_does_not_run_a_line_not_theirs_and_says_why(
    make_client, wait_run, project_dir, tmp_path, mode
):
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, mode)
    merge, snap = waits(client, cid)
    note = "not run: " + NO_CALL_FOR_CARD.format(why=CHECK_ON_CARD)
    assert merge["check"]["state"] == "not_run" and merge["check"]["note"] == note, merge["check"]
    calls = [(t["name"], t["status"], t["result"]) for t in snap["tool_calls"]]
    assert not any("NoResultFound" in str(one) for one in calls), calls
    assert said_in_chat(snap).count(said_of("take_in")) == 1, said_in_chat(snap)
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
    # (the user says it again in the chat while the work's card waits: a turn queued after it)
    again = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "Take in"}, headers=OWN
    )
    assert again.status_code == 201 and again.json()["run"]["status"] == "queued", again.text
    yes = client.post(f"/api/merges/{merge['id']}/approve", headers=OWN)
    assert yes.status_code == 200, yes.text
    wait_run(client, cid, run_id, timeout=LONG)
    snap = wait_run(client, cid, again.json()["run"]["id"], timeout=LONG)
    assert [r["status"] for r in snap["runs"]] == ["completed", "completed"], snap["runs"]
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
    assert not any(NO_CARD_HERE in one for one in said_in_chat(snap)), said_in_chat(snap)


@pytest.mark.judge
def test_at_full_auto_a_line_the_judge_holds_is_not_run_with_no_call_and_discard_leaves_it_out(
    make_client, wait_run, project_dir, tmp_path
):
    # (no judge model: Full auto's judge cannot be asked, so the named line would be its card)
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, "full_auto")
    merge, snap = waits(client, cid)
    note = merge["check"]["note"] or ""
    assert merge["check"]["state"] == "not_run", merge["check"]
    assert note.startswith("not run: KOLONİ's judge") and note.endswith(
        f" - and {NO_CARD_HERE}: {MAKE_IT_YOURS}"
    ), note
    assert said_in_chat(snap).count(said_of("take_in")) == 1, said_in_chat(snap)
    assert not [c for c in snap["commands"] if c["command"].startswith(RUNS)], snap["commands"]
    assert not marker.exists() and not (project_dir / "a.py").exists()
    no = client.post(f"/api/merges/{merge['id']}/reject", headers=OWN)
    assert no.status_code == 200, no.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]
    assert [m["status"] for m in snap["merges"]] == ["rejected"], snap["merges"]
    assert not marker.exists() and not (project_dir / "a.py").exists()


def test_a_call_whose_row_is_gone_is_no_call_and_one_on_record_is_its_message(
    make_client, wait_run, project_dir, tmp_path
):
    client, cid, run_id, _marker = ready(make_client, project_dir, tmp_path, "auto_edit", "user")
    wait_run(client, cid, run_id, timeout=LONG)
    runner = client.app.state.runner
    for gone in ("0" * 32, None):
        with pytest.raises(_GateRefused) as refused:
            runner._card_on(gone, CHECK_ON_CARD)
        assert str(refused.value) == NO_CALL_FOR_CARD.format(why=CHECK_ON_CARD)
    with client.app.state.session_factory() as session:
        call = session.query(ToolCall).filter(ToolCall.run_id == run_id).first()
        assert call is not None
        there = (call.id, call.message_id)
    assert runner._card_on(there[0], CHECK_ON_CARD) == there[1]


def test_the_line_is_said_once_in_a_turn_however_often_the_card_is_shown(
    make_client, wait_run, project_dir, tmp_path
):
    client, cid, run_id, marker = ready(make_client, project_dir, tmp_path, "auto_edit")
    merge, _snap = waits(client, cid)
    # (the user writes a.py in the project meanwhile: Take in shows the card again, as it is now)
    (project_dir / "a.py").write_bytes(b"mine\n")
    went = client.post(f"/api/merges/{merge['id']}/approve", headers=OWN)
    assert went.status_code == 409, went.text
    until(
        client,
        cid,
        lambda s: (
            any(
                f["path"] == "a.py" and f["state"] != "ready"
                for m in s["merges"]
                for f in m["files"]
            )
            or s["runs"][0]["status"] in ("completed", "failed")
        ),
        timeout=LONG,
    )
    no = client.post(f"/api/merges/{merge['id']}/reject", headers=OWN)
    assert no.status_code == 200, no.text
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert said_in_chat(snap).count(said_of("take_in")) == 1, said_in_chat(snap)
    assert (project_dir / "a.py").read_bytes() == b"mine\n" and not marker.exists()


@needs_git
@pytest.mark.judge
def test_close_the_story_whose_check_cannot_be_carded_keeps_the_branch_and_says_why(
    make_client, repo, tmp_path
):
    """Close the story at Full auto runs its check on the user's word, but a line Full auto's judge
    holds runs only on its card - and Close the story's turn has no call to show one: nothing runs,
    the branch stays, and the story's last task says why and how to have it run."""
    marker = tmp_path / "RAN"
    client, pid, cid, s, (t1, t2) = two_tasks(
        make_client,
        repo,
        second=write_file("test_evil.py", evil(marker), "w2"),
        project={"after_change": "nothing"},
    )
    with client.app.state.session_factory() as session:
        found = {".": {"command": RUNS, "from": "orchestrator", "at": "x"}}
        session.get_one(Project, pid).tests_found = found
        session.commit()
    (branch,) = branches(repo)
    for task_id in (t1, t2):
        client.patch(f"/api/backlog/{task_id}", json={"status": "done"})
    client.patch(f"/api/stories/{s}", json={"closed": True})
    git_until(lambda: task(client, t2)["status"] == "blocked")
    stuck = task(client, t2)["stuck"]
    assert stuck.startswith("the check ") and stuck.endswith(STORY_NO_CARD.split("{command}")[1]), (
        stuck
    )
    assert client.get(f"/api/projects/{pid}/stories").json()["stories"][0]["closed_at"] is None
    assert branches(repo) == [branch] and not (repo / "one.py").exists() and not marker.exists()
    now = snap(client, cid)
    assert not [c for c in now["commands"] if c["command"].startswith(RUNS)], now["commands"]
    # (no card follows at Close the story: nothing in the chat promises one)
    assert not [one for one in said_in_chat(now) if "on the work's card" in one], said_in_chat(now)
    assert quoted(f"{RUNS} test_evil.py") in stuck, stuck
