"""A chat's Best way round by round (`app.agent.best_way`), after the slice's
review: whether it is done is the Orchestrator's word - another round, or the end -, one alone waits
for the others of its answer, the user's Stop opens no next round, a candidate declined on its card
or an agent with no branch leaves the order whole, and the role is held to its switch on the work
path too. The texts asserted are written out, not imported."""

import asyncio
import re
import threading

import pytest

from app.agent import best_way
from app.db.models import Agent, Merge, Role
from tests.conftest import Gate, answer_question, set_settings
from tests.test_best_way import (
    OWN,
    back,
    cards,
    chat,
    coder,
    lead_saw,
    measured,
    rounds_of,
    said,
    send,
    spawns,
)
from tests.test_best_way_chat import offered
from tests.test_best_way_chat_safety import coder_off, writers
from tests.test_chat_flow import text
from tests.test_claim_scenarios import over
from tests.test_dropped_call import changed, last, on_the_other
from tests.test_outlive_scenarios import until_true
from tests.test_parallel import until
from tests.test_plain_chat_scenarios import say
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import git, needs_git
from tests.test_wake_scenarios import woken_runs
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)

pytestmark = needs_git
TWO = ", two ways tried"  # (in KOLONİ's order of a round of two)
R1_OF_2 = "Best way: round 1, two ways tried."


def cheat(gate):
    """A Coder that makes the measure print 99."""
    return [*over("measure.py", "print(99)\n", id="m"), gate.step(text("built"))]


def lines(client, cid) -> str:
    return "\n".join(said(client, cid))


def orders(client, cid) -> list[str]:
    """KOLONİ's order of each round, as the chat has it."""
    return [one for one in said(client, cid) if re.match(r"Best way: round \d+, .+ tried\.", one)]


