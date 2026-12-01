"""What a live test prints when a turn does not finish in time (tests.test_live._stuck):
each agent's state and last tool call, and what the turn is waiting on. Checked here, on
real snapshots of held turns, so that it tells something the day a live turn stalls.

And a sub-agent that is stuck (0.1.11): its own clock - one that moves nothing of its work for
its minutes is told once, then stopped (`LimitsMixin._agent_moved`, `_agent_due`)."""

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.agent.limits_mixin import AGENT_IDLE, AGENT_IDLE_NUDGE, AGENT_NUDGE
from app.agent.words import STOP_FINISHED
from app.config import load_settings
from app.db import models
from app.main import create_app
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_backlog_auto import until as until_true
from tests.test_chat_flow import text
from tests.test_lead_decides import fire
from tests.test_live import _stuck
from tests.test_parallel import statuses, until
from tests.test_questions import OWN
from tests.test_spawn import begin, call, spawn, step
from tests.test_team_requests_scenarios import agent
from tests.turn_helpers import HeldClock


def test_a_stalled_turn_says_who_stands_where_and_what_it_waits_on(
    make_client, wait_run, project_dir
):
    a = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Coder", "do A"), text("done")],
            "Coder": [step(call("list_dir", {}, "l1")), a.step(text("Looked."), partial="Lo")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    a.wait_partial()
    snap = until(
        client,
        cid,
        lambda s: any(m["status"] == "streaming" and m["content"] for m in s["messages"]),
    )
    said = _stuck(snap)
    a.release()
    wait_run(client, cid, run_id)
    lines = said.splitlines()
    assert lines[0] == "the run did not finish in time. Turn: running."
    assert lines[1:4] == [
        "Agents:",
        "- Lead (Lead role, Local · fake-model): waiting; last tool call: spawn_agent "
        '{"role": "Coder", "task": "do A"} - running',
        "- Coder (Coder role, Local · fake-model): running; last tool call: list_dir {} - "
        "succeeded",
    ]
    assert lines[4:] == [
        "Waiting on:",
        "- the tool call spawn_agent of Lead (running)",
        "- the model of Coder: 2 characters of its message written so far",
    ]


def test_a_turn_waiting_for_the_user_says_for_what(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1"),
                    call("spawn_agent", {"role": "Reviewer", "task": "look"}, "s2"),
                ),
                text("done"),
            ],
            "Coder": [text("A done")],
            "Reviewer": [
                step(call("ask_user", {"question": "Strict or lenient?"}, "q")),
                text("looked"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="ask")
    snap = until(client, cid, lambda s: s["questions"] and statuses(s).get("Coder") == "proposed")
    waiting = _stuck(snap).split("Waiting on:\n")[1].splitlines()
    assert "- your approval to open Coder" in waiting
    assert '- your answer to Reviewer: "Strict or lenient?"' in waiting
    assert "the run did not finish in time. Turn: waiting_approval." in _stuck(snap)
    client.post(
        f"/api/questions/{snap['questions'][0]['id']}/answer",
        json={"answer": "strict"},
        headers=OWN,
    )
    coder = next(x for x in snap["agents"] if x["name"] == "Coder")
    client.post(f"/api/agents/{coder['id']}/approve")
    wait_run(client, cid, run_id)


def test_an_agent_at_work_with_nothing_open_is_named_too(make_client, wait_run, project_dir):
    a = Gate()
    client, model = make_client([a.step(text("done"))])  # held before its first word
    cid, run_id = begin(client, project_dir, mode="full_auto")
    a.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    said = _stuck(snap)
    a.release()
    wait_run(client, cid, run_id)
    assert "- Lead (Lead role, Local · fake-model): running; no tool call yet" in said
    assert said.endswith(
        "Waiting on:\n- the model of Lead: no open call and nothing written yet (its first "
        "token, or a CLI that has said nothing)"
    )


def test_a_snapshot_it_cannot_read_still_gives_a_message():
    assert _stuck({}).startswith("the run did not finish in time")
    odd = {
        "runs": [{}],
        "agents": [{"id": 1}],
        "tool_calls": [{"agent_id": 1, "arguments": None}],
        "messages": [{"status": "streaming", "content": None}],
        "questions": [{}],
    }
    assert _stuck(odd).startswith("the run did not finish in time")


# --- a sub-agent's own clock (0.1.11) -------------------------------------------------------------


class Quiet(ScriptedModel):
    """A CLI session for every agent: the Lead opens a Coder and, once it is back, answers with
    what it heard of it; the Coder makes `calls` one at a time - its first at once, each next
    once the test lets it (`let`) - then says nothing more, with nothing open: idle."""

    session = True

    def __init__(self, *calls):
        super().__init__([])
        self.calls = list(calls) or [("list_dir", {})]
        self.allowed, self.leads = 1, 0
        self.results: list[str] = []
        self.lead_heard = ""

    def let(self):
        self.allowed += 1

    async def run_session(
        self,
        model_id,
        messages,
        tools,
        call_tool,
        on_text,
        on_message=None,
        effort=None,
        on_live=None,
    ):
        done = SimpleNamespace(input_tokens=5, output_tokens=1, model=None)
        if "Your name here is" in str(messages[0]["content"]):  # (the Coder)
            for i, (name, args) in enumerate(self.calls):
                while self.allowed <= i:
                    await asyncio.sleep(0.01)
                self.results.append((await call_tool(name, json.dumps(args)))[1])
            await asyncio.sleep(3600)
            return done
        self.leads += 1
        if self.leads == 1:
            await call_tool("spawn_agent", json.dumps({"role": "Coder", "task": "look around"}))
        else:
            self.lead_heard = str(messages)
        await on_text("done")
        return done


@pytest.fixture
def quiet(settings_env, project_dir):
    """A watched turn of a Quiet Lead and Coder, every clock held: (client, cli, cid, run_id,
    the Coder's id), once the Coder's first call is back."""
    opened = []

    def make(*calls):
        cli = Quiet(*calls)
        client = TestClient(
            create_app(load_settings(settings_env), model=cli), base_url="http://127.0.0.1:8790"
        )
        client.__enter__()
        opened.append(client)
        client.app.state.runner.call_later = HeldClock(agents=True)
        client.headers["Origin"] = OWN["Origin"]
        cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
        until_true(lambda: cli.results)
        coder = agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["id"]
        return client, cli, cid, run_id, coder

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def clock_of(client, agent_id):
    return client.app.state.runner._agent_clocks.get(agent_id)


def quiet_spell(client, agent_id, back=timedelta(minutes=11)):
    """Its minutes go by with no sign of it: its last word or call on record put `back` past them
    (a CLI session is under way while it is heard from), then its clock."""
    runner = client.app.state.runner
    with runner._factory() as session:
        session.get_one(models.Agent, agent_id).last_event_at = models.now() - back
        session.commit()
    fire(client, clock_of(client, agent_id))


def heard_later(client, agent_id):
    return client.app.state.runner._heard_later.get(agent_id, [])


IDLE_TOLD = AGENT_IDLE_NUDGE.format(minutes=10)


def test_a_watched_sub_agent_that_moves_nothing_is_told_at_ten_minutes_then_stopped(
    quiet, wait_run
):
    client, cli, cid, run_id, coder = quiet(("list_dir", {}), ("list_dir", {}))
    runner = client.app.state.runner
    # (what its opener is told after a stop of KOLONİ's own: the advice too, as after a loop's)
    runner._one_tier_up = lambda child, after_check=False: "\n\nOne tier up: a stronger model"
    first = clock_of(client, coder)
    assert first.delay == 10 * 60.0  # (a turn the user watches)
    quiet_spell(client, coder)  # (ten minutes, and nothing of its work moved: it is told)
    again = clock_of(client, coder)
    assert again is not None and again is not first
    cli.let()  # (its next call: the same as its first, so no move - and it hears the word)
    until_true(lambda: len(cli.results) == 2)
    assert IDLE_TOLD in cli.results[1], cli.results
    assert clock_of(client, coder) is again and not again.cancelled
    quiet_spell(client, coder)  # (ten minutes more: stopped)
    snap = wait_run(client, cid, run_id, timeout=30)
    found = agent(snap, "Coder")
    assert (found["status"], found["error"]) == ("failed", AGENT_IDLE.format(minutes=10)), found
    assert "Coder failed: stopped: nothing of its work moved for 10 minutes" in cli.lead_heard
    assert "One tier up: a stronger model" in cli.lead_heard, cli.lead_heard
    assert snap["runs"][0]["status"] == "completed" and snap["questions"] == []


def test_a_session_cli_heard_from_within_its_minutes_is_under_way(quiet):
    # (its model's time - a long think, a big argument written - shows nothing else of it)
    client, cli, cid, run_id, coder = quiet(("list_dir", {}), ("list_dir", {}))
    fire(client, clock_of(client, coder))  # (its last call is within the minutes)
    assert heard_later(client, coder) == [] and clock_of(client, coder) is not None
    # (the stamp of the call that set its clock comes a moment after it: no sign - it is told at
    # its minutes, not at twice them)
    quiet_spell(client, coder, back=timedelta(minutes=10) - timedelta(seconds=5))
    assert heard_later(client, coder) == [IDLE_TOLD]
    client.post(f"/api/runs/{run_id}/cancel")


def test_told_by_the_loop_guard_a_quiet_spell_after_it_moved_is_told_not_stopped(quiet):
    gone, sub = ("read_file", {"path": "gone.py"}), ("list_dir", {"path": "sub"})
    client, cli, cid, run_id, coder = quiet(*[gone] * 5, sub, sub)
    for n in range(2, 7):
        cli.let()
        until_true(lambda n=n: len(cli.results) == n)
    assert AGENT_NUDGE.format(tool="read_file") in cli.results[4]  # (the loop guard's word)
    quiet_spell(client, coder)  # (it moved since: one quiet spell is told, not stopped)
    assert heard_later(client, coder) == [IDLE_TOLD], cli.results
    cli.let()
    until_true(lambda: len(cli.results) == 7)
    assert IDLE_TOLD in cli.results[6]
    assert agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["status"] == "running"
    client.post(f"/api/runs/{run_id}/cancel")


def test_told_it_was_quiet_a_later_quiet_spell_after_it_moved_is_told_again(quiet):
    sub = ("list_dir", {"path": "sub"})
    client, cli, cid, run_id, coder = quiet(("list_dir", {}), sub, sub)
    quiet_spell(client, coder)  # (told)
    cli.let()  # (real work: a call that brings something new)
    until_true(lambda: len(cli.results) == 2)
    assert IDLE_TOLD in cli.results[1]
    quiet_spell(client, coder)  # (a later quiet spell: told again, not stopped)
    assert heard_later(client, coder) == [IDLE_TOLD], cli.results
    cli.let()
    until_true(lambda: len(cli.results) == 3)
    assert IDLE_TOLD in cli.results[2]
    assert agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["status"] == "running"
    client.post(f"/api/runs/{run_id}/cancel")


@pytest.mark.parametrize(
    "how", ["polls its command", "polls its service", "polls its agent", "fails"]
)
def test_one_that_waits_on_its_own_command_is_not_stopped_for_polling_it(quiet, wait_run, how):
    # (command_output on its own command that still runs says the same each time)
    same = ("read_file", {"path": "gone.py"}) if how == "fails" else ("list_dir", {})
    client, cli, cid, run_id, coder = quiet(*[same] * 25)
    runner = client.app.state.runner
    with runner._factory() as session:
        session.add(
            models.Agent(  # (an agent it opened, still at work)
                run_id=run_id,
                role_name="Tester",
                name="Tester",
                parent_agent_id=coder,
                depth=2,
                tools=[],
            )
            if how == "polls its agent"
            else models.Command(
                run_id=run_id,
                agent_id=coder,
                command="pytest --long",
                location="host",
                timeout_seconds=7200,
                status="running",
                keep_running=how == "polls its service",
            )
        )
        session.commit()
    cli.allowed = 25

    def coder_now():
        return agent(client.get(f"/api/conversations/{cid}").json(), "Coder")

    until_true(lambda: len(cli.results) == 25 or coder_now()["status"] == "failed")
    if how == "fails":  # (the same failure five times is not an honest wait: told, then stopped)
        assert AGENT_NUDGE.format(tool="read_file") in cli.results[4]
        # (its 10th result carries its last step's word, 0.1.11; its 11th call ends it, not run)
        assert len(cli.results) == 10 and coder_now()["error"].startswith(
            "stopped going round in circles: read_file failed 5 times"
        ), cli.results
        wait_run(client, cid, run_id, timeout=30)
        return
    # (told at its 11th poll; at its 22nd it goes on, its counts dropped - its command still runs)
    assert AGENT_NUDGE.format(tool="list_dir") in cli.results[10]
    assert len(cli.results) == 25 and coder_now()["status"] == "running", coder_now()
    client.post(f"/api/runs/{run_id}/cancel")


def test_the_users_stop_and_kolonis_own_do_not_cross(quiet, wait_run):
    client, _cli, cid, run_id, coder = quiet()
    runner = client.app.state.runner

    async def both():  # (the user's Stop, and the agent's clock at the same moment)
        first = await runner.stop_agent(coder)
        return first, await runner.stop_agent(coder, failed=AGENT_IDLE.format(minutes=10))

    assert client.portal.call(both) == (None, STOP_FINISHED.format(name="Coder"))
    found = agent(wait_run(client, cid, run_id, timeout=30), "Coder")
    assert (found["status"], found["error"]) == ("cancelled", "stopped by the user"), found


def test_an_unwatched_sub_agents_clock_is_the_apps_minutes(client):
    client.headers.update(OWN)
    assert client.put("/api/unattended", json={"stuck_minutes": 45}).status_code == 200
    runner = client.app.state.runner
    clock = runner.call_later = HeldClock(agents=True)
    night = SimpleNamespace(
        agent_id="a1", run_id="r1", depth=1, answering=False, discussion=None, model=None
    )
    runner._away_jobs["r1"] = "lead"  # (a night's job: nobody is there to watch it)
    runner._agent_moved(night, arm=True)
    runner._away_jobs.pop("r1")
    runner._agent_moved(SimpleNamespace(**{**vars(night), "agent_id": "a2"}), arm=True)
    assert [t.delay for t in clock.set] == [45 * 60.0, 10 * 60.0]
    for one in ("a1", "a2"):
        runner._agent_clock_off(one)
    assert runner._agent_clocks == {} and all(t.cancelled for t in clock.set)


def test_a_cli_working_with_its_own_tools_has_no_clock_of_its_own(client):
    # (KOLONİ does not see its own reads: it is stopped only where it calls a tool of KOLONİ's)
    runner = client.app.state.runner
    clock = runner.call_later = HeldClock(agents=True)
    native = SimpleNamespace(
        agent_id="a1",
        run_id="r1",
        depth=1,
        answering=False,
        discussion=None,
        model=SimpleNamespace(native=True),
    )
    runner._agent_moved(native, arm=True)
    runner._agent_due(native)  # (one set before it ran on its own tools: nothing)
    assert (clock.set, runner._agent_clocks, runner._circling_told) == ([], {}, set())


@pytest.mark.parametrize("what", ["command", "step", "card", "agent"])
def test_what_is_under_way_keeps_an_agents_clock_from_ending_it(quiet, what):
    from app.db.models import Agent, Command, Message, Question

    client, _cli, cid, run_id, coder = quiet()
    row = {
        "command": lambda: Command(
            run_id=run_id,
            agent_id=coder,
            command="train --long",
            location="host",
            timeout_seconds=7200,
            status="running",
        ),
        "step": lambda: Message(
            conversation_id=cid,
            run_id=run_id,
            agent_id=coder,
            role="assistant",
            content="",
            status="streaming",
        ),
        "card": lambda: Question(
            run_id=run_id, agent_id=coder, question="Strict or lenient?", options=[]
        ),
        "agent": lambda: Agent(
            run_id=run_id,
            role_name="Tester",
            name="Tester",
            parent_agent_id=coder,
            depth=2,
            tools=[],
        ),
    }[what]()
    runner = client.app.state.runner
    with runner._factory() as session:
        session.add(row)
        session.commit()
    first = clock_of(client, coder)
    quiet_spell(client, coder)  # (no word or call of it for the minutes: only the row is busy)
    # (not told, not stopped: its clock starts again)
    assert coder not in runner._circling_told and clock_of(client, coder) not in (None, first)
    assert agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["status"] == "running"
    client.post(f"/api/runs/{run_id}/cancel")


def test_a_new_result_or_its_own_change_starts_its_clock_again(quiet, wait_run):
    client, cli, cid, run_id, coder = quiet(
        ("list_dir", {}),
        ("list_dir", {}),  # (the same call, the same result: no move)
        ("list_dir", {"path": "nowhere"}),  # (a new result)
        ("write_file", {"path": "a.txt", "content": "A"}),  # (its own change)
    )
    seen = [clock_of(client, coder)]
    for n in (2, 3, 4):
        cli.let()
        until_true(lambda n=n: len(cli.results) == n)
        seen.append(clock_of(client, coder))
    assert seen[1] is seen[0], cli.results  # (a repeat starts nothing again)
    assert seen[0].cancelled and seen[2] not in (None, seen[0]), cli.results
    assert seen[2].cancelled and seen[3] not in (None, seen[2]), cli.results
    client.post(f"/api/runs/{run_id}/cancel")
    wait_run(client, cid, run_id, timeout=20)


def test_the_orchestrator_has_no_such_clock(make_client, wait_run, project_dir):
    held = Gate()
    client, _model = make_client([step(call("list_dir", {}, "l1")), held.step(text("done"))])
    clock = client.app.state.runner.call_later = HeldClock(agents=True)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    held.wait_partial()
    assert client.app.state.runner._agent_clocks == {}
    assert not [t for t in clock.set if t.delay == 10 * 60.0]
    held.release()
    wait_run(client, cid, run_id)


def test_an_agent_that_ended_leaves_no_timer(make_client, wait_run, project_dir):
    held = Gate()
    client, _model = make_client(
        {"Lead": [spawn("Coder"), held.step(text("done"))], "Coder": [text("looked")]}
    )
    client.app.state.runner.call_later = HeldClock(agents=True)
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    held.wait_partial()  # (the Coder is back: its clock is still set)
    coder = agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["id"]
    fire(client, clock_of(client, coder))  # (its minutes, after it ended: nothing)
    assert clock_of(client, coder) is None  # (not set again)
    held.release()
    wait_run(client, cid, run_id)
    assert client.app.state.runner._agent_clocks == {}
