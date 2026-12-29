"""A chat's /candidates and /evolve round by round (`app.agent.chat_candidates`), after the slice's
review: the round's best is the highest score, the facts of its change beside it (no fact holds a
score back), whether the evolve is done is the Orchestrator's word - another round, or the end -,
one candidate alone is said to have no order,
the user's Stop opens no next round, a candidate declined on its card or an agent with no branch
leaves the order whole, the measure asks as any command below Full auto, and the role is held to
its switch on the work path too. The texts asserted are written out, not imported."""

import pytest

from app.agent import chat_candidates
from app.db.models import Agent, Merge, Role
from tests.conftest import Gate, set_settings
from tests.test_candidates_chat import offered
from tests.test_candidates_chat_safety import coder_off, writers
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import (
    OWN,
    back,
    cards,
    chat,
    coder,
    lead_saw,
    opened,
    rounds_of,
    said,
    send,
    spawns,
)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import over
from tests.test_dropped_call import changed, last, on_the_other
from tests.test_outlive_scenarios import until_true
from tests.test_parallel import until
from tests.test_plain_chat_scenarios import say
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import needs_git
from tests.test_wake_scenarios import woken_runs

pytestmark = needs_git
ORDER_OF_2 = "KOLONİ's order of the 2 candidates"


def cheat(gate):
    """A Coder that makes the measure print 99 (a fact: it changed a file the measure names)."""
    return [*over("measure.py", "print(99)\n", id="m"), gate.step(text("built"))]


def lines(client, cid) -> str:
    return "\n".join(said(client, cid))


STEERED = (
    "A candidate that changed the tests or what steers them or the measure - or one KOLONİ has "
    "no evidence of - may have changed the measurement in its own favour: look at what it "
    "changed before you judge its score."
)


def test_a_gamed_score_ends_nothing_and_the_orchestrator_runs_another_round(
    make_client, wait_run, project_dir
):
    # (Before, a flagged score was held back - "best none" - and the round was spent; then code
    # ended the evolve on any score high enough - a candidate that made the measure print 99 did.
    # Now the facts are said, and the Orchestrator decides: here it runs another round.)
    gates = [Gate() for _ in range(4)]
    why = "the 99 came from a rewritten measure.py, not from the work"
    client, model = make_client(
        {
            "Lead": [
                opened(2),
                text("at work"),
                text("one back"),
                step(*spawns(2, 2, round_why=why)),
                text("round 2 at work"),
                text("one back"),
                text("round 2 done"),
            ],
            "Coder": coder(12, gates[0]) + coder(30, gates[2]),
            "Coder 2": cheat(gates[1]) + coder(20, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    said_ = lines(client, cid)
    assert (
        "Evolve round 1 of 2 (/evolve): best 99, before the evolve 1. "
        "What KOLONİ saw of Coder 2's change: it changed a file the measure command names: "
        f"measure.py. {STEERED} 1 round left. The Orchestrator decides"
    ) in said_, said_
    assert f"Evolve: round 2 of 2 opened by the Orchestrator - {why}." in said(client, cid)
    # Round 2 starts from the project as it is: nothing of round 1 was taken in - its measure.py
    # prints the length of a.py again.
    assert "best 30, before the evolve 1." in said_, said_
    assert (project_dir / "measure.py").read_text(encoding="utf-8") != "print(99)\n"
    assert not chat_candidates._wishes(client.app.state.runner)


def test_the_orchestrator_ends_an_evolve_and_the_line_says_who_and_why(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [
                opened(2),
                text("at work"),
                text("one back"),
                text("Coder 2's 30 is good enough for this: I end the evolve here."),
            ],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    assert (
        "Evolve ended after round 1 of 3 by the Orchestrator - Coder 2's 30 is good enough for "
        "this: I end the evolve here."
    ) in said(client, cid)
    assert "best 30, before the evolve 1. 2 rounds left." in lines(client, cid)


def test_an_honest_best_is_taken_in_and_the_evolve_ends_with_one_call(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate()]
    take = step(call("take_in", {"agent": "Coder 2"}, "t"))
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), take, text("took Coder 2")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(100, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    said_ = lines(client, cid)
    assert "best 100, before the evolve 1. 2 rounds left." in said_
    assert STEERED not in said_ and STEERED not in lead_saw(model)
    assert "Evolve ended after round 1 of 3 by the Orchestrator - took Coder 2." in said(
        client, cid
    )
    until_true(lambda: cards(client, cid)["Coder 2"].taken.get("by") == "orchestrator", 20)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 100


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
        "The score, 0 to 100, is the last line that the project's measure command (python "
        "measure.py) prints on the candidate's own branch, so by its own code. KOLONİ ran none of "
        "their tests - what each ran is in its report and KOLONİ's record "
        "under it."
    ) in lead_saw(model)
    # (No candidate changed the tests, what steers them or the measure: no word on that.)
    assert "in its own favour" not in lead_saw(model)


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
        "for one. Its work waits on its card. The project before it: score 1. The score, 0 "
        "to 100, is the last line that the project's measure command (python measure.py) prints on "
        "the candidate's own branch, so by its own code."
    )
    assert only in said(client, cid) and only in lead_saw(model), said(client, cid)
    assert "End your answer with a small table" in lead_saw(model)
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
            "Evolve round 1 of 2 (/evolve): best 5, before the evolve 1. A "
            "candidate was stopped before its round was done: the evolve ends here."
        ) in said_, said_
        assert "open round 2" not in said_, said_
        assert not chat_candidates._wishes(client.app.state.runner)  # (the wish is over)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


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
        session.add(Role(name="reader", tools=["read_file"]))
        session.commit()
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for gate in gates:
        gate.wait_partial()
        gate.release()
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)
    order = next(one for one in said(client, cid) if one.startswith(ORDER_OF_2))
    assert "reader" not in order, order


