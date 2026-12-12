"""Slice 33a's review round: what differs every time - and only that - is left out of an
error; anything that moved in the turn starts a count again; only KOLONİ's own stops are
counted as such in the record; the record is made once a turn; a CLI that writes is not
quiet; a middle value stands only where every agent has it."""

import os
import time

from app.llm.model_client import StepResult
from app.teams import record as kept
from app.toolbox import signs
from tests.test_chat_flow import text
from tests.test_observer_scenarios import SAME_FAILURE, agent, miss, record, spawn, told, watched
from tests.test_session_agent import session_app, start  # noqa: F401 - a fixture
from tests.test_spawn import begin


def test_only_what_differs_every_time_is_left_out_of_an_error():
    alike = [
        "exit code 1 (0.3s)\n12:00:01 FAILED test_x in 0.31s (pid 4411)\n",
        "exit code 1 (1.2s)\n12:01:44.5 FAILED test_x in 30 ms (pid 4610)\n",
    ]
    assert len({signs.same_error(error) for error in alike}) == 1
    for one, other in [
        ("test_case_1 assert 3 == 4", "test_case_2 assert 7 == 4"),
        ("3 failed, 2 passed", "1 failed, 4 passed"),
        ("exit code 1 (0.3s)\nboom", "exit code 2 (0.3s)\nboom"),
    ]:
        assert signs.same_error(one) != signs.same_error(other), (one, other)


def test_a_long_run_of_digits_in_a_result_is_read_at_once():
    # Every tool result goes through `same_error`, on the server's loop. Before (Sonar S8786) a
    # run of digits held it: 10k digits 1.25 s, a read_file of 128 lines of 2000 digits 6.5 s
    # (2.1 s and 22 s on a loaded machine). Now milliseconds.
    digits = "7" * 10_000
    read = "\n".join(
        f"{at:>6}\t{digits[:2000]} [line truncated: 1000000 characters]" for at in range(1, 129)
    )
    began = time.perf_counter()
    said = [signs.same_error(digits), signs.same_error(read)]
    took = time.perf_counter() - began
    assert said == [digits, read]  # (no clock time, duration or pid in them)
    limit = 2.0 if os.environ.get("CI") else 0.5
    assert took < limit, took


def test_a_sub_agent_at_work_in_between_starts_the_count_again_and_the_sign_is_earlier(
    make_client, wait_run, project_dir
):
    model, snap = watched(
        make_client,
        wait_run,
        project_dir,
        {
            "Lead": [
                miss("a"),
                miss("b"),
                miss("c"),
                spawn("s"),
                miss("d"),
                miss("e"),
                text("done"),
            ],
            "Coder": [text("I looked.")],
        },
    )
    results = told(model)
    assert SAME_FAILURE.format(n=3) in results[2]
    # after the sub-agent: counted from one again, and nothing said at the second
    assert not any("times" in result for result in results[4:])
    sign = agent(snap)["sign"]
    assert sign["count"] == 3 and sign["text"].startswith(signs.EARLIER)


def test_the_record_is_made_once_a_turn(make_client, wait_run, project_dir, monkeypatch):
    made = []
    real = kept.as_it_began
    monkeypatch.setattr(kept, "as_it_began", lambda *given: made.append(1) or real(*given))
    _model, snap = watched(
        make_client, wait_run, project_dir, {"Lead": [miss("a"), miss("b"), text("done")]}
    )
    assert snap["runs"][0]["status"] == "completed" and made == [1]


def test_a_middle_value_stands_only_where_every_agent_has_it(make_client, wait_run, project_dir):
    client, _model = make_client({"Lead": [StepResult("hello", [], None, None), text("again")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"})
    wait_run(client, cid, posted.json()["run"]["id"])
    lead = record(client)["Lead"]
    assert lead["agents"] == 2 and lead["input_tokens"] is None and lead["output_tokens"] is None


def test_a_session_that_only_writes_is_not_quiet(
    session_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (its second half - a session stopped at its role's step limit counted as KOLONİ's stop - went
    # with the step limit in 0.1.14)
    client, provider, _ = session_app([{"say": "Let me think."}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][0]["last_event_at"] is not None


def test_an_agent_koloni_stopped_at_its_roles_limit_is_koloni_s_stop_in_the_record(
    make_client, wait_run, project_dir
):
    # (the second half of the test above until 0.1.14, there with a role's step limit)
    from tests.test_model_choice import ORIGIN, looks
    from tests.test_spawn import role_id

    client, _model = make_client(
        {"Lead": [spawn("s"), text("the lead goes on")], "Coder": [looks(1), looks(2)]}
    )
    client.headers["Origin"] = ORIGIN
    assert (
        client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"max_tokens": 5}).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    assert agent(snap, "Coder")["error"].startswith("stopped at its role's limit of 5 tokens")
    ended = record(client)["Coder"]["ended"]
    assert (ended["done"], ended["stopped_by_koloni"], ended["failed"]) == (0, 1, 0), ended