def test_a_gamed_value_ends_nothing_and_the_orchestrator_runs_another_round(
    make_client, wait_run, project_dir
):
    # (Code once ended it on any number high enough - a candidate that made the measure print 99
    # did. Now the facts are said, and the Orchestrator decides: here it runs another round.)
    gates = [Gate() for _ in range(4)]
    why = "the 99 came from a rewritten measure.py, not from the work"
    client, model = make_client(
        {
            "Lead": [
                measured(2),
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
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    first, second = orders(client, cid)
    assert first.startswith(
        f'{R1_OF_2} "Length": "1" before; Coder "12", Coder 2 "99". As they were'
    ), first
    assert "1 round left. The Orchestrator decides" in first, first
    assert f"Best way: round 2 of 2 opened by the Orchestrator - {why}." in said(client, cid)
    # Round 2 starts from the project as it is: nothing of round 1 was taken in - its measure.py
    # prints the length of a.py again.
    assert second.startswith(
        'Best way: round 2, two ways tried. "Length": "1" before; Coder "30", Coder 2 "20". As'
    ), second
    assert (project_dir / "measure.py").read_text(encoding="utf-8") != "print(99)\n"
    assert not best_way._wishes(client.app.state.runner)


def test_the_user_asked_whether_to_go_on_keeps_the_round_open_and_their_yes_opens_the_next(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]
    ask = step(call("ask_user", {"question": "One more round, to make it longer?"}, "q"))
    client, model = make_client(
        {
            "Lead": [
                *(measured(2), text("at work"), text("one back")),
                *(step(call("take_in", {"agent": "Coder 2"}, "t")), ask),
                *(step(*spawns(2, 2, round_why="you said yes")), text("round 2 at work")),
                *(text("one back"), text("done")),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(20, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    gates[1].wait_partial()
    gates[1].release()

    def asking():
        snap = client.get(f"/api/conversations/{cid}").json()
        return any(one["status"] == "pending" for one in snap["questions"])

    until_true(asking, 30)
    (wish,) = set(map(id, best_way._wishes(client.app.state.runner).values()))
    assert not any("ended after round" in line for line in said(client, cid)), lines(client, cid)
    answer_question(client, cid, "yes")
    for at, gate in enumerate(gates[2:], 3):
        gate.wait_partial()
        assert {id(one) for one in best_way._wishes(client.app.state.runner).values()} == {wish}
        back(client, cid, gate, at)
    first, second = orders(client, cid)
    assert '"Length": "1" before; Coder "5", Coder 2 "12".' in first, first
    assert '"Length": "12" before; Coder "40", Coder 2 "20".' in second, second
    assert "else ask first with ask_user, in one short question" in str(model.calls_of["Lead"])
    # What it looks for is what the second round's are given too.
    for name in ("Coder", "Coder 2"):
        assert '1. "a.py is long"' in str(model.calls_of[name][-1])
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)


def test_a_round_begins_from_the_project_as_it_is_then_mended_by_the_orchestrator_too(
    make_client, wait_run, project_dir
):
    # (What was measured of the way taken in was said to be the project's: here it is not.)
    gates = [Gate() for _ in range(4)]
    client, cid, _model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            step(call("take_in", {"agent": "Coder 2"}, "t")),
            *over("a.py", "x" * 50, id="m"),
            step(*spawns(2, 2, round_why="longer still")),
            *(text("round 2 at work"), text("one back"), text("done")),
        ],
        {
            "Coder": coder(5, gates[0]) + coder(60, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(70, gates[3]),
        },
        gates,
    )
    _first, second = orders(client, cid)
    assert '"Length": "50" before; Coder "60", Coder 2 "70".' in second, second


NONE_OPEN = (
    "No best way is open, so round_why opens no round: call try_ways first for one, or leave "
    "round_why out for an agent that mends or looks"
)


def test_a_yes_to_a_question_asked_in_words_opens_no_round_and_no_agent_for_one(
    make_client, wait_run, project_dir
):
    # (Its answer was over, and the best way with it: the agents it then opened were ordinary ones.)
    gates = [Gate(), Gate(), Gate()]
    client, cid, _model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            text("Another round, to make it longer?"),
            step(*spawns(2, 2, round_why="you said yes")),
            *(step(*spawns(1, 4)), text("at work"), text("done")),
        ],
        {
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]),
        },
        gates[:2],
    )
    wait_run(client, cid, say(client, cid, "yes"), 30)
    for refused in ("s2", "s3"):
        assert NONE_OPEN in told_at_once(client, cid, refused), told_at_once(client, cid, refused)
    gates[2].wait_partial()
    back(client, cid, gates[2], 3)
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"]) == ([1, None], [1]), rounds


def test_a_round_has_no_more_ways_than_the_users_number(make_client, wait_run, project_dir):
    # (Settings allow 3 here; "/best 2" had four at work.) One that failed frees its place.
    fails, *gates = [Gate() for _ in range(3)]

    async def broken_then(on_delta):
        await fails.step(text(""))(on_delta)
        await broken(on_delta)

    client, _model = make_client(
        {
            "Lead": [
                step(call("try_ways", {}, "w"), *spawns(3)),
                *(text("two at work"), step(*spawns(1, 3)), text("one more"), *[text("on")] * 3),
            ],
            "Coder": [broken_then, *coder(30, gates[1])],
            "Coder 2": coder(12, gates[0]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, 2), 30)
    result = told_at_once(client, cid, "s2")
    said_ = "No more ways in this round: 2 is the most, the number the user asked for."
    assert said_ in result, result
    assert "An agent for other work: once this round is over" in result, result
    fails.wait_partial()
    fails.release()
    until_true(lambda: OVER["fails"] in lines(client, cid), 30)
    until_true(lambda: "s3" in called(client, cid), 30)
    assert "No more ways" not in told_at_once(client, cid, "s3")
    for gate in gates:
        gate.wait_partial()
        gate.release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 60)
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"]) == ([1, 1], [1]), rounds


@pytest.mark.parametrize("who", ["the Orchestrator", "the user"])
def test_the_place_of_a_way_the_orchestrator_stops_is_free_and_of_one_the_user_stops_is_not(
    make_client, wait_run, project_dir, who
):
    # (At "/best 2" an agent for other work, opened first, had taken a way's place.)
    held, *gates = [Gate() for _ in range(4)]
    other = call("spawn_agent", {"role": "Worker", "task": "the docs", "background": True}, "o")
    stop = [step(call("stop_agent", {"name": "Worker"}, "x"))] if who != "the user" else []
    client, model = make_client(
        {
            "Lead": [
                *(step(other, *spawns(2)), *stop, held.step(step(*spawns(1, 3)))),
                *[text("on")] * 4,
            ],
            "Worker": coder(3, gates[0]),
            "Coder": coder(5, gates[1]),
            "Coder 2": coder(12, gates[2]),
        }
    )
    cid = chat(client, project_dir)
    run_id = send(client, cid, 2)
    held.wait_partial()
    assert "Open only the ways now: other work of the message" in str(model.calls_of["Lead"][0])
    full = told_at_once(client, cid, "s1")
    assert "one opened for other work frees its place once you stop it" in full, full
    if who == "the user":
        agents = client.get(f"/api/conversations/{cid}").json()["agents"]
        (its,) = [one["id"] for one in agents if one["name"] == "Worker"]
        assert client.post(f"/api/agents/{its}/stop", headers=OWN).status_code == 204
    its_line = OVER["fails"].replace("Coder", "Worker")
    gone = its_line if who == "the user" else "The Orchestrator stopped Worker (at work for"
    until_true(lambda: gone in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 30)
    said_ = told_at_once(client, cid, "s3")
    assert ("No more ways in this round: 2" in said_) == (who == "the user"), said_
    for gate in gates[1 : 2 if who == "the user" else 3]:
        gate.wait_partial()
        gate.release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 60)


