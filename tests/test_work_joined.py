"""What the user writes while agents of an earlier answer work on goes into that work (K454,
`LivingMixin.work_joined`): the same list of steps goes on, with no new plan and no second approval
where the work is an approved plan's. Their message stays their own word: whose word a push rests on
is as it was (`chain_of`, never `request_of`)."""

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.agent import AgentRunner, push_words
from app.agent.chain import chain_of, plan_work, request_of
from app.db.models import Message, Run
from app.told.orchestrator import APPROVED, STEPS_GO_ON, STEPS_SO_FAR
from tests.conftest import Gate
from tests.test_background_spawn import bg, said_in
from tests.test_chat_flow import text
from tests.test_outlive_scenarios import a_repository, outlived, until_true  # noqa: F401
from tests.test_parallel import until
from tests.test_plan_first_scenarios import run_of
from tests.test_plan_list import row
from tests.test_plan_marks import kept, update
from tests.test_plan_word_now import STEPS, at_work
from tests.test_send_now import now
from tests.test_spawn import call, step
from tests.test_wake_scenarios import settled, woken_one
from tests.test_woken_chain import _agent, _chat, _turns

TOLD = STEPS_GO_ON.split("{", 1)[0]


def last_list(client, cid, run_id):
    """The steps the one list of that answer shows (`seq` is counted by answer)."""
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    (shown,) = [one for one in calls if (one["run_id"], one["name"]) == (run_id, "update_plan")]
    return json.loads(shown["arguments"])["steps"]


def working(make_client, wait_run, project_dir, *more):
    """An approved plan's work whose answer is over, its Coder on step 2 and its Tester on step 3
    (the plan's "C") at work; `more`: what the Orchestrator's next answers say."""
    coder, tester = Gate(), Gate()
    begun = [row(1, "completed", step="A"), row(2, "inProgress", step="B"), row(3, step="C")]
    spawns = [
        call("spawn_agent", {"role": who, "task": "go", "background": True, "step": at}, f"s{at}")
        for who, at in (("Coder", 2), ("Tester", 3))
    ]
    client, model, cid, work = at_work(
        make_client,
        project_dir,
        [text(STEPS), update("p0", *begun), step(*spawns), text("Both are at work"), *more],
        Coder=[coder.step(text("B done"))],
        Tester=[tester.step(text("C done"))],
    )
    wait_run(client, cid, work)
    until_true(lambda: work in client.app.state.runner._answer_over)
    return client, model, cid, work, coder, tester


def test_what_they_write_goes_into_the_approved_work_with_no_new_plan(
    make_client, wait_run, project_dir
):
    after = [
        row(1, "completed", step="A"),
        row(2, "inProgress", step="B"),
        row(3, "left_out", step="C", why="you dropped it"),
        row(4, step="D"),
    ]
    done = [after[0], after[1] | {"status": "completed"}, after[2], after[3]]
    client, model, cid, work, coder, _tester = working(
        make_client,
        wait_run,
        project_dir,
        step(call("stop_agent", {"name": "Tester"}, "x1")),
        update("p1", *after),
        text("C is out, D is in."),
        update("p2", *done),
        text("B is in."),
    )
    sent = now(client, cid, "no C, but D too", pasted=[]).json()
    run = sent["run"]
    assert (run["plan_turn"], run["by_user"], run["woken"]) == (False, True, False)
    assert run["woken_by"] == work and run["id"] != work
    snap = wait_run(client, cid, run["id"])
    assert run_of(snap, run["id"])["status"] == "completed", run_of(snap, run["id"])["error"]
    first = model.calls_of["Lead"][4]
    assert said_in(first, "no C, but D too") == 1 and TOLD in str(first[0]["content"])
    assert "B (inProgress)" in str(first[0]["content"])
    steps = last_list(client, cid, run["id"])
    assert [(one["id"], one["status"], one.get("added")) for one in steps] == [
        (1, "completed", None),
        (2, "inProgress", None),
        (3, "left_out", None),
        (4, "pending", True),
    ]
    agents = {one["name"]: one["status"] for one in snap["agents"] if one["depth"]}
    assert agents == {"Coder": "running", "Tester": "cancelled"}
    assert len(snap["runs"]) == 3 and not any(
        (one["plan"] or {}).get("status") == "proposed" for one in snap["runs"]
    )
    # The Coder's report still wakes an answer, once, which has the list as it is now.
    coder.release()
    woken = woken_one(client, cid, 30)
    assert woken.woken_by == work
    snap = settled(client, cid, 30)
    assert len(snap["runs"]) == 4
    told = str(model.calls_of["Lead"][7][0]["content"])
    assert STEPS_SO_FAR.split("{", 1)[0] in told and "D (pending)" in told
    assert kept(project_dir).startswith("- [x] 1. A\n- [x] 2. B\n- [ ] 3. C")


