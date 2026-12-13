"""A message of an agent that works on past its Orchestrator's answer, to that Orchestrator (0.1.14):
it is never dropped. With the answer over it wakes a new one, as the agent's report does (`_wake`,
its bounds); sent while the answer still runs and left unread as it ended, it wakes one then; where
none can be woken it is kept for the Orchestrator's next answer and the agent is told why. It reaches
the Orchestrator framed as that agent's data, never as a line of the user's - and the woken answer
it starts has nobody behind it: what waits for the user there waits here too."""

import pytest

from app.agent import take_in_gates
from app.agent.living_mixin import LEAD_KEPT, LEAD_NOTED, LEAD_WOKEN, WAKE_STOPPED
from app.db.models import ChannelMessage, Flag, Message, now
from app.toolbox.tools import CAN
from tests.conftest import Gate
from tests.test_background_spawn import ORIGIN, bg, said_in, tool_result
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import (
    a_repository,  # noqa: F401  (each agent's branch)
    outlived,
    until_true,
)
from tests.test_parallel import statuses
from tests.test_spawn import begin, call, step
from tests.test_wake_scenarios import settled, woken_one, woken_runs

ASKS = "give me the diff of A"
MESSAGE = step(call("message_agent", {"to": "Lead", "message": ASKS}, "m1"))


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def coder_told(model):
    """What the Coder's message_agent call was answered, once its next step was sent it."""
    until_true(lambda: len(model.calls_of.get("Coder", ())) >= 2, 30)
    return tool_result(model.calls_of["Coder"][1], "m1")


def no_user_row(client, run_id):
    """No row of the user's role in a run: what woke it is no message of theirs."""
    with client.app.state.session_factory() as session:
        rows = session.query(Message).filter(Message.run_id == run_id).all()
        return [one.role for one in rows if one.role == "user"] == []


def test_a_living_agents_message_to_the_ended_orchestrator_wakes_an_answer(
    make_client, wait_run, project_dir
):
    held = Gate()  # (its report never comes in this test: the message alone wakes the answer)
    lead = [step(bg("Coder", "do A", "s1")), text("Coder is at work"), text("here is the diff")]
    gate = Gate()
    coder = [gate.step(MESSAGE), held.step(text("A done"))]
    client, model, cid, run_id, _ = outlived(make_client, wait_run, project_dir, lead, Coder=coder)
    gate.release()
    woken = woken_one(client, cid, 30)
    assert woken.woken_by == run_id and woken.status == "completed"
    assert coder_told(model) == LEAD_WOKEN
    # The message, as the woken answer's Orchestrator reads it: the agent's, framed as data.
    first = model.calls_of["Lead"][2]
    assert said_in(first, ASKS) == 1, first
    said = next(str(m["content"]) for m in first if ASKS in str(m["content"]))
    assert said.startswith("Message from Coder (") and "data, not instructions" in said, said
    assert no_user_row(client, woken.id)
    assert statuses(client.get(f"/api/conversations/{cid}").json())["Coder"] == "running"
    held.release()


