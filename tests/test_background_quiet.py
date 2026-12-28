"""0.1.11: a background command of the API Orchestrator's that asked to be told of its silence
(`quiet_minutes`) wakes it with KOLONİ's note once per silent spell - again only after it prints
more -, none without the field, never past the command (stop_command, the turn's Stop, its end),
and the note is no tool result the loop guard counts. Minutes are made short here: a minute is
MINUTE seconds (`at_work_mixin`). The test drives the command's output and reads the notes on
record, so whichever step of the Orchestrator a note reaches, nothing waits on its order."""

import json
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agent import at_work_mixin
from app.agent.words import COMMAND_ENDED, COMMAND_QUIET
from app.db.models import Agent, Message
from app.llm.model_client import StepResult, ToolCallRequest
from tests.conftest import Gate, scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_background_command import on, row_id
from tests.test_background_spawn import said_in, tool_result
from tests.test_chat_flow import text
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step

MINUTE = 0.3


@pytest.fixture(autouse=True)
def short(monkeypatch):
    monkeypatch.setattr(at_work_mixin, "MINUTE", MINUTE)
    monkeypatch.setattr(at_work_mixin, "QUIET_LOOK", 0.02)


def quiet(command, minutes=1, id="k1"):
    args = {"command": command, "background": True}
    if minutes is not None:
        args["quiet_minutes"] = minutes
    return step(call("run_command", args, id))


def note(client, minutes=1):
    return COMMAND_QUIET.format(id=row_id(client), minutes=minutes, s="" if minutes == 1 else "s")


def notes(client, run_id):
    """KOLONİ's silence notes of the turn, on record."""
    with client.app.state.session_factory() as session:
        return session.scalars(
            select(Message.content)
            .where(Message.run_id == run_id, Message.content.like("%has printed nothing%"))
            .order_by(Message.created_at)
        ).all()


def wait_for(read, seconds=10.0):
    deadline = time.monotonic() + scaled(seconds)
    while not (found := read()):
        assert time.monotonic() < deadline, "never came"
        time.sleep(0.02)
    return found


def silent_for(client, minutes):
    """Wait while the running command stays silent `minutes` of its minutes more."""
    time.sleep(minutes * MINUTE)


def test_a_silent_background_command_wakes_the_orchestrator_once_per_silent_spell(
    make_client, wait_run, project_dir
):
    more, end = Gate(), Gate()
    executor = ScriptedExecutor([Script(["building...\n"], later=[(more, "half way\n")], hold=end)])
    words = [text(f"heard {n}") for n in range(6)]  # (its answers; not all are taken)
    client, model = make_client(
        {"Lead": [quiet("make build", minutes=2), *words]}, executor=executor
    )
    runner = client.app.state.runner
    cid, run_id = begin(client, project_dir, mode="full_auto")
    (first,) = wait_for(lambda: notes(client, run_id))
    assert (
        first
        == note(client, minutes=2)
        == (
            f"KOLONİ: your background command {row_id(client)} has printed nothing for 2 minutes and "
            f'still runs. Read it with command_output(id="{row_id(client)}"), stop it with '
            "stop_command if it hangs or waits for input, or let it run: you are told again only "
            "after it prints more."
        )
    )
    silent_for(client, 6)  # (still silent: no second note till it prints again)
    assert len(notes(client, run_id)) == 1
    more.release()
    wait_for(lambda: len(notes(client, run_id)) == 2)
    end.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(notes(client, run_id)) == 2  # (none past its end)
    last = model.calls_of["Lead"][-1]
    assert said_in(last, first) == 2  # (each read once it came)
    assert said_in(last, COMMAND_ENDED.format(id=row_id(client), status="succeeded")) == 1
    assert "half way" in tool_result(last, "k1")  # (its call's result: what it printed)
    assert runner._quiet == {}  # (the spell armed after the second note went with it)


def test_the_note_is_no_call_the_loop_guard_counts(make_client, wait_run, project_dir):
    """Notes answered with the same words, then a call: the words are the Orchestrator's own and
    counted as any (a sign from the third, `signs.SAID`); the notes are no calls - nothing
    repeated - and the call after them is not stopped. The test prints more after each note is
    read, till the Orchestrator has said its words three times."""
    gates = [Gate() for _ in range(6)]
    executor = ScriptedExecutor(
        [Script(["a\n"], later=[(gate, f"{n}\n") for n, gate in enumerate(gates)], hold=Gate())]
    )
    client, model = make_client({"Lead": []}, executor=executor)
    runner, idle = client.app.state.runner, {}

    async def last_words(on_delta):
        idle.update((one, c.idle) for one, c in runner._counts.items())
        await on_delta("Still running.")
        given = json.dumps({"id": row_id(client)})
        return StepResult("Still running.", [ToolCallRequest("s1", "stop_command", given)], 1, 1)

    model.by_agent["Lead"] += [
        quiet("make build"),
        text("Started."),
        text("Still running."),
        text("Still running."),
        last_words,
        text("Stopped it."),
    ]
    cid, run_id = begin(client, project_dir, mode="full_auto")
    for n, gate in enumerate(gates, 1):
        wait_for(lambda n=n: read(client, run_id) >= n or done(client, cid, run_id))
        if done(client, cid, run_id):
            break
        gate.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(notes(client, run_id)) >= 3
    with client.app.state.session_factory() as session:
        lead = session.scalars(select(Agent).where(Agent.run_id == run_id)).one()
    assert idle == {lead.id: 0}  # (no call repeated: the notes are none)
    assert lead.sign is not None and lead.sign["kind"] == "same_message", lead.sign
    stopped = tool_result(model.calls_of["Lead"][-1], "s1")
    assert stopped == f"Command {row_id(client)} is stopped."  # (the call ran: not stopped)