@pytest.mark.parametrize("how", ["/plan", "/best", "a new topic", "a plan waits"])
def test_what_is_a_job_or_a_plan_of_its_own_is_not_joined(make_client, wait_run, project_dir, how):
    client, _model, cid, _work, coder, tester = working(
        make_client, wait_run, project_dir, text("1. E\n2. F"), text("Which step?")
    )
    words = "/plan another job" if how in ("/plan", "a plan waits") else "another job"
    url, own = f"/api/conversations/{cid}/messages", {"Origin": "http://127.0.0.1:8790"}
    body: dict = {"content": words, "new_topic": how == "a new topic"}
    body |= {"best": {"most": 2}} if how == "/best" else {}
    run = client.post(url, json=body, headers=own).json()["run"]
    assert (run["plan_turn"], run["woken_by"]) == (True, None)
    wait_run(client, cid, run["id"])
    if how == "a plan waits":  # (what they write then is about it: a yes, a change, a question)
        run = now(client, cid, "what is E?").json()["run"]
        assert (run["plan_turn"], run["woken_by"]) == (True, None)
        wait_run(client, cid, run["id"])
    coder.release()
    tester.release()


@pytest.mark.parametrize("choice", ["off", "plan", "spec"])
def test_work_nobody_approved_is_joined_only_where_no_plan_comes_first(
    make_client, wait_run, project_dir, choice
):
    """Plan first's promise stands: nothing changes before they approve."""
    first = [row(1, "inProgress"), row(2), row(3)]
    lead = [
        update("p1", *first),
        step(bg("Coder", "do A", "s1")),
        text("at work"),
        text("1. E\n2. F"),
        text("x"),
    ]
    client, model, cid, run_id, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    own = {"Origin": "http://127.0.0.1:8790"}
    client.patch(f"/api/conversations/{cid}", json={"plan_first": choice}, headers=own)
    run = now(client, cid, "and a button").json()["run"]
    assert run["plan_turn"] is (choice == "plan")
    assert run["woken_by"] == (run_id if choice == "off" else None)
    wait_run(client, cid, run["id"])
    assert (TOLD in str(model.calls_of["Lead"][3][0]["content"])) is (choice == "off")
    gate.release()
    settled(client, cid, 30)


