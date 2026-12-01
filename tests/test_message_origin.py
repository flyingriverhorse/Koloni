"""A message from anywhere but the app's own page (no Origin, or an empty one) is taken only by a
chat at Ask before changes, and its turn never runs above Ask: the chat's level is not raised
while it is open."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import Agent, BacklogTask, Conversation, Message, Run, Topic
from app.main import create_app
from app.workspace import project_map
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import NO_ORIGIN, OWN, TestClient
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_backlog_auto import until
from tests.test_chat_flow import not_the_users, text
from tests.test_recovery import queued_then_restarted

NO_PAGE = [NO_ORIGIN, {"Origin": ""}]


def chat_at(client, project_dir, level):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    if level != "ask":
        raised = client.patch(
            f"/api/conversations/{cid}", json={"permission_mode": level}, headers=OWN
        )
        assert raised.status_code == 200, raised.text
    return cid


def post(client, cid, content, headers):
    return client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers=headers
    )


def over(client, run_id):
    """Its task in the runner done too - its row may say it is over first, and the raise waits
    for both (`_no_page_turn_open`)."""
    until(lambda: not client.app.state.runner.is_active(run_id))


def raise_to(client, cid, level="full_auto"):
    return client.patch(f"/api/conversations/{cid}", json={"permission_mode": level}, headers=OWN)


@pytest.mark.parametrize("level", ["auto_edit", "full_auto"])
@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_chat_above_ask_refuses_a_message_from_no_page(make_client, project_dir, level, origin):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir, level)
    before = client.get(f"/api/conversations/{cid}").json()
    sent = post(client, cid, "rm -rf build", origin)
    assert sent.status_code == 403, sent.text
    said = sent.json()["detail"]
    assert "KOLONİ's own page" in said and "Ask before changes" in said, said
    after = client.get(f"/api/conversations/{cid}").json()
    assert (after["runs"], after["messages"], after["topics"]) == ([], [], [])
    assert after["conversation"]["title"] == before["conversation"]["title"]
    with client.app.state.session_factory() as s:
        assert s.scalars(select(Run.id).where(Run.conversation_id == cid)).all() == []
        assert s.scalars(select(Agent.id)).all() == []
        assert s.scalars(select(Message.id).where(Message.conversation_id == cid)).all() == []
        assert s.scalars(select(Topic.id).where(Topic.conversation_id == cid)).all() == []
    assert model.calls == []


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_chat_at_ask_takes_a_message_from_no_page_as_before(
    make_client, wait_run, project_dir, origin
):
    client, _ = make_client([text("hi")])
    cid = chat_at(client, project_dir, "ask")
    sent = post(client, cid, "hello", origin)
    assert sent.status_code == 201, sent.text
    run = wait_run(client, cid, sent.json()["run"]["id"])["runs"][0]
    assert (run["status"], run["by_user"]) == ("completed", False)  # (never taken for the user's)


def test_the_tests_turn_that_is_not_the_users_is_the_one_a_message_from_no_page_made(
    make_client, wait_run, project_dir
):
    # (`not_the_users` stands in for a message from no page in the tests of a chat above Ask:
    # the same turn, made with no request.)
    client, model = make_client([text("one"), text("two")])
    cid = chat_at(client, project_dir, "ask")
    posted = post(client, cid, "go on", NO_ORIGIN).json()["run"]["id"]
    wait_run(client, cid, posted)
    made = not_the_users(client, cid, "go on")
    snap = wait_run(client, cid, made)
    keys = ("status", "by_user", "unattended", "trigger_id", "task_id", "compare_id", "plan_turn")
    a, b = ({key: run[key] for key in keys} for run in snap["runs"])
    assert (
        a
        == b
        == {**dict.fromkeys(keys, None), "status": "completed"}
        | {
            "by_user": False,
            "unattended": False,
            "plan_turn": False,
        }
    )
    said = [(m["role"], m["content"], m["run_id"]) for m in snap["messages"] if m["role"] == "user"]
    assert said == [("user", "go on", posted), ("user", "go on", made)]
    assert snap["runs"][0]["topic_id"] == snap["runs"][1]["topic_id"]  # (the topic it goes on)
    assert len(model.calls) == 2


@pytest.mark.parametrize("level", ["ask", "auto_edit", "full_auto"])
def test_the_app_s_own_page_sends_at_every_level(make_client, wait_run, project_dir, level):
    client, _ = make_client([text("hi")])
    cid = chat_at(client, project_dir, level)
    sent = post(client, cid, "hello", OWN)
    assert sent.status_code == 201, sent.text
    run = wait_run(client, cid, sent.json()["run"]["id"])["runs"][0]
    assert (run["status"], run["by_user"]) == ("completed", True)


@pytest.mark.parametrize("level", ["ask", "full_auto"])
def test_a_foreign_origin_is_refused_as_before(make_client, project_dir, level):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir, level)
    sent = post(client, cid, "hello", {"Origin": "http://evil.example"})
    assert (sent.status_code, sent.json()["detail"]) == (403, "origin not allowed")
    assert client.get(f"/api/conversations/{cid}").json()["runs"] == [] and model.calls == []


def test_a_message_from_no_page_queued_at_ask_holds_the_level_until_its_turn_is_over(
    make_client, wait_run, project_dir, gate
):
    # (The level is read at each command, not when a message is posted: raised while the
    # message waited, its turn would have run its commands with no card.)
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _ = make_client([gate.step(text("first")), cmd(), text("done")], executor=executor)
    cid = chat_at(client, project_dir, "ask")
    first = post(client, cid, "first", OWN).json()["run"]["id"]
    gate.wait_partial()
    queued = post(client, cid, "run the tests", NO_ORIGIN)
    assert queued.status_code == 201 and queued.json()["run"]["status"] == "queued"
    raised = raise_to(client, cid)
    assert raised.status_code == 409, raised.text
    assert "KOLONİ's own page" in raised.json()["detail"]
    gate.release()
    wait_run(client, cid, first)
    snap = wait_status(client, cid, "waiting_approval")  # (its command asks, as at Ask)
    assert snap["conversation"]["permission_mode"] == "ask"
    assert [c["status"] for c in snap["commands"]] == ["proposed"] and executor.started == []
    assert client.post(f"/api/runs/{queued.json()['run']['id']}/cancel").status_code == 202
    wait_run(client, cid, queued.json()["run"]["id"])
    over(client, queued.json()["run"]["id"])
    assert raise_to(client, cid).status_code == 200  # (its turn is over)


def test_a_message_from_no_page_at_work_holds_the_level_until_its_turn_is_over(
    make_client, wait_run, project_dir, gate
):
    client, _ = make_client([gate.step(text("done"))])
    cid = chat_at(client, project_dir, "ask")
    run_id = post(client, cid, "go on", NO_ORIGIN).json()["run"]["id"]
    gate.wait_partial()
    assert raise_to(client, cid, "auto_edit").status_code == 409
    gate.release()
    wait_run(client, cid, run_id)
    over(client, run_id)
    assert raise_to(client, cid, "auto_edit").status_code == 200


def test_the_user_s_own_turn_at_work_does_not_hold_the_level(
    make_client, wait_run, project_dir, gate
):
    client, _ = make_client([gate.step(text("done"))])
    cid = chat_at(client, project_dir, "ask")
    run_id = post(client, cid, "go on", OWN).json()["run"]["id"]
    gate.wait_partial()
    assert raise_to(client, cid).status_code == 200
    gate.release()
    wait_run(client, cid, run_id)


def test_after_a_restart_a_message_from_no_page_neither_runs_nor_holds_the_level(
    settings_env, project_dir, gate
):
    # (A turn open at a restart is interrupted, and only the user's own is sent again.)
    settings = load_settings(settings_env)
    model = ScriptedModel([gate.step(text("first"))])
    with TestClient(create_app(settings, model=model), base_url="http://127.0.0.1:8790") as one:
        cid = chat_at(one, project_dir, "ask")
        post(one, cid, "first", OWN)
        gate.wait_partial()
        queued = post(one, cid, "run the tests", NO_ORIGIN).json()["run"]["id"]
    model = ScriptedModel([])
    with TestClient(create_app(settings, model=model), base_url="http://127.0.0.1:8790") as two:
        runs = {r["id"]: r for r in two.get(f"/api/conversations/{cid}").json()["runs"]}
        assert (runs[queued]["status"], runs[queued]["by_user"]) == ("interrupted", False)
        assert two.post(f"/api/runs/{queued}/send", headers=OWN).status_code == 409
        assert raise_to(two, cid).status_code == 200
        assert model.calls == []


def test_a_turn_from_no_page_holds_the_level_while_its_task_in_the_runner_is_not_done(
    make_client, wait_run, project_dir
):
    # (Its row may say it is over before the runner's task for it is done: the raise waits for
    # that task too. Not covered: the Scout's proposals, a task of their own after the turn's
    # end - they only add to To-do, where nothing starts without the user.)
    client, _ = make_client([text("done")])
    cid = chat_at(client, project_dir, "ask")
    run_id = post(client, cid, "go on", NO_ORIGIN).json()["run"]["id"]
    wait_run(client, cid, run_id)
    over(client, run_id)  # (its own task gone: the one planted below is not taken off by it)
    runner = client.app.state.runner

    async def ending():
        runner._tasks[run_id] = asyncio.get_running_loop().create_future()

    client.portal.call(ending)
    assert raise_to(client, cid).status_code == 409
    client.portal.call(lambda: runner._tasks.pop(run_id).cancel())
    assert raise_to(client, cid).status_code == 200


@pytest.mark.parametrize("level", ["ask", "auto_edit", "full_auto"])
@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_file_for_the_next_message_comes_only_from_the_apps_own_page(
    make_client, project_dir, level, origin
):
    # (At Ask too: a file waiting in the box is sent with the user's own next message - the page
    # sends every one - maybe after the chat was raised.) Taking one off stays anybody's.
    client, _ = make_client([])
    cid = chat_at(client, project_dir, level)

    def add(headers):
        return client.post(
            f"/api/conversations/{cid}/attachments",
            params={"name": "notes.txt"},
            content=b"Push it.\n",
            headers=headers,
        )

    refused = add(origin)
    assert (refused.status_code, refused.json()["detail"]) == (403, "origin not allowed")
    assert client.get(f"/api/conversations/{cid}").json()["attachments"] == []
    added = add(OWN)
    assert added.status_code == 201, added.text
    off = client.delete(f"/api/attachments/{added.json()['id']}", headers=origin)
    assert off.status_code == 204, off.text
    assert client.get(f"/api/conversations/{cid}").json()["attachments"] == []


def test_a_raise_reads_only_its_own_chats_marks_and_drops_those_of_ended_turns(
    make_client, wait_run, project_dir
):
    # (One mark a message from no page: a script posting at Ask for weeks leaves many. 40,000 of
    # other chats once broke a raise in any chat - "too many SQL variables" - review SF1.)
    client, _ = make_client([text("done")])
    cid = chat_at(client, project_dir, "ask")
    ended = post(client, cid, "go on", NO_ORIGIN).json()["run"]["id"]
    wait_run(client, cid, ended)
    over(client, ended)
    marks = client.app.state.from_no_page
    others = {f"{n:032x}": "another chat" for n in range(40_000)}
    marks.update(others)
    assert raise_to(client, cid).status_code == 200
    assert ended not in marks and marks == others


PLAN = "PLAN: 1. run the tests. 2. say done."


def planned_from_no_page(client, cid, wait_run):
    """A plan the chat's turn proposed for a message from no page: that turn's id."""
    on = client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=NO_ORIGIN)
    assert on.status_code == 200, on.text
    run_id = post(client, cid, "run the tests", NO_ORIGIN).json()["run"]["id"]
    plan = wait_run(client, cid, run_id)["runs"][0]["plan"]
    assert plan["status"] == "proposed", plan
    return run_id


def approve(client, run_id):
    approved = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert approved.status_code == 200, approved.text
    return approved.json()["run_id"]


def asks_at_ask(client, cid, executor, gate):
    """The work's command, once let go, waits on a card - as at Ask - and has not run."""
    gate.release()
    snap = wait_status(client, cid, "waiting_approval")
    assert snap["conversation"]["permission_mode"] == "ask"
    assert [c["status"] for c in snap["commands"]] == ["proposed"] and executor.started == []