def called(client, cid) -> set[str]:
    """The calls that have a result."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    return {one["provider_call_id"] for one in calls if one["result"]}


def test_ways_at_most_in_settings_holds_a_round_too(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [measured(3), *[text("on")] * 3],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(12, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, candidates_most=2)
    wait_run(client, cid, send(client, cid), 30)
    held = "No more ways in this round: 2 is the most, by Ways at most in Settings"
    assert held in told_at_once(client, cid, "s2"), told_at_once(client, cid, "s2")
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)


def test_a_new_best_way_in_the_same_answer_is_no_way_past_rounds_at_most(
    make_client, wait_run, project_dir
):
    held, *gates = [Gate() for _ in range(3)]
    again = step(call("try_ways", {}, "w2")), held.step(step(call("try_ways", {}, "w3")))
    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), text("at work"), text("one back"), step(*spawns(1, 2)), *again),
                *[text("done")] * 3,
            ],
            "Coder": [*coder(5, gates[0]), text("the README is right")],
            "Coder 2": coder(12, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=1)
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    gates[1].wait_partial()
    gates[1].release()
    held.wait_partial()
    # (No round is left, and nothing holds an agent for other work any more, a Coder too.)
    assert told_at_once(client, cid, "s2").startswith("started: Coder"), lines(client, cid)
    none = "No round is left for another best way in this answer: Rounds at most in Settings"
    assert none in told_at_once(client, cid, "w2"), told_at_once(client, cid, "w2")
    assert "a new message of the user's starts anew" in told_at_once(client, cid, "w2")
    # Raised in Settings meanwhile, it is the new number less the round there was.
    set_settings(client, evolve_rounds=6)
    held.release()
    until_true(lambda: "w3" in called(client, cid), 30)
    assert "up to 5 rounds in all" in told_at_once(client, cid, "w3")
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)


def test_a_new_message_has_rounds_of_its_own_also_where_its_answer_reads_the_last_ones_order(
    make_client, wait_run, project_dir
):
    held, *gates = [Gate() for _ in range(3)]
    looks = held.step(step(call("list_files", {"path": "."}, "l")))
    client, model = make_client(
        {
            "Lead": [
                *(measured(2), text("at work"), text("one back")),
                *(looks, step(call("try_ways", {}, "w2")), *[text("done")] * 3),
            ],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(12, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=1)
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    later = say(client, cid, "try the title two ways too")
    held.wait_partial()
    gates[1].wait_partial()
    gates[1].release()
    until_true(lambda: R1_OF_2 in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, later, 30)
    told = told_at_once(client, cid, "w2")
    assert "up to 1 round in all" in told, (told, lines(client, cid))


def test_an_honest_best_is_taken_in_and_it_ends_with_one_call(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    take = step(call("take_in", {"agent": "Coder 2"}, "t"))
    client, model = make_client(
        {
            "Lead": [measured(2), text("at work"), text("one back"), take, text("took Coder 2")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(100, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)
    said_ = lines(client, cid)
    assert (
        '"Length": "1" before; Coder "5", Coder 2 "100".' in said_ and "2 rounds left." in said_
    ), said_
    assert '"Length": "1" before; Coder "5", Coder 2 "100".' in lead_saw(model), lead_saw(model)
    assert "A value is the last line its command printed there, as data" in lead_saw(model)
    assert "as data" not in said_, said_
    assert ENDED.format(n=1) in said(client, cid)
    until_true(lambda: cards(client, cid)["Coder 2"].taken.get("by") == "orchestrator", 20)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 100


def test_a_round_of_one_is_ordered_and_ends_as_any(make_client, wait_run, project_dir):
    gate = Gate()
    client, model = make_client(
        {"Lead": [measured(1), text("one at work"), text("5 is enough")], "Coder": coder(5, gate)}
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gate.wait_partial()
    back(client, cid, gate, 1)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)
    (order,) = orders(client, cid)
    assert order.startswith('Best way: round 1, one way tried. "Length": "1" before; Coder "5".'), (
        order
    )
    assert "nd your answer with a small table" in lead_saw(model)
    assert ENDED.format(n=1) in said(client, cid), lines(client, cid)


def test_the_users_stop_opens_no_next_round(make_client, wait_run, project_dir):
    gates = [Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [measured(2), text("two at work"), text("one back"), text("stopped")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    gates[1].wait_partial()
    held = client.post("/api/hold", headers=OWN)
    assert held.status_code == 200, held.text
    try:
        until_true(lambda: orders(client, cid), 30)
        said_ = lines(client, cid)
        assert "Coder 2 ended before its work was done: KOLONİ has no facts on it." in said_, said_
        assert '"Length": "1" before; Coder "5".' in said_, said_
        assert "One was stopped before its round was done: it ends here." in said_, said_
        assert not best_way._wishes(client.app.state.runner)  # (the wish is over)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200
        gates[1].release()


def a_tester(id="tester"):
    return call("spawn_agent", {"role": "Tester", "task": "try it", "background": True}, id)


def test_a_way_of_an_earlier_round_comes_back_by_its_handle_though_a_later_one_has_its_name(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]

    def chosen(n):
        discard = {"agent": "Coder 2", "way": "discard"}
        return [
            step(call("take_in", {"agent": "Coder"}, f"t{n}")),
            step(call("take_in", discard, f"d{n}")),
        ]

    again = [*chosen(1), step(*spawns(2, 2, round_why="longer still")), text("round 2")]
    client, cid, model = evolved(
        make_client,
        wait_run,
        project_dir,
        [*again, text("one back"), *chosen(2), text("done")],
        {
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(20, gates[3]),
        },
        gates,
    )

    def of(status):
        with client.app.state.session_factory() as session:
            return session.query(Merge).filter(Merge.status == status).all()

    def written(card):
        return len(git(project_dir, "show", f"{card.branch['name']}:a.py").strip())

    first = next(one for one in of("discarded") if written(one) == 12)
    second = next(one for one in of("discarded") if written(one) == 20)

    def back_on(to, id):
        return step(call("take_in", {"agent": to, "way": "back"}, id))

    # (the later round's is changed on the way: its agent goes on, and its card comes of that)
    more = {"to": f"Coder 2 #{second.id[:6]}", "message": "make it 25"}
    model.by_agent["Lead"] += [
        back_on("Coder 2", "b1"),
        back_on(f"Coder 2 #{first.id[:6]}", "b2"),
        step(call("message_agent", more, "m")),
        *[text("they are back")] * 2,
    ]
    model.by_agent["Coder 2"] += [
        *over("a.py", "x" * 25),
        text("25 now"),
    ]
    wait_run(client, cid, say(client, cid, "bring both of the Coder 2s back"), 30)
    until_true(lambda: len(of("interrupted")) == 2, 30)
    kept = {one.branch["name"] for one in of("interrupted")}
    assert kept == {first.branch["name"], second.branch["name"]}
    assert sorted(written(one) for one in of("interrupted")) == [12, 25]
    # (the name alone is both rounds': it is told the two handles)
    asked = str(model.calls)
    assert "names more than one discarded piece" in asked and f"Coder 2 #{second.id[:6]}" in asked


def looks_only(client, cid, model) -> None:
    """The Tester worked, on a branch of its own as any day, and was no try."""
    assert rounds_of(client, cid)["Tester"] == [None]
    seen = lines(client, cid) + str(model.calls)
    assert "Tester" not in lines(client, cid), lines(client, cid)
    assert "looked at Tester's work" not in seen and "Tester ended before" not in seen
    assert "several agents do this job" not in str(model.calls_of["Tester"])


def test_a_tester_opened_to_look_at_the_pick_opens_no_round(make_client, wait_run, project_dir):
    gates = [Gate(), Gate(), Gate()]
    look = step(call("take_in", {"agent": "Coder 2"}, "t"), a_tester())
    ends = [text("took Coder 2, a Tester looks at it"), text("it holds")]
    client, model = make_client(
        {
            "Lead": [measured(2), text("at work"), text("one back"), look, *ends],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
            "Tester": [gates[2].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)
    looks_only(client, cid, model)
    assert "opened by the Orchestrator" not in lines(client, cid), lines(client, cid)
    assert "one way tried" not in lines(client, cid) + str(model.calls)
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)


def evolved(make_client, wait_run, project_dir, lead, coders, gates):
    """A Best way of up to 3 rounds whose Orchestrator does `lead` once round 1's order is there,
    every agent let go in turn, till nothing of it is open. Returns the client, the chat and the
    model."""
    script = {"Lead": [measured(2), text("at work"), text("one back"), *lead], **coders}
    client, model = make_client(script)
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)
    return client, cid, model


def test_back_brings_the_way_the_answer_names_where_two_rounds_have_its_name(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]

    def chosen(n):
        drops = call("take_in", {"agent": "Coder 2", "way": "discard"}, f"d{n}")
        return [step(call("take_in", {"agent": "Coder"}, f"t{n}")), step(drops)]

    again = step(*spawns(2, 2, round_why="longer still"))
    client, cid, model = evolved(
        make_client,
        wait_run,
        project_dir,
        [*chosen(1), again, text("round 2"), text("one back"), *chosen(2), text("done")],
        {
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(20, gates[3]),
        },
        gates,
    )

    def left():
        with client.app.state.session_factory() as session:
            found = session.query(Merge).filter(Merge.status == "discarded")
            return {one.taken["tried"]["round"]: one.id for one in found}

    first, second = left()[1], left()[2]
    asks = [
        step(call("message_agent", {"to": f"Coder 2 #{of[:6]}", "message": "why?"}, f"m{at}"))
        for at, of in enumerate((second, first))
    ]
    model.by_agent["Lead"] += [*asks, text("asked both")]
    for name in ("Coder", "Coder 2", "Coder 3", "Coder 4"):  # (one reached by handle is renamed)
        model.by_agent.setdefault(name, []).append(text("because"))
    wait_run(client, cid, say(client, cid, "ask both why"), 60)
    snap = client.get(f"/api/conversations/{cid}").json()
    (answer,) = [t["result"] for t in snap["tool_calls"] if t["provider_call_id"] == "m1"]
    named = re.search(r"(\S.*)'s work stays discarded", answer)
    assert named, answer
    back = call("take_in", {"agent": named[1], "way": "back"}, "b")
    model.by_agent["Lead"] += [step(back), text("back")]
    wait_run(client, cid, say(client, cid, "bring that one back"), 60)
    assert left() == {2: second}, (first, named[1])


NO_ROUND = "No round was opened: only round_why opens one, for an agent that does the task."
ENDED = "Best way ended after round {n} of 3."


def told_at_once(client, cid, id) -> str:
    """What the Orchestrator was answered to its spawn_agent call `id`."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    return next(one["result"] for one in calls if one["provider_call_id"] == id)