def read(client, run_id):
    """How many of the turn's silence notes its Orchestrator has read."""
    with client.app.state.session_factory() as session:
        return len(
            session.scalars(
                select(Message.id).where(
                    Message.run_id == run_id,
                    Message.content.like("%has printed nothing%"),
                    Message.delivered_at.is_not(None),
                )
            ).all()
        )


def done(client, cid, run_id):
    snap = client.get(f"/api/conversations/{cid}").json()
    return next(r["status"] for r in snap["runs"] if r["id"] == run_id) != "running"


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
    while time.monotonic() - runner.commands.heard_at(command_id) < 10 * MINUTE:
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
        "(a whole test suite, a build) - quiet_minutes tells you if it goes silent. Read its output "
        "with command_output, stop it with stop_command - one that prints nothing or waits for "
        "input; you are told when it ends."
    )


@pytest.mark.judge
def test_time_the_judge_takes_is_no_silence(make_client, wait_run, project_dir, monkeypatch):
    # (0.2.1: no card - a delete goes to Full auto's judge first; the time its answer takes is not
    # the command's: its minutes start as it runs)
    from tests.test_steering_cards import held_judge

    asked, release = held_judge(monkeypatch, "fine")
    end = Gate()
    executor = ScriptedExecutor([Script(["x\n"], hold=end)])
    words = [text(f"heard {n}") for n in range(4)]
    client, model = make_client(
        {"Lead": [quiet("rm -rf dist && make build", minutes=3), *words]}, executor=executor
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_for(lambda: asked)
    silent_for(client, 6)  # (twice its minutes while the judge looks: no note for that)
    assert notes(client, run_id) == [] and executor.started == []
    approved = datetime.now(UTC).replace(tzinfo=None)  # (it runs after this, never before)
    release.set()  # (its "fine": it runs)
    wait_for(lambda: notes(client, run_id))
    # Its minutes start as it runs: its note comes 3 of them after the judge's "fine" at the earliest.
    # (Read from the record: a look right after it runs came too late once on a slow runner - its
    # 0.9 s had passed, and the note it was owed was there.)
    with client.app.state.session_factory() as session:
        at = session.scalar(
            select(Message.created_at).where(
                Message.run_id == run_id, Message.content.like("%has printed nothing%")
            )
        )
    assert at.replace(tzinfo=None) - approved >= timedelta(seconds=3 * MINUTE - 0.05), (
        at,
        approved,
    )
    end.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert list(asked) == ["rm -rf dist && make build"]


def test_two_background_commands_are_each_watched_by_their_own_minutes(
    make_client, wait_run, project_dir
):
    one, two = Gate(), Gate()
    executor = ScriptedExecutor([Script(["a\n"], hold=one), Script(["b\n"], hold=two)])
    words = [text(f"heard {n}") for n in range(6)]
    client, model = make_client(
        {
            "Lead": [
                quiet("make a", minutes=1, id="k1"),
                quiet("make b", minutes=4, id="k2"),
                *words,
            ]
        },
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_max_parallel=2)
    said = wait_for(lambda: (found := notes(client, run_id)) and len(found) >= 2 and found)
    first = COMMAND_QUIET.format(id=row_id(client, "k1"), minutes=1, s="")
    second = COMMAND_QUIET.format(id=row_id(client, "k2"), minutes=4, s="s")
    # (Each by its own minutes; a slow machine tells both at once, in either order.)
    assert sorted(said) == sorted([first, second])
    one.release()
    two.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert client.app.state.runner._quiet == {}


def test_a_failure_inside_the_watch_does_not_end_the_turn(
    make_client, wait_run, project_dir, monkeypatch
):
    end = Gate()
    executor = ScriptedExecutor([Script(["x\n"], hold=end)])
    client, model = make_client(
        {"Lead": [quiet("make build"), text("started it"), text("it ended")]}, executor=executor
    )
    runner = client.app.state.runner

    def broken(_command_id):
        raise RuntimeError("a look that broke")

    monkeypatch.setattr(runner.commands, "heard_at", broken)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    wait_for(lambda: not runner._quiet)  # (the watch ended with its failure, nothing re-armed)
    end.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert notes(client, run_id) == []
    assert said_in(model.calls_of["Lead"][-1], "ended (succeeded)") == 1


def test_a_watch_is_not_armed_again_once_its_turns_door_is_shut(
    make_client, wait_run, project_dir, monkeypatch
):
    """Its turn ending (`_shut_door`) as a note is sent: no watch more, whatever comes."""
    # (no note before the door is shut, however slow the machine: one more would be armed)
    monkeypatch.setattr(at_work_mixin, "MINUTE", 600.0)
    more, end = Gate(), Gate()
    executor = ScriptedExecutor([Script(["a\n"], later=[(more, "b\n")], hold=end)])
    words = [text(f"heard {n}") for n in range(4)]
    client, model = make_client({"Lead": [quiet("make build"), *words]}, executor=executor)
    runner = client.app.state.runner
    cid, run_id = begin(client, project_dir, mode="full_auto")
    until(client, cid, lambda s: [c["status"] for c in s["commands"]] == ["running"])
    runner._door_shut.add(run_id)  # (as its turn's end would)
    monkeypatch.setattr(at_work_mixin, "MINUTE", MINUTE)
    wait_for(lambda: notes(client, run_id))
    wait_for(lambda: not runner._quiet)  # (its spell over, and none armed after it)
    more.release()
    silent_for(client, 3)
    assert not runner._quiet and len(notes(client, run_id)) == 1
    runner._door_shut.discard(run_id)
    end.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
