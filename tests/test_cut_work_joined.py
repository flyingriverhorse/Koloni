"""Work that was cut short - KOLONİ closed, its plan's limit, Stop, a failure - is gone on with by
what the user writes next (`LivingMixin.work_joined`, `_cut_why`): no new plan, the same
list, agents to open. An answer that had ended well counts as cut where an agent of it was."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event

from app.agent.chain import request_of
from app.config import load_settings
from app.db.models import Agent, Conversation, Message, Run, ToolCall
from app.llm.model_native import ClaudeNativeClient
from app.main import create_app
from app.told.orchestrator import CUT_BY, OTHER_WORK, STEPS_CUT, STEPS_GO_ON
from tests.conftest import Gate
from tests.fakes import ScriptedModel
from tests.keyed import OWN, TestClient
from tests.test_chat_flow import text
from tests.test_claude_native import FAKE, claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as native_start
from tests.test_outlive_scenarios import a_repository  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_plan_first_scenarios import run_of
from tests.test_plan_list import row
from tests.test_plan_marks import update
from tests.test_plan_take_in import approve
from tests.test_plan_word_now import STEPS, at_work
from tests.test_plan_words import planned
from tests.test_send_now import now
from tests.test_spawn import call, role_id, step
from tests.test_woken_chain import _agent, _chat, _turns
from tests.test_work_joined import last_list, working

BEGUN = [row(1, "completed", step="A"), row(2, "inProgress", step="B"), row(3, step="C")]
B_IN = [one | {"status": "completed"} for one in BEGUN]
PLAN = text("1. E\n2. F")


def cut_told(why, first=True):
    return STEPS_CUT.format(why=CUT_BY[why], other=OTHER_WORK[first], steps="")


def system(model, at=0):
    return str(model.calls_of["Lead"][at][0]["content"])


def restarted(make_client, client, steps):
    """KOLONİ closed and started again on the same data."""
    client.__exit__(None, None, None)
    return make_client(steps)


def plans(snap):
    return [(one["plan"] or {}).get("status") for one in snap["runs"]]


def test_an_agent_a_restart_cut_off_is_gone_on_with_and_then_the_work_is_over(
    make_client, wait_run, project_dir
):
    """Seen live: the next answer was a plan's, with no tool to open the Reviewer again."""
    client, _model, cid, work, _coder, _tester = working(make_client, wait_run, project_dir)
    again = call("spawn_agent", {"role": "Coder", "task": "B again", "step": 2}, "g1")
    lead = [text("At B."), step(again), update("p1", *B_IN), text("B is in."), PLAN]
    client, model = restarted(make_client, client, {"Lead": lead, "Coder": [text("B done")]})
    snap = client.get(f"/api/conversations/{cid}").json()
    assert run_of(snap, work)["status"] == "completed"
    cut = {one["name"]: one["status"] for one in snap["agents"] if one["depth"]}
    assert cut == {"Coder": "interrupted", "Tester": "interrupted"}
    # A question first, as seen live: its answer ends well, and leaves the work as cut as it was.
    asked = now(client, cid, "nerede kalmıştık?").json()["run"]
    assert (asked["plan_turn"], asked["woken_by"], asked["woken"]) == (False, work, False)
    wait_run(client, cid, asked["id"])
    run = now(client, cid, "devam et").json()["run"]
    assert (run["plan_turn"], run["woken_by"], run["woken"]) == (False, asked["id"], False)
    snap = wait_run(client, cid, run["id"])
    assert run_of(snap, run["id"])["status"] == "completed", run_of(snap, run["id"])["error"]
    # (no answer had started by itself: theirs is the first asked of a model, and the third there is)
    assert len(snap["runs"]) == 4 and "nerede" in str(model.calls_of["Lead"][0])
    assert cut_told("interrupted") in system(model) and "2. B (inProgress)" in system(model)
    assert all(cut_told("interrupted") in system(model, at) for at in (1, 2, 3))
    assert STEPS_GO_ON.split("{", 1)[0] not in system(model)
    assert len(model.calls_of["Coder"]) == 1 and "proposed" not in plans(snap)
    steps = last_list(client, cid, run["id"])
    assert [one["status"] for one in steps] == ["completed"] * 3
    # Its steps all done: what they write then is a job of its own.
    run = now(client, cid, "another job").json()["run"]
    assert (run["plan_turn"], run["woken_by"]) == (True, None)
    wait_run(client, cid, run["id"])