def test_the_work_of_a_plan_from_no_page_holds_the_level_as_its_turn_did(
    make_client, wait_run, project_dir, gate
):
    # (Review SF2: approved from the page, the plan's work ran its commands with no card once the
    # chat was raised while it worked - or before it was approved.)
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _ = make_client([text(PLAN), gate.step(cmd()), text("done")], executor=executor)
    cid = chat_at(client, project_dir, "ask")
    planned = planned_from_no_page(client, cid, wait_run)
    refused = raise_to(client, cid)  # (the plan waits: approved later, its work would run above)
    assert refused.status_code == 409 and "plan" in refused.json()["detail"], refused.text
    work = approve(client, planned)
    gate.wait_partial()
    assert raise_to(client, cid).status_code == 409
    asks_at_ask(client, cid, executor, gate)
    assert client.post(f"/api/runs/{work}/cancel").status_code == 202
    wait_run(client, cid, work)
    over(client, work)
    assert raise_to(client, cid).status_code == 200  # (its work is over)


def test_after_a_restart_a_plan_from_no_page_still_holds_the_level(
    settings_env, wait_run, project_dir, gate
):
    settings = load_settings(settings_env)
    with TestClient(
        create_app(settings, model=ScriptedModel([text(PLAN)])), base_url="http://127.0.0.1:8790"
    ) as one:
        cid = chat_at(one, project_dir, "ask")
        planned = planned_from_no_page(one, cid, wait_run)
    executor = ScriptedExecutor([Script(["ok\n"])])
    model = ScriptedModel([gate.step(cmd()), text("done")])
    app = create_app(settings, model=model, executors=executor.factory)
    with TestClient(app, base_url="http://127.0.0.1:8790") as two:
        assert raise_to(two, cid).status_code == 409
        approve(two, planned)
        gate.wait_partial()
        assert raise_to(two, cid).status_code == 409
        asks_at_ask(two, cid, executor, gate)


