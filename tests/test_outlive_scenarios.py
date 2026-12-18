"""Step 4, S2 (0.2.0): an agent the API Orchestrator opens in the background in a chat of the
user's goes on after the answer ends (`LivingMixin._outlives`) - as a Claude Code session's
background agent does. The answer is over (its record, its Stop); the agent is not: its place,
copy, files, the secrets given in its turn and its canary stay while it works, and go with the last
such agent. Its report is a note the chat's next answer reads. Nothing wakes an answer by itself.
Its own Stop, Stop everything and its turn's limits end it; a chat or a project with one at work
says so. Away, To-do, recipes, stories, plans, Fix it and an agent writing in the project itself
still wait for their agents."""

import asyncio
import pathlib
import shutil
import time
from dataclasses import replace
from datetime import timedelta

import pytest

from app.agent import AgentRunner
from app.agent.ctx import Ctx
from app.agent.merge import recover_interrupted
from app.agent.words import CANARY_STOPPED
from app.db.models import Agent, Merge, Message, Run, now
from tests.conftest import Gate, scaled
from tests.test_background_spawn import ORIGIN, bg, said_in
from tests.test_chat_flow import text
from tests.test_parallel import statuses, until
from tests.test_spawn import begin, call, step
from tests.test_take_in_scenarios import ready
from tests.test_woken_chain import _agent, _chat, _turns


@pytest.fixture(autouse=True)
def a_repository(request, project_dir):
    # (an agent the Orchestrator opens works on a branch of its own, which git holds only in a
    # repository; where it holds none the agent works in the project itself and is waited for)
    if shutil.which("git") and "repo" not in request.fixturenames:
        ready(project_dir)


def outlived(make_client, wait_run, project_dir, lead=None, **more):
    """A chat whose answer ended while its background Coder works on: (client, model, cid,
    run_id, the Coder's gate)."""
    gate = Gate()
    client, model = make_client(
        {
            "Lead": lead or [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [gate.step(text("A done"))],
            **more,
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap) == {"Lead": "completed", "Coder": "running"}
    # (its answer over in memory too, not only on record: a repository's end reads git first)
    until_true(lambda: run_id in client.app.state.runner._answer_over)
    return client, model, cid, run_id, gate


def coder_of(snap) -> dict:
    return next(one for one in snap["agents"] if one["name"] == "Coder")


def living(client, run_id) -> set:
    return set(client.app.state.runner._living.get(run_id, ()))


def gone(client, run_id):
    """Once the turn's last living agent ended, nothing of the turn is held."""
    runner = client.app.state.runner
    until_true(lambda: run_id not in runner._slots and run_id not in runner._answer_over)
    assert not living(client, run_id)


def until_true(check, seconds=5.0):
    deadline = time.monotonic() + scaled(seconds)
    while not check():
        assert time.monotonic() < deadline, "never came"
        time.sleep(0.02)


def test_the_answer_ends_while_a_background_coder_works(make_client, wait_run, project_dir):
    client, model, cid, run_id, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[step(bg("Coder", "do A", "s1")), text("Coder is at work on it"), text("read it")],
    )
    runner = client.app.state.runner
    coder = coder_of(until(client, cid, lambda s: statuses(s)["Coder"] == "running"))
    assert living(client, run_id) == {coder["id"]}
    assert run_id in runner._slots  # (its place stays with it: `test_its_slot_holds_until_it_ends`)
    assert len(model.calls_of["Lead"]) == 2  # (it did not wait: its answer is given)
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    assert snap["runs"][0]["status"] == "completed"
    gone(client, run_id)
    # (its report woke one answer - S3, `test_wake_scenarios` - which read it)
    until(client, cid, lambda s: len(s["runs"]) == 2 and s["runs"][-1]["status"] == "completed")
    assert len(model.calls_of["Lead"]) == 3


def test_its_slot_holds_until_it_ends(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    slots = runner._slots[run_id]
    held = slots._value
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert slots._value == held + 1  # (its place, given back once)


def test_a_report_that_woke_nothing_reaches_the_next_answer(make_client, wait_run, project_dir):
    from app.db.models import Flag
    from app.todo import backlog

    client, model, cid, run_id, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[step(bg("Coder", "do A", "s1")), text("Coder is at work on it"), text("A is done")],
    )
    with client.app.state.session_factory() as session:  # (held: as after a restart, no wake)
        session.add(Flag(name=backlog.HOLD, value=now().isoformat()))
        session.commit()
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    with client.app.state.session_factory() as session:
        (note,) = [
            one
            for one in session.query(Message).filter(Message.role == "agent").all()
            if "A done" in one.content
        ]
        assert note.delivered_at is None and note.run_id == run_id
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "how did it go?"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    first = model.calls_of["Lead"][2]  # (the next answer's first step)
    assert said_in(first, "A done") == 1
    assert any("Message from Coder (" in str(m["content"]) for m in first)  # (its words: data)
    with client.app.state.session_factory() as session:
        moved = session.get_one(Message, note.id)
        assert moved.run_id == posted["run"]["id"] and moved.delivered_at is not None


def test_stop_ends_the_answer_not_the_coder(make_client, wait_run, project_dir):
    hold, gate = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), hold.step(text("never"))],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    hold.wait_partial()
    gate.wait_partial()
    assert client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN).status_code == 202
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert statuses(snap)["Coder"] == "running"
    gate.release()
    hold.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_cancel_of_an_ended_answer_says_who_still_works(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    refused = client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "this answer is over; Coder is still at work: stop it first"
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN).json()["detail"] == (
        "run already finished"
    )