def test_a_word_an_ending_answer_did_not_read_goes_into_the_work_too(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, _model, cid, work, coder, tester = working(
        make_client, wait_run, project_dir, held.step(text("never")), text("read"), text("x")
    )
    one = now(client, cid, "how far is it?").json()["run"]["id"]
    held.wait_partial()
    assert now(client, cid, "and D").json()["run"]["id"] == one
    assert client.post(f"/api/runs/{one}/cancel").status_code == 202
    held.release()
    snap = until(
        client, cid, lambda s: len(s["runs"]) == 4 and s["runs"][-1]["status"] == "completed"
    )
    moved = snap["runs"][-1]
    assert (moved["plan_turn"], moved["woken_by"], moved["by_user"]) == (False, one, True)
    with client.app.state.session_factory() as session:
        assert request_of(session, moved["id"]) == [work, one, moved["id"]]
        assert plan_work(session, moved["id"])
    coder.release()
    tester.release()


def test_work_that_is_stopped_or_over_is_joined_by_nothing(make_client, wait_run, project_dir):
    client, _model, cid, work, coder, tester = working(
        make_client, wait_run, project_dir, text("x")
    )
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        topic = session.get_one(Run, work).topic_id
        assert runner.work_joined(session, cid, topic) == work
        assert runner.work_joined(session, cid, "another") is None
        living = runner._living_in(cid)
        runner._stopped_one.update(dict.fromkeys(living, "stopped"))  # (a stop under way)
        assert runner.work_joined(session, cid, topic) is None
        for one in living:
            del runner._stopped_one[one]
    coder.release()
    tester.release()
    until_true(lambda: not runner._living_in(cid))
    with client.app.state.session_factory() as session:
        assert runner.work_joined(session, cid, topic) is None


def test_work_past_its_token_limit_takes_no_message_with_it(make_client, wait_run, project_dir):
    """Over it the work stops: what they write then starts from zero, as Settings says."""
    client, _model, cid, _run_id, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[step(bg("Coder", "do A", "s1")), text("at work"), text("hello"), text("x")],
    )
    own = {"Origin": "http://127.0.0.1:8790"}
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    client.patch(f"/api/projects/{pid}", json={"turn_token_limit": 1000}, headers=own)
    with client.app.state.session_factory() as session:
        _agent(session, _run_id, spent=5000, name="Earlier")
        session.commit()
    run = now(client, cid, "hello").json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert run_of(snap, run["id"])["status"] == "completed", run_of(snap, run["id"])["error"]
    assert run["woken_by"] is None
    gate.release()


def test_one_queued_leaves_work_that_passes_its_token_limit_before_it_starts(
    make_client, wait_run, project_dir
):
    held = Gate()
    plan = text("1. E\n2. F")
    client, _model, cid, _work, coder, tester = working(
        make_client, wait_run, project_dir, held.step(text("so far")), plan, text("x"), text("x")
    )
    one = now(client, cid, "how far is it?").json()["run"]["id"]
    held.wait_partial()
    url, own = f"/api/conversations/{cid}/messages", {"Origin": "http://127.0.0.1:8790"}
    later = client.post(url, json={"content": "and D too"}, headers=own).json()["run"]
    assert (later["status"], later["woken_by"], later["plan_turn"]) == ("queued", one, False)
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    client.patch(f"/api/projects/{pid}", json={"turn_token_limit": 1000}, headers=own)
    with client.app.state.session_factory() as session:
        _agent(session, one, spent=5000, name="Earlier")
        session.commit()
    held.release()
    run = run_of(wait_run(client, cid, later["id"]), later["id"])
    assert (run["status"], run["woken_by"], run["plan_turn"]) == ("completed", None, True), run
    coder.release()
    tester.release()


def test_one_sent_again_after_a_restart_is_a_message_of_its_own(make_client, wait_run, project_dir):
    client, _model, cid, work, coder, tester = working(
        make_client, wait_run, project_dir, text("read"), text("1. E\n2. F"), text("x"), text("x")
    )
    run = now(client, cid, "and D too").json()["run"]
    assert (run["woken_by"], run["plan_turn"]) == (work, False)
    wait_run(client, cid, run["id"])
    with client.app.state.session_factory() as session:  # (as a restart leaves one still queued)
        row_ = session.get_one(Run, run["id"])
        row_.status, row_.started_at = "interrupted", None
        session.commit()
    own = {"Origin": "http://127.0.0.1:8790"}
    again = client.post(f"/api/runs/{run['id']}/send", json={}, headers=own).json()["run"]
    assert (again["woken_by"], again["plan_turn"]) == (None, True)
    wait_run(client, cid, run["id"])
    coder.release()
    tester.release()


