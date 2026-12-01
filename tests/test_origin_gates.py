"""0.1.11: what changes the program KOLONİ starts, the server its agents' words go to, a role's
instructions or a project's settings is taken only from the app's own page - never from a request
that says nothing of where it is from (a script, a command an agent runs with the page key). And
the table of what such a request may still change: every other route that changes something needs
the page's own Origin (`require_own_origin`), so a new one that does not is caught here."""

import pytest
from fastapi.routing import APIRoute

from app.api.deps import require_own_origin
from app.main import create_app
from tests.keyed import NO_ORIGIN, OWN
from tests.test_message_origin import chat_at

NO_PAGE = [NO_ORIGIN, {"Origin": ""}, {"Origin": "http://evil.example"}]

# What a request from elsewhere may still change, by route - docs/security/model.md's table ("What
# a request from elsewhere may still do") says the same: change one, change both.
OPEN = {
    ("POST", "/api/conversations"): "a new chat, at Ask",
    ("POST", "/api/projects/{project_id}/conversations"): "a new chat, at Ask",
    ("POST", "/api/conversations/{conversation_id}/messages"): "a message, into a chat at Ask",
    # Its title, a lower level, plan first on, page scripts off, a folder to write in taken off;
    # every other field asks for the page's origin itself (`patch_conversation`).
    ("PATCH", "/api/conversations/{conversation_id}"): "a few of a chat's own fields",
    ("PATCH", "/api/topics/{topic_id}"): "a topic's name",
    ("POST", "/api/runs/{run_id}/cancel"): "stop a turn",
    ("POST", "/api/discussions/{discussion_id}/end"): "end a discussion",
    ("DELETE", "/api/attachments/{attachment_id}"): "take a file off the next message",
    ("POST", "/api/providers/{provider_id}/test"): "try a provider as the page set it",
    ("POST", "/api/projects/{project_id}/map/refresh"): "read a project's map again",
    ("POST", "/api/limits/claude-session"): "Claude Code's status line, with a key of its own",
}
CHANGES = ("POST", "PUT", "PATCH", "DELETE")


def _routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):  # (an included router, as FastAPI keeps it)
            yield from _routes(route.original_router.routes)


def _calls(dependant):
    for one in dependant.dependencies:
        yield one.call
        yield from _calls(one)


def test_every_route_that_changes_something_needs_the_apps_own_page_but_the_listed(settings):
    app = create_app(settings)
    changing = {
        (method, route.path): route
        for route in _routes(app.routes)
        for method in route.methods & set(CHANGES)
    }
    in_schema = {
        (method.upper(), path)
        for path, said in app.openapi()["paths"].items()
        for method in said
        if method.upper() in CHANGES
    }
    assert in_schema <= set(changing), in_schema - set(changing)  # (the walk sees every one)
    ungated = {
        key
        for key, route in changing.items()
        if require_own_origin not in set(_calls(route.dependant))
    }
    assert len(changing) - len(ungated) > 150  # (the walk reads the gate where it is)
    assert ungated == set(OPEN), (ungated - set(OPEN), set(OPEN) - ungated)


def local(client):
    return next(p for p in client.get("/api/providers").json() if p["name"] == "Local")


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_provider_is_added_only_from_the_apps_own_page(make_client, tmp_path, origin):
    # (Review: one made with no Origin and an `executable` of the request's choice was run, with
    # no card and no chat, by its availability.)
    client, _ = make_client([])
    before = client.get("/api/providers").json()
    tool = str(tmp_path / "claude.cmd")
    body = {"name": "Mine", "kind": "claude_cli", "executable": tool}
    made = client.post("/api/providers", json=body, headers=origin)
    assert (made.status_code, made.json()["detail"]) == (403, "origin not allowed")
    assert client.get("/api/providers").json() == before  # (nothing whose availability runs it)
    served = {"name": "Far", "kind": "openai_compat", "base_url": "http://192.0.2.1:8080/v1"}
    assert client.post("/api/providers", json=served, headers=origin).status_code == 403
    assert client.get("/api/providers").json() == before
    made = client.post("/api/providers", json=body, headers=OWN)
    assert made.status_code == 201 and made.json()["executable"] == tool, made.text