def test_an_answer_cut_with_no_agent_and_a_message_not_sent(make_client, wait_run, project_dir):
    """Both were planned anew: what was queued behind the answer, and is sent after the restart
    (Send), goes into its work too - but `/plan`, a job of its own."""
    held = Gate()
    lead = [text(STEPS), update("p0", *BEGUN), held.step(text("never"))]
    client, _model, cid, work = at_work(make_client, project_dir, lead)
    held.wait_partial()
    url = f"/api/conversations/{cid}/messages"
    queued = [
        client.post(url, json={"content": said}, headers=OWN).json()["run"]
        for said in ("and D too", "/plan another job")
    ]
    assert [(one["status"], one["woken_by"]) for one in queued] == [("queued", None)] * 2
    client, model = restarted(make_client, client, {"Lead": [text("B and D are in."), PLAN]})
    sent = client.post(f"/api/runs/{queued[0]['id']}/send", json={}, headers=OWN).json()["run"]
    assert (sent["plan_turn"], sent["woken_by"]) == (False, work)
    snap = wait_run(client, cid, sent["id"])
    assert run_of(snap, sent["id"])["status"] == "completed", run_of(snap, sent["id"])["error"]
    assert cut_told("interrupted") in system(model) and "2. B (inProgress)" in system(model)
    assert "proposed" not in plans(snap)
    sent = client.post(f"/api/runs/{queued[1]['id']}/send", json={}, headers=OWN).json()["run"]
    assert (sent["plan_turn"], sent["woken_by"]) == (True, None)
    wait_run(client, cid, sent["id"])


@pytest.mark.parametrize("unread", [True, False])
def test_work_the_user_stopped_is_gone_on_with(make_client, wait_run, project_dir, unread):
    """By a word the stopped answer had not read, which goes on by itself, or by the next message."""
    held = Gate()
    lead = [text(STEPS), step(call("spawn_agent", {"role": "Coder", "task": "A"}, "s1")), text("r")]
    coder = [held.step(text("never"))]
    client, model, cid, work = at_work(make_client, project_dir, lead, Coder=coder)
    held.wait_partial()  # (the answer waits for its Coder)
    if unread:
        assert now(client, cid, "and D").json()["run"]["id"] == work
    assert client.post(f"/api/runs/{work}/cancel").status_code == 202
    held.release()
    wait_run(client, cid, work)
    if not unread:
        now(client, cid, "and D")
    snap = until(
        client, cid, lambda s: len(s["runs"]) == 3 and s["runs"][-1]["status"] == "completed", 30
    )
    run = snap["runs"][-1]
    assert (run["plan_turn"], run["woken_by"], run["by_user"]) == (False, work, True)
    assert cut_told("cancelled") in system(model, -1)


def test_with_no_plan_first_a_cut_answer_is_joined_only_with_a_list(
    make_client, wait_run, project_dir
):
    one, two = Gate(), Gate()
    lead = [one.step(text("x")), text("hi"), update("p0", *BEGUN), two.step(text("x")), text("ok")]
    client, model = make_client({"Lead": lead})
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    for gate, listed in ((one, False), (two, True)):
        first = now(client, cid, "a job").json()["run"]["id"]
        gate.wait_partial()
        assert client.post(f"/api/runs/{first}/cancel").status_code == 202
        gate.release()
        wait_run(client, cid, first)
        run = now(client, cid, "and now?").json()["run"]
        assert run["woken_by"] == (first if listed else None)  # (their tokens are not shared)
        wait_run(client, cid, run["id"])
        assert (cut_told("cancelled", first=False) in system(model, -1)) is listed


T = datetime(2027, 1, 2, tzinfo=UTC)


def at(minutes):
    return T + timedelta(minutes=minutes)


def work_of(session, cid, *turns):
    """Turns of the user's, a minute each, every one into the one before; a turn: its status and
    the steps it showed, None for none."""
    ids = _turns(session, cid, ["you"] * len(turns))
    for n, (run_id, (status, steps)) in enumerate(zip(ids, turns, strict=True)):
        run = session.get_one(Run, run_id)
        run.status, run.woken_by = status, ids[n - 1] if n else None
        run.created_at = run.started_at = at(n)
        run.ended_at = at(n + 0.5)
        if steps:
            said = Message(conversation_id=cid, run_id=run_id, role="assistant", content="")
            session.add(said)
            session.flush()
            call_ = {"name": "update_plan", "arguments": json.dumps({"steps": steps})}
            lead = _agent(session, run_id, depth=0).id
            more = {"message_id": said.id, "agent_id": lead, "status": "succeeded", "seq": 1}
            session.add(ToolCall(run_id=run_id, provider_call_id=f"c{n}", **more, **call_))
    session.flush()
    return ids


