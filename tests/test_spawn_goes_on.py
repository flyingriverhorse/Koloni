"""The Orchestrator's spawn_agent goes on by default (step 4, S5): wherever the agent may outlive
the answer (`_outlives`: a plain chat answer of the user's or a woken one, an agent in a place of
its own), the answer does not wait for it - its report wakes the next one; `background: false`
waits, for a result this answer needs. Anywhere else a plain spawn is waited for, as before."""

import pytest

from app.agent import take_in_gates
from app.toolbox.tools_at_work import SPAWN_GOES_ON, SPAWN_WAIT_PROPERTY
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import a_repository  # noqa: F401  (each agent's branch)
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step
from tests.test_wake_scenarios import settled, woken_runs


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def spawn(role, task, id, **more):
    """`background=None`: the call says nothing of it - the default (`tests.fakes.waited`)."""
    return call("spawn_agent", {"role": role, "task": task, **more}, id)


def test_a_plain_spawn_goes_on_the_answer_ends_and_the_report_wakes_the_next(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, model = make_client(
        {
            "Lead": [
                step(spawn("Coder", "do A", "s1", background=None)),
                text("Coder is at work"),
                text("A is in"),
            ],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "running"}, statuses(snap)
    told = [m for m in model.calls_of["Lead"][1] if m.get("tool_call_id") == "s1"]
    assert told and "started" in str(told[0]["content"]).lower(), told
    (offered,) = [
        t["function"] for t in model.tool_args[0] if t["function"]["name"] == "spawn_agent"
    ]
    assert (
        SPAWN_GOES_ON in offered["description"]
        and "You wait while it works." not in offered["description"]
    )
    assert offered["parameters"]["properties"]["background"] == SPAWN_WAIT_PROPERTY
    gate.release()
    until(client, cid, lambda s: len(s["runs"]) == 2, timeout=10)
    settled(client, cid, 10)
    (woken,) = woken_runs(client, cid)
    assert woken.woken_by == run_id


def test_background_false_waits_for_the_agent_in_this_answer(make_client, wait_run, project_dir):
    gate = Gate()
    client, model = make_client(
        {
            "Lead": [step(spawn("Coder", "do A", "s1", background=False)), text("A says done")],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: statuses(s).get("Coder") == "running")
    snap = until(client, cid, lambda s: statuses(s).get("Lead") in ("running", "waiting"))
    assert snap["runs"][0]["status"] == "running"
    gate.release()
    wait_run(client, cid, run_id)
    assert woken_runs(client, cid) == []
    told = [m for m in model.calls_of["Lead"][1] if m.get("tool_call_id") == "s1"]
    assert "A done" in str(told[0]["content"]), told


def test_with_take_in_off_a_plain_spawn_is_waited_for_as_before(
    make_client, wait_run, project_dir, monkeypatch
):
    # (a turn whose Orchestrator takes nothing in itself - a To-do task's, a job's, a story's: as
    # with the suite's switch off - keeps the waited spawn)
    monkeypatch.setattr(take_in_gates, "ON", False)
    client, _model = make_client(
        {
            "Lead": [step(spawn("Coder", "do A", "s1", background=None)), text("x")],
            "Coder": [text("A done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "completed"}
    assert woken_runs(client, cid) == []


def test_the_orchestrator_is_told_its_answer_does_not_wait_and_when_to_wait():
    assert "does not wait" in SPAWN_GOES_ON
    said = SPAWN_WAIT_PROPERTY["description"]
    assert said.startswith("Optional, false: ") and "THIS answer" in said
    assert "Do not message it to ask whether it is done" in said