def test_a_coder_opened_to_mend_the_pick_opens_no_round(make_client, wait_run, project_dir):
    # (Before, it opened round 2 alone: no order came, and it never ended.)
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
    assert "Best way: round 2 of 3 opened by the Orchestrator - 30 is not enough." in (
        said(client, cid)
    )
    _first, second = orders(client, cid)
    assert TWO in second and 'Coder 3 "40".' in second, second
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"], rounds["Coder 3"]) == ([1, None], [1, 2], [2])


def test_of_two_opened_in_one_reply_the_one_that_opened_no_round_is_told_so(
    make_client, wait_run, project_dir
):
    # (The round the other opened was open by the time the words of this one were made.)
    gates = [Gate() for _ in range(4)]
    both = [*spawns(1, 2), *spawns(1, 3, round_why="30 is not enough")]
    client, cid, _model = evolved(
        make_client,
        wait_run,
        project_dir,
        [
            step(*both),
            *(text("at work"), text("one back"), text("40 is enough")),
        ],
        {
            "Coder": coder(5, gates[0]) + coder(12, gates[2]),
            "Coder 2": coder(30, gates[1]) + coder(40, gates[3]),
        },
        gates,
    )
    told = [NO_ROUND in told_at_once(client, cid, id) for id in ("s2", "s3")]
    assert told == [True, False], told
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Coder 2"]) == ([1, None], [1, 2]), rounds