@pytest.mark.parametrize(
    ("status", "failure", "agent", "why"),
    [
        ("completed", None, None, ""),
        ("completed", None, ("completed", None, 5), ""),
        ("completed", None, ("interrupted", None, 5), "interrupted"),
        ("completed", None, ("failed", "rate_limited", 5), "limit"),
        ("completed", None, ("failed", "credits_exhausted", 5), "limit"),
        ("completed", None, ("failed", "rate_limited", 0.2), ""),  # (the answer finished for it)
        ("completed", None, ("failed", "other", 5), ""),  # (its opener was told, and decided)
        ("completed", None, ("cancelled", None, 5), ""),
        ("cancelled", None, None, "cancelled"),
        ("interrupted", None, None, "interrupted"),
        ("failed", "other", None, "failed"),
        ("failed", "rate_limited", None, "limit"),
        ("cancelled", None, ("running", None, None), ""),  # (at work still)
        ("cancelled", None, ("completed", None, 20), ""),  # (was at work then)
        ("running", None, None, ""),
    ],
)
def test_why_work_was_cut_short(client, status, failure, agent, why):
    with client.app.state.session_factory() as session:
        (run_id,) = work_of(session, _chat(session), (status, BEGUN))
        lead = session.query(Agent).filter_by(run_id=run_id).one()
        lead.failure, lead.status = failure, "failed" if failure else "completed"
        if agent:
            one: Agent = _agent(session, run_id)
            one.status, one.failure = agent[0], agent[1]
            one.ended_at = None if agent[2] is None else at(agent[2])
        session.flush()
        assert client.app.state.runner._cut_why(session, run_id, [run_id], at(10)) == why


@pytest.mark.parametrize(
    ("turns", "joined"),
    [
        ([("cancelled", BEGUN), ("completed", None), ("completed", None)], True),  # (questions)
        ([("cancelled", BEGUN), ("completed", BEGUN)], False),  # (it took up work, and ended well)
        ([("cancelled", BEGUN), ("completed", BEGUN), ("completed", None)], False),
        ([("cancelled", B_IN)], False),  # (Stop during its closing words)
        ([("cancelled", BEGUN), ("completed", B_IN)], False),
        ([("cancelled", None)], False),  # (no list, no plan)
    ],
)
def test_what_ends_work_that_was_cut(client, turns, joined):
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        session.get_one(Conversation, cid).plan_first = "off"
        ids = work_of(session, cid, *turns)
        found = client.app.state.runner.work_joined(session, cid, None)
        assert found == (ids[-1] if joined else None)


def test_a_long_row_of_questions_costs_no_more_to_look_back_over(client):
    """Read answer by answer, 400 took 2029 queries, and 1100 failed the message."""
    with client.app.state.session_factory() as session:
        asked: list[str] = []
        event.listen(session.get_bind(), "before_cursor_execute", lambda *one: asked.append(one[2]))
        counts = []
        for many in (3, 1100):
            cid = _chat(session)
            session.get_one(Conversation, cid).plan_first = "off"
            ids = work_of(session, cid, ("cancelled", BEGUN), *[("completed", None)] * many)
            session.expire_all()
            asked.clear()
            assert client.app.state.runner.work_joined(session, cid, None) == ids[-1]
            counts.append(len(asked))
        assert counts[0] == counts[1] < 40


def test_a_second_unread_word_is_not_told_that_finished_work_was_cut(
    make_client, wait_run, project_dir
):
    held = Gate()
    lead = [text(STEPS), held.step(text("never")), update("p1", *B_IN), text("all in"), text("ok")]
    client, model, cid, work = at_work(make_client, project_dir, lead)
    held.wait_partial()
    for words in ("and D", "thanks"):
        assert now(client, cid, words).json()["run"]["id"] == work
    assert client.post(f"/api/runs/{work}/cancel").status_code == 202
    held.release()
    over = lambda s: len(s["runs"]) == 4 and s["runs"][-1]["status"] == "completed"  # noqa: E731
    until(client, cid, over, 30)
    assert cut_told("cancelled") in system(model, 2)
    assert "stopped before it was done" not in system(model, -1)


def test_what_is_told_stays_short():
    for other in OTHER_WORK.values():
        for why in CUT_BY.values():
            assert len(STEPS_CUT.format(why=why, other=other, steps="")) <= 550


NO_PLAN = "In this turn I cannot create files. Send it again to retry."