def test_one_taken_out_of_the_queue_is_no_answer_of_the_work(make_client, wait_run, project_dir):
    held = Gate()
    client, _model, cid, work, coder, tester = working(
        make_client, wait_run, project_dir, held.step(text("so far")), text("x"), text("x")
    )
    one = now(client, cid, "how far is it?").json()["run"]["id"]
    held.wait_partial()
    url, own = f"/api/conversations/{cid}/messages", {"Origin": "http://127.0.0.1:8790"}
    later = client.post(url, json={"content": "and D"}, headers=own).json()["run"]
    assert (later["status"], later["woken_by"]) == ("queued", one)
    assert client.post(f"/api/runs/{later['id']}/cancel").status_code == 202
    with client.app.state.session_factory() as session:
        assert session.get_one(Run, later["id"]).woken_by is None
        assert request_of(session, work) == [work, one]
    for gate in (held, coder, tester):
        gate.release()


@pytest.mark.parametrize("joined", [True, False])
def test_whose_word_a_push_rests_on_is_as_it_was(client, joined):
    """An answer woken by the new message's agents rests on that message, never on the one whose
    work it went into - and one woken by the older one's agents on the older one."""
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        old, new = _turns(session, cid, ["you", "you"])
        for run_id, words in ((old, "make a page, then push it"), (new, "and a button")):
            message = session.query(Message).filter_by(run_id=run_id).one()
            message.content = message.typed = words
            message.pasted = []
        if joined:
            session.get_one(Run, new).woken_by = old
        woken = {}
        for head in (old, new):
            run = Run(conversation_id=cid, status="running", woken=True, woken_by=head)
            session.add(run)
            session.flush()
            woken[head] = run.id
        runner = SimpleNamespace(_chain_git={old: {}, new: {}})
        for head, run_id in woken.items():
            ctx = SimpleNamespace(run_id=run_id, cid=cid)
            assert AgentRunner._push_turn(runner, session, ctx) == head
            chain = chain_of(session, run_id)
            assert chain == [head, run_id]
            said, _short = push_words.read(session, cid, head, True, chain)
            began = [one.text for one in said if one.head]
            assert began == ["make a page, then push it" if head == old else "and a button"]
        ctx = SimpleNamespace(run_id=new, cid=cid)
        assert AgentRunner._push_turn(runner, session, ctx) == new
        whole = [old, new, woken[old], woken[new]]
        assert request_of(session, new) == (whole if joined else [new, woken[new]])


@pytest.mark.parametrize("joined", [True, False])
def test_the_plans_words_ask_for_nothing_in_a_message_into_its_work(client, joined):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        work, new = _turns(session, cid, ["you", "you"])
        head = session.get_one(Run, work)
        head.by_user, head.users_click = False, True
        plan = session.query(Message).filter_by(run_id=work).one()
        plan.content, plan.typed, plan.pasted = f"{APPROVED}1. Push it to main", "make a page", []
        said = session.query(Message).filter_by(run_id=new).one()
        said.content, said.typed, said.pasted = "and a button", "and a button", []
        said.created_at = plan.created_at + timedelta(seconds=1)
        session.get_one(Run, new).woken_by = work if joined else None
        woken = Run(conversation_id=cid, status="running", woken=True, woken_by=new)
        session.add(woken)
        session.flush()
        assert plan_work(session, new) is plan_work(session, woken.id) is joined
        for chain in ([new], chain_of(session, woken.id)):
            read, _short = push_words.read(session, cid, new, len(chain) > 1, chain)
            assert [one.text for one in read] == ["make a page", "and a button"]


@pytest.mark.parametrize("joined", [True, False])
def test_the_limit_on_tokens_is_the_requests(client, joined):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        old, new = _turns(session, cid, ["you", "you"])
        _agent(session, old, 900)
        _agent(session, new, 50)
        session.get_one(Run, new).woken_by = old if joined else None
        session.flush()
        assert AgentRunner._turn_spent(session, new)[0] == (950 if joined else 50)
