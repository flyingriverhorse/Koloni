"""0.1.11: a command has no time limit by default, so one that runs to its end (not a server) is
stopped alone from its row - the user's Stop, from the app's own page: its process ends as at the
turn's Stop, its record says the user stopped it, and its agent is told so as its result and goes
on; the turn is not ended. A CLI's own command keeps its own Stop (it ends that CLI's turn)."""

import pytest

from app.agent.words import COMMAND_ENDED
from app.shell.foreground import STOPPED, STOPPED_NOTE
from tests.conftest import Gate
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import NO_ORIGIN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import write
from tests.test_background_command import row_id
from tests.test_background_quiet import quiet, wait_for
from tests.test_background_spawn import said_in
from tests.test_chat_flow import start_in_mode, text
from tests.test_parallel import until
from tests.test_proof_background_scenarios import held, rows_of, soon  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import begin
from tests.test_spawn import begin as begin_lead

OWN = {"Origin": "http://127.0.0.1:8790"}


def test_its_rows_stop_ends_the_command_alone_and_its_agent_goes_on(
    make_client, wait_run, project_dir
):
    gate = Gate()  # (never released: it would run for good)
    executor = ScriptedExecutor([Script(["serving on 0.0.0.0\n"], hold=gate)])
    client, model = make_client(
        [cmd("python serve.py"), text("It was stopped; I go on without it.")], executor=executor
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    command_id = snap["commands"][0]["id"]
    # (from the app's own page only)
    assert client.post(f"/api/commands/{command_id}/stop", headers=NO_ORIGIN).status_code == 403
    assert client.post(f"/api/commands/{command_id}/stop", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]  # (it went on)
    (command,) = snap["commands"]
    assert command["status"] == "killed" and executor.killed == [command_id]
    assert command["output"] == "serving on 0.0.0.0\n" + STOPPED_NOTE  # (the record says so)
    (call,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert call["status"] == "failed" and call["result"].startswith(f"error: {STOPPED}\n")
    assert "serving on 0.0.0.0" in call["result"]
    told = model.calls[-1][-1]  # (its agent's next step was told it)
    assert told["role"] == "tool" and told["content"].startswith(f"error: {STOPPED}")
    # Over: nothing to stop.
    assert client.post(f"/api/commands/{command_id}/stop", headers=OWN).status_code == 409


def test_the_turns_stop_still_ends_the_turn(make_client, wait_run, project_dir):
    gate = Gate()
    executor = ScriptedExecutor([Script(["working\n"], hold=gate)])
    client, model = make_client([cmd("make long"), text("never")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert STOPPED_NOTE not in snap["commands"][0]["output"]  # (not the row's Stop)
    assert len(model.calls) == 1  # (no step after it)


@pytest.mark.usefixtures("soon")
def test_its_rows_stop_on_kolonis_own_test_run_says_it_stopped_and_frees_the_machine(
    make_client, wait_run, project_dir, gate
):
    executor = ScriptedExecutor([held(gate, "....\n")])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)  # (the suite goes on after the answer)
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    assert (
        client.post(f"/api/commands/{snap['commands'][0]['id']}/stop", headers=OWN).status_code
        == 200
    )
    (row,) = wait_for(
        lambda: [one for one in rows_of(client, cid, run_id) if one["state"] != "running"]
    )
    assert (row["state"], row["text"]) == ("not_run", "Tests not finished: stopped"), row
    wait_for(lambda: not client.app.state.runner.checking(run_id))
    assert client.app.state.runner._test_slot.taken == 0  # (released once)


def test_its_rows_stop_on_a_background_command_is_its_end_note_and_ends_its_watch(
    make_client, wait_run, project_dir
):
    gate = Gate()
    executor = ScriptedExecutor([Script(["building...\n"], hold=gate)])
    client, model = make_client(
        {"Lead": [quiet("make build", minutes=60), text("started it"), text("heard it ended")]},
        executor=executor,
    )
    runner = client.app.state.runner
    cid, run_id = begin_lead(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    assert runner._quiet  # (its silence watched)
    assert (
        client.post(f"/api/commands/{snap['commands'][0]['id']}/stop", headers=OWN).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (
        said_in(
            model.calls_of["Lead"][-1], COMMAND_ENDED.format(id=row_id(client), status="failed")
        )
        == 1
    )
    assert runner._quiet == {}