def test_back_to_an_approved_plan_whose_steps_were_dropped_for_other_work(
    make_client, wait_run, project_dir
):
    """Seen live (2 Jan 2027): "go on with the handbook" began a plan turn, whose answer was this
    apology; it stood as the plan, and the next message approved it into a document."""
    held = Gate()
    dropped = [one | {"status": "left_out", "why": "a price list instead"} for one in BEGUN[1:]]
    other = [update("p1", BEGUN[0], *dropped), text("The price list is in.")]
    lead = [text(STEPS), update("p0", *BEGUN), held.step(text("x")), *other, text(NO_PLAN), PLAN]
    client, model, cid, work = at_work(make_client, project_dir, lead)
    held.wait_partial()
    assert client.post(f"/api/runs/{work}/cancel").status_code == 202
    held.release()
    wait_run(client, cid, work)
    run = now(client, cid, "a price list instead").json()["run"]
    assert (run["plan_turn"], run["woken_by"]) == (False, work)
    wait_run(client, cid, run["id"])
    assert "steps they drop, not just put aside" in system(model, -1)
    for plan in (None, "proposed"):  # (an answer that is no plan, then the plan again)
        run = now(client, cid, "no, go on with the handbook").json()["run"]
        assert (run["plan_turn"], run["woken_by"]) == (True, None)
        snap = wait_run(client, cid, run["id"])
        assert run_of(snap, run["id"])["status"] == "completed", run_of(snap, run["id"])["error"]
        assert plans(snap)[-1] == plan
        assert "approved work that was put aside" in system(model, -1)
    assert len(list((project_dir / ".koloni" / "plans").glob("*.md"))) == 1
    work = approve(client, run["id"])
    wait_run(client, cid, work)
    assert len(list((project_dir / ".koloni" / "plans").glob("*.md"))) == 2


def test_a_native_clis_answer_that_is_no_plan_is_none_to_approve(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider, _model = claude_app([{"say": NO_PLAN}])
    cid, first = native_start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, first, 60)
    client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    run = now(client, cid, "go on with the handbook").json()["run"]
    snap = wait_run(client, cid, run["id"], 60)
    assert run["plan_turn"] and run_of(snap, run["id"])["status"] == "completed"
    assert plans(snap) == [None, None]


def test_a_native_clis_cut_work_is_gone_on_with(
    claude_app,  # noqa: F811
    settings_env,
    tmp_path,
    wait_run,
    project_dir,
):
    """As measured: Claude Code natively, the plan approved, killed at work with no agent."""
    client, provider, _model = claude_app([{"say": STEPS}])
    cid, first = native_start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, first, 60)
    plan_id = planned(client, cid, "Make the three lists.")
    script = tmp_path / "plan.json"
    told = json.loads(script.read_text(encoding="utf-8"))

    def rescript(*steps):
        script.write_text(json.dumps({**told, "script": list(steps)}), encoding="utf-8")

    rescript({"koloni": "update_plan", "args": {"steps": BEGUN}}, {"hang": True})
    work = approve(client, plan_id)
    until(
        client,
        cid,
        lambda s: any(
            c["name"] == "update_plan"
            and c["status"] == "succeeded"
            and json.loads(c["arguments"])["steps"][0]["status"] == "completed"
            for c in s["tool_calls"]
            if c["run_id"] == work
        ),
        60,
    )
    client.__exit__(None, None, None)
    rescript(
        {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "do B"}}, {"say": "B is in."}
    )
    cli = ClaudeNativeClient(
        launcher=FAKE, timeout=30, own_setup=False, env={"FAKE_CLI_PLAN": str(script)}
    )
    default = ScriptedModel({"Coder": [text("B done")]}, model_id="big-model")
    app = create_app(load_settings(settings_env), model=default, clients={"Claude": cli})
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        local = next(p for p in client.get("/api/providers").json() if p["id"] != provider["id"])
        client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
        run = now(client, cid, "devam et").json()["run"]
        assert (run["plan_turn"], run["woken_by"]) == (False, work)
        snap = wait_run(client, cid, run["id"], 60)
        assert run_of(snap, run["id"])["status"] == "completed", run_of(snap, run["id"])["error"]
        assert "proposed" not in plans(snap)
        assert any(a["name"] == "Coder" and a["run_id"] == run["id"] for a in snap["agents"])
        with client.app.state.session_factory() as session:
            assert request_of(session, run["id"])[:2] == [work, run["id"]]
        told_it = json.dumps(cut_told("interrupted"), ensure_ascii=False)[1:-1]
        assert told_it in claude_app.record()["stdin"]