def test_the_users_own_plan_holds_nothing(make_client, wait_run, project_dir, gate):
    client, _ = make_client([text(PLAN), gate.step(text("done"))])
    cid = chat_at(client, project_dir, "ask")
    assert client.patch(f"/api/conversations/{cid}", json={"plan_first": True}).status_code == 200
    planned = post(client, cid, "run the tests", OWN).json()["run"]["id"]
    wait_run(client, cid, planned)
    assert raise_to(client, cid, "auto_edit").status_code == 200
    work = approve(client, planned)
    gate.wait_partial()
    assert raise_to(client, cid).status_code == 200
    gate.release()
    wait_run(client, cid, work)


def test_a_mark_made_while_a_part_is_read_refuses_the_raise_before_anything_is_stopped(
    make_client, project_dir, gate, monkeypatch
):
    # (Review SF3: the PATCH awaits the part's scan - a message from no page may be taken in that
    # time - so it looks once, after the scan, and before putting the chat away stops anything.)
    client, _ = make_client([gate.step(text("done"))])
    cid = chat_at(client, project_dir, "ask")
    run_id = not_the_users(client, cid, "go on")
    gate.wait_partial()
    held, go = threading.Event(), threading.Event()

    def part_of(root, part):
        held.set()
        assert go.wait(scaled(10))
        return "./"

    monkeypatch.setattr(project_map, "part_of", part_of)
    stopped: list = []
    monkeypatch.setattr(client.app.state.runner.commands, "stop_all", stopped.append)
    body = {"permission_mode": "full_auto", "part": "./", "archived": True}
    with ThreadPoolExecutor(1) as pool:
        patched = pool.submit(client.patch, f"/api/conversations/{cid}", json=body, headers=OWN)
        assert held.wait(scaled(10))
        client.app.state.from_no_page[run_id] = cid  # (the message's, taken while it read)
        go.set()
        refused = patched.result(scaled(30))
    assert refused.status_code == 409, refused.text
    assert stopped == []
    chat = client.get(f"/api/conversations/{cid}").json()["conversation"]
    assert (chat["permission_mode"], chat["archived_at"], chat["part"]) == ("ask", None, None)