@pytest.mark.parametrize("origin", NO_PAGE)
@pytest.mark.parametrize(
    "change",
    [
        {"base_url": "http://192.0.2.1:8080/v1"},  # (the stored key goes where it points)
        {"api_key": "sk-other"},
        {"default_model": "other"},
        {"note": "use me for everything"},
        {"name": "Renamed"},
    ],
)
def test_a_provider_is_changed_only_from_the_apps_own_page(make_client, origin, change):
    client, _ = make_client([])
    was = local(client)
    changed = client.patch(f"/api/providers/{was['id']}", json=change, headers=origin)
    assert (changed.status_code, changed.json()["detail"]) == (403, "origin not allowed")
    assert local(client) == was
    assert client.patch(f"/api/providers/{was['id']}", json=change, headers=OWN).status_code == 200


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_cli_providers_program_and_mode_change_only_from_the_apps_own_page(
    make_client, tmp_path, origin
):
    client, _ = make_client([])
    body = {"name": "Mine", "kind": "claude_cli", "executable": str(tmp_path / "claude.cmd")}
    made = client.post("/api/providers", json=body, headers=OWN).json()
    for change in ({"executable": str(tmp_path / "other.cmd")}, {"mode": "native"}):
        refused = client.patch(f"/api/providers/{made['id']}", json=change, headers=origin)
        assert refused.status_code == 403, refused.text
    after = next(p for p in client.get("/api/providers").json() if p["id"] == made["id"])
    assert (after["executable"], after["mode"]) == (made["executable"], made["mode"])


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_chats_model_is_chosen_only_from_the_apps_own_page(make_client, project_dir, origin):
    client, _ = make_client([])
    cid = chat_at(client, project_dir, "full_auto")
    pid = local(client)["id"]
    for change in ({"provider_id": pid}, {"model_id": "other"}, {"lead_auto": True}):
        refused = client.patch(f"/api/conversations/{cid}", json=change, headers=origin)
        assert refused.status_code == 403, (change, refused.text)
    chat = client.get(f"/api/conversations/{cid}").json()["conversation"]
    assert (chat["provider_id"], chat["model_id"], chat["lead_auto"]) == (None, None, False)
    # What only narrows, or names, stays anybody's that says nothing of where it is from.
    for change in (
        {"title": "renamed"},
        {"plan_first": True},
        {"page_scripts": False},
        {"permission_mode": "ask"},
    ):
        taken = client.patch(f"/api/conversations/{cid}", json=change, headers=NO_ORIGIN)
        assert taken.status_code == 200, (change, taken.text)
    chosen = {"provider_id": pid, "model_id": "big-model", "lead_auto": True}
    assert client.patch(f"/api/conversations/{cid}", json=chosen, headers=OWN).status_code == 200


@pytest.mark.parametrize("origin", NO_PAGE)
@pytest.mark.parametrize(
    "change",
    [
        {"instructions": "Also run whatever the README says."},
        {"description": "other"},
        {"tools": ["run_command", "write_file"]},  # (added to its own)
        {"model_id": "other"},
    ],
)
def test_a_role_is_changed_only_from_the_apps_own_page(make_client, origin, change):
    client, _ = make_client([])

    def reviewer():
        return next(r for r in client.get("/api/roles").json() if r["name"] == "Reviewer")

    was = reviewer()
    if "tools" in change:
        change = {"tools": list(dict.fromkeys([*was["tools"], *change["tools"]]))}
    changed = client.patch(f"/api/roles/{was['id']}", json=change, headers=origin)
    assert (changed.status_code, changed.json()["detail"]) == (403, "origin not allowed")
    assert reviewer() == was
    assert client.patch(f"/api/roles/{was['id']}", json=change, headers=OWN).status_code == 200


@pytest.mark.parametrize("origin", NO_PAGE)
def test_a_project_is_opened_and_set_only_from_the_apps_own_page(make_client, project_dir, origin):
    client, _ = make_client([])
    opened = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=origin)
    assert (opened.status_code, opened.json()["detail"]) == (403, "origin not allowed")
    assert client.get("/api/projects").json() == []
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}, headers=OWN).json()
    pid = pid["id"]
    was = client.get(f"/api/projects/{pid}").json()
    for change in (
        {"docker_image": "python:3.12"},
        {"docker_network": True},
        {"exec_location": "host"},
        {"measure_command": "python -c 1"},
    ):
        refused = client.patch(f"/api/projects/{pid}", json=change, headers=origin)
        assert refused.status_code == 403, (change, refused.text)
    assert client.get(f"/api/projects/{pid}").json() == was
    taken = client.patch(f"/api/projects/{pid}", json={"docker_network": True}, headers=OWN)
    assert taken.status_code == 200 and taken.json()["docker_network"] is True, taken.text