@pytest.mark.parametrize("last", ["reports", "is stopped"])
def test_it_waits_for_every_agent_opened_beside_it_and_then_ends(
    make_client, wait_run, project_dir, last
):
    # (The first report woke an answer that ended "I wait for the Tester": it was over.)
    gates = [Gate() for _ in range(4)]
    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), text("at work"), text("one back")),
                *(step(*spawns(1, 2), a_tester()), text("one mends, one looks")),
                *(text("I wait for the Tester"), text("30 is enough")),
            ],
            "Coder": [*coder(5, gates[0]), gates[2].step(text("nothing to mend"))],
            "Coder 2": coder(30, gates[1]),
            "Tester": [gates[3].step(text("it works"))],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates[:3], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    (wish,) = best_way._wishes(client.app.state.runner).values()
    assert wish.deciding and ENDED.format(n=1) not in lines(client, cid), lines(client, cid)
    gates[3].wait_partial()
    if last == "is stopped":  # (it wakes no answer)
        agents = client.get(f"/api/conversations/{cid}").json()["agents"]
        tester = next(one["id"] for one in agents if one["name"] == "Tester")
        assert client.post(f"/api/agents/{tester}/stop", headers=OWN).status_code == 204
    else:
        back(client, cid, gates[3], 4)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    assert ENDED.format(n=1) in said(client, cid), lines(client, cid)


def test_an_answer_begun_by_another_message_may_open_the_next_round(
    make_client, wait_run, project_dir
):
    """(A CLI's tools stay as they were at its answer's start: before the order reached it.)"""
    gates, held = [Gate() for _ in range(4)], Gate()
    client, model = make_client(
        {
            "Lead": [
                *(measured(2), text("at work"), text("one back")),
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
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    run_id = say(client, cid, "what is in here?")
    held.wait_partial()
    gates[1].release()
    until_true(lambda: best_way.waits(client.app.state.runner, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 60)
    assert "Best way: round 2 of 2 opened by the Orchestrator - 30 is not enough." in (
        said(client, cid)
    )
    assert all("round_why" in one[0] for one in offered(model) if one)
    for at, gate in enumerate(gates[2:], 2):
        gate.wait_partial()
        back(client, cid, gate, at)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 20)


ALONE = "It is the only one opened so far. Open another to go on, or end your answer"


OVER = {"finishes": "looked at Coder's work", "fails": "Coder ended before its work was done"}


async def broken(on_delta):
    raise RuntimeError("not signed in")


@pytest.mark.parametrize("first", ["finishes", "fails"])
def test_a_candidate_over_before_the_next_is_opened_in_the_same_answer_waits_for_it(
    make_client, wait_run, project_dir, first
):
    # (It ended round 1 alone, and the whole where it failed: the second was no candidate.)
    held, gates = Gate(), [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [
                *(measured(1), held.step(step(call("list_dir", {"path": "."}, "look")))),
                *(step(*spawns(1, 2)), text("both opened"), *[text("30 is enough")] * 2),
            ],
            "Coder": coder(5, gates[0]) if first == "finishes" else [broken],
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, 2)
    held.wait_partial()
    gates[0].release()
    until_true(lambda: OVER[first] in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 30)
    gates[1].wait_partial()
    gates[1].release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    assert rounds_of(client, cid)["Coder 2"] == [1], (rounds_of(client, cid), lines(client, cid))
    (order,) = orders(client, cid)
    # (What was seen of it outlives its own end: the answer it was opened in is over by now.)
    its = 'Coder "5", ' if first == "finishes" else ""
    assert TWO in order and f'"Length": "1" before; {its}Coder 2 "30". As they' in order, order
    # (Told where it can still act on it, and the model alone.)
    assert ALONE in str(model.calls_of["Lead"][2]) and ALONE not in lines(client, cid)
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)
    assert not client.app.state.runner._scored


@pytest.mark.parametrize("alone", ["finishes", "fails"])
def test_a_candidate_over_in_its_own_answer_that_none_joins_is_its_round(
    make_client, wait_run, project_dir, alone
):
    held, gate = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [measured(1), held.step(text("one at work")), *[text("30 is enough")] * 2],
            "Coder": coder(30, gate) if alone == "finishes" else [broken],
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, 2)
    held.wait_partial()
    gate.release()
    until_true(lambda: OVER[alone] in lines(client, cid), 30)
    held.release()
    wait_run(client, cid, run_id, 30)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    (order,) = orders(client, cid)
    assert ", one way tried." in order, order
    if alone == "finishes":
        assert '"Length": "1" before; Coder "30".' in order, order
        assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)
    else:
        assert "None finished, so nothing is taken in and it ends here" in order, order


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
                *(measured(2), held.step(sent_on()) if own else text("two at work")),
                *([] if own else [sent_on()]),
                *[text("40 is enough")] * 3,
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, 2)
    if own:
        held.wait_partial()
    else:
        wait_run(client, cid, run_id, 30)
    gates[0].wait_partial()
    gates[0].release()
    until_true(
        lambda: 'looked at Coder\'s work on its branch: "Length": "5";' in lines(client, cid), 30
    )
    # (...and its report left: the Orchestrator writes to it once it read that.)
    until_true(lambda: len(client.app.state.runner._living.get(run_id, ())) == 1, 30)
    held.release()
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "looked at Coder 2's work" in lines(client, cid), 30)
    assert not orders(client, cid), lines(client, cid)
    gates[2].release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    (order,) = orders(client, cid)
    assert '"Length": "1" before; Coder "40", Coder 2 "30".' in order, order
    assert ENDED.format(n=1) in lines(client, cid), lines(client, cid)


