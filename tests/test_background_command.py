"""Task 8 (0.1.11): the API Orchestrator's run_command in the background - answered at once, run
as its own call runs it (list, judge, cards), read with command_output, stopped with stop_command
or the turn's Stop, held to the chat's spawn_max_parallel; at its end KOLONİ's note wakes it and
its call's result is what it printed."""

import asyncio
import json
from types import SimpleNamespace

from sqlalchemy import select

from app.agent.risk_judge_mixin import RiskJudgeMixin
from app.agent.words import COMMAND_ENDED, COMMAND_LATER, COMMAND_STOPPED
from app.db.models import ToolCall
from app.llm.model_client import StepResult, ToolCallRequest
from tests.conftest import Gate
from tests.fakes import Script, ScriptedExecutor
from tests.test_background_spawn import said_in, tool_result
from tests.test_chat_flow import text
from tests.test_command_output import ONCE
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def later(command, id="k1"):
    return step(call("run_command", {"command": command, "background": True}, id))


def row_id(client, provider_id="k1"):
    with client.app.state.session_factory() as session:
        return session.scalar(select(ToolCall.id).where(ToolCall.provider_call_id == provider_id))


def executor_started(client):
    """Whether a command runs and has printed something."""
    return any(said for _cid, said in client.app.state.runner.commands._live.values())


def on(client, tool, id="k1", running=True, call_as=None, **more):
    """A step that calls `tool` on the background command `id` started - its id read as it runs
    (`running`: once it runs; else at once, as of one that has ended)."""

    async def asked(on_delta):
        while running and not executor_started(client):  # (a stand-in starts at once)
            await asyncio.sleep(0.01)
        given = json.dumps({"id": row_id(client, id), **more})
        return StepResult("", [ToolCallRequest(call_as or f"{tool}-{id}", tool, given)], 1, 1)

    return asked


def once_over(client, tool, call_as, id="k1", **more):
    """A step that calls `tool` on the background command `id` started, once it is over."""

    async def asked(on_delta):
        while row_id(client, id) not in client.app.state.runner._commands_over:
            await asyncio.sleep(0.01)
        return await on(client, tool, id, running=False, call_as=call_as, **more)(on_delta)

    return asked


def test_a_background_command_answers_at_once_and_its_end_wakes_the_orchestrator(
    make_client, wait_run, project_dir
):
    gate = Gate()
    executor = ScriptedExecutor([Script(["building...\n", "built\n"], hold=gate)])
    client, model = make_client(
        {"Lead": [later("make build"), text("started it"), text("read it")]}, executor=executor
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and s["commands"])
    assert snap["commands"][0]["status"] == "running" and snap["runs"][0]["status"] == "running"
    call_id = row_id(client)
    assert tool_result(model.calls_of["Lead"][1], "k1") == COMMAND_LATER.format(id=call_id)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    last = model.calls_of["Lead"][-1]
    assert len(model.calls_of["Lead"]) == 3
    assert said_in(last, COMMAND_ENDED.format(id=call_id, status="succeeded")) == 1
    assert "built" in tool_result(last, "k1")  # its call's result is what it printed
    assert snap["commands"][0]["status"] == "exited"