def test_the_coders_own_stop_works_after_its_answer(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    coder = coder_of(until(client, cid, lambda s: statuses(s)["Coder"] == "running"))
    stopped = client.post(f"/api/agents/{coder['id']}/stop", headers=ORIGIN)
    assert stopped.status_code == 204, stopped.text
    until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled")
    gone(client, run_id)
    gate.release()


def test_stop_everything_stops_a_living_coder(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    held = client.post("/api/hold", headers=ORIGIN)
    assert held.status_code == 200, held.text
    snap = until(client, cid, lambda s: statuses(s)["Coder"] in ("cancelled", "interrupted"))
    assert snap["runs"][0]["status"] == "completed"
    gone(client, run_id)
    state = client.get("/api/hold").json()
    assert state["running"] == 0 and state["stopping"] == 0
    assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200
    gate.release()


def test_a_chat_with_a_living_coder_is_moved_or_deleted_only_once_it_stops(
    make_client, wait_run, project_dir
):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    said = "Coder is still at work: stop it first"
    moved = client.patch(f"/api/conversations/{cid}", json={"project_id": None}, headers=ORIGIN)
    assert moved.status_code == 409 and moved.json()["detail"] == said, moved.text
    # (put away - and so deleted - only once it stops; a chat archived before: `test_woken_chain`)
    archived = client.patch(f"/api/conversations/{cid}", json={"archived": True}, headers=ORIGIN)
    assert archived.status_code == 409 and archived.json()["detail"] == said, archived.text
    coder = coder_of(until(client, cid, lambda s: statuses(s)["Coder"] == "running"))
    assert client.post(f"/api/agents/{coder['id']}/stop", headers=ORIGIN).status_code == 204
    until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled")
    gone(client, run_id)
    archived = client.patch(f"/api/conversations/{cid}", json={"archived": True}, headers=ORIGIN)
    assert archived.status_code == 200, archived.text
    assert client.post("/api/conversations/delete", json={"ids": [cid]}, headers=ORIGIN).json()[
        "deleted"
    ] == [cid]
    gate.release()


def test_the_coders_secret_stays_masked_after_the_answer(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    # (as a card gives one, and as the turn's canary is planted - by hand: the flow is theirs)
    runner._secrets_given.setdefault(run_id, {})["DEPLOY_KEY"] = "s3cr3t-value-9f2"
    runner._canaries[run_id] = "canary-7d1e-planted"
    spelled = runner.given_spellings(run_id)
    assert "s3cr3t-value-9f2" in spelled and "canary-7d1e-planted" in spelled
    assert runner.commands.secrets(run_id)["DEPLOY_KEY"] == "s3cr3t-value-9f2"
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert runner.given_spellings(run_id) == runner.given_spellings(run_id) == []
    assert "DEPLOY_KEY" not in runner.commands.secrets(run_id)


def test_a_canary_stops_a_living_agent_whose_answer_ended(make_client, wait_run, project_dir):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    client.portal.call(_over, runner, run_id)  # (on the loop: as the canary's trip does)
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "failed")
    with client.app.state.session_factory() as session:
        assert session.get_one(Agent, coder_of(snap)["id"]).stopped_by_koloni is True
    gone(client, run_id)
    gate.release()


async def _over(runner, run_id):
    runner._over_budget(run_id, CANARY_STOPPED)


def test_no_end_check_while_an_agent_works(make_client, wait_run, project_dir):
    # (Its answer ended with the Coder at work: no end look - T2 removed Ready for you's own.)
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_a_coder_in_the_project_is_still_waited_for(
    make_client, wait_run, project_dir, monkeypatch
):
    # (one with no place of its own - it writes in the project itself: `_copy_owner` None)
    gate = Gate()
    client, model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("asked"), text("read")],
            "Coder": [gate.step(text("A done"))],
        }
    )
    real = AgentRunner._copy_owner
    monkeypatch.setattr(
        AgentRunner,
        "_copy_owner",
        lambda self, ctx: None if ctx.name == "Coder" else real(self, ctx),
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = until(client, cid, lambda s: statuses(s) == {"Lead": "waiting", "Coder": "running"})
    assert snap["runs"][0]["status"] == "running" and not living(client, run_id)
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "completed"}
    assert said_in(model.calls_of["Lead"][-1], "A done") == 1


