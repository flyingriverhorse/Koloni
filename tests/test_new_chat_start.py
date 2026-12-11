"""Settings › How agents work › A new chat starts with (Settings in one place, slice 4): the level,
Plan first and model a new chat begins with - its model checked as
a chat's is, one that cannot be used now no choice; its level copied only where the user opened the
chat from the app's own page."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import NoResultFound

from app.db.models import Conversation
from app.db.settings_models import AppSettings, app_settings
from app.shapes.schemas_settings import AppSettingsPatch
from tests.conftest import set_settings
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import NO_ORIGIN, OWN
from tests.test_agent_commands import cmd
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text

# Where a request is from, and the level a new chat starts at with Settings at Full auto (or 403):
# only the app's own page is the user's; one that says nothing (an agent's command against the
# app's address, its key in hand) starts at Ask before changes; another page is refused, as before.
FROM = [
    (OWN, "full_auto"),
    (NO_ORIGIN, "ask"),
    ({"Origin": ""}, "ask"),
    ({"Origin": "http://evil.example"}, 403),
    ({"Origin": "null"}, 403),
]


def _provider(client, name="Second", **more) -> str:
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={
            "name": name,
            "kind": "openai_compat",
            "base_url": "http://127.0.0.1:9/v1",
            "default_model": "small",
            **more,
        },
    )
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def test_the_new_chats_model_is_checked_as_a_chats(client):
    prov = _provider(client)

    def patch(body):
        return client.patch("/api/settings", json=body, headers=OWN)

    before = client.get("/api/settings").json()
    assert patch({"new_chat_provider_id": "nope"}).status_code == 422  # unknown provider
    assert patch({"new_chat_model_id": "big"}).status_code == 422  # no provider
    assert patch({"new_chat_provider_id": prov, "new_chat_model_id": "a\nb"}).status_code == 422
    assert patch({"new_chat_provider_id": prov, "new_chat_model_id": "-x"}).status_code == 422
    assert patch({"new_chat_provider_id": None, "new_chat_model_id": "big"}).status_code == 422
    assert client.get("/api/settings").json() == before  # (refused: nothing of it saved)
    got = patch({"new_chat_provider_id": prov, "new_chat_model_id": " big "}).json()
    assert (got["new_chat_provider_id"], got["new_chat_model_id"]) == (prov, "big")
    other = _provider(client, name="Third")
    got = patch({"new_chat_provider_id": other}).json()  # another provider: its default
    assert (got["new_chat_provider_id"], got["new_chat_model_id"]) == (other, None)
    got = patch({"new_chat_model_id": "big"}).json()  # (a model of the provider saved)
    assert (got["new_chat_provider_id"], got["new_chat_model_id"]) == (other, "big")
    got = patch({"new_chat_model_id": None}).json()
    assert (got["new_chat_provider_id"], got["new_chat_model_id"]) == (other, None)
    got = patch({"new_chat_model_id": "big"}).json()
    got = patch({"new_chat_provider_id": None}).json()  # the Models page's first: both go
    assert (got["new_chat_provider_id"], got["new_chat_model_id"]) == (None, None)
    assert patch({"new_chat_mode": None}).status_code == 422  # null is no level
    assert patch({"new_chat_mode": "yolo"}).status_code == 422


def test_what_get_says_goes_back_even_with_a_gone_provider(client):
    gone = _provider(client)
    set_settings(client, new_chat_provider_id=gone, new_chat_model_id="big")
    assert client.delete(f"/api/providers/{gone}", headers=OWN).status_code == 204
    said = client.get("/api/settings").json()
    assert (said["new_chat_provider_id"], said["new_chat_model_id"]) == (gone, "big")  # kept
    sent = {name: value for name, value in said.items() if name in AppSettingsPatch.model_fields}
    back = client.patch("/api/settings", json=sent, headers=OWN)
    assert back.status_code == 200, back.text
    # (but a gone provider is no new choice: only the one saved is taken back)
    other = client.patch("/api/settings", json={"new_chat_provider_id": "gone2"}, headers=OWN)
    assert other.status_code == 422


def pick(chat: dict) -> tuple:
    return (
        chat["permission_mode"],
        chat["plan_first"],
        chat["provider_id"],
        chat["model_id"],
    )


def _project(client, project_dir) -> str:
    made = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN)
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def _chat(client, pid=None, headers=OWN) -> dict:
    made = client.post("/api/conversations", json={"project_id": pid}, headers=headers)
    assert made.status_code == 201, made.text
    return made.json()


def _made(client, route: str, pid: str, headers: dict, **more):
    """A new chat by `route`: in folder `pid` either way, or with none ("plain"); `more`: the
    rest of its body."""
    if route == "folder":
        return client.post(f"/api/projects/{pid}/conversations", json=more or None, headers=headers)
    return client.post(
        "/api/conversations",
        json={"project_id": None if route == "plain" else pid, **more},
        headers=headers,
    )


def _chats(client) -> int:
    with client.app.state.session_factory() as session:
        return session.scalar(select(func.count()).select_from(Conversation))


def test_a_new_chat_automatic_stored_before_0_1_14_is_read_by_nothing(client, project_dir):
    """A settings row of the old shape, with "New chats' Orchestrator model: automatic" on: its
    chats are made as any chat is, and neither Settings nor the chat says it."""
    with client.app.state.session_factory() as session:
        app_settings(session).new_chat_lead_auto = True
        session.commit()
    assert "new_chat_lead_auto" not in client.get("/api/settings").json()
    chat = _chat(client, _project(client, project_dir))
    assert "lead_auto" not in chat and pick(chat) == ("ask", False, None, None)


def test_automatic_sent_by_a_script_is_refused_in_settings_and_ignored_by_a_chat(
    client, project_dir
):
    """0.1.14: "Orchestrator model: automatic" is gone - a setting a script still sends is refused
    (422, nothing saved); a chat's PATCH with it changes nothing of the chat."""
    before = client.get("/api/settings").json()
    sent = client.patch("/api/settings", json={"new_chat_lead_auto": True}, headers=OWN)
    assert sent.status_code == 422
    assert client.get("/api/settings").json() == before
    chat = _chat(client, _project(client, project_dir))
    patched = client.patch(
        f"/api/conversations/{chat['id']}", json={"lead_auto": True}, headers=OWN
    )
    assert patched.status_code == 200, patched.text
    after = client.get(f"/api/conversations/{chat['id']}").json()["conversation"]
    assert after == {**chat, "updated_at": after["updated_at"]} and "lead_auto" not in after
    with client.app.state.session_factory() as session:
        assert session.get_one(Conversation, chat["id"]).lead_auto is False


