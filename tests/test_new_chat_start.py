"""Settings › How agents work › A new chat starts with (Settings in one place, slice 4): the level,
Plan first, model and "Orchestrator model: automatic" a new chat begins with - its model checked as
a chat's is, one that cannot be used now no choice; its level copied only where the user opened the
chat from the app's own page."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import NoResultFound

from app.db.models import Conversation
from app.db.settings_models import AppSettings
from app.shapes.schemas_settings import AppSettingsPatch
from tests.conftest import set_settings
from tests.keyed import NO_ORIGIN, OWN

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
        chat["lead_auto"],
    )


def _project(client, project_dir) -> str:
    made = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN)
    assert made.status_code in (200, 201), made.text
    return made.json()["id"]


def _chat(client, pid=None, headers=OWN) -> dict:
    made = client.post("/api/conversations", json={"project_id": pid}, headers=headers)
    assert made.status_code == 201, made.text
    return made.json()


def _made(client, route: str, pid: str, headers: dict):
    """A new chat by `route`: in folder `pid` either way, or with none ("plain")."""
    if route == "folder":
        return client.post(f"/api/projects/{pid}/conversations", headers=headers)
    return client.post(
        "/api/conversations",
        json={"project_id": None if route == "plain" else pid},
        headers=headers,
    )


def _chats(client) -> int:
    with client.app.state.session_factory() as session:
        return session.scalar(select(func.count()).select_from(Conversation))


def test_a_new_kolonis_chats_start_as_before(client, project_dir):
    pid = _project(client, project_dir)
    made = (
        _chat(client, pid),
        _chat(client),
        _chat(client, pid, headers=NO_ORIGIN),
        client.post(f"/api/projects/{pid}/conversations", headers=OWN).json(),
    )
    for chat in made:
        assert pick(chat) == ("ask", False, None, None, False)


@pytest.mark.parametrize("route", ["chats", "folder", "plain"])
@pytest.mark.parametrize(("headers", "level"), FROM)
def test_a_chat_starts_at_settings_level_only_from_the_apps_own_page(
    client, project_dir, route, headers, level
):
    pid = _project(client, project_dir)
    set_settings(
        client, new_chat_mode="full_auto", new_chat_plan_first=True, new_chat_lead_auto=True
    )
    before = _chats(client)
    made = _made(client, route, pid, headers)
    if level == 403:
        assert made.status_code == 403, made.text
        assert _chats(client) == before
        return
    assert made.status_code == 201, made.text
    # (Plan first and automatic either way: one narrows, the other any chat may change unasked)
    assert pick(made.json()) == (level, True, None, None, True)
    kept = client.get(f"/api/conversations/{made.json()['id']}").json()["conversation"]
    assert kept["permission_mode"] == level


def test_a_chat_you_start_takes_what_settings_say_and_then_keeps_its_own(client, project_dir):
    pid, prov = _project(client, project_dir), _provider(client)
    set_settings(
        client,
        new_chat_mode="auto_edit",
        new_chat_plan_first=True,
        new_chat_provider_id=prov,
        new_chat_model_id="big",
        new_chat_lead_auto=True,
    )
    first = _chat(client, pid)
    assert pick(first) == ("auto_edit", True, prov, "big", True)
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