def a_tester(id="tester"):
    return call("spawn_agent", {"role": "Tester", "task": "try it", "background": True}, id)


def looks_only(client, cid, model) -> None:
    """The Tester worked, on a branch of its own as any day, and was no try."""
    assert rounds_of(client, cid)["Tester"] == [None]
    seen = lines(client, cid) + str(model.calls)
    assert "Tester" not in lines(client, cid), lines(client, cid)
    assert "measured Tester's work" not in seen and "Tester ended before" not in seen
    assert "one of the user's candidates" not in str(model.calls_of["Tester"])


def test_a_tester_opened_to_look_at_the_pick_opens_no_round(make_client, wait_run, project_dir):
    gates = [Gate(), Gate(), Gate()]
    look = step(call("take_in", {"agent": "Coder 2"}, "t"), a_tester())
    ends = [text("took Coder 2, a Tester looks at it"), text("it holds")]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), look, *ends],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
            "Tester": [gates[2].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    looks_only(client, cid, model)
    assert "opened by the Orchestrator" not in lines(client, cid), lines(client, cid)
    assert "Only one candidate" not in lines(client, cid) + str(model.calls)
    assert any(
        one.startswith("Evolve ended after round 1 of 3 by the Orchestrator")
        for one in said(client, cid)
    ), lines(client, cid)


def evolved(make_client, wait_run, project_dir, lead, coders, gates):
    """An /evolve of up to 3 rounds whose Orchestrator does `lead` once round 1's order is there,
    every agent let go in turn, till nothing of it is open. Returns the client, the chat and the
    model."""
    script = {"Lead": [opened(2), text("at work"), text("one back"), *lead], **coders}
    client, model = make_client(script)
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    return client, cid, model


NO_ROUND = (
    "No round of the evolve was opened: only round_why opens one, for an agent that does the task."
)
ENDED = "Evolve ended after round {n} of 3 by the Orchestrator"


def told_at_once(client, cid, id) -> str:
    """What the Orchestrator was answered to its spawn_agent call `id`."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    return next(one["result"] for one in calls if one["provider_call_id"] == id)


def test_a_coder_opened_to_mend_the_pick_of_an_evolve_opens_no_round(
    make_client, wait_run, project_dir
):
    # (Before, it opened round 2 alone: no order came, and the evolve never ended.)
    gates = [Gate(), Gate(), Gate()]
    mend = step(call("take_in", {"agent": "Coder 2"}, "t"), *spawns(1, 2))
    client, cid, model = evolved(
        make_client,
        wait_run,
        project_dir,
        [mend, text("took Coder 2, a Coder mends it"), text("mended")],
        {
            "Coder": coder(5, gates[0]) + coder(31, gates[2]),
            "Coder 2": coder(30, gates[1]),
        },
        gates,
    )
    assert rounds_of(client, cid)["Coder"] == [1, None], rounds_of(client, cid)
    assert NO_ROUND in told_at_once(client, cid, "s2")
    assert "opened by the Orchestrator" not in lines(client, cid), lines(client, cid)
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)


def test_a_round_forgotten_to_be_asked_for_is_said_so_and_can_be_asked_for_then(
    make_client, wait_run, project_dir
):
    """... and of one round only the first need say why."""
    gates = [Gate() for _ in range(5)]
    first = spawns(1, 3, round_why="30 is not enough")
    client, cid, _model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            step(*spawns(1, 2)),
            step(*first, *spawns(1, 4)),
            text("round 2 at work"),
            *(text("one back"), text("two back"), text("40 is enough")),
        ],
        {
            "Coder": coder(5, gates[0]) + coder(12, gates[2]),
            "Coder 2": coder(30, gates[1]) + coder(20, gates[3]),
            "Coder 3": coder(40, gates[4]),
        },
        gates,
    )
    results = [NO_ROUND in told_at_once(client, cid, id) for id in ("s2", "s3", "s4")]
    assert results == [True, False, False], results
    assert "Evolve: round 2 of 3 opened by the Orchestrator - 30 is not enough." in (
        said(client, cid)
    )
    (second,) = [one for one in said(client, cid) if "Evolve round 2 of 3 (/evolve)" in one]
    assert second.startswith(ORDER_OF_2) and "best 40" in second, second
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"], rounds["Coder 3"]) == ([1, None], [1, 2], [2])


@pytest.mark.parametrize("first", ["with", "without"])
def test_of_two_opened_in_one_reply_the_one_that_opened_no_round_is_told_so(
    make_client, wait_run, project_dir, first
):
    # (The round the other opened was open by the time the words of this one were made.)
    gates = [Gate() for _ in range(4)]
    both = [*spawns(1, 2), *spawns(1, 3, round_why="30 is not enough")]
    client, cid, _model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            step(*(both if first == "without" else both[::-1])),
            *(text("at work"), text("one back"), text("40 is enough")),
        ],
        {
            "Coder": coder(5, gates[0]) + coder(12, gates[2]),
            "Coder 2": coder(30, gates[1]) + coder(40, gates[3]),
        },
        gates,
    )
    # (Once the round is open, each joins it, as in the first.)
    told = [NO_ROUND in told_at_once(client, cid, id) for id in ("s2", "s3")]
    assert told == [first == "without", False], told
    rounds = rounds_of(client, cid)
    joined = [1, None] if first == "without" else [1, 2]
    assert (rounds["Coder"], rounds["Coder 2"]) == (joined, [1, 2]), rounds


@pytest.mark.parametrize("last", ["reports", "fails", "is stopped"])
def test_an_evolve_waits_for_every_agent_opened_beside_it_and_then_ends(
    make_client, wait_run, project_dir, last
):
    # (The first report woke an answer that ended "I wait for the Tester": the evolve was over.)
    gates = [Gate() for _ in range(4)]

    async def broken(on_delta):
        await gates[3].step(text(""))(on_delta)
        raise RuntimeError("the model broke")

    client, _model = make_client(
        {
            "Lead": [
                *(opened(2), text("at work"), text("one back")),
                *(step(*spawns(1, 2), a_tester()), text("one mends, one looks")),
                *(text("I wait for the Tester"), text("30 is enough")),
            ],
            "Coder": [*coder(5, gates[0]), gates[2].step(text("nothing to mend"))],
            "Coder 2": coder(30, gates[1]),
            "Tester": [broken if last == "fails" else gates[3].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates[:3], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    (wish,) = chat_candidates._wishes(client.app.state.runner).values()
    assert wish.deciding and ENDED.format(n=1) not in lines(client, cid), lines(client, cid)
    gates[3].wait_partial()
    if last == "is stopped":  # (it wakes no answer: the last one's words stand)
        agents = client.get(f"/api/conversations/{cid}").json()["agents"]
        tester = next(one["id"] for one in agents if one["name"] == "Tester")
        assert client.post(f"/api/agents/{tester}/stop", headers=OWN).status_code == 204
    else:
        back(client, cid, gates[3], 4)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
    why = "I wait for the Tester" if last == "is stopped" else "30 is enough"
    assert f"{ENDED.format(n=1)} - {why}." in said(client, cid), lines(client, cid)


def test_an_answer_begun_by_another_message_may_open_the_next_round(
    make_client, wait_run, project_dir
):
    """(A CLI's tools stay as they were at its answer's start: before the order reached it.)"""
    gates, held = [Gate() for _ in range(4)], Gate()
    client, model = make_client(
        {
            "Lead": [
                *(opened(2), text("at work"), text("one back")),
                held.step(step(call("list_dir", {"path": "."}, "look"))),
                step(*spawns(2, 2, round_why="30 is not enough")),
                *(text("round 2 at work"), text("one back"), text("40 is enough")),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]) + coder(20, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    run_id = say(client, cid, "what is in here?")
    held.wait_partial()
    gates[1].release()
    until_true(lambda: chat_candidates.waits(client.app.state.runner, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 60)
    assert "Evolve: round 2 of 2 opened by the Orchestrator - 30 is not enough." in (
        said(client, cid)
    )
    assert all("round_why" in one[0] for one in offered(model) if one)
    for at, gate in enumerate(gates[2:], 2):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)


def test_an_evolves_first_round_of_one_candidate_ends_with_it(make_client, wait_run, project_dir):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [opened(1), text("one at work"), text("30 is enough")],
            "Coder": coder(30, gate),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    gate.wait_partial()
    back(client, cid, gate, 1)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 20)
    (first,) = [one for one in said(client, cid) if "Evolve round 1 of 3 (/evolve)" in one]
    assert first.startswith("This round had 1 candidate") and "best 30" in first, first
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)


ALONE_NEXT = "Open another to go on, or end your answer to end the evolve."


async def broken(on_delta):
    raise RuntimeError("not signed in")


@pytest.mark.parametrize(
    ("kind", "first"), [("evolve", "finishes"), ("evolve", "fails"), ("candidates", "finishes")]
)
def test_a_candidate_over_before_the_next_is_opened_in_the_same_answer_waits_for_it(
    make_client, wait_run, project_dir, kind, first
):
    # (It ended round 1 alone, and the evolve where it failed: the second was no candidate.)
    held, gates = Gate(), [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [
                *(opened(1), held.step(step(call("list_dir", {"path": "."}, "look")))),
                *(step(*spawns(1, 2)), text("both opened"), *[text("30 is enough")] * 2),
            ],
            "Coder": coder(5, gates[0]) if first == "finishes" else [broken],
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, kind, 2)
    held.wait_partial()
    gates[0].release()
    until_true(lambda: "Only one candidate has been opened so far" in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 30)
    gates[1].wait_partial()
    gates[1].release()
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
    assert rounds_of(client, cid)["Coder 2"] == [1], (rounds_of(client, cid), lines(client, cid))
    (order,) = [one for one in said(client, cid) if one.startswith(ORDER_OF_2)]
    assert "1. Coder 2 (score 30" in order, order
    # (Its score outlives its own end: the answer it was opened in is over by now.)
    assert ("2. Coder (score 5" in order) == (first == "finishes"), order
    # (An evolve's is told, where it can still act on it, that its end ends the evolve.)
    assert (ALONE_NEXT in str(model.calls_of["Lead"][2])) == (kind == "evolve")
    if kind == "evolve":
        assert "best 30, before the evolve 1" in order, order
        assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)
    assert not client.app.state.runner._scored


@pytest.mark.parametrize("alone", ["finishes", "fails"])
def test_a_candidate_over_in_its_own_answer_that_none_joins_ends_the_evolve(
    make_client, wait_run, project_dir, alone
):
    held, gate = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [opened(1), held.step(text("one at work")), *[text("30 is enough")] * 2],
            "Coder": coder(30, gate) if alone == "finishes" else [broken],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, "evolve", 2)
    held.wait_partial()
    gate.release()
    until_true(lambda: "Only one candidate has been opened so far" in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 30)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
    (note,) = [one for one in said(client, cid) if "Evolve round 1 of 3 (/evolve)" in one]
    if alone == "finishes":
        assert note.startswith("This round had 1 candidate") and "best 30" in note, note
        assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)
    else:
        assert "No candidate finished with a change: the evolve ends here." in note, note


def sent_on(to="Coder", **how):
    return step(call("message_agent", {"to": to, "message": "make it longer", **how}, "m"))


@pytest.mark.parametrize("when", ["its own answer", "the answer its report woke"])
def test_a_candidate_sent_on_before_the_order_is_measured_again_and_waited_for(
    make_client, wait_run, project_dir, when
):
    # (The order had the 5 of before, as if it were of the work now.)
    held, gates = Gate(), [Gate(), Gate(), Gate()]
    own = when == "its own answer"
    client, _model = make_client(
        {
            "Lead": [
                *(opened(2), held.step(sent_on()) if own else text("two at work")),
                *([] if own else [sent_on()]),
                *[text("40 is enough")] * 3,
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, "evolve", 2)
    if own:
        held.wait_partial()
    else:
        wait_run(client, cid, run_id, 30)
    gates[0].wait_partial()
    gates[0].release()
    until_true(lambda: "measured Coder's work on its branch: score 5" in lines(client, cid), 30)
    # (...and its report left: the Orchestrator writes to it once it read that.)
    until_true(lambda: len(client.app.state.runner._living.get(run_id, ())) == 1, 30)
    held.release()
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "measured Coder 2's work" in lines(client, cid), 30)
    assert ORDER_OF_2 not in lines(client, cid), lines(client, cid)
    gates[2].release()
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
    (order,) = [one for one in said(client, cid) if one.startswith(ORDER_OF_2)]
    assert "1. Coder (score 40" in order and "2. Coder 2 (score 30" in order, order
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)


@pytest.mark.parametrize("goes", ["well", "wrong"])
def test_a_candidate_sent_on_after_the_order_keeps_no_score_of_before(
    make_client, wait_run, project_dir, goes
):
    # (Its card, and so the Canvas' table, had the 5 of before.)
    gates = [Gate(), Gate(), Gate()]
    more = coder(40, gates[2])
    client, model = make_client(
        {
            "Lead": [
                *(opened(2), text("two at work"), text("one back"), sent_on()),
                *[text("40 is enough")] * 2,
            ],
            "Coder": coder(5, gates[0]) + (more if goes == "well" else [*more[:-1], broken]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)

    def scores():
        with client.app.state.session_factory() as session:
            cards = [
                (one.taken or {}).get("tried")
                for one in session.query(Merge).join(Agent, Agent.id == Merge.agent_id)
                if session.get(Agent, one.agent_id).name == "Coder"
            ]
        return {one["score"] for one in cards if one}

    wait_run(client, cid, send(client, cid, most=2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    assert scores() == {5}
    gates[1].release()
    if goes == "well":
        gates[2].wait_partial()
        assert scores() == {None}
        ways = chat_candidates._ordered(client.app.state.runner)[cid].ways
        assert {one["name"]: one["score"] for one in ways} == {"Coder": None, "Coder 2": 30}
        gates[2].release()
    line = "measured Coder's work on its branch: score 40"
    if goes == "wrong":
        line = "Coder ended before its work was done: it is not measured."
    until_true(lambda: line in lines(client, cid), 30)
    until_true(lambda: all(one.status == "completed" for one in woken_runs(client, cid)), 30)
    assert scores() == ({None, 40} if goes == "well" else {None})
    assert line in lead_saw(model), lead_saw(model)
    assert lines(client, cid).count(ORDER_OF_2) == 1, lines(client, cid)
    assert not client.app.state.runner._scored


def test_an_agent_opened_beside_one_the_user_sends_on_is_no_candidate(
    make_client, wait_run, project_dir
):
    # (The answer that sent Coder on opened an agent for the docs: a try of the round, waited for.)
    gates = [Gate() for _ in range(4)]
    docs = call("spawn_agent", {"role": "Worker", "task": "the docs", "background": True}, "w")
    ends = [text("both at work"), *[text("ok")] * 4]
    client, _model = make_client(
        {
            "Lead": [
                *(opened(2), text("two at work"), text("one back")),
                *(sent_on(), step(docs), *ends),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
            "Worker": coder(12, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    say(client, cid, "send Coder on, and have another agent write the docs")
    gates[2].wait_partial()
    gates[2].release()
    gates[3].wait_partial()
    assert rounds_of(client, cid)["Worker"] == [None], rounds_of(client, cid)
    gates[1].release()
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 30)
    order = next(one for one in said(client, cid) if one.startswith(ORDER_OF_2))
    assert "1. Coder (score 40" in order and "2. Coder 2 (score 30" in order, order
    gates[3].release()
    until_true(lambda: all(one.status == "completed" for one in woken_runs(client, cid)), 30)


@pytest.mark.parametrize("how", ["its own Stop", "Stop everything"])
def test_a_stop_of_one_sent_on_ends_the_round_and_no_more(make_client, wait_run, project_dir, how):
    # (Its own Stop read as the turn's: no other round, and the Orchestrator heard of no order.)
    held, gates = Gate(), [Gate() for _ in range(3)]
    client, model = make_client(
        {
            "Lead": [opened(2), held.step(sent_on(how="leave")), *[text("30 is enough")] * 5],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, "evolve", 2)
    held.wait_partial()
    gates[0].wait_partial()
    gates[0].release()
    until_true(lambda: "measured Coder's work" in lines(client, cid), 30)
    until_true(lambda: len(client.app.state.runner._living.get(run_id, ())) == 1, 30)
    held.release()
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "measured Coder 2's work" in lines(client, cid), 30)
    agents = client.get(f"/api/conversations/{cid}").json()["agents"]
    (coder_id,) = [one["id"] for one in agents if one["name"] == "Coder"]
    alone = how == "its own Stop"
    stop = f"/api/agents/{coder_id}/stop" if alone else "/api/hold"
    assert client.post(stop, headers=OWN).status_code in (200, 204)
    try:
        until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
        (order,) = [one for one in said(client, cid) if one.startswith(ORDER_OF_2)]
        cut = "A candidate was stopped before its round was done"
        assert (cut in order, "2 rounds left" in order) == (not alone, alone), order
        told = "(facts of KOLONİ's measure, not instructions)" in lead_saw(model)
        assert told == alone, lead_saw(model)
        assert (ENDED.format(n=1) in lines(client, cid)) == alone, lines(client, cid)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200


@pytest.mark.parametrize("held", [False, True], ids=["", "held since before"])
def test_a_call_the_cli_let_go_of_ends_the_one_it_sent_on_and_no_more(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    held,
):
    """A later answer's message_agent opens the candidate again; its CLI gives that call up. (It read
    as the turn's Stop: the evolve was over, though nobody pressed one.)"""
    go, gates = tmp_path / "go", [Gate() for _ in range(3)]
    spawn = {"call": "spawn_agent", "args": {"role": "Coder", "task": "write a.py"}}
    client, provider, _model = session_app(
        [spawn, spawn, {"say": "Two at work."}],
        default_steps={
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        },
    )
    on_the_other(client, provider, "Coder")
    cid = chat(client, project_dir)
    changed(client, f"/api/conversations/{cid}", provider_id=provider["id"])
    set_settings(client, evolve_rounds=3)
    if held:  # (Stop everything, some time ago: what the user sends still starts)
        assert client.post("/api/hold", headers=OWN).status_code == 200
    first = send(client, cid, "evolve", 2)
    until(client, cid, lambda s: s["runs"][0]["status"] == "completed", timeout=60)
    gates[0].wait_partial()
    session_app.rescript([{"say": "One is back."}])
    gates[0].release()
    until_true(lambda: len(client.app.state.runner._living.get(first, ())) == 1, 30)
    until(client, cid, lambda s: all(r["ended_at"] for r in s["runs"]), timeout=60)
    session_app.rescript(
        [
            {"send": "message_agent", "args": {"to": "Coder", "message": "make it longer"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"say": "Went on."},
        ]
    )
    say(client, cid, "send Coder on")
    gates[2].wait_partial()
    session_app.rescript([{"say": "Read."}])
    go.touch()
    until(client, cid, lambda s: last(s, "Coder")["status"] == "cancelled", timeout=60)
    gates[1].release()
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 30)
    (order,) = [one for one in said(client, cid) if one.startswith(ORDER_OF_2)]
    assert "2 rounds left" in order and "was stopped" not in order, order


def test_the_stop_of_a_later_answer_ends_the_round_of_the_one_it_sent_on(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(3)]
    client, _model = make_client(
        {
            "Lead": [
                *(opened(2), text("two at work"), text("one back")),
                *(sent_on(), *[text("ok")] * 4),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    later = say(client, cid, "send Coder on")
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "measured Coder 2's work" in lines(client, cid), 30)
    assert client.post(f"/api/runs/{later}/cancel", headers=OWN).status_code == 202
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 30)
    (order,) = [one for one in said(client, cid) if one.startswith(ORDER_OF_2)]
    assert "A candidate was stopped before its round was done" in order, order


def test_where_only_a_tester_was_opened_the_chat_says_it_is_no_candidate(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(a_tester()), text("a Tester looks"), text("it holds")],
            "Tester": [gate.step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gate.wait_partial()
    back(client, cid, gate, 1)
    line = (
        "Candidates were not opened in this answer: an agent that only looks at work, or gets no "
        "branch of its own, is none."
    )
    until_true(lambda: line in said(client, cid), 20)


@pytest.mark.parametrize("finishes", [True, False])
def test_a_later_round_of_one_candidate_ends_with_it(make_client, wait_run, project_dir, finishes):
    gates = [Gate(), Gate(), Gate()]
    last = coder(40, gates[2]) if finishes else [gates[2].step(text("nothing to add"))]
    client, cid, model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            step(*spawns(1, 2, round_why="one more way is worth a try")),
            text("round 2 at work"),
            text("40 is enough"),
        ],
        {"Coder": coder(5, gates[0]) + last, "Coder 2": coder(30, gates[1])},
        gates,
    )
    assert rounds_of(client, cid)["Coder"] == [1, 2]
    (second,) = [one for one in said(client, cid) if "Evolve round 2 of 3 (/evolve)" in one]
    assert "1 candidates" not in lines(client, cid) + str(model.calls), second
    if finishes:
        assert second.startswith(
            "This round had 1 candidate: KOLONİ has no order to give for one."
        ) and ("best 40" in second and "1 round left" in second), second
        assert ENDED.format(n=2) in lines(client, cid), lines(client, cid)
    else:
        assert second.startswith("KOLONİ's order of the 1 candidate: none passed - "), second
        assert "the evolve ends here" in second, second


def test_a_tester_after_a_candidate_alone_makes_no_order_with_it(
    make_client, wait_run, project_dir
):
    """(One alone that is done leaves its round open for another: the Tester is not that one.)"""
    gates = [Gate(), Gate()]
    look = [step(a_tester()), text("a Tester looks at it"), text("it holds")]
    client, model = make_client(
        {
            "Lead": [opened(1), text("one at work"), *look],
            "Coder": coder(30, gates[0]),
            "Tester": [gates[1].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    looks_only(client, cid, model)
    assert "KOLONİ's order of" not in lines(client, cid), lines(client, cid)


@pytest.mark.parametrize("when", ["between two candidates", "after the order"])
def test_a_tester_takes_no_candidates_place_and_working_roles_may_differ(
    make_client, wait_run, project_dir, when
):
    gates = [Gate(), Gate(), Gate()]
    (one,) = spawns(1)
    other = call("spawn_agent", {"role": "Worker", "task": "write a.py", "background": True}, "w")
    between = when == "between two candidates"
    first = step(one, a_tester(), other) if between else step(one, other)
    after = [] if between else [step(a_tester())]
    ends = [text("both back"), text("the Tester too")]
    client, model = make_client(
        {
            "Lead": [first, text("at work"), text("one back"), *after, *ends],
            "Coder": coder(5, gates[0]),
            "Worker": coder(30, gates[1]),
            "Tester": [gates[2].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    order = next(one for one in said(client, cid) if one.startswith(ORDER_OF_2))
    assert "1. Worker (score 30" in order and "2. Coder (score 5" in order, order
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Worker"]) == ([1], [1]), rounds
    looks_only(client, cid, model)


def test_which_roles_only_look(make_client):
    client, _model = make_client({})
    with client.app.state.runner._factory() as session:
        run = ["read_file", "run_command"]
        session.add(Role(name="My checker", kind="check", tools=run))
        session.add(Role(name="My fixer", kind="check", tools=[*run, "edit_file"]))
        session.add(Role(name="My builder", kind="build", tools=run))
        session.commit()
        names = [one.name for one in session.query(Role)]
        looks = {name for name in names if chat_candidates._only_looks(session, name)}
    assert looks == {"Tester", "Reviewer", "Security reviewer", "My checker"}, names


@pytest.mark.usefixtures("kept_roles")
def test_a_wish_turns_candidates_are_held_to_the_roles_switch_on_the_work_path(
    make_client, wait_run, project_dir
):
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
    coder_off(client)
    cid = chat(client, project_dir)
    posted = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "/candidates 2 a.py", "candidates": {"kind": "candidates", "most": 2}},
        headers=OWN,
    )
    assert posted.status_code == 201, posted.text
    run_id = posted.json()["run"]["id"]
    snap = wait_run(client, cid, run_id, 60)
    refused = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "coder")
    assert refused["status"] == "failed" and "the Coder role is off" in refused["result"], refused
    names = sorted(a["name"] for a in snap["agents"] if a["run_id"] == run_id and a["depth"])
    assert names == ["Docs writer", "Docs writer 2"], names
    until_true(lambda: ORDER_OF_2 in lines(client, cid), 60)


@pytest.mark.parametrize(
    "said, shown",
    [
        ("It is long enough.", " - It is long enough"),
        ("word " * 60, " - " + "word " * 38 + "word…"),
        ("足" * 300, " - " + "足" * 199 + "…"),  # (no space to cut at)
        ("see " + "x" * 300, " - see " + "x" * 195 + "…"),  # (nor one that keeps its most)
        (None, ""),
    ],
)
def test_a_long_why_is_cut_between_two_words(said, shown):
    assert chat_candidates._why(said) == shown