def test_a_new_kolonis_chats_start_as_before(client, project_dir):
    pid = _project(client, project_dir)
    made = (
        _chat(client, pid),
        _chat(client),
        _chat(client, pid, headers=NO_ORIGIN),
        client.post(f"/api/projects/{pid}/conversations", headers=OWN).json(),
    )
    for chat in made:
        assert pick(chat) == ("ask", False, None, None)


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
@pytest.mark.parametrize(("headers", "level"), FROM)
def test_a_chat_starts_at_settings_level_only_from_the_apps_own_page(
    client, project_dir, route, headers, level
):
    pid = _project(client, project_dir)
    set_settings(client, new_chat_mode="full_auto", new_chat_plan_first=True)
    before = _chats(client)
    made = _made(client, route, pid, headers)
    if level == 403:
        assert made.status_code == 403, made.text
        assert _chats(client) == before
        return
    assert made.status_code == 201, made.text
    # (Plan first either way: it narrows)
    assert pick(made.json()) == (level, True, None, None)
    kept = client.get(f"/api/conversations/{made.json()['id']}").json()["conversation"]
    assert kept["permission_mode"] == level


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
@pytest.mark.parametrize("level", ["ask", "auto_edit", "full_auto"])
def test_the_page_starts_a_chat_at_the_level_it_picked(client, project_dir, route, level):
    """A chat is born with what the page picked for it: the level picked in the message box
    before there was a chat, or To-do's Plan it in a chat's Ask before changes - above Settings'
    too (raising a level is the page's to do); the rest as Settings say."""
    pid, prov = _project(client, project_dir), _provider(client)
    set_settings(
        client,
        new_chat_mode="auto_edit",
        new_chat_plan_first=True,
        new_chat_provider_id=prov,
        new_chat_model_id="big",
    )
    made = _made(client, route, pid, OWN, permission_mode=level)
    assert made.status_code == 201, made.text
    assert pick(made.json()) == (level, True, prov, "big")


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
def test_the_page_starts_a_chat_with_each_pick_and_the_rest_as_settings_say(
    client, project_dir, route
):
    """Its level not picked: Settings' (the app's own page's, as with no body)."""
    pid, prov = _project(client, project_dir), _provider(client)
    set_settings(client, new_chat_mode="full_auto", new_chat_plan_first=True)
    picked = {"plan_first": False, "provider_id": prov, "model_id": " big "}
    made = _made(client, route, pid, OWN, **picked, lead_effort="high")
    assert made.status_code == 201, made.text
    assert pick(made.json()) == ("full_auto", False, prov, "big")
    assert made.json()["lead_effort"] == "high"
    first = _made(client, route, pid, OWN, provider_id=None)  # (the Models page's first)
    assert pick(first.json()) == ("full_auto", True, None, None)


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
@pytest.mark.parametrize("headers", [NO_ORIGIN, {"Origin": ""}])
def test_a_chat_asked_for_from_elsewhere_takes_of_the_body_only_what_narrows(
    client, project_dir, route, headers
):
    """A request that says nothing of where it is from (an agent's command against the app's
    address) is not the user's: its chat is at Ask before changes whatever it asks, Plan first on
    if it asks for it - never off, nor another model or reasoning level than Settings'."""
    pid, prov = _project(client, project_dir), _provider(client)
    set_settings(client, new_chat_mode="full_auto", new_chat_plan_first=True)
    before = _chats(client)
    asked = {"permission_mode": "full_auto", "plan_first": False}
    made = _made(client, route, pid, headers, **asked, provider_id=prov, lead_effort="max")
    assert made.status_code == 201, made.text
    assert pick(made.json()) == ("ask", True, None, None)
    assert made.json()["lead_effort"] is None
    set_settings(client, new_chat_plan_first=False)
    planned = _made(client, route, pid, headers, plan_first=True, permission_mode="auto_edit")
    assert pick(planned.json())[:2] == ("ask", True)
    assert _chats(client) == before + 2


