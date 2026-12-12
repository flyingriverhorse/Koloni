"""Every agent the Orchestrator opens works on a git branch of its own (step 6, S2): in a plain chat
answer, unasked, `koloni/<role>-<6 of its id>`; where git holds none for it (no repository, HEAD
on no branch, no commit yet) it changes nothing and is told why - never a plain copy in its place,
never the project. A candidate's, a recipe's, a job's and a To-do turn's agents keep the copy of
their kind (unchanged here)."""

import pytest

from app.agent import take_in_gates
from app.agent.take_in_mixin import NO_PLACE_TO_WRITE
from app.db.models import Agent, Merge
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import CHECK, LINES, git, needs_git, repository, start
from tests.test_take_in_tool import edit

pytestmark = needs_git


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)
    monkeypatch.setattr(take_in_gates, "BRANCH_ALWAYS", True)  # (S2b turns it on for all)


CODER = [step(edit("two", "TWO-agent")), text("Done: changed lines.txt.")]
LEAD = [step(call("spawn_agent", {"role": "Coder", "task": "do it"}, "s")), text("done")]


def ready(project_dir):
    """The project as `start` writes it, its first commit made: nothing of the user's uncommitted."""
    (project_dir / "lines.txt").write_bytes(LINES.encode())
    (project_dir / "check.py").write_bytes(CHECK.encode())
    repository(project_dir)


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


def test_a_project_with_no_repository_lets_no_agent_write_and_says_why(
    make_client, wait_run, project_dir
):
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    snap = wait_run(client, cid, run_id, 30)
    (edited,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    head = NO_PLACE_TO_WRITE.split("{why}")[0]
    assert edited["status"] in ("denied", "failed") and head in (edited["result"] or ""), edited
    assert "two" in (project_dir / "lines.txt").read_text()  # (nor written in the project)
    with client.app.state.session_factory() as session:
        assert session.query(Merge).filter(Merge.run_id == run_id).count() == 0


def test_a_detached_head_lets_no_agent_write_and_says_why(make_client, wait_run, project_dir):
    ready(project_dir)
    git(project_dir, "checkout", "-q", "--detach")
    client, _pid, cid, run_id = start(make_client, project_dir, CODER, lead=LEAD)
    snap = wait_run(client, cid, run_id, 30)
    (edited,) = [t for t in snap["tool_calls"] if t["name"] == "edit_file"]
    assert edited["status"] in ("denied", "failed") and "branch" in (edited["result"] or ""), edited
    assert "two" in (project_dir / "lines.txt").read_text()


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


def test_a_stopped_coder_with_unsaved_work_ends_as_a_commit_on_its_branch(
    make_client, wait_run, project_dir
):
    # (its card after a Stop of the whole answer is S2b's: found from the branch's ref - today an
    # Orchestrator-named branch gets none either; its work is on the branch, nothing lost)
    from tests.conftest import Gate

    held = Gate()
    ready(project_dir)
    coder = [step(edit("two", "TWO-agent")), held.step(text("still at it"))]
    client, _pid, cid, run_id = start(make_client, project_dir, coder, lead=LEAD)
    held.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    held.release()
    wait_run(client, cid, run_id, 30)
    branch = f"koloni/coder-{coder_of(client, cid).id[:6]}"
    until_true(lambda: "TWO-agent" in git(project_dir, "show", f"{branch}:lines.txt"), 20)
    assert "TWO-agent" not in (project_dir / "lines.txt").read_text()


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
