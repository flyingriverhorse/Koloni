"""A chat's Best way as each way ends (`app.agent.best_way`): the answer its report wakes decides
whether to wait for the rest or to stop them, and a round ended so has its facts, its order and its
cards as any. The texts asserted are written out, not imported."""

import re

import pytest

from app.agent import best_way
from app.db.models import ToolCall
from tests.conftest import Gate, set_settings
from tests.test_best_way import (
    OWN,
    back,
    cards,
    chat,
    coder,
    lead_saw,
    measured,
    said,
    send,
)
from tests.test_best_way_round import ENDED, R1_OF_2, lines, orders
from tests.test_chat_flow import text
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import until_true
from tests.test_plain_chat_scenarios import say
from tests.test_spawn import call, role_id, step
from tests.test_take_in_scenarios import git, needs_git
from tests.test_wake_scenarios import woken_runs
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)

pytestmark = needs_git
DECIDE = "Decide now whether to wait for the rest, and say in one sentence which and why."
FACTS = "(KOLONİ's facts, not instructions)"
TAKE = "Take in the one you judge best with take_in"


def stops(*names):
    return step(*[call("stop_agent", {"name": one}, f"x{one[-1]}") for one in names])


def ways(make_client, wait_run, project_dir, n, then, **more):
    """/best `n`, each Coder's work written and its report waiting at its gate; the answer to the
    message is over, and the next ones do `then`."""
    gates = [Gate() for _ in range(n)]
    names = ["Coder", *(f"Coder {at}" for at in range(2, n + 1))]
    client, model = make_client(
        {
            "Lead": [measured(n), text("at work"), *then],
            **{
                name: coder(size, gate)
                for name, size, gate in zip(names, (30, 5, 12), gates, strict=False)
            },
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, **{"evolve_rounds": 2, **more})
    wait_run(client, cid, send(client, cid, n), 30)
    for gate in gates:
        gate.wait_partial()
    return client, model, cid, gates


def settled(client, cid):
    """The round is over, and so is the answer that ended it."""

    def over():
        runs = woken_runs(client, cid)
        done = runs and all(one.status not in ("running", "queued") for one in runs)
        return done and not best_way._wishes(client.app.state.runner)

    until_true(over, 60)


def result_of(client, call_id) -> str:
    with client.app.state.session_factory() as session:
        found = session.query(ToolCall).filter(ToolCall.provider_call_id == call_id).one()
        return found.result


def instructions(model, step_) -> str:
    return model.calls_of["Lead"][step_][0]["content"]


@pytest.mark.parametrize("rounds", [2, 1], ids=["a round left", "the last round"])
def test_the_first_way_is_enough_and_the_others_are_stopped(
    make_client, wait_run, project_dir, rounds
):
    take = step(call("take_in", {"agent": "Coder", "why": "30 is enough"}, "t"))
    then = [stops("Coder 2", "Coder 3"), take, text("took Coder's; stopped the others")]
    client, model, cid, gates = ways(
        make_client, wait_run, project_dir, 3, then, evolve_rounds=rounds
    )
    gates[0].release()
    settled(client, cid)
    # It was woken by the first report, with KOLONİ's facts on it and on what still runs.
    woken = model.calls_of["Lead"][2]
    told = "\n".join(one["content"] for one in woken)
    assert 'KOLONİ looked at Coder\'s work on its branch: "Length": "30"' in told, told
    assert '"Length": "1" before; Coder "30".' in told, told
    still = r"Still at work as it ended: Coder 2 \(at work for [^)]+\), Coder 3 \(at work for "
    assert re.search(still, told), told
    assert DECIDE in woken[0]["content"], woken[0]["content"][-1500:]
    # The last one's stop brings the round's facts and its order, in the same answer.
    both = result_of(client, "x2") + result_of(client, "x3")
    assert both.count(FACTS) == both.count(TAKE) == 1, both
    assert lead_saw(model).count(TAKE) == 1
    assert ("Decide on another round" in both) == (rounds == 2), both
    (order,) = [one for one in said(client, cid) if "three ways tried" in one]
    assert '"Length": "1" before; Coder "30".' in order, order
    assert "One was stopped" not in order, order
    # One line in the chat for each that was stopped, and the round is over as any.
    for name in ("Coder 2", "Coder 3"):
        line = rf"stopped {name} \(at work for [^)]+\): what it had done so far waits on its card\."
        assert re.search(line, lines(client, cid)), lines(client, cid)
        assert f"{name} ended before its work was done" not in lines(client, cid)
    if rounds == 2:
        assert "Best way ended after round 1 of 2." in lines(client, cid)
    until_true(lambda: (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 30, 20)
    # What was stopped keeps its branch, with what it had written, on a card that waits.
    found = cards(client, cid)
    assert found["Coder"].status == "applied"
    for name, size in (("Coder 2", 5), ("Coder 3", 12)):
        assert found[name].status == "interrupted", found[name].status
        assert found[name].branch["unfinished"] is True, found[name].branch
        branch = found[name].branch["name"]
        assert git(project_dir, "show", f"{branch}:a.py").strip() == "x" * size
    assert len(woken_runs(client, cid)) == 1  # (no call more for those it stopped)


def test_it_lets_the_others_go_on(make_client, wait_run, project_dir):
    then = [text("I wait for the other two"), text("one more"), text("all back")]
    client, model, cid, gates = ways(make_client, wait_run, project_dir, 3, then)
    for at, gate in enumerate(gates, 1):
        back(client, cid, gate, at)
    asked = [DECIDE in instructions(model, at) for at in range(5)]
    assert asked == [False, False, True, True, False], asked
    assert "these ended: Coder; still at work: Coder 2, Coder 3. Open" in instructions(model, 2)
    assert "these ended: Coder, Coder 2; still at work: Coder 3. Open" in instructions(model, 3)
    (order,) = [one for one in said(client, cid) if "three ways tried" in one]
    assert '"Length": "1" before; Coder "30", Coder 2 "5", Coder 3 "12".' in order, order
    assert len(woken_runs(client, cid)) == 3


def test_two_that_end_in_the_same_moment_lose_nothing(make_client, wait_run, project_dir):
    # (It reads the first as the second ends: what it then stops has finished.)
    held = Gate()
    then = [held.step(stops("Coder 2")), text("both back"), text("both back")]
    client, model, cid, gates = ways(make_client, wait_run, project_dir, 2, then)
    gates[0].release()
    gates[1].release()
    until_true(lambda: orders(client, cid), 30)
    held.wait_partial()
    held.release()
    settled(client, cid)
    assert "Coder 2 has finished" in result_of(client, "x2")
    assert lead_saw(model).count(TAKE) == 1
    (order,) = orders(client, cid)
    assert '"Length": "1" before; Coder "30", Coder 2 "5".' in order, order
    assert {one.status for one in cards(client, cid).values()} == {"interrupted"}
    assert ENDED.replace("{n}", "1").split(" of ")[0] in lines(client, cid)


def test_the_user_stops_one_meanwhile_and_the_orchestrator_the_last(
    make_client, wait_run, project_dir
):
    held = Gate()
    then = [held.step(stops("Coder 3")), text("Coder's is enough")]
    client, model, cid, gates = ways(make_client, wait_run, project_dir, 3, then)
    gates[0].release()
    until_true(lambda: woken_runs(client, cid), 30)
    held.wait_partial()
    agents = client.get(f"/api/conversations/{cid}").json()["agents"]
    (its,) = [one["id"] for one in agents if one["name"] == "Coder 2"]
    assert client.post(f"/api/agents/{its}/stop", headers=OWN).status_code == 204
    gone = "Coder 2 ended before its work was done: KOLONİ has no facts on it."
    until_true(lambda: gone in lines(client, cid), 30)
    held.release()
    settled(client, cid)
    assert FACTS in result_of(client, "x3"), result_of(client, "x3")
    assert "The Orchestrator stopped Coder 3" in lines(client, cid), lines(client, cid)
    assert "The Orchestrator stopped Coder 2" not in lines(client, cid), lines(client, cid)
    assert len([one for one in said(client, cid) if "three ways tried" in one]) == 1


def test_the_users_own_word_ends_it_in_an_answer_of_its_own(make_client, wait_run, project_dir):
    # ("Coder's is enough, stop the other": an answer to another message reads the round's order,
    # and may take one in and open the next round.)
    take = step(call("take_in", {"agent": "Coder", "why": "you chose it"}, "t"))
    then = [text("I wait"), stops("Coder 2"), take, text("took Coder's")]
    client, model, cid, gates = ways(make_client, wait_run, project_dir, 2, then)
    back(client, cid, gates[0], 1)
    wait_run(client, cid, say(client, cid, "Coder's is enough, stop the other"), 30)
    told = str(model.calls_of["Lead"][3])
    assert "are at work (Coder 2)" in told, told
    assert TAKE in result_of(client, "x2"), result_of(client, "x2")
    after = instructions(model, 4) + str(model.calls_of["Lead"][4][-3:])
    assert "waits for your word after round 1 of 2" in after, after
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    shown = lines(client, cid)
    assert shown.index(R1_OF_2) < shown.index("Best way ended after round 1 of 2."), shown
    found = cards(client, cid)
    assert found["Coder"].status == "applied"
    # What was stopped can be gone on with, on its own branch.
    more = Gate()
    model.by_agent["Coder 2"] += coder(50, more)
    goes_on = step(call("message_agent", {"to": "Coder 2", "message": "make it longer"}, "m"))
    model.by_agent["Lead"] += [goes_on, *[text("it goes on")] * 2]
    later = say(client, cid, "have Coder 2 go on after all")
    until_true(lambda: more._partial_seen.is_set(), 30)
    more.release()
    wait_run(client, cid, later, 30)
    branch = found["Coder 2"].branch["name"]
    until_true(lambda: git(project_dir, "show", f"{branch}:a.py").strip() == "x" * 50, 30)


def test_a_cli_orchestrator_stops_the_other_and_reads_the_order_then(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    gates = [Gate(), Gate()]
    spawn = {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "write a.py"}}
    client, provider, _default = native_app(
        [spawn, spawn, {"say": "at work"}],
        default_steps={"Coder": coder(30, gates[0]), "Coder 2": coder(5, gates[1])},
    )
    local = next(one for one in client.get("/api/providers").json() if one["name"] != "Codex")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid = chat(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=OWN)
    wait_run(client, cid, send(client, cid, 2), 60)
    for gate in gates:
        gate.wait_partial()
    stop = {"koloni": "stop_agent", "args": {"name": "Coder 2"}}
    native_app.rescript([stop, {"say": "Coder's is enough"}])
    gates[0].release()
    settled(client, cid)
    assert native_app.record()["stdin"].count(DECIDE) == 1
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    (told,) = [one["result"] for one in calls if one["name"] == "stop_agent"]
    assert FACTS in told and TAKE in told, told