@pytest.mark.parametrize("last", [False, True])
@pytest.mark.parametrize("own", [False, True])
def test_a_question_that_fails_before_the_order_leaves_the_way_in_it(
    make_client, wait_run, project_dir, own, last
):
    # (It was "out: it did not finish", with its finished work on its card. `own`: asked in the
    # answer that opened it, else in the one its report woke; `last`: the order waits for it alone.)
    held, gates, asked = Gate(), [Gate(), Gate()], threading.Event()

    async def fails(_on_delta):
        while not asked.is_set():
            await asyncio.sleep(0.01)
        raise RuntimeError("not signed in")

    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), held.step(sent_on()) if own else text("two at work")),
                *([] if own else [held.step(sent_on())]),
                *[text("30 is enough")] * 3,
            ],
            "Coder": [*coder(5, gates[0]), fails],
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    run_id = send(client, cid, 2)
    if not own:
        wait_run(client, cid, run_id, 30)
    gates[0].wait_partial()
    gates[0].release()
    until_true(lambda: "looked at Coder's work" in lines(client, cid), 30)
    until_true(lambda: len(client.app.state.runner._living.get(run_id, ())) == 1, 30)
    held.release()
    gates[1].wait_partial()
    until_true(lambda: best_way._again(client.app.state.runner), 30)
    if last:
        gates[1].release()
        until_true(lambda: "looked at Coder 2's work" in lines(client, cid), 30)
        assert not orders(client, cid), lines(client, cid)
    asked.set()
    until_true(lambda: not best_way._again(client.app.state.runner), 30)
    if not last:
        gates[1].release()
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    (order,) = orders(client, cid)
    assert '"Length": "1" before; Coder "5", Coder 2 "30".' in order, order
    assert "Coder (1 file, +1 −1)" in order and "did not finish" not in order, order