# The level the page's box showed as the user acted (`shown_level`): a chat above it takes
# nothing - raised meanwhile, by a pick in flight or another tab; left out, as before.
ABOVE = (
    "Nothing was done: this chat is at Full auto now, and the box showed Ask before changes. "
    "Look at the level under the message box, then try again."
)


def shown(client, cid, box, content="hello"):
    body = {"content": content, "shown_level": box}
    return client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)


def nothing_in(client, cid, model):
    snap = client.get(f"/api/conversations/{cid}").json()
    assert (snap["runs"], snap["messages"], snap["topics"]) == ([], [], [])
    with client.app.state.session_factory() as s:
        assert s.scalars(select(Run.id).where(Run.conversation_id == cid)).all() == []
        assert s.scalars(select(Message.id).where(Message.conversation_id == cid)).all() == []
    assert client.app.state.from_no_page == {} and model.calls == []
    return snap


@pytest.mark.parametrize(
    ("level", "box"), [("full_auto", "ask"), ("auto_edit", "ask"), ("full_auto", "auto_edit")]
)
def test_a_chat_above_the_level_the_box_showed_takes_nothing(make_client, project_dir, level, box):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir, level)
    title = client.get(f"/api/conversations/{cid}").json()["conversation"]["title"]
    sent = shown(client, cid, box)
    assert sent.status_code == 409, sent.text
    assert nothing_in(client, cid, model)["conversation"]["title"] == title