def test_a_pick_the_server_refuses_makes_no_chat_and_is_refused_as_a_chats_own(client, project_dir):
    """The model picked before the chat is checked as a chat's own choice is (`apply_choice`):
    what a chat's PATCH refuses, the creating request refuses - and no chat is made."""
    pid, prov = _project(client, project_dir), _provider(client)
    chat = _chat(client, pid)["id"]
    for body in (
        {"provider_id": "nope"},
        {"provider_id": prov, "model_id": "a\nb"},
        {"provider_id": prov, "model_id": "-x"},
        {"provider_id": prov, "model_id": "big"},
        {"model_id": "big"},
    ):
        patched = client.patch(f"/api/conversations/{chat}", json=body, headers=OWN)
        before = _chats(client)
        made = _made(client, "chats", pid, OWN, **body)
        assert (made.status_code == 201) == (patched.status_code == 200), (body, made.text)
        if made.status_code != 201:
            assert made.status_code == patched.status_code == 422, (body, made.text)
            assert _chats(client) == before
    for level in ("yolo", "Ask"):
        before = _chats(client)
        assert _made(client, "folder", pid, OWN, permission_mode=level).status_code == 422
        assert _chats(client) == before


def test_a_chat_you_start_takes_what_settings_say_and_then_keeps_its_own(client, project_dir):
    pid, prov = _project(client, project_dir), _provider(client)
    set_settings(
        client,
        new_chat_mode="auto_edit",
        new_chat_plan_first=True,
        new_chat_provider_id=prov,
        new_chat_model_id="big",
    )
    first = _chat(client, pid)
    assert pick(first) == ("auto_edit", True, prov, "big")
    made = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()
    assert pick(made) == pick(first)  # (the other route makes the same)
    # its own from here: a chat's change changes no setting, a setting's change no chat made before
    lowered = client.patch(
        f"/api/conversations/{first['id']}", json={"permission_mode": "ask"}, headers=OWN
    )
    assert lowered.status_code == 200, lowered.text
    assert client.get("/api/settings").json()["new_chat_mode"] == "auto_edit"
    set_settings(client, new_chat_mode="full_auto", new_chat_plan_first=False)
    kept = client.get(f"/api/conversations/{made['id']}").json()["conversation"]
    assert (kept["permission_mode"], kept["plan_first"]) == ("auto_edit", True)
    assert pick(_chat(client, pid))[:2] == ("full_auto", False)


def test_a_chat_with_no_folder_takes_plan_first_and_plans_once_moved(client, project_dir):
    pid = _project(client, project_dir)
    set_settings(client, new_chat_mode="auto_edit", new_chat_plan_first=True)
    plain = _chat(client)
    assert pick(plain)[:2] == ("auto_edit", True)
    moved = client.patch(f"/api/conversations/{plain['id']}", json={"project_id": pid}, headers=OWN)
    assert moved.status_code == 200, moved.text
    # (its level and Plan first go with it: its next message is a plan turn - `post_message`)
    assert (moved.json()["permission_mode"], moved.json()["plan_first"]) == ("auto_edit", True)


def test_a_chat_asked_for_from_elsewhere_stays_at_ask_moved_or_raised(client, project_dir):
    """A move applies nothing of Settings again (and is the user's alone); raising the level is
    the user's, as before."""
    pid = _project(client, project_dir)
    set_settings(client, new_chat_mode="full_auto")
    plain = _chat(client, headers=NO_ORIGIN)
    url = f"/api/conversations/{plain['id']}"
    assert client.patch(url, json={"project_id": pid}, headers=NO_ORIGIN).status_code == 403
    moved = client.patch(url, json={"project_id": pid}, headers=OWN)
    assert moved.status_code == 200, moved.text
    assert moved.json()["permission_mode"] == "ask"
    raised = client.patch(url, json={"permission_mode": "full_auto"}, headers=NO_ORIGIN)
    assert raised.status_code == 403
    assert client.get(url).json()["conversation"]["permission_mode"] == "ask"


