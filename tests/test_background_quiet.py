"""0.1.11: a background command of the API Orchestrator's that asked to be told of its silence
(`quiet_minutes`) wakes it with KOLONİ's note once per silent spell - again only after it prints
more -, none without the field, never past the command (stop_command, the turn's Stop, its end),
and the note is no tool result the loop guard counts. Minutes are made short here: a minute is
MINUTE seconds (`at_work_mixin`)."""

import asyncio
import time

import pytest
from sqlalchemy import select

from app.agent import at_work_mixin
from app.agent.words import COMMAND_ENDED, COMMAND_QUIET
from app.db.models import Agent
from tests.conftest import Gate, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_background_command import row_id
from tests.test_background_spawn import said_in, tool_result
from tests.test_chat_flow import text
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step


@pytest.fixture(autouse=True)
def short(monkeypatch):
    monkeypatch.setattr(at_work_mixin, "MINUTE", 0.3)
    monkeypatch.setattr(at_work_mixin, "QUIET_LOOK", 0.02)


def quiet(command, minutes=1, id="k1"):
    args = {"command": command, "background": True}
    if minutes is not None:
        args["quiet_minutes"] = minutes
    return step(call("run_command", args, id))


def note(client, minutes=1):
    return COMMAND_QUIET.format(id=row_id(client), minutes=minutes, s="" if minutes == 1 else "s")


def then(act, words, wait=0.0):
    """A step that waits `wait` seconds (the command stays silent meanwhile), does `act`, and
    says `words`."""

    async def asked(on_delta):
        await asyncio.sleep(wait)
        act()
        return text(words)

    return asked


def test_a_silent_background_command_wakes_the_orchestrator_once_per_silent_spell(
    make_client, wait_run, project_dir
):
    more, end = Gate(), Gate()
    executor = ScriptedExecutor([Script(["building...\n"], later=[(more, "half way\n")], hold=end)])
    client, model = make_client({"Lead": []}, executor=executor)
    runner, idle = client.app.state.runner, {}
    model.by_agent["Lead"] += [
        # (3 minutes: its first note comes well after "started it" is asked for)
        quiet("make build", minutes=3),
        text("started it"),
        # (silent 5 minutes more after the first note: no second one till it prints again)
        then(more.release, "still on it", wait=5 * at_work_mixin.MINUTE),
        then(end.release, "let it end"),
        # (the loop guard's counts, as the turn has them before its end forgets them)
        then(lambda: idle.update((one, c.idle) for one, c in runner._counts.items()), "it ended"),
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    calls = model.calls_of["Lead"]
    assert len(calls) == 5
    said = note(client, minutes=3)
    assert [said_in(one, said) for one in calls] == [0, 0, 1, 2, 2]
    assert said == (
        f"KOLONİ: your background command {row_id(client)} has printed nothing for 3 minutes and "
        f'still runs. Read it with command_output(id="{row_id(client)}"), stop it with '
        "stop_command if it hangs or waits for input, or let it run: you are told again only "
        "after it prints more."
    )
    assert said_in(calls[-1], COMMAND_ENDED.format(id=row_id(client), status="succeeded")) == 1
    assert "half way" in tool_result(calls[-1], "k1")  # (its result: what it printed)
    assert runner._quiet == {}  # (the spell armed after the second note went with it)
    # The loop guard: the notes are no calls - nothing repeated, no sign.
    with client.app.state.session_factory() as session:
        lead = session.scalars(select(Agent).where(Agent.run_id == run_id)).one()
    assert idle == {lead.id: 0} and lead.sign is None


def test_without_the_field_a_silent_command_wakes_nobody(make_client, wait_run, project_dir):
    end = Gate()
    executor = ScriptedExecutor([Script(["x\n"], hold=end)])
    client, model = make_client(
        {"Lead": [quiet("make long", minutes=None), text("started it"), text("ended")]},
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: statuses(s) == {"Lead": "waiting"} and s["commands"])
    runner = client.app.state.runner
    assert runner._quiet == {}
    command_id = snap["commands"][0]["id"]
    deadline = time.monotonic() + scaled(10)  # (silent past ten of its minutes)
    while time.monotonic() - runner.commands.heard_at(command_id) < 10 * at_work_mixin.MINUTE:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    end.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(model.calls_of["Lead"]) == 3
    assert not any("has printed nothing" in str(m["content"]) for m in model.calls_of["Lead"][-1])


@pytest.mark.parametrize("wrong", [0, 1441, True, "5", 2.5])
def test_quiet_minutes_out_of_bounds_is_a_tool_error(make_client, wait_run, project_dir, wrong):
    executor = ScriptedExecutor([])
    client, model = make_client(
        {"Lead": [quiet("make build", minutes=wrong), text("told")]}, executor=executor
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    said = tool_result(model.calls_of["Lead"][1], "k1")
    assert said == "error: quiet_minutes must be a whole number of minutes, 1 to 1440", said
    assert executor.started == [] and snap["commands"] == []


def test_stop_command_and_the_turns_stop_end_its_watch(make_client, wait_run, project_dir):
    gate = Gate()
    executor = ScriptedExecutor([Script(["x\n"], hold=gate), Script(["y\n"], hold=gate)])
    client, model = make_client({"Lead": []}, executor=executor)
    runner = client.app.state.runner

    async def stop_it(on_delta):
        from tests.test_background_command import on

        return await on(client, "stop_command")(on_delta)

    model.by_agent["Lead"] += [quiet("make one", minutes=60), stop_it, text("stopped it")]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert runner._quiet == {}
    # The turn's Stop: the command and its watch go with the turn.
    model.by_agent["Lead"] += [quiet("make two", minutes=60, id="k2"), text("started it")]
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "again"}).json()
    run_id = again["run"]["id"]
    until(client, cid, lambda s: [c["status"] for c in s["commands"]][-1:] == ["running"])
    spell = next(iter(runner._quiet.values()))
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202
    wait_run(client, cid, run_id)
    until(client, cid, lambda s: not runner._quiet and spell.done())
    assert spell.cancelled()
    gate.release()


def test_the_field_is_offered_beside_background_with_its_words(make_client, wait_run, project_dir):
    client, model = make_client({"Lead": [text("hi")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    (run,) = [t for t in model.tool_args[0] if t["function"]["name"] == "run_command"]
    offered = run["function"]["parameters"]["properties"]
    assert offered["quiet_minutes"] == {
        "type": "integer",
        "description": "Optional, with background: you are told if it prints nothing for this "
        "many minutes (1 to 1440) while it runs - once, and again only after it prints more.",
    }
    assert offered["background"]["description"] == (
        "Optional, true: the command starts and you go on at once - for one expected to run long "
        "(a whole test suite, a build). Read its output with command_output, stop it with "
        "stop_command - one that prints nothing or waits for input; you are told when it ends."
    )