def test_a_recipes_step_or_a_todo_turn_still_holds_its_agents(client):
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        cid = _chat(session)
        mine, todo = _turns(session, cid, ["you", "todo"])
        session.commit()
    lead = Ctx(run_id=mine, cid=cid, root=".", agent_id="l", role="Orchestrator", tools=(), depth=0)
    child = Ctx(
        run_id=mine, cid=cid, root=".", agent_id="c", role="Coder", tools=(), depth=1, parent_id="l"
    )
    runner._ctxs.update({"l": lead, "c": child})
    try:
        assert runner._outlives(lead, child)
        runner._recipe_turns.add(mine)  # (a recipe's turn holds no agent by that alone: T3)
        assert runner._outlives(lead, child)
        runner._in_recipe.add("c")  # (a step's agent the Orchestrator opened is waited for)
        assert not runner._outlives(lead, child)
        runner._leads["c"] = ()  # (the team's lead, which runs the recipe, outlives the answer)
        assert runner._outlives(lead, child)
        runner._recipe_turns.discard(mine)
        runner._in_recipe.discard("c")
        runner._leads.pop("c")
        todo_lead = Ctx(
            run_id=todo, cid=cid, root=".", agent_id="t", role="Orchestrator", tools=(), depth=0
        )
        assert not runner._outlives(todo_lead, replace(child, run_id=todo))
        assert not runner._outlives(lead, replace(child, depth=2))
    finally:
        for one in ("l", "c"):
            runner._ctxs.pop(one, None)


def test_a_living_coders_question_finds_its_answers_orchestrator(
    make_client, wait_run, project_dir
):
    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    coder = runner._ctxs[coder_of(until(client, cid, lambda s: True))["id"]]
    lead = runner._lead_for(coder)
    assert lead is not None and lead.depth == 0 and lead.run_id == run_id
    assert runner._lead_of(run_id) is None  # (never at work again: its answer is over)
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert runner._lead_for(coder) is None