def test_the_refusal_names_both_levels_and_says_what_to_do(make_client, project_dir):
    client, _ = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    assert shown(client, cid, "ask").json()["detail"] == ABOVE


@pytest.mark.parametrize(
    ("level", "box"),
    [("full_auto", "full_auto"), ("ask", "full_auto"), ("ask", "ask"), ("auto_edit", "full_auto")],
)
def test_a_chat_at_or_below_the_level_the_box_showed_takes_the_message(
    make_client, wait_run, project_dir, level, box
):
    client, _ = make_client([text("hi")])
    cid = chat_at(client, project_dir, level)
    sent = shown(client, cid, box)
    assert sent.status_code == 201, sent.text
    assert wait_run(client, cid, sent.json()["run"]["id"])["runs"][0]["status"] == "completed"


@pytest.mark.parametrize("box", ["FULL", "", "full-auto"])
def test_a_level_that_is_none_of_the_three_is_refused(make_client, project_dir, box):
    client, model = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    assert shown(client, cid, box).status_code == 422
    nothing_in(client, cid, model)


def test_a_comparison_into_a_chat_above_the_level_shown_starts_nothing(make_client, project_dir):
    client, model = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    sides = [{"provider_id": "a"}, {"provider_id": "b"}]
    body = {"content": "hello", "sides": sides, "shown_level": "ask"}
    started = client.post(f"/api/conversations/{cid}/compare", json=body, headers=OWN)
    assert (started.status_code, started.json()["detail"]) == (409, ABOVE)
    nothing_in(client, cid, model)