def test_command_output_reads_it_while_it_runs_and_stop_command_stops_it(
    make_client, wait_run, project_dir
):
    gate = Gate()
    executor = ScriptedExecutor([Script(["first line\n"], hold=gate)])
    client, model = make_client({"Lead": []}, executor=executor)
    model.by_agent["Lead"] += [  # (its steps name the command by the id it was given)
        later("make serve"),
        step(call("list_dir", {}, "l1")),  # (it goes on)
        on(client, "command_output"),
        on(client, "stop_command"),
        on(client, "command_output", running=False, call_as="o2"),
        text("stopped it"),
        text("read its end"),
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    gate.release()
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    read = tool_result(model.calls_of["Lead"][3], "command_output-k1")
    assert "runs in the background" in read and "first line" in read
    stopped = tool_result(model.calls_of["Lead"][4], "stop_command-k1")
    assert stopped == f"Command {row_id(client)} is stopped."
    after = tool_result(model.calls_of["Lead"][5], "o2")  # (its record's, once stopped)
    assert "has ended (" in after and "first line" in after, after
    assert executor.killed
    assert snap["commands"][0]["status"] in ("killed", "interrupted")
    (its,) = [one for one in snap["tool_calls"] if one["id"] == row_id(client)]
    assert (its["status"], its["result"]) == ("interrupted", COMMAND_STOPPED)  # (not "running")


def test_a_background_command_stopped_while_it_is_checked_is_said_stopped(
    make_client, wait_run, project_dir, monkeypatch
):
    """Stopped before it is on record (Full auto's judge looks at it still): its call ends on
    record, and command_output says stop_command stopped it."""
    checked = []

    async def held(_self, _ctx, _command, _cwd, _root, found, **_more):
        checked.append(True)
        await asyncio.Event().wait()  # (till it is stopped)
        return found

    monkeypatch.setattr(RiskJudgeMixin, "_risk_judged", held)
    executor = ScriptedExecutor([])
    client, model = make_client({"Lead": []}, executor=executor)

    async def stop_once_checked(on_delta):
        while not checked:
            await asyncio.sleep(0.01)
        return await on(client, "stop_command", running=False, call_as="s1")(on_delta)

    model.by_agent["Lead"] += [
        later("make x"),
        stop_once_checked,
        on(client, "command_output", running=False, call_as="o1"),
        text("stopped it"),
        text("spare"),  # (where something wakes it once more)
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    call_id, calls = row_id(client), model.calls_of["Lead"]
    assert tool_result(calls[2], "s1") == f"Command {call_id} is stopped."
    read = tool_result(calls[3], "o1")
    assert read == f"Command {call_id} ended before it started: stop_command stopped it."
    (its,) = [one for one in snap["tool_calls"] if one["id"] == call_id]
    assert (its["status"], its["result"]) == ("interrupted", COMMAND_STOPPED)
    assert snap["commands"] == [] and executor.started == []


def test_a_background_command_that_ended_is_read_from_its_record_and_not_stopped_again(
    make_client, wait_run, project_dir
):
    """Codex P2 on PR #32: read by the id it was given once it has ended - from its end on, not
    only while it runs - and a stop_command then says it is over. Its since is checked as a
    server's is."""
    gate = Gate()
    executor = ScriptedExecutor([Script(["building...\n", "built\n"], hold=gate)])
    client, model = make_client({"Lead": []}, executor=executor)
    model.by_agent["Lead"] += [
        later("make build"),
        text("started it"),
        on(client, "command_output", running=False, call_as="o1"),  # (its end woke it)
        on(client, "command_output", running=False, call_as="o2", until="never printed"),
        on(client, "stop_command", running=False, call_as="s1"),
        on(client, "command_output", running=False, call_as="b1", since=-1),
        on(client, "command_output", running=False, call_as="b2", since=True),
        text("read it"),
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and s["commands"])
    gate.release()
    until(client, cid, lambda s: s["commands"][0]["status"] == "exited")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    calls = model.calls_of["Lead"]
    read = tool_result(calls[3], "o1")
    assert "has ended (exited" in read and "built" in read, read
    seen = tool_result(calls[4], "o2")  # (at once, not its 30 s: it is over)
    assert seen.startswith("Not seen: it is no longer running.") and "has ended" in seen, seen
    stopped = tool_result(calls[5], "s1")
    assert stopped == f"Command {row_id(client)} has already ended: there is nothing to stop."
    assert executor.killed == []
    bad = "error: argument since must be a whole number, 0 or more"
    assert tool_result(calls[6], "b1") == tool_result(calls[7], "b2") == bad
    until(client, cid, lambda s: not client.app.state.runner._commands_over)  # (the turn's end)


def test_a_background_command_refused_before_it_was_on_record_is_said_ended(
    make_client, wait_run, project_dir
):
    """Its plan refused (no such folder) before its record was written: command_output and
    stop_command on the id it was given say it ended - not that no such command runs."""
    client, model = make_client({"Lead": []}, executor=ScriptedExecutor([]))
    model.by_agent["Lead"] += [
        step(call("run_command", {"command": "make x", "cwd": "nope", "background": True}, "k1")),
        once_over(client, "command_output", "o1"),
        once_over(client, "stop_command", "s1"),
        text("read it"),
        text("spare"),  # (where its end's note wakes it once more)
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    call_id, calls = row_id(client), model.calls_of["Lead"]
    read = tool_result(calls[2], "o1")
    assert read == f"Command {call_id} ended before it started: its call's result says why."
    stopped = tool_result(calls[3], "s1")
    assert stopped == f"Command {call_id} has already ended: there is nothing to stop."
    assert snap["commands"] == []


def test_an_ended_background_command_read_on_the_users_word_is_not_given_again(
    make_client, wait_run, project_dir
):
    """As a server's (`_recallable_call`): a line that names .env is read for that once - its
    call's result -, not given again by command_output."""
    (project_dir / ".env").write_text("DB_PASSWORD=hunter2hunter2\n", encoding="utf-8")
    executor = ScriptedExecutor([Script(["config loaded: db pass hunter2hunter2 ok\n"])])
    client, model = make_client({"Lead": []}, executor=executor)
    model.by_agent["Lead"] += [
        later("node --env-file=.env server.js"),
        once_over(client, "command_output", "o1"),
        text("read it"),
        text("spare"),  # (where its end's note wakes it once more)
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["proposed"])
    (asked,) = snap["commands"]
    approved = client.post(
        f"/api/commands/{asked['id']}/approve", json={"remember": False}, headers=ORIGIN
    )
    assert approved.status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert tool_result(model.calls_of["Lead"][2], "o1") == f"error: {ONCE}"


def test_a_background_command_is_its_orchestrators_alone(make_client):
    """Not on record yet (its check) or ended before it was: another agent of the turn - a
    sub-agent has stop_command too - finds none by its id; its own Orchestrator does."""
    client, _model = make_client({"Lead": []})
    runner = client.app.state.runner
    lead = SimpleNamespace(run_id="r", agent_id="lead")
    helper = SimpleNamespace(run_id="r", agent_id="coder")
    runner._commands_later["a" * 32] = ("r", "lead", None)  # (checked still)
    runner._commands_over["b" * 32] = ("r", "lead")  # (ended before it was on record)
    for one in ("a" * 32, "b" * 32):
        assert runner._command_later_of(lead, one) == (one, None)
        assert runner._command_later_of(helper, one) is None


def test_an_ordinary_command_of_the_turn_is_no_background_one_to_command_output(
    make_client, wait_run, project_dir
):
    gate = Gate()
    executor = ScriptedExecutor([Script(["x\n"]), Script(["b\n"], hold=gate)])
    client, model = make_client({"Lead": []}, executor=executor)
    model.by_agent["Lead"] += [
        step(call("run_command", {"command": "make x"}, "r1")),
        later("make b"),
        text("started it"),
        on(client, "command_output", id="r1", running=False),  # (the background one's end woke it)
        text("read it"),
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and len(s["commands"]) == 2)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    said = tool_result(model.calls_of["Lead"][4], "command_output-r1")
    assert said.startswith(
        "error: no command that keeps running in this conversation has the id"
    ), said


def test_the_turns_stop_kills_a_background_command(make_client, wait_run, project_dir):
    gate = Gate()
    executor = ScriptedExecutor([Script(["working\n"], hold=gate)])
    client, model = make_client(
        {"Lead": [later("make long"), text("started it"), text("never")]}, executor=executor
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and s["commands"])
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    snap = wait_run(client, cid, run_id)
    gate.release()
    assert snap["runs"][0]["status"] == "cancelled"
    assert executor.killed and snap["commands"][0]["status"] in ("killed", "interrupted")
    assert len(model.calls_of["Lead"]) == 2  # no step after the Stop


def test_a_background_command_over_after_its_turns_end_is_not_kept(
    make_client, wait_run, project_dir
):
    """Stopped with the turn, its process slow to die: over after the turn's end, nothing of it
    is kept for a command_output nobody can call any more."""
    gate = Gate()
    executor = ScriptedExecutor([Script(["working\n"], hold=gate, kill_seconds=0.5)])
    client, model = make_client(
        {"Lead": [later("make long"), text("started it"), text("never")]}, executor=executor
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and s["commands"])
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    gate.release()
    runner = client.app.state.runner
    until(client, cid, lambda s: not runner._commands_later)  # (its task over)
    assert runner._commands_over == {}


def test_background_commands_are_held_to_the_chats_ceiling(make_client, wait_run, project_dir):
    gate = Gate()
    executor = ScriptedExecutor([Script(["a\n"], hold=gate), Script(["b\n"])])
    client, model = make_client(
        {"Lead": [later("make a", "k1"), later("make b", "k2"), text("one runs"), text("ended")]},
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=1)
    until(client, cid, lambda s: len(model.calls_of["Lead"]) >= 3)
    refused = tool_result(model.calls_of["Lead"][2], "k2")
    assert refused.startswith("error: 1 of your commands run in the background already")
    assert row_id(client, "k1") in refused  # (the one at work named)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one[0] for one in executor.started] == ["make a"]


def test_its_card_waits_while_the_orchestrator_goes_on_and_a_no_is_its_note(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(["x\n"])])
    client, model = make_client(
        {"Lead": [later("make deploy"), text("asked for it"), text("heard the no")]},
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["proposed"])
    until(client, cid, lambda s: len(model.calls_of["Lead"]) >= 2)  # it went on meanwhile
    (asked,) = snap["commands"]
    assert client.post(f"/api/commands/{asked['id']}/reject", headers=ORIGIN).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert executor.started == []
    assert said_in(model.calls_of["Lead"][-1], "ended (denied)") == 1


def test_background_is_offered_to_the_api_orchestrator_at_its_own_work_only(
    make_client, wait_run, project_dir
):
    client, model = make_client({"Lead": [text("hi")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    run = next(t for t in model.tool_args[0] if t["function"]["name"] == "run_command")
    assert "background" in run["function"]["parameters"]["properties"]
    runner = client.app.state.runner
    asked = SimpleNamespace(name="run_command")
    lead = SimpleNamespace(
        depth=0,
        answering=False,
        discussion=False,
        model=SimpleNamespace(),
        run_id=run_id,
        tools=("run_command",),
        agent_id="x",
        role="Lead",
    )
    assert runner._command_offered_later(lead, asked, {"background": True})
    assert not runner._command_offered_later(
        lead, asked, {"background": True, "keep_running": True}
    )
    for no in (
        {"depth": 1},
        {"answering": True},
        {"model": SimpleNamespace(native=True)},
        {"tools": ()},
    ):
        assert not runner._command_offered_later(
            SimpleNamespace(**{**vars(lead), **no}), asked, {"background": True}
        )
