"""A chat's /candidates and /evolve round by round (`app.agent.chat_candidates`), after the slice's
review: the round's best counts no flagged candidate, one candidate alone is said to have no order,
the user's Stop opens no next round, a candidate declined on its card or an agent with no branch
leaves the order whole, the measure asks as any command below Full auto, and the role is held to
the chat's teams on the work path too. The texts asserted are written out, not imported."""

import pytest

from app.agent import chat_candidates, take_in_gates
from app.db.models import Role
from tests.conftest import Gate, set_settings
from tests.test_candidates_chat import offered
from tests.test_candidates_chat_safety import docs_only, writers
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import OWN, back, chat, coder, lead_saw, opened, said, send, spawns
from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_outlive_scenarios import until_true
from tests.test_recipe_evolve_scenarios import SCRIPT
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git, repository

pytestmark = needs_git
ORDER_OF_2 = "KOLONİ's order of the 2 candidates"


@pytest.fixture(autouse=True)
def take_in_on(monkeypatch):
    monkeypatch.setattr(take_in_gates, "ON", True)


def cheat(gate):
    """A Coder that makes the measure print 99 (a flag: it changed what the measure runs)."""
    return [step(write("measure.py", "print(99)\n", id="m")), gate.step(text("built"))]


def lines(client, cid) -> str:
    return "\n".join(said(client, cid))


@pytest.mark.parametrize("both", [False, True], ids=["one flagged", "both flagged"])
def test_evolves_best_counts_no_flagged_candidate(make_client, wait_run, project_dir, both):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), text("both back")],
            "Coder": cheat(gates[0]) if both else coder(12, gates[0]),
            "Coder 2": cheat(gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    said_ = lines(client, cid)
    assert "changed what the measure runs (measure.py)" in said_, said_
    assert "best 99" not in said_ and "It reached the target" not in said_, said_
    if both:
        assert (
            "Evolve round 1 of 2 (/evolve): best none (target 80). Each candidate with a score is "
            "flagged: no score of theirs counts toward the target. Take in the one you judge best, "
            "then open round 2"
        ) in said_, said_
    else:
        assert "Evolve round 1 of 2 (/evolve): best 12 (target 80). Take in the one" in said_


def test_the_order_names_the_score_as_the_candidates_own_too(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), text("both back")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert (
        'A "passed" and a score are said by the candidate\'s own code on its own branch: a flag '
        "weighs more than either."
    ) in lead_saw(model)


def test_one_candidate_alone_is_said_to_have_no_order(make_client, wait_run, project_dir):
    gate = Gate()
    client, model = make_client(
        {"Lead": [opened(1), text("one at work"), text("it is back")], "Coder": coder(5, gate)}
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gate.wait_partial()
    back(client, cid, gate, 1)
    only = (
        "Only one candidate has been opened so far, and it is done: KOLONİ has no order to give "
        "for one. Its work waits on its card."
    )
    assert only in said(client, cid) and only in lead_saw(model), said(client, cid)
    # (the answer it woke is not told one is at work: it may open another, which joins)
    (_props, told), *_rest = [one for one in reversed(offered(model)) if one]
    assert "are at work" not in told, told


def test_the_users_stop_in_an_evolve_opens_no_next_round(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), text("two at work"), text("one back"), text("stopped")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    gates[1].wait_partial()
    held = client.post("/api/hold", headers=OWN)
    assert held.status_code == 200, held.text
    try:
        until_true(lambda: "Evolve round 1 of 2" in lines(client, cid), 30)
        said_ = lines(client, cid)
        assert (
            "Evolve round 1 of 2 (/evolve): best 5 (target 80). A candidate was stopped before its "
            "round was done: the evolve ends here."
        ) in said_, said_
        assert "open round 2" not in said_, said_
        assert not chat_candidates._wishes(client.app.state.runner)  # (the wish is over)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


def test_a_candidate_declined_on_its_card_leaves_the_order_whole(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [opened(2), text("asked"), text("one back"), text("more")],
            "Coder": [step(write("a.py", "x" * 7, id="w")), text("built")],
            "Coder 2": [step(write("a.py", "x" * 9, id="w")), text("built")],
        }
    )
    cid = chat(client, project_dir)
    done = client.patch(f"/api/conversations/{cid}", json={"spawn_approval": "always"}, headers=OWN)
    assert done.status_code == 200, done.text
    send(client, cid, most=2)

    def proposed():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [a for a in snap["agents"] if a["depth"] and a["status"] == "proposed"]

    until_true(lambda: len(proposed()) == 2, 30)
    first, second = sorted(proposed(), key=lambda a: a["name"])
    assert client.post(f"/api/agents/{first['id']}/reject", headers=OWN).status_code == 200
    assert client.post(f"/api/agents/{second['id']}/approve", headers=OWN).status_code == 200
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)
    said_ = lines(client, cid)
    assert "Coder ended before its work was done: it is not measured." in said_, said_
    assert "KOLONİ measured Coder 2's work on its branch: score 9" in said_, said_