def test_a_restart_closes_the_living_agent(client):
    factory = client.app.state.session_factory
    with factory() as session:
        cid = _chat(session)
        (mine,) = _turns(session, cid, ["you"])
        session.get_one(Run, mine).ended_at = now() - timedelta(seconds=1)
        coder = _agent(session, mine, status="running")
        session.commit()
    recover_interrupted(factory)
    with factory() as session:
        assert session.get_one(Agent, coder.id).status == "interrupted"
        assert session.get_one(Run, mine).status == "completed"  # (its answer as it ended)


def test_a_report_as_the_answer_ends_is_read_in_one_step_more(make_client, wait_run, project_dir):
    hold, gate = Gate(), Gate()
    client, model = make_client(
        {
            "Lead": [
                step(bg("Coder", "do A", "s1")),
                hold.step(text("Coder is at work on it")),
                text("A is done, here it is"),
            ],
            "Coder": [gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    hold.wait_partial()
    gate.release()  # (it ends while its Orchestrator gives what would be its last answer)
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    hold.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(model.calls_of["Lead"]) == 3 and said_in(model.calls_of["Lead"][2], "A done") == 1
    gone(client, run_id)


SECRET = "s3cr3t-value-9f2"


def test_the_secrets_given_in_its_answer_stay_masked_after_it(make_client, wait_run, project_dir):
    hold, gate = Gate(), Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), hold.step(text("Coder is at work on it"))],
            "Coder": [gate.step(text(f"A done; the key read {SECRET}"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    hold.wait_partial()
    runner = client.app.state.runner
    # (as a card gives one in the answer, and its canary is planted - by hand: those flows are
    # theirs; what is asked here is how long the values live)
    runner._secrets_given.setdefault(run_id, {})["DEPLOY_KEY"] = SECRET
    runner._canaries[run_id] = "canary-7d1e-planted"
    hold.release()
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "running"}
    spelled = runner.given_spellings(run_id)
    assert SECRET in spelled and "canary-7d1e-planted" in spelled
    assert runner.commands.secrets(run_id)["DEPLOY_KEY"] == SECRET
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert runner.given_spellings(run_id) == []
    assert "DEPLOY_KEY" not in runner.commands.secrets(run_id)
    with client.app.state.session_factory() as session:
        (note,) = [
            one.content
            for one in session.query(Message).filter(Message.role == "agent").all()
            if "A done" in one.content
        ]
    assert SECRET not in note, note  # (its report, after its answer: masked as in it)


def test_a_living_coders_command_card_waits_after_its_answer(make_client, wait_run, project_dir):
    from tests.test_agent_commands import cmd

    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [cmd("rm -rf build", id="k9"), text("A done")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="always")
    coder = coder_of(until(client, cid, lambda s: statuses(s).get("Coder") == "proposed"))
    opened = client.post(f"/api/agents/{coder['id']}/approve", headers=ORIGIN)
    assert opened.status_code < 300, opened.text
    snap = until(
        client,
        cid,
        lambda s: (
            s["runs"][0]["status"] in ("completed", "failed")
            and any(c["status"] == "proposed" for c in s["commands"])
        ),
        timeout=20,
    )
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (card,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    (asked,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert asked["status"] in ("pending", "running")  # (its answer's end cut nothing of it)
    rejected = client.post(f"/api/commands/{card['id']}/reject", headers=ORIGIN)
    assert rejected.json()["status"] == "rejected"
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_recall_finds_a_late_report(make_client, wait_run, project_dir):
    from sqlalchemy import text as sql

    client, _model, cid, run_id, gate = outlived(make_client, wait_run, project_dir)
    factory = client.app.state.session_factory
    said = sql("SELECT said FROM said_in_turns WHERE run_id = :run")
    with factory() as session:
        assert session.execute(said, {"run": run_id}).all() == []  # (indexed once: at its end)
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    with factory() as session:
        found = [row[0] for row in session.execute(said, {"run": run_id})]
    assert any("A done" in one for one in found), found


def test_a_todo_turns_leftover_note_is_not_adopted(client):
    runner = client.app.state.runner
    factory = client.app.state.session_factory
    with factory() as session:
        cid = _chat(session)
        mine, todo, now_run = _turns(session, cid, ["you", "todo", "you"])
        notes = {}
        for run_id in (mine, todo):
            session.get_one(Run, run_id).ended_at = now() - timedelta(seconds=5)
            lead, coder = _agent(session, run_id, depth=0), _agent(session, run_id)
            note = Message(
                conversation_id=cid,
                run_id=run_id,
                agent_id=lead.id,
                from_agent_id=coder.id,
                role="agent",
                content=f"report of {run_id}",
            )
            session.add(note)
            session.flush()
            notes[run_id] = note.id
        session.get_one(Run, now_run).status = "running"
        new = _agent(session, now_run, depth=0).id
        session.commit()
    ctx = Ctx(
        run_id=now_run, cid=cid, root=".", agent_id=new, role="Orchestrator", tools=(), depth=0
    )
    runner._adopt_notes(ctx)
    with factory() as session:
        assert session.get_one(Message, notes[mine]).run_id == now_run
        assert session.get_one(Message, notes[todo]).run_id == todo  # (a To-do turn's: its own)


def test_an_agent_left_at_work_with_nothing_working_it_is_ended_by_its_stop(client):
    factory = client.app.state.session_factory
    with factory() as session:
        cid = _chat(session)
        mine, other = _turns(session, cid, ["you", "you"])
        left = _agent(session, mine, status="running")
        also = _agent(session, other, status="waiting")
        session.commit()
    assert client.post(f"/api/agents/{left.id}/stop", headers=ORIGIN).status_code == 204
    assert client.post("/api/hold", headers=ORIGIN).status_code == 200
    with factory() as session:
        assert session.get_one(Agent, left.id).status == "interrupted"
        assert session.get_one(Agent, also.id).status == "interrupted"
    assert client.get("/api/hold").json()["running"] == 0
    assert client.post("/api/hold/resume", headers=ORIGIN).status_code == 200


def test_a_living_coder_keeps_its_files_after_its_answer(make_client, wait_run, project_dir):
    from tests.test_claim_scenarios import write

    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [step(write("shared.txt", "one")), gate.step(text("A done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    snap = wait_run(client, cid, run_id)
    assert statuses(snap) == {"Lead": "completed", "Coder": "running"}
    coder = coder_of(snap)
    held = [one for one in snap["claims"] if one["agent_id"] == coder["id"]]
    assert [one["path"] for one in held] == ["shared.txt"], snap["claims"]  # (its, past its answer)
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert (project_dir / "shared.txt").exists() is False  # (its work waits on its card)


def test_the_messages_token_limit_stops_a_living_coder(make_client, wait_run, project_dir):
    gate = Gate()
    client, _model = make_client(
        {
            # (the answer spends 7 + 8; the Coder's first step 7 more - 22 over a limit of 20)
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [
                gate.step(step(call("read_file", {"path": "hello.py"}, "r1"))),
                text("never"),
            ],
        }
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    limited = client.patch(f"/api/projects/{pid}", json={"turn_token_limit": 20}, headers=ORIGIN)
    assert limited.status_code == 200, limited.text
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=ORIGIN
        ).status_code
        == 200
    )
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=ORIGIN
    ).json()["run"]["id"]
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert statuses(snap)["Coder"] == "running"
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "failed")
    with client.app.state.session_factory() as session:
        assert session.get_one(Agent, coder_of(snap)["id"]).stopped_by_koloni is True
    gone(client, run_id)


# --- the security review of S2 (12 Dec 2026): its reproduced cases ------------------------------


def snap_of(client, cid, query=""):
    return client.get(f"/api/conversations/{cid}{query}").json()


def stopped_answer(make_client, wait_run, project_dir, coder, mode="full_auto"):
    """An answer stopped while its living Coder waits on a card: (client, cid, run_id)."""
    hold = Gate()
    client, _model = make_client(
        {"Lead": [step(bg("Coder", "do A", "s1")), hold.step(text("never"))], "Coder": coder}
    )
    cid, run_id = begin(client, project_dir, mode=mode)
    hold.wait_partial()
    return client, cid, run_id, hold


def test_the_answers_stop_leaves_a_living_coders_command_card(make_client, wait_run, project_dir):
    from tests.test_agent_commands import cmd

    client, cid, run_id, hold = stopped_answer(
        make_client, wait_run, project_dir, [cmd("rm -rf build", id="k9"), text("A done")]
    )
    until(client, cid, lambda s: any(c["status"] == "proposed" for c in s["commands"]))
    assert client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN).status_code == 202
    snap = wait_run(client, cid, run_id)
    hold.release()
    assert snap["runs"][0]["status"] == "cancelled" and statuses(snap)["Coder"] == "waiting"
    assert [c["status"] for c in snap["commands"]] == ["proposed"]  # (its own: still its card)
    card = snap["commands"][0]
    assert client.post(f"/api/commands/{card['id']}/reject", headers=ORIGIN).status_code == 200
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_the_answers_stop_leaves_a_living_coders_question(make_client, wait_run, project_dir):
    asked = step(call("ask_user", {"question": "which one?", "options": ["red", "blue"]}, "q1"))
    client, cid, run_id, hold = stopped_answer(
        make_client, wait_run, project_dir, [asked, text("A done")]
    )
    # (k-soru: its question is with the Orchestrator, whose step is held: the answer's Stop makes it
    # the user's card, which outlives the answer as the Coder does)
    until(client, cid, lambda s: client.app.state.runner._to_lead)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=ORIGIN).status_code == 202
    wait_run(client, cid, run_id)
    hold.release()
    snap = until(client, cid, lambda s: any(q["status"] == "pending" for q in s["questions"]))
    (question,) = snap["questions"]
    assert question["status"] == "pending", question
    answered = client.post(
        f"/api/questions/{question['id']}/answer", json={"answer": "red"}, headers=ORIGIN
    )
    assert answered.status_code == 200, answered.text
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_a_command_card_closed_on_record_is_decided_once(make_client, wait_run, project_dir):
    from tests.test_agent_commands import cmd

    # (a line that deletes: its card waits at Full auto - a plain one runs unasked since 0.2.1)
    (project_dir / "build").mkdir()
    client, _model = make_client({"Lead": [cmd("rm -rf build", id="k9"), text("done")]})
    cid, run_id = begin(client, project_dir, mode="full_auto")
    card = until(client, cid, lambda s: [c for c in s["commands"] if c["status"] == "proposed"])
    card = card["commands"][0]
    client.portal.call(_close_open, client.app.state.runner, run_id, cid)  # (closed, its waiter on)
    late = client.post(
        f"/api/commands/{card['id']}/approve", json={"remember": False}, headers=ORIGIN
    )
    assert late.status_code == 409, late.text  # (a card is decided once: no later yes runs it)
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "rejected" and (project_dir / "build").is_dir()


async def _close_open(runner, run_id, cid):
    runner.commands.close_open(run_id, cid)


@pytest.mark.parametrize("everything_first", [False, True])
def test_two_stops_racing_keep_one_card_and_its_folder(
    make_client, wait_run, project_dir, monkeypatch, everything_first
):
    from tests.test_claim_scenarios import write

    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [step(write("shared.txt", "one")), gate.step(text("A done"))],
        }
    )
    real, began = AgentRunner._branch_ready, []

    async def slow_keep(self, owner, copy):  # (a big branch committed on a slow disk)
        began.append(owner.agent_id)
        await asyncio.sleep(0.6)
        return await real(self, owner, copy)

    monkeypatch.setattr(AgentRunner, "_branch_ready", slow_keep)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    gate.wait_partial()
    coder = coder_of(wait_run(client, cid, run_id))
    first, second = ("/api/hold", f"/api/agents/{coder['id']}/stop")
    if not everything_first:
        first, second = second, first
    assert client.post(first, headers=ORIGIN).status_code in (200, 204)
    until_true(lambda: bool(began))
    assert client.post(second, headers=ORIGIN).status_code in (200, 204, 409)
    gone(client, run_id)
    with client.app.state.session_factory() as session:
        kept = [(m.status, m.kept_in) for m in session.query(Merge).all()]
    assert len(kept) == 1 and kept[0][0] == "interrupted", kept
    assert pathlib.Path(kept[0][1]).is_dir(), kept  # (its worktree, behind its card)
    with client.app.state.session_factory() as session:
        (card,) = session.query(Merge).all()
        assert card.branch["name"].startswith("koloni/coder-"), card.branch
    assert not (project_dir / "shared.txt").exists()
    client.post("/api/hold/resume", headers=ORIGIN)
    gate.release()


@pytest.mark.parametrize("how", ["own", "canary"])
def test_a_living_coders_own_helper_ends_with_it(make_client, wait_run, project_dir, how):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [step(call("spawn_agent", {"role": "Tester", "task": "test it"}, "h1"))],
            "Tester": [gate.step(text("T done"))],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    snap = until(client, cid, lambda s: statuses(s).get("Tester") == "running")
    if how == "own":
        assert (
            client.post(f"/api/agents/{coder_of(snap)['id']}/stop", headers=ORIGIN).status_code
            == 204
        )
    else:
        client.portal.call(_over, client.app.state.runner, run_id)
    gone(client, run_id)
    snap = until(client, cid, lambda s: statuses(s)["Tester"] not in ("running", "waiting"))
    assert statuses(snap)["Tester"] == "cancelled"
    assert client.get("/api/hold").json()["running"] == 0
    gate.release()


@pytest.mark.parametrize("ended", [False, True])
def test_one_whose_copy_cannot_be_made_never_writes_in_the_project_unwaited(
    make_client, wait_run, project_dir, monkeypatch, ended
):
    from tests.test_claim_scenarios import write

    gate = Gate()
    writes = [step(write("leak.txt", "x")), text("A done")]
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it"), text("read")],
            "Coder": [gate.step(writes[0]), writes[1]] if ended else writes,
        }
    )

    async def too_big(self, ctx, owner, name, left):
        return None, "too_big"

    monkeypatch.setattr(AgentRunner, "_made_copy", too_big)
    # (a plain copy's agent, made at its first write - a part's: one on a branch has its place
    # before its opener hears it began, and is waited for: `test_dal_place`)
    monkeypatch.setattr(AgentRunner, "_gets_branch", lambda self, ctx: False)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    if not ended:  # (its answer still at work: it waits for the Coder, as before)
        snap = wait_run(client, cid, run_id)
        assert statuses(snap) == {"Lead": "completed", "Coder": "completed"}
        assert (project_dir / "leak.txt").exists() and not living(client, run_id)
        gone(client, run_id)
        return
    gate.wait_partial()
    snap = wait_run(client, cid, run_id)  # (its answer ended before its first write)
    assert statuses(snap)["Coder"] == "running"
    gate.release()
    snap = until(client, cid, lambda s: statuses(s)["Coder"] == "failed")
    assert "it got no copy or branch of its own (the project is too big for one)" in (
        coder_of(snap)["error"] or ""
    )
    assert not (project_dir / "leak.txt").exists()
    gone(client, run_id)