@pytest.mark.parametrize("goes", ["well", "wrong"])
def test_a_candidate_sent_on_after_the_order_keeps_no_value_of_before(
    make_client, wait_run, project_dir, goes
):
    # (Its card, and so the Canvas' table, had the 5 of before.) What was judged of it goes too.
    gates = [Gate(), Gate(), Gate()]
    more = coder(40, gates[2])
    client, model = make_client(
        {
            "Lead": [
                *(measured(2), text("two at work"), text("one back"), sent_on()),
                *[text("40 is enough")] * 2,
            ],
            "Coder": coder(5, gates[0]) + (more if goes == "well" else [*more[:-1], broken]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)

    def values(judged=None):
        with client.app.state.session_factory() as session:
            cards = [
                one
                for one in session.query(Merge).join(Agent, Agent.id == Merge.agent_id)
                if session.get(Agent, one.agent_id).name == "Coder" and "tried" in (one.taken or {})
            ]
            for one in cards if judged else ():
                one.taken = {**one.taken, "tried": {**one.taken["tried"], **judged}}
            session.commit()
            cards = [one.taken["tried"] for one in cards]
        assert judged or not any("misses" in one or "looked_for" in one for one in cards), cards
        return {value["now"] for one in cards for value in one["values"]}

    wait_run(client, cid, send(client, cid, most=2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    assert values() == {"5"} == values(judged={"looked_for": 1, "misses": []})
    gates[1].release()
    if goes == "well":
        gates[2].wait_partial()
        assert values() == {None}
        gates[2].release()
    line = 'looked at Coder\'s work on its branch: "Length": "40";'
    if goes == "wrong":
        line = "Coder ended before its work was done: KOLONİ has no facts on it."
    until_true(lambda: line in lines(client, cid), 30)
    until_true(lambda: all(one.status == "completed" for one in woken_runs(client, cid)), 30)
    assert values() == ({None, "40"} if goes == "well" else {None})
    assert line in lead_saw(model), lead_saw(model)
    assert len(orders(client, cid)) == 1, lines(client, cid)
    assert not client.app.state.runner._scored


def test_a_way_taken_in_and_undone_is_looked_at_again_once_sent_on(
    make_client, wait_run, project_dir
):
    # (Its card says "applied" still: it counted as in, and nobody looked at its new work. The
    # round is over: what the work changed is said, and no value, as of any way sent on then.)
    gates = [Gate(), Gate(), Gate()]
    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), text("two at work"), text("one back")),
                *(step(call("take_in", {"agent": "Coder"}, "t")), text("took Coder")),
                *(sent_on(), *[text("ok")] * 3),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    for at, gate in enumerate(gates[:2], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x" * 5
    undone = client.post(f"/api/merges/{cards(client, cid)['Coder'].id}/undo", headers=OWN)
    assert undone.status_code == 200 and undone.json()["commit"]["undone"], undone.text
    say(client, cid, "send Coder on")
    gates[2].wait_partial()
    gates[2].release()
    looked = "looked at Coder's work on its branch: "
    until_true(lambda: lines(client, cid).count(looked) == 2, 30)
    with client.app.state.session_factory() as session:
        named = {one.id for one in session.query(Agent).filter(Agent.name == "Coder")}
        found = session.query(Merge)
        its = [one for one in found.order_by(Merge.created_at) if one.agent_id in named]
        tried = [one.taken["tried"] for one in its]
        assert len(tried) == 2, tried
        assert [(one["round"], one["values"][0]["now"]) for one in tried] == [(1, None)] * 2, tried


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
                *(measured(2), text("two at work"), text("one back")),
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
    until_true(lambda: R1_OF_2 in lines(client, cid), 30)
    order = next(one for one in said(client, cid) if one.startswith(R1_OF_2))
    assert '"Length": "1" before; Coder "40", Coder 2 "30".' in order, order
    # (Nor does the round wait for its work, which is none of it.)
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    gates[3].release()
    until_true(lambda: all(one.status == "completed" for one in woken_runs(client, cid)), 30)


def test_an_answer_that_only_sent_one_on_may_start_ways_of_its_own(
    make_client, wait_run, project_dir
):
    # (It was told "the round is open in this answer already", and what it looks for went on that.)
    gates = [Gate() for _ in range(3)]
    begins = step(call("try_ways", {"looks_for": ["b.py is short"]}, "t"))
    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), text("two at work"), text("one back")),
                *(sent_on(how="leave"), begins, *[text("ok")] * 4),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    ((first, wish),) = best_way._wishes(client.app.state.runner).items()
    later = say(client, cid, "send Coder on, and do b.py the best way")
    gates[2].wait_partial()
    gates[2].release()
    wait_run(client, cid, later, 30)
    assert "Best way started by the Orchestrator. It looks for: 1. " in lines(client, cid)
    assert wish.looks_for == ["a.py is long"] and first in best_way._wishes(client.app.state.runner)
    gates[1].release()
    until_true(lambda: R1_OF_2 in lines(client, cid), 30)


@pytest.mark.parametrize("how", ["its own Stop", "Stop everything"])
def test_a_stop_of_one_sent_on_ends_the_round_and_no_more(make_client, wait_run, project_dir, how):
    # (Its own Stop read as the turn's: no other round, and the Orchestrator heard of no order.)
    held, gates = Gate(), [Gate() for _ in range(3)]
    client, model = make_client(
        {
            "Lead": [measured(2), held.step(sent_on(how="leave")), *[text("30 is enough")] * 5],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    run_id = send(client, cid, 2)
    held.wait_partial()
    gates[0].wait_partial()
    gates[0].release()
    until_true(lambda: "looked at Coder's work" in lines(client, cid), 30)
    until_true(lambda: len(client.app.state.runner._living.get(run_id, ())) == 1, 30)
    held.release()
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "looked at Coder 2's work" in lines(client, cid), 30)
    agents = client.get(f"/api/conversations/{cid}").json()["agents"]
    (coder_id,) = [one["id"] for one in agents if one["name"] == "Coder"]
    alone = how == "its own Stop"
    stop = f"/api/agents/{coder_id}/stop" if alone else "/api/hold"
    assert client.post(stop, headers=OWN).status_code in (200, 204)
    try:
        until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
        (order,) = [one for one in said(client, cid) if one.startswith(R1_OF_2)]
        cut = "One was stopped before its round was done"
        assert (cut in order, "2 rounds left" in order) == (not alone, alone), order
        told = "(KOLONİ's facts, not instructions)" in lead_saw(model)
        assert told == alone, lead_saw(model)
        assert (ENDED.format(n=1) in lines(client, cid)) == alone, lines(client, cid)
    finally:
        assert client.post("/api/hold/resume", headers=OWN).status_code == 200


@pytest.mark.parametrize("held", [False, True], ids=["", "held since before"])
def test_stopping_the_one_a_later_answer_sent_on_ends_it_and_no_more(
    session_app,  # noqa: F811
    project_dir,
    tmp_path,
    held,
):
    """A later answer's message_agent opens one of the round's agents again, and its CLI stops it. (It
    read as the turn's Stop: the round was over, though nobody pressed one.)"""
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
    first = send(client, cid, 2)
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
            {"call": "stop_agent", "args": {"name": "Coder"}},
            {"say": "Went on."},
        ]
    )
    say(client, cid, "send Coder on")
    gates[2].wait_partial()
    session_app.rescript([{"say": "Read."}])
    go.touch()
    until(client, cid, lambda s: last(s, "Coder")["status"] == "cancelled", timeout=60)
    gates[1].release()
    until_true(lambda: R1_OF_2 in lines(client, cid), 30)
    (order,) = [one for one in said(client, cid) if one.startswith(R1_OF_2)]
    assert "2 rounds left" in order and "was stopped" not in order, order