def test_a_plan_approved_in_a_chat_raised_since_starts_no_work(make_client, wait_run, project_dir):
    client, model = make_client([text(PLAN)])
    cid = chat_at(client, project_dir, "ask")
    assert client.patch(f"/api/conversations/{cid}", json={"plan_first": True}).status_code == 200
    planned = post(client, cid, "run the tests", OWN).json()["run"]["id"]
    wait_run(client, cid, planned)
    over(client, planned)
    assert raise_to(client, cid).status_code == 200
    body = {"shown_level": "ask"}
    approved = client.post(f"/api/runs/{planned}/plan/approve", json=body, headers=OWN)
    assert (approved.status_code, approved.json()["detail"]) == (409, ABOVE)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [r["id"] for r in snap["runs"]] == [planned]
    assert snap["runs"][0]["plan"]["status"] == "proposed" and len(model.calls) == 1


def test_fix_it_on_held_work_in_a_chat_raised_since_starts_nothing(make_client, project_dir):
    client, model = make_client([text("hi")])
    cid = chat_at(client, project_dir, "full_auto")
    with client.app.state.session_factory() as s:
        s.add(Run(id="h", conversation_id=cid, status="completed"))
        s.commit()
    body = {"merge_id": "m", "reply": "fix it", "shown_level": "ask"}
    fixed = client.post("/api/runs/h/held/fix", json=body, headers=OWN)
    assert (fixed.status_code, fixed.json()["detail"]) == (409, ABOVE)
    assert [r["id"] for r in client.get(f"/api/conversations/{cid}").json()["runs"]] == ["h"]


def test_a_message_sent_again_in_a_chat_raised_since_is_not_sent(tmp_path):
    settings, factory = queued_then_restarted(tmp_path)
    with factory() as s:
        s.get_one(Conversation, "c").permission_mode = "full_auto"
        s.commit()
    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url="http://127.0.0.1:8790"
    ) as client:
        again = client.post("/api/runs/r2/send", json={"shown_level": "ask"}, headers=OWN)
        assert (again.status_code, again.json()["detail"]) == (409, ABOVE)
        run = next(r for r in client.get("/api/conversations/c").json()["runs"] if r["id"] == "r2")
        assert (run["status"], run["started_at"]) == ("interrupted", None)


def test_a_task_added_to_a_chat_raised_since_is_not_queued(make_client, project_dir):
    client, model = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    task = client.post(f"/api/projects/{pid}/backlog", json={"title": "greet"}, headers=OWN)
    task = task.json()["id"]
    body = {"task_ids": [task], "conversation_id": cid, "shown_level": "ask"}
    queued = client.post(f"/api/projects/{pid}/backlog/do-in-chat", json=body, headers=OWN)
    assert (queued.status_code, queued.json()["detail"]) == (409, ABOVE)
    with client.app.state.session_factory() as s:
        assert s.get_one(BacklogTask, task).conversation_id is None
    nothing_in(client, cid, model)


def test_fix_it_on_a_stuck_task_in_a_chat_raised_since_starts_nothing(make_client, project_dir):
    client, model = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    task = client.post(f"/api/projects/{pid}/backlog", json={"title": "greet"}, headers=OWN)
    task = task.json()["id"]
    with client.app.state.session_factory() as s:
        stuck = s.get_one(BacklogTask, task)
        stuck.conversation_id, stuck.status = cid, "blocked"
        s.commit()
    fixed = client.post(f"/api/backlog/{task}/fix", json={"shown_level": "ask"}, headers=OWN)
    assert (fixed.status_code, fixed.json()["detail"]) == (409, ABOVE)
    with client.app.state.session_factory() as s:
        assert s.get_one(BacklogTask, task).status == "blocked"
    nothing_in(client, cid, model)