def test_a_living_coder_is_on_every_page_of_its_chat_and_keeps_it_from_its_archive(
    make_client, wait_run, project_dir
):
    client, _model, cid, run_id, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[step(bg("Coder", "do A", "s1")), text("at work"), text("two"), text("three")],
    )
    for words in ("two", "three"):
        posted = client.post(
            f"/api/conversations/{cid}/messages", json={"content": words}, headers=ORIGIN
        ).json()
        wait_run(client, cid, posted["run"]["id"])
    page = snap_of(client, cid, "?turns=1")
    assert run_id in [r["id"] for r in page["runs"]]
    assert statuses(page)["Coder"] == "running"
    archived = client.patch(f"/api/conversations/{cid}", json={"archived": True}, headers=ORIGIN)
    assert archived.status_code == 409
    assert archived.json()["detail"] == "Coder is still at work: stop it first"
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)


def test_a_secret_given_while_only_a_living_coder_works_reaches_it(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [
                step(call("ask_secret", {"name": "DEPLOY_KEY", "why": "to deploy"}, "q1")),
                gate.step(text("A done")),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    snap = until(
        client,
        cid,
        lambda s: [
            t for t in s["tool_calls"] if t["name"] == "ask_secret" and t["status"] == "pending"
        ],
    )
    (card,) = [t for t in snap["tool_calls"] if t["name"] == "ask_secret"]
    runner = client.app.state.runner
    assert client.portal.call(_give, runner, card["id"], SECRET) is True
    gate.wait_partial()
    assert SECRET in runner.given_spellings(run_id)
    assert runner.commands.secrets(run_id)["DEPLOY_KEY"] == SECRET
    gate.release()
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    gone(client, run_id)
    assert runner.given_spellings(run_id) == []


async def _give(runner, call_id, value):
    return runner.give_secret(call_id, value)


def test_a_later_answers_orchestrator_lists_and_stops_a_living_coder(
    make_client, wait_run, project_dir
):
    from app.agent.words import STOP_DONE_NOTHING
    from tests.test_background_spawn import tool_result

    client, model, cid, run_id, gate = outlived(
        make_client,
        wait_run,
        project_dir,
        lead=[
            step(bg("Coder", "do A", "s1")),
            text("Coder is at work on it"),
            step(call("agents_at_work", {}, "w1")),
            step(call("stop_agent", {"name": "Coder"}, "x1")),
            text("stopped it"),
        ],
    )
    posted = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "stop the coder"}, headers=ORIGIN
    ).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    last = model.calls_of["Lead"][-1]
    assert "- Coder (Coder role): " in tool_result(last, "w1")
    # (it had written nothing: no work of it is kept)
    assert tool_result(last, "x1") == STOP_DONE_NOTHING.format(name="Coder")
    until(client, cid, lambda s: statuses(s)["Coder"] == "cancelled")
    gone(client, run_id)
    gate.release()


def test_a_clean_shutdown_ends_a_living_coder_as_interrupted(settings_env, project_dir):
    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient

    gate = Gate()
    model = ScriptedModel(
        {
            "Lead": [step(bg("Coder", "do A", "s1")), text("Coder is at work on it")],
            "Coder": [gate.step(text("A done"))],
        }
    )
    app = create_app(load_settings(settings_env), model=model)
    client = TestClient(app, base_url="http://127.0.0.1:8790")
    client.__enter__()
    try:
        cid, run_id = begin(client, project_dir, mode="full_auto")
        until(client, cid, lambda s: s["runs"][0]["status"] == "completed")
    finally:
        client.__exit__(None, None, None)
        gate.release()
    with app.state.session_factory() as session:
        (coder,) = session.query(Agent).filter(Agent.name == "Coder").all()
        assert coder.status == "interrupted"  # (the app closed under it - as recovery says it)
