"""A model's name cannot start with "-": it reaches a CLI as the value after --model, and
nobody's model is named like an option. Refused wherever a name is saved, skipped in a remote
list, and, for a row from before this rule, refused where a client is made."""

import asyncio

import pytest

from app.db.models import Provider
from app.llm import catalog, models_dev
from app.llm.providers import NotListed, Providers, allowed
from tests.test_compare_scenarios import ORIGIN, two  # noqa: F401  (the fixture)

OWN = {"Origin": "http://127.0.0.1:8790"}
BAD = ["-x", "  --flag", "-"]
GOOD = ["gpt-5", "claude-haiku-5-5", "qwen/qwen-max", "a-b", "ab-", "  m-1  "]
SAYS = 'cannot start with "-"'


def local(client) -> dict:
    return client.get("/api/providers").json()[0]


@pytest.mark.parametrize("name", BAD)
def test_a_provider_refuses_such_a_default_model_new_or_changed(make_client, name):
    client, _ = make_client([])
    one = local(client)
    patched = client.patch(f"/api/providers/{one['id']}", headers=OWN, json={"default_model": name})
    assert patched.status_code == 422 and SAYS in patched.json()["detail"], patched.text
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={
            "name": "New",
            "kind": "openai_compat",
            "base_url": "http://127.0.0.1:9/v1",
            "default_model": name,
        },
    )
    assert made.status_code == 422 and SAYS in made.json()["detail"], made.text


@pytest.mark.parametrize("name", BAD)
def test_a_provider_refuses_such_a_name_in_its_list_new_or_changed(make_client, name):
    client, _ = make_client([])
    one = local(client)
    patched = client.patch(
        f"/api/providers/{one['id']}", headers=OWN, json={"models": [{"name": name}]}
    )
    assert patched.status_code == 422 and SAYS in patched.json()["detail"], patched.text
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={
            "name": "New",
            "kind": "openai_compat",
            "base_url": "http://127.0.0.1:9/v1",
            "models": [{"name": name}],
        },
    )
    assert made.status_code == 422 and SAYS in made.json()["detail"], made.text
    assert (local(client)["models"] or []) == []


def test_ordinary_names_are_taken_as_default_model_and_in_a_list(make_client):
    client, _ = make_client([])
    one = local(client)
    for name in GOOD:
        patched = client.patch(
            f"/api/providers/{one['id']}",
            headers=OWN,
            json={"default_model": name, "models": [{"name": name}]},
        )
        assert patched.status_code == 200, (name, patched.text)
        assert patched.json()["default_model"] == name.strip()


@pytest.mark.parametrize("name", BAD)
def test_a_chats_model_and_the_models_facts_refuse_it(make_client, project_dir, name):
    client, _ = make_client([])
    one = local(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}", headers=OWN, json={"provider_id": one["id"], "model_id": name}
    )
    assert patched.status_code == 422 and SAYS in patched.json()["detail"], patched.text
    facts = client.get(f"/api/providers/{one['id']}/model-facts", params={"model": name})
    assert facts.status_code == 422, facts.text
    ok = client.patch(
        f"/api/conversations/{cid}",
        headers=OWN,
        json={"provider_id": one["id"], "model_id": "qwen/qwen-max"},
    )
    assert ok.status_code == 200, ok.text


@pytest.mark.parametrize("name", BAD)
def test_a_roles_model_and_its_preferred_list_refuse_it(make_client, name):
    client, _ = make_client([])
    one = local(client)
    role = next(r["id"] for r in client.get("/api/roles").json() if r["name"] == "Reviewer")
    for body in (
        {"provider_id": one["id"], "model_id": name},
        {"models": [{"provider_id": one["id"], "model_id": name}]},
    ):
        patched = client.patch(f"/api/roles/{role}", headers=OWN, json=body)
        assert patched.status_code == 422 and SAYS in patched.json()["detail"], patched.text


@pytest.mark.parametrize("name", BAD)
def test_a_compare_side_refuses_it(two, project_dir, name):  # noqa: F811
    client, providers = two([], [])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    refused = client.post(
        f"/api/conversations/{cid}/compare",
        json={
            "content": "x",
            "sides": [
                {"provider_id": providers[0]["id"]},
                {"provider_id": providers[1]["id"], "model_id": name},
            ],
        },
    )
    assert refused.status_code == 422 and SAYS in refused.json()["detail"], refused.text
    assert client.get(f"/api/conversations/{cid}").json()["runs"] == []


def test_a_name_a_server_lists_or_models_dev_carries_is_not_stored():
    rows, _ = catalog.fill("openai_compat", [], ["-x", "--flag", "fine-1"], {})
    assert [row["name"] for row in rows] == ["fine-1"]
    told = {
        "svc": {
            "id": "svc",
            "name": "Svc",
            "api": "https://svc.example/v1",
            "models": {"-bad": {"name": "-bad"}, "good-1": {"name": "good-1"}},
        }
    }
    assert list(models_dev.clean(told)["svc"]["models"]) == ["good-1"]


@pytest.mark.parametrize("kind", ["claude_cli", "codex_cli", "copilot_cli", "agy_cli"])
def test_a_row_from_before_the_rule_starts_no_cli(kind, tmp_path):
    provider = Provider(name="Old", kind=kind, executable="/nonexistent/never-started")
    with pytest.raises(NotListed, match=SAYS):
        allowed(provider, "--old")
    assert allowed(provider, "good-1") is None
    # Also where the provider's own default is the name, and through the registry.
    provider.default_model = "-dflt"
    with pytest.raises(NotListed, match=SAYS):
        allowed(provider, None)
    ours = Providers.__new__(Providers)
    ours.named, ours.override, ours._cache = {}, None, {}
    refused = ours.client(provider, "--old")
    with pytest.raises(NotListed, match=SAYS):
        asyncio.run(refused.info())
