"""S2's second review, its leftovers (12 Dec 2026): what may write into the project is decided where
the answer ends, with no window; a stopped branch agent's work is on a card; what agents_at_work
lists can be messaged; every card kind is decided once, by its record."""

import asyncio

import pytest

from app.agent import AgentRunner, take_in_gates
from app.db.models import FileChange, Merge
from tests.conftest import Gate
from tests.test_background_spawn import ORIGIN, bg
from tests.test_branches import repo  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_outlive_scenarios import a_repository, coder_of, gone  # noqa: F401
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def test_a_no_copy_write_as_the_answer_ends_is_stopped_with_its_reason(
    make_client, wait_run, project_dir, monkeypatch
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work")],
            "Coder": [gate.step(step(write("leak.txt", "x"))), text("A done")],
        }
    )

    async def too_big(self, ctx, owner, name, left):
        return None, "too_big"

    real, slowed = AgentRunner._git_after, []

    async def slow_after(self, run_id, cid, root):  # (the window after its record ended)
        slowed.append(run_id)
        await asyncio.sleep(1.5)
        return await real(self, run_id, cid, root)

    monkeypatch.setattr(AgentRunner, "_made_copy", too_big)
    monkeypatch.setattr(AgentRunner, "_git_after", slow_after)
    # (a plain copy's agent, made at its first write: one on a branch has its place first)
    monkeypatch.setattr(AgentRunner, "_gets_branch", lambda self, ctx: False)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    wait_run(client, cid, run_id)  # (completed on record; its end still under way)
    assert slowed == [run_id]
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] not in ("running", "waiting"))
    assert not (project_dir / "leak.txt").exists()
    assert statuses(snap)["Coder"] == "failed"
    assert "it got no copy or branch of its own" in (coder_of(snap)["error"] or ""), coder_of(snap)
    gone(client, run_id)


@pytest.mark.parametrize("how", ["own", "everything"])
def test_b_a_stopped_branch_agents_work_is_on_a_card(make_client, wait_run, repo, how):  # noqa: F811
    gate = Gate()
    on_branch = {"role": "Coder", "task": "do A", "background": True, "on_branch": "fix"}
    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", on_branch, "s1")), text("Coder is at work")],
            "Coder": [step(write("shared.txt", "one")), gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, repo, mode="full_auto")
    gate.wait_partial()
    coder = coder_of(wait_run(client, cid, run_id))
    stop = f"/api/agents/{coder['id']}/stop" if how == "own" else "/api/hold"
    assert client.post(stop, headers=ORIGIN).status_code in (200, 204)
    gone(client, run_id)
    with client.app.state.session_factory() as session:
        cards = [
            (m.status, (m.branch or {}).get("name"), [f["path"] for f in m.files])
            for m in session.query(Merge).all()
        ]
    assert cards == [("interrupted", "koloni/fix", ["shared.txt"])], cards
    client.post("/api/hold/resume", headers=ORIGIN)
    gate.release()


def test_c_what_agents_at_work_lists_can_be_messaged(make_client, wait_run, project_dir):
    from tests.test_background_spawn import tool_result

    gate = Gate()
    client, model = make_client(
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                text("Coder is at work"),
                step(call("message_agent", {"to": "Coder", "message": "also do B"}, "m1")),
                text("told it"),
            ],
            "Coder": [
                gate.step(step(call("read_file", {"path": "hello.py"}, "r1"))),
                text("A done"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    wait_run(client, cid, run_id)
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "tell the Coder"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    said = tool_result(model.calls_of["Lead"][-1], "m1")
    assert not said.startswith("error"), said
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    assert any("also do B" in str(m["content"]) for m in model.calls_of["Coder"][-1])
    gone(client, run_id)


def test_d_a_file_change_closed_on_record_is_decided_once(make_client, wait_run, project_dir):
    from tests.conftest import set_settings
    from tests.test_agent_writes import STANDING, edit, read, standing, wait_status
    from tests.test_chat_flow import start

    standing(project_dir)  # (a file that steers agents: its card at Auto-edit)
    client, _model = make_client([edit(STANDING), text("done")])
    set_settings(client, lead_work="itself")  # (the Orchestrator writes: its card is the user's)
    cid, run_id = start(client, project_dir, "say hello instead")
    change = wait_status(client, cid, "waiting_approval")["file_changes"][0]
    with client.app.state.session_factory() as session:  # (closed on record, its waiter on)
        session.get_one(FileChange, change["id"]).status = "rejected"
        session.commit()
    late = client.post(f"/api/file-changes/{change['id']}/approve", headers=ORIGIN)
    assert late.status_code == 409, late.text
    assert "'hi'" in read(project_dir, STANDING)  # (no later yes wrote it)
    client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN)
    wait_run(client, cid, run_id)
