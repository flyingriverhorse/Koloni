"""Every agent the Orchestrator opens works on a git branch of its own (step 6, S2): in a plain chat
answer, unasked, `koloni/<role>-<6 of its id>`; where git holds none for it (no repository, HEAD
on no branch, no commit yet) it works in the project itself, as the owner's own Claude Code session
does in such a folder, and the Orchestrator is told the fact - never a plain copy. A candidate's, a recipe's, a job's and a To-do turn's agents keep the copy of
their kind (unchanged here)."""

import pytest

from app.agent import take_in_gates
from app.agent.take_in_mixin import NO_PLACE_TOLD
from app.db.models import Agent, Merge
from tests.test_chat_flow import text
from tests.test_first_commit import hostile  # noqa: F401
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git, ready, start
from tests.test_take_in_tool import edit

pytestmark = needs_git


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)
    monkeypatch.setattr(take_in_gates, "BRANCH_ALWAYS", True)  # (its rest of S2b turns it on)


CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
LEAD = [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")]


def coder_of(client, cid):
    with client.app.state.session_factory() as session:
        return session.query(Agent).filter(Agent.role_name == "Coder").one()


def waiting_card(client, run_id):
    """The Coder's card, once it waits (its work committed on its branch)."""

    def card():
        with client.app.state.session_factory() as session:
            return session.query(Merge).filter(Merge.run_id == run_id).all()

    until_true(lambda: any(one.status == "interrupted" and one.branch for one in card()), 20)
    (merge,) = [one for one in card() if one.status == "interrupted"]
    return merge


def test_a_coder_gets_a_branch_unasked(make_client, wait_run, project_dir):
    ready(project_dir)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    merge = waiting_card(client, run_id)
    coder = coder_of(client, cid)
    branch = f"koloni/coder-{coder.id[:6]}"
    assert merge.branch["name"] == branch and not merge.branch["dirty"], merge.branch
    assert branch in git(project_dir, "branch", "--list", branch)
    assert "two" in (project_dir / "lines.txt").read_text()  # (nothing in the project yet)


def in_the_project(client, cid, run_id, project_dir, wait_run, why):
    """The Coder wrote in the project itself, nothing waits on a card, and its opener heard why."""
    snap = wait_run(client, cid, run_id, 30)
    (edited,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    assert edited["status"] == "succeeded", edited
    assert "TWO-agent" in (project_dir / "lines.txt").read_text()
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    head = NO_PLACE_TOLD.split("{why}")[0]
    assert head in spawned["result"] and why in spawned["result"], spawned["result"]
    assert "works in the project itself" in spawned["result"]
    with client.app.state.session_factory() as session:
        assert session.query(Merge).filter(Merge.run_id == run_id).count() == 0
        assert coder_of(client, cid).copy["state"] == "no_branch"


def test_a_project_with_no_repository_its_coder_writes_in_it_and_the_orchestrator_hears_why(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, project_dir, wait_run, "git repository")


def test_a_detached_head_its_coder_writes_in_the_project_and_the_orchestrator_hears_why(
    make_client, wait_run, project_dir
):
    ready(project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    in_the_project(client, cid, run_id, project_dir, wait_run, "branch")


def test_with_take_in_off_a_coder_keeps_its_plain_copy(
    make_client, wait_run, project_dir, monkeypatch
):
    # (a turn whose Orchestrator takes nothing in itself - a To-do task's, a job's: as with the
    # suite's switch off - keeps the copy of its kind)
    monkeypatch.setattr(take_in_gates, "ON", False)
    ready(project_dir)
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    with client.app.state.session_factory() as session:
        assert all(not one.branch for one in session.query(Merge).filter(Merge.run_id == run_id))


@pytest.mark.parametrize("named", [None, "fix-two"])
def test_a_whole_answer_stopped_mid_work_leaves_a_commit_and_a_waiting_card(
    make_client, wait_run, project_dir, named
):
    # (the work ends as a commit on its branch AND on a card the user sees - unasked or named)
    from tests.conftest import Gate

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("still at it"))]
    spawn = {"role": "Coder", "task": "do it", **({"on_branch": named} if named else {})}
    lead = [step(call("spawn_agent", spawn, "s")), text("done")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    held.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    held.release()
    wait_run(client, cid, run_id, 30)
    branch = f"koloni/{named}" if named else f"koloni/coder-{coder_of(client, cid).id[:6]}"
    until_true(lambda: "TWO-agent" in git(project_dir, "show", f"{branch}:lines.txt"), 20)
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()
    merge = waiting_card(client, run_id)
    assert merge.branch["name"] == branch and merge.taken.get("waits"), (merge.branch, merge.taken)
    assert [one["path"] for one in merge.files] == ["lines.txt"], merge.files


def test_a_woken_answer_takes_a_living_coders_branch_in(make_client, wait_run, project_dir):
    from tests.conftest import Gate
    from tests.test_wake_scenarios import woken_one

    gate = Gate()
    ready(project_dir)
    lead = [
        step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": True}, "s")),
        text("Coder is at work"),
        step(call("take_in", {"agent": "Coder"}, "t")),
        text("taken in"),
    ]
    coder = [step(edit("two", "TWO-agent")), gate.step(text("Done: changed lines.txt."))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    assert snap["runs"][0]["status"] == "completed"
    gate.release()
    woken = woken_one(client, cid, 30)
    assert woken.woken_by == run_id
    until_true(lambda: "TWO-agent" in (project_dir / "lines.txt").read_text(), 20)
    assert "koloni/coder-" in git(project_dir, "log", "-1", "--format=%s")


def test_a_coder_ended_by_an_error_leaves_its_work_on_a_waiting_card(
    make_client, wait_run, project_dir
):
    from app.llm.model_client import ModelUnavailable

    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), ModelUnavailable("model server unreachable: refused")]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=LEAD)
    wait_run(client, cid, run_id, 30)
    merge = waiting_card(client, run_id)
    assert merge.branch["name"].startswith("koloni/coder-") and merge.taken.get("waits"), (
        merge.taken
    )
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


def test_after_a_repository_is_made_the_next_coder_gets_a_branch(
    make_client, wait_run, project_dir, hostile
):
    lead = [*LEAD, *LEAD]
    coder = [step(edit("two", "TWO-agent")), text("Done."), step(edit("three", "3")), text("Done.")]
    client, pid, cid, run_id = start(make_client, project_dir, coder, lead=lead)
    snap = wait_run(client, cid, run_id, 30)
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert "works in the project itself" in spawned["result"]
    assert not (project_dir / ".git").exists()  # (KOLONİ makes none by itself)
    # (the user's click: “Make this a git repository”)
    assert client.post(f"/api/projects/{pid}/git-start").status_code == 200
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, again.json()["run"]["id"], 30)
    merge = waiting_card(client, again.json()["run"]["id"])
    assert merge.branch["name"].startswith("koloni/coder") and merge.taken.get("waits")
    assert "three" in (project_dir / "lines.txt").read_text()  # (on its card, not in the project)
