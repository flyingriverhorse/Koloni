"""Settings › How agents work › A new chat starts with (Settings in one place, slice 4): the level,
Plan first, model and "Orchestrator model: automatic" a new chat begins with - its model checked as
a chat's is, one that cannot be used now no choice; its level copied only where the user opened the
chat from the app's own page."""

from app.shapes.schemas_settings import AppSettingsPatch
from tests.conftest import set_settings
from tests.keyed import OWN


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
