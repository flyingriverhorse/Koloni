"""A message from anywhere but the app's own page (no Origin, or an empty one) is refused: KOLONİ
takes a message only from its own page (0.2.0) - at Full auto, the one level since 0.2.1."""

import pytest
from sqlalchemy import select

from app.db.models import Agent, Conversation, Message, Run, Topic
from app.main import create_app
from app.shapes.schemas import LEVEL_GONE_SAID
from tests.fakes import ScriptedModel
from tests.keyed import NO_ORIGIN, OWN, TestClient
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_recovery import queued_then_restarted

NO_PAGE = [NO_ORIGIN, {"Origin": ""}]
FROM_NO_PAGE = "KOLONİ takes a message only from its own page: send it from there."


def chat_at(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    made = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()
    assert made["permission_mode"] == "full_auto"
    return made["id"]


def post(client, cid, content, headers):
    return client.post(
        f"/api/conversations/{cid}/messages", json={"content": content}, headers=headers
    )


def nothing_in(client, cid, model):
    snap = client.get(f"/api/conversations/{cid}").json()
    assert (snap["runs"], snap["messages"], snap["topics"]) == ([], [], [])
    with client.app.state.session_factory() as s:
        assert s.scalars(select(Run.id).where(Run.conversation_id == cid)).all() == []
        assert s.scalars(select(Agent.id)).all() == []
        assert s.scalars(select(Message.id).where(Message.conversation_id == cid)).all() == []
        assert s.scalars(select(Topic.id).where(Topic.conversation_id == cid)).all() == []
    assert model.calls == []
    return snap


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_message_from_no_page_is_refused(make_client, project_dir, origin):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir)
    before = client.get(f"/api/conversations/{cid}").json()
    sent = post(client, cid, "rm -rf build", origin)
    assert (sent.status_code, sent.json()["detail"]) == (403, FROM_NO_PAGE)
    after = nothing_in(client, cid, model)
    assert after["conversation"]["title"] == before["conversation"]["title"]


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_chat_made_from_no_page_takes_no_message_from_no_page(make_client, project_dir, origin):
    # (Made from no page, a chat starts at the lowest level, Full auto, whatever Settings say: and
    # nothing but the page can then start a turn in it.)
    client, model = make_client([text("never")])
    raised = client.patch("/api/settings", json={"new_chat_mode": "full_auto"}, headers=OWN)
    assert raised.status_code == 200, raised.text
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    made = client.post(f"/api/projects/{pid}/conversations", headers=origin)
    assert made.status_code == 201, made.text
    assert made.json()["permission_mode"] == "full_auto"
    cid = made.json()["id"]
    sent = post(client, cid, "rm -rf build", origin)
    assert (sent.status_code, sent.json()["detail"]) == (403, FROM_NO_PAGE)
    nothing_in(client, cid, model)


def test_the_app_s_own_page_sends(make_client, wait_run, project_dir):
    client, _ = make_client([text("hi")])
    cid = chat_at(client, project_dir)
    sent = post(client, cid, "hello", OWN)
    assert sent.status_code == 201, sent.text
    run = wait_run(client, cid, sent.json()["run"]["id"])["runs"][0]
    assert (run["status"], run["by_user"]) == ("completed", True)


def test_a_foreign_origin_is_refused_as_before(make_client, project_dir):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir)
    sent = post(client, cid, "hello", {"Origin": "http://evil.example"})
    assert (sent.status_code, sent.json()["detail"]) == (403, "origin not allowed")
    assert client.get(f"/api/conversations/{cid}").json()["runs"] == [] and model.calls == []


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_file_for_the_next_message_comes_only_from_the_apps_own_page(
    make_client, project_dir, origin
):
    # (A file waiting in the box is sent with the user's own next message - the page sends every
    # one - maybe after the chat was raised.) Taking one off stays anybody's.
    client, _ = make_client([])
    cid = chat_at(client, project_dir)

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


PLAN = "# PLAN: 1. run the tests. 2. say done."


def over(client, run_id):
    until(lambda: not client.app.state.runner.is_active(run_id))