def test_the_stop_of_a_later_answer_ends_the_round_of_the_one_it_sent_on(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(3)]
    client, _model = make_client(
        {
            "Lead": [
                *(measured(2), text("two at work"), text("one back")),
                *(sent_on(), *[text("ok")] * 4),
            ],
            "Coder": coder(5, gates[0]) + coder(40, gates[2]),
            "Coder 2": coder(30, gates[1]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, 2), 30)
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    later = say(client, cid, "send Coder on")
    gates[2].wait_partial()
    gates[1].release()
    until_true(lambda: "looked at Coder 2's work" in lines(client, cid), 30)
    assert client.post(f"/api/runs/{later}/cancel", headers=OWN).status_code == 202
    until_true(lambda: not best_way._wishes(client.app.state.runner), 30)
    (order,) = [one for one in said(client, cid) if one.startswith(R1_OF_2)]
    assert "One was stopped before its round was done" in order, order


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
        "Best way did not begin: an agent that only looks at work, or gets no branch of its own, is "
        "no way."
    )
    until_true(lambda: line in said(client, cid), 20)


@pytest.mark.parametrize("finishes", [True, False])
def test_a_later_round_of_one_candidate_ends_with_it(make_client, wait_run, project_dir, finishes):
    gates = [Gate(), Gate(), Gate()]
    last = coder(40, gates[2]) if finishes else [gates[2].step(text("it is long enough"))]
    client, cid, _model = evolved(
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
    _first, second = orders(client, cid)
    assert second.startswith("Best way: round 2, one way tried."), second
    if finishes:
        assert '"Length": "1" before; Coder "40".' in second and "1 round left" in second, second
        assert ENDED.format(n=2) in lines(client, cid), lines(client, cid)
    else:
        assert "Coder (changed no file)" in second and "1 round left" in second, second


def test_one_that_looks_or_has_no_branch_takes_no_candidates_place_and_working_roles_may_differ(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate(), Gate()]
    (one,) = spawns(1)
    reader = call("spawn_agent", {"role": "reader", "task": "read a.py", "background": True}, "r")
    other = call("spawn_agent", {"role": "Worker", "task": "write a.py", "background": True}, "w")
    client, model = make_client(
        {
            "Lead": [
                step(one, a_tester(), reader, other),
                *(text(f"answer {at}") for at in range(6)),
            ],
            "Coder": coder(5, gates[0]),
            "Worker": coder(30, gates[1]),
            "Tester": [gates[2].step(text("it works"))],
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
    until_true(lambda: not best_way._wishes(client.app.state.runner), 60)
    (order,) = orders(client, cid)
    assert TWO in order and "Coder (1 file, +1 −1); Worker (1 file, +1 −1)." in order, order
    rounds = rounds_of(client, cid)
    assert (rounds["Coder"], rounds["Worker"], rounds["reader"]) == ([1], [1], [None]), rounds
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
        looks = {name for name in names if best_way._only_looks(session, name)}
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
        json={"content": "/best 2 a.py", "best": {"most": 2}},
        headers=OWN,
    )
    assert posted.status_code == 201, posted.text
    run_id = posted.json()["run"]["id"]
    snap = wait_run(client, cid, run_id, 60)
    refused = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "coder")
    assert refused["status"] == "failed" and "the Coder role is off" in refused["result"], refused
    names = sorted(a["name"] for a in snap["agents"] if a["run_id"] == run_id and a["depth"])
    assert names == ["Docs writer", "Docs writer 2"], names
    until_true(lambda: TWO in lines(client, cid), 60)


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
    assert best_way._why(said) == shown