def test_a_chat_from_no_page_is_at_ask_so_a_message_from_no_page_gets_a_card(
    make_client, project_dir
):
    """The two rules meet: a chat the page starts at Settings' Full auto takes no message from no
    page (403, 0.1.11); one started from no page is at Ask, so it does - and its command waits on
    a card, never run unasked."""
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, model = make_client([cmd()], executor=executor)
    pid = _project(client, project_dir)
    set_settings(client, new_chat_mode="full_auto")
    own = _made(client, "chats", pid, OWN).json()
    assert own["permission_mode"] == "full_auto"
    sent = client.post(
        f"/api/conversations/{own['id']}/messages", json={"content": "go"}, headers=NO_ORIGIN
    )
    assert sent.status_code == 403, sent.text
    assert model.calls == []
    elsewhere = _made(client, "chats", pid, NO_ORIGIN).json()
    assert elsewhere["permission_mode"] == "ask"
    url = f"/api/conversations/{elsewhere['id']}/messages"
    sent = client.post(url, json={"content": "run the tests"}, headers=NO_ORIGIN)
    assert sent.status_code == 201, sent.text
    snap = wait_status(client, elsewhere["id"], "waiting_approval")
    assert [c["status"] for c in snap["commands"]] == ["proposed"], snap["commands"]
    assert executor.started == []


def test_a_model_that_cannot_be_used_is_no_choice(client, project_dir):
    pid = _project(client, project_dir)
    prov = _provider(
        client, models=[{"name": "big", "enabled": True}, {"name": "old", "enabled": False}]
    )
    set_settings(client, new_chat_provider_id=prov, new_chat_model_id="old")  # its row off
    assert pick(_chat(client, pid))[2:4] == (None, None)
    set_settings(client, new_chat_model_id="big")
    assert pick(_chat(client, pid))[2:4] == (prov, "big")
    set_settings(client, new_chat_model_id=None)  # (its default, "small": no row switched off)
    assert pick(_chat(client, pid))[2:4] == (prov, None)
    set_settings(client, new_chat_model_id="big")
    off = client.patch(f"/api/providers/{prov}", json={"enabled": False}, headers=OWN)
    assert off.status_code == 200, off.text  # the provider switched off
    assert pick(_chat(client, pid))[2:4] == (None, None)
    assert client.delete(f"/api/providers/{prov}", headers=OWN).status_code == 204  # gone
    assert pick(_chat(client, pid))[2:4] == (None, None)
    said = client.get("/api/settings").json()
    assert (said["new_chat_provider_id"], said["new_chat_model_id"]) == (prov, "big")  # chosen


def test_a_model_its_provider_does_not_run_with_is_no_choice(make_client, wait_run, project_dir):
    """The review's P4: one the provider's own rules refuse (`allowed`) - "Only these models" with
    its default outside the list, an Anthropic provider with no default - would fail each new
    chat's first message; it is no choice either, and the first message runs on the first."""
    client, _model = make_client([text("hello back")])
    pid = _project(client, project_dir)
    listed = _provider(client, models=[{"name": "big"}], only_listed=True)
    set_settings(client, new_chat_provider_id=listed)  # its default, "small", is not listed
    chat = _chat(client, pid)
    assert pick(chat)[2:4] == (None, None)
    sent = client.post(
        f"/api/conversations/{chat['id']}/messages", json={"content": "hi"}, headers=OWN
    )
    assert sent.status_code == 201, sent.text
    run_id = sent.json()["run"]["id"]
    (run,) = [r for r in wait_run(client, chat["id"], run_id)["runs"] if r["id"] == run_id]
    assert run["status"] == "completed", run
    set_settings(client, new_chat_model_id="big")  # (a listed one is)
    assert pick(_chat(client, pid))[2:4] == (listed, "big")
    claude = client.post(
        "/api/providers", json={"name": "Claude", "kind": "anthropic", "api_key": "k"}, headers=OWN
    )
    assert claude.status_code == 201, claude.text
    set_settings(client, new_chat_provider_id=claude.json()["id"])  # no default: no model at all
    assert pick(_chat(client, pid))[2:4] == (None, None)


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
def test_with_no_settings_row_no_chat_is_made(client, project_dir, route):
    """Slice 2's rule: the row missing is a broken database - a loud failure, never a chat at a
    default that may not be the user's."""
    pid = _project(client, project_dir)
    with client.app.state.session_factory() as session:
        session.delete(session.get_one(AppSettings, 1))
        session.commit()
    before = _chats(client)
    with pytest.raises(NoResultFound):
        _made(client, route, pid, OWN)
    assert _chats(client) == before