def raise_to(client, cid, level="full_auto"):
    return client.patch(f"/api/conversations/{cid}", json={"permission_mode": level}, headers=OWN)


# The level the page's box showed as the user acted (`shown_level`): a box left open from before
# 0.2.1 that still shows Auto-edit is told the level is gone, and nothing is done.
def gone(sent) -> bool:
    return sent.status_code == 422 and LEVEL_GONE_SAID in sent.text


def shown(client, cid, box, content="hello"):
    body = {"content": content, "shown_level": box}
    return client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)


def test_a_box_that_showed_auto_edit_takes_nothing_and_is_told_it_is_gone(make_client, project_dir):
    client, model = make_client([text("never")])
    cid = chat_at(client, project_dir)
    title = client.get(f"/api/conversations/{cid}").json()["conversation"]["title"]
    sent = shown(client, cid, "auto_edit")
    assert gone(sent), sent.text
    assert nothing_in(client, cid, model)["conversation"]["title"] == title


def test_a_chat_at_the_level_the_box_showed_takes_the_message(make_client, wait_run, project_dir):
    client, _ = make_client([text("hi")])
    cid = chat_at(client, project_dir)
    sent = shown(client, cid, "full_auto")
    assert sent.status_code == 201, sent.text
    assert wait_run(client, cid, sent.json()["run"]["id"])["runs"][0]["status"] == "completed"


# ("ask" too: the level that was, 0.2.0 - an open tab that still sends it is refused once and keeps
# the words.)
@pytest.mark.parametrize("box", ["FULL", "", "full-auto", "ask"])
def test_a_level_that_is_not_full_auto_is_refused(make_client, project_dir, box):
    client, model = make_client([])
    cid = chat_at(client, project_dir)
    assert shown(client, cid, box).status_code == 422
    nothing_in(client, cid, model)


@pytest.mark.parametrize("level", ["ask", "auto_edit"])
def test_a_gone_level_is_no_level_a_chat_or_settings_take(make_client, project_dir, level):
    client, _ = make_client([])
    cid = chat_at(client, project_dir)
    assert raise_to(client, cid, level).status_code == 422
    sent = client.patch("/api/settings", json={"new_chat_mode": level}, headers=OWN)
    assert sent.status_code == 422, sent.text
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    made = client.post(
        f"/api/projects/{pid}/conversations", json={"permission_mode": level}, headers=OWN
    )
    assert made.status_code == 422, made.text
    # (Auto-edit, 0.2.1: by name, never a bare "not a level")
    assert all(gone(one) for one in (sent, made)) == (level == "auto_edit")


def test_a_plan_approved_from_a_box_that_showed_auto_edit_starts_no_work(
    make_client, wait_run, project_dir
):
    client, model = make_client([text(PLAN)])
    cid = chat_at(client, project_dir)
    assert client.patch(f"/api/conversations/{cid}", json={"plan_first": True}).status_code == 200
    planned = post(client, cid, "run the tests", OWN).json()["run"]["id"]
    wait_run(client, cid, planned)
    over(client, planned)
    body = {"shown_level": "auto_edit"}
    approved = client.post(f"/api/runs/{planned}/plan/approve", json=body, headers=OWN)
    assert gone(approved), approved.text
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [r["id"] for r in snap["runs"]] == [planned]
    assert snap["runs"][0]["plan"]["status"] == "proposed" and len(model.calls) == 1


def test_a_message_sent_again_from_a_box_that_showed_auto_edit_is_not_sent(tmp_path):
    settings, factory = queued_then_restarted(tmp_path)
    with factory() as s:
        assert s.get_one(Conversation, "c").permission_mode == "full_auto"
    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url="http://127.0.0.1:8790"
    ) as client:
        again = client.post("/api/runs/r2/send", json={"shown_level": "auto_edit"}, headers=OWN)
        assert gone(again), again.text
        run = next(r for r in client.get("/api/conversations/c").json()["runs"] if r["id"] == "r2")
        assert (run["status"], run["started_at"]) == ("interrupted", None)