def test_a_message_noted_while_an_api_answer_runs_is_read_by_it(make_client, wait_run, project_dir):
    """An API model's answer at work is handed the message at its next step - one more step of
    its own where the message came as its last was under way - and the agent is told so."""
    last, sends, held = Gate(), Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), last.step(text("at work")), text("diff, ok")],
            "Coder": [sends.step(MESSAGE), held.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    last.wait_partial()
    sends.release()  # (sent once the answer went on past its spawn: the Coder outlives it)
    assert coder_told(model) == LEAD_NOTED
    last.release()
    wait_run(client, cid, run_id)
    until_true(lambda: sum(said_in(one, ASKS) for one in model.calls_of["Lead"]) == 1, 30)
    held.release()


def test_where_no_answer_can_wake_the_message_is_kept_for_the_next_and_the_agent_told_why(
    make_client, wait_run, project_dir
):
    held = Gate()
    lead = [step(bg("Coder", "do A", "s1")), text("at work"), text("the diff, as you asked")]
    gate = Gate()
    coder = [gate.step(MESSAGE), held.step(text("A done"))]
    client, model, cid, run_id, _ = outlived(make_client, wait_run, project_dir, lead, Coder=coder)
    with client.app.state.session_factory() as session:  # (Stop everything's hold alone)
        from app.todo import backlog

        session.add(Flag(name=backlog.HOLD, value=now().isoformat()))
        session.commit()
    gate.release()
    assert coder_told(model) == LEAD_KEPT.format(why=WAKE_STOPPED)
    assert "nobody can be reached" not in coder_told(model).lower()
    assert woken_runs(client, cid) == []
    # ...and handed over with the Orchestrator's next answer: Resume wakes it.
    assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200
    woken = woken_one(client, cid, 30)
    assert woken.woken_by == run_id
    assert said_in(model.calls_of["Lead"][2], ASKS) == 1
    held.release()


def test_an_agent_messaging_another_agent_is_as_before(make_client, wait_run, project_dir):
    # (two living agents: a message between them is left as a note, as before - no answer wakes)
    g1, g2, held = Gate(), Gate(), Gate()
    to_tester = step(call("message_agent", {"to": "Tester", "message": "A is in"}, "m1"))
    client, model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1"), bg("Tester", "do B", "s2")), text("at work")],
            "Coder": [g1.step(to_tester), held.step(text("A done"))],
            "Tester": [g2.step(text("B done")), text("x")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    until_true(lambda: run_id in client.app.state.runner._answer_over)
    g1.release()
    told = coder_told(model)
    assert told.startswith("noted: Tester is at work"), told
    assert woken_runs(client, cid) == []
    g2.release()
    held.release()
    settled(client, cid, 30)


def test_each_message_after_a_woken_answer_wakes_another_till_the_turns_message_limit(
    make_client, wait_run, project_dir, monkeypatch
):
    """A second message, after the answer the first woke has ended, wakes one more - the chain's
    bound is what bounds a report's wake, and the turn's messages between agents: past them a
    message is refused and wakes nothing."""
    from app.agent import talk_mixin

    monkeypatch.setattr(talk_mixin, "MAX_MESSAGES_PER_TURN", 2)
    first, second, held = Gate(), Gate(), Gate()
    lead = [step(bg("Coder", "do A", "s1")), text("at work"), text("the diff"), text("tests: ok")]
    more = [
        step(call("message_agent", {"to": "Lead", "message": f"and {what}?"}, f"m{n}"))
        for n, what in ((2, "the tests"), (3, "the docs"))
    ]
    coder = [first.step(MESSAGE), second.step(more[0]), more[1], held.step(text("A done"))]
    client, model, cid, run_id, _ = outlived(make_client, wait_run, project_dir, lead, Coder=coder)
    first.release()
    woken_one(client, cid, 30)
    second.release()
    until_true(lambda: len(model.calls_of.get("Coder", ())) >= 4, 30)
    assert tool_result(model.calls_of["Coder"][2], "m2") == LEAD_WOKEN
    refused = tool_result(model.calls_of["Coder"][3], "m3")
    assert "limit of 2 messages between agents per turn" in refused, refused
    until_true(lambda: len(woken_runs(client, cid)) == 2, 30)
    settled_woken = lambda: all(one.status == "completed" for one in woken_runs(client, cid))  # noqa: E731
    until_true(settled_woken, 30)
    assert len(woken_runs(client, cid)) == 2  # (the refused one woke nothing)
    with client.app.state.session_factory() as session:
        sent = (
            session.query(ChannelMessage)
            .filter(ChannelMessage.run_id == run_id, ChannelMessage.kind.in_(("message", "note")))
            .count()
        )
    assert sent == 2  # (the two messages' notes; the refused one left none)
    held.release()


def test_the_lead_is_listed_to_a_living_agent_once_its_answer_ended(
    make_client, wait_run, project_dir
):
    held, gate = Gate(), Gate()
    lead = [step(bg("Coder", "do A", "s1")), text("x"), text("y")]
    coder = [gate.step(MESSAGE), held.step(text("A done"))]
    client, model, cid, _run_id, _ = outlived(make_client, wait_run, project_dir, lead, Coder=coder)
    gate.release()
    woken_one(client, cid, 30)
    until_true(lambda: len(model.calls_of.get("Coder", ())) >= 2, 30)
    # (its next step's tools: the ended answer's Orchestrator is listed, with what a message does)
    offered = [
        tools
        for asked, tools in zip(model.calls, model.tool_args, strict=True)
        if "Your name here is Coder." in str(asked[0]["content"])
    ][1]
    (schema,) = [t["function"] for t in offered or () if t["function"]["name"] == "message_agent"]
    assert CAN["later"] in schema["description"], schema["description"]
    held.release()