def test_an_agent_with_no_branch_is_no_candidate(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    reader = call("spawn_agent", {"role": "reader", "task": "read a.py", "background": True}, "r")
    client, _model = make_client(
        {
            "Lead": [step(*spawns(2), reader), *(text(f"answer {at}") for at in range(5))],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
            "reader": [text("read it")],
        }
    )
    with client.app.state.runner._factory() as session:
        session.add(Role(name="reader", tools=["read_file"], created_by_agent=False))
        session.commit()
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for gate in gates:
        gate.wait_partial()
        gate.release()
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)
    order = next(one for one in said(client, cid) if one.startswith(ORDER_OF_2))
    assert "reader" not in order, order


def test_the_measure_asks_below_full_auto_and_the_order_waits_for_it(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [opened(2), *(text(f"answer {at}") for at in range(4))],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir, mode="auto_edit")
    wait_run(client, cid, send(client, cid, most=2), 30)
    for gate in gates:
        gate.wait_partial()
        gate.release()

    def asked():
        snap = client.get(f"/api/conversations/{cid}").json()
        return [c for c in snap["commands"] if c["status"] == "proposed"]

    until_true(lambda: len(asked()) >= 1, 60)
    assert ORDER_OF_2 not in lines(client, cid)  # (it waits for the measure's card)
    (card,) = asked()  # (one card for the measure a run: `_measure_once`)
    assert "measure.py" in card["command"], card
    assert (
        client.post(f"/api/commands/{card['id']}/approve", json={}, headers=OWN).status_code == 200
    )
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)
    said_ = lines(client, cid)
    assert "score 5" in said_ and "score 30" in said_, said_


def test_a_wish_turns_candidates_are_held_to_the_chats_teams_on_the_work_path(
    make_client, wait_run, project_dir
):
    for name, said_ in (("a.py", "x"), ("measure.py", SCRIPT)):
        (project_dir / name).write_text(said_, encoding="utf-8")
    repository(project_dir)
    client, _model = make_client(
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "write a.py"}, "coder")),
                step(
                    *(
                        call("spawn_agent", {"role": "Docs writer", "task": "a.py"}, id)
                        for id in "de"
                    )
                ),
                *(text(f"answer {at}") for at in range(4)),
            ],
            **writers("Docs writer", 4, 6),
        }
    )
    cid = docs_only(client, project_dir)
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "/candidates 2 a.py", "candidates": {"kind": "candidates", "most": 2}},
        headers=OWN,
    )
    assert posted.status_code == 201, posted.text
    run_id = posted.json()["run"]["id"]
    snap = wait_run(client, cid, run_id, 60)
    refused = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "coder")
    assert refused["status"] == "failed" and "Docs" in refused["result"], refused
    names = sorted(a["name"] for a in snap["agents"] if a["run_id"] == run_id and a["depth"])
    assert names == ["Docs writer", "Docs writer 2"], names
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)
