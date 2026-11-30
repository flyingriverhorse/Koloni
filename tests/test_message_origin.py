"""A message from anywhere but the app's own page (no Origin, or an empty one) is taken only by a
chat at Ask before changes, and its turn never runs above Ask: the chat's level is not raised
while it is open."""

import asyncio

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import Agent, Message, Run, Topic
from app.main import create_app
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import NO_ORIGIN, OWN, TestClient
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import not_the_users, text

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
