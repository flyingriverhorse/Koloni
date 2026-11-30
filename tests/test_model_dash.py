"""A model's name cannot start with "-": it reaches a CLI as the value after --model, and
nobody's model is named like an option. Refused wherever a name is saved, skipped in a remote
list, and, for a row from before this rule, refused where a client is made."""

import asyncio

import pytest

from app.config import load_settings
from app.db.models import Provider, Role
from app.llm import catalog, models_dev
from app.llm.providers import NotListed, Providers, Refused, allowed
from app.teams.team import choose, describe, guide
from tests.test_claude_native import (  # noqa: F401  (claude_app: a fixture)
    CHECKER,
    MEASURED,
    ORIGIN,
    agents_given,
    claude_app,
    turn,
)
from tests.test_compare_scenarios import two  # noqa: F401  (the fixture)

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


def test_a_row_from_before_the_rule_starts_no_cli(settings_env, monkeypatch):
    ours = Providers(load_settings(settings_env))

    def reached(*_a, **_k):
        raise AssertionError("a client was built for a name starting with '-'")

    monkeypatch.setattr(ours, "_build", reached)
    for kind in ("claude_cli", "codex_cli", "copilot_cli", "agy_cli"):
        provider = Provider(name="Old", kind=kind, executable="/nonexistent/never-started")
        with pytest.raises(NotListed, match=SAYS):
            allowed(provider, "--old")
        assert allowed(provider, "good-1") is None
        assert isinstance(ours.client(provider, "--old"), Refused)
        provider.default_model = "-dflt"  # (the provider's own default is the name)
        assert isinstance(ours.client(provider, None), Refused)
    with pytest.raises(NotListed, match=SAYS):
        asyncio.run(ours.client(provider, "--old").info())


# --- the review's second round: the --agents channel, old rows, and the routes around them ---


def _inside(client, provider, wait_run, project_dir, claude_app, model, listed=None, row=None):
    if listed is not None:
        patched = client.patch(
            f"/api/providers/{provider['id']}",
            headers=OWN,
            json={"default_model": "claude-sonnet-5", "models": listed, "only_listed": True},
        )
        assert patched.status_code == 200, patched.text
    made = client.post(
        "/api/roles",
        json={**CHECKER, "provider_id": provider["id"], "model_id": model},
        headers={"Origin": ORIGIN},
    )
    assert made.status_code == 201, made.text
    if row:  # (an old row, written before the rule)
        with client.app.state.session_factory() as session:
            session.get(Role, made.json()["id"]).model_id = row
            session.commit()
    turn(client, project_dir, provider, wait_run)
    return agents_given(claude_app.record()["argv"])["koloni-checker"]


@pytest.mark.parametrize(
    ("model", "listed", "row", "kept"),
    [
        ("claude-haiku-5", None, "-x", False),  # an old row
        ("claude-haiku-5", [{"name": "claude-sonnet-5"}, {"name": "claude-haiku-5"}], None, True),
        ("claude-haiku-5", [{"name": "claude-sonnet-5"}], None, False),  # not in "Only these"
        (
            "claude-haiku-5",
            [{"name": "claude-sonnet-5"}, {"name": "claude-haiku-5", "enabled": False}],
            None,
            False,
        ),  # switched off
    ],
)
def test_a_role_inside_claude_code_is_given_its_model_only_where_it_may_run(
    claude_app, wait_run, project_dir, model, listed, row, kept
):
    client, provider, _ = claude_app([{"say": "Done."}], version=MEASURED)
    given = _inside(client, provider, wait_run, project_dir, claude_app, model, listed, row)
    assert ("model" in given) is kept, given
    assert not kept or given["model"] == model


def test_a_patch_that_leaves_the_models_alone_is_not_refused_for_an_old_row(make_client):
    client, _ = make_client([])
    one = local(client)
    with client.app.state.session_factory() as session:
        session.get(Provider, one["id"]).models = [{"name": "-old", "agents": True}]
        session.commit()
    ok = client.patch(f"/api/providers/{one['id']}", headers=OWN, json={"note": "hello"})
    assert ok.status_code == 200, ok.text
    sent = client.patch(
        f"/api/providers/{one['id']}", headers=OWN, json={"models": [{"name": "-old"}]}
    )
    assert sent.status_code == 422 and SAYS in sent.json()["detail"]
    with client.app.state.session_factory() as session:
        session.get(Provider, one["id"]).default_model = "-old"
        session.commit()
    again = client.patch(f"/api/providers/{one['id']}", headers=OWN, json={"default_model": "-old"})
    assert again.status_code == 422 and "change the default model" in again.json()["detail"]


def test_an_old_name_can_still_be_forgotten(make_client):
    client, _ = make_client([])
    one = local(client)
    gone = client.delete(
        f"/api/providers/{one['id']}/tried-inputs", headers=OWN, params={"model": "-old"}
    )
    assert gone.status_code == 204, gone.text


def test_fill_does_not_bring_an_old_row_back_nor_offer_a_dashed_name():
    rows, _ = catalog.fill("openai_compat", [{"name": "-x"}], ["fine-1", "-y"], {})
    assert {row["name"] for row in rows} == {"fine-1"}
    named, _ = catalog.fill("anthropic", [], [], {})
    assert not any(row["name"].startswith("-") for row in named)


def test_fill_all_save_is_not_failed_by_an_old_row_the_page_sends_back(make_client):
    client, _ = make_client([])
    one = local(client)
    with client.app.state.session_factory() as session:
        session.get(Provider, one["id"]).models = [
            {"name": "-old", "agents": True},
            {"name": "keep-1", "agents": True},
        ]
        session.commit()
    shown = next(
        p
        for p in client.post("/api/providers/fill-all", headers=OWN).json()["providers"]
        if p["id"] == one["id"]
    )
    # (A provider with no catalogue keeps its stored rows in the proposal, the old one too.)
    sent = [{"name": m["name"]} for m in shown["models"]]
    assert "-old" in [m["name"] for m in sent]
    ok = client.post(
        "/api/providers/fill-all/save",
        headers=OWN,
        json={
            "providers": [{"id": one["id"], "for_agents": not shown["for_agents"], "models": sent}]
        },
    )
    assert ok.status_code == 200, ok.text
    assert [m["name"] for m in local(client)["models"]] == ["keep-1"]
    bad = client.post(
        "/api/providers/fill-all/save",
        headers=OWN,
        json={"providers": [{"id": one["id"], "for_agents": True, "models": [{"name": "-new"}]}]},
    )
    assert bad.status_code == 422 and SAYS in bad.json()["detail"], bad.text


def test_fill_all_adds_nothing_for_an_only_listed_provider_whose_old_row_is_dropped(make_client):
    client, _ = make_client([])
    made = client.post(
        "/api/providers",
        headers=OWN,
        json={"name": "Claude", "kind": "claude_cli", "models": [{"name": "mine-1"}]},
    )
    assert made.status_code == 201, made.text
    with client.app.state.session_factory() as session:
        row = session.get(Provider, made.json()["id"])
        row.models = [{"name": "-x", "agents": True}, {"name": "mine-1", "agents": True}]
        row.only_listed = True
        session.commit()
    shown = next(
        p
        for p in client.post("/api/providers/fill-all", headers=OWN).json()["providers"]
        if p["id"] == made.json()["id"]
    )
    assert [m["name"] for m in shown["models"]] == ["mine-1"]


def test_a_catalogue_fill_of_an_account_that_listed_nothing_adds_nothing(make_client, settings_env):
    from types import SimpleNamespace

    from app.api import providers as api

    client, _ = make_client([])
    provider = Provider(
        name="Cop",
        kind="copilot_cli",
        models=[{"name": "-x", "agents": True}, {"name": "mine-1", "agents": True}],
        offers={"models": [], "tiers": []},
    )
    state = SimpleNamespace(settings=load_settings(settings_env), providers=None)
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    rows, left = asyncio.run(api._fill(provider, request))
    assert [row["name"] for row in rows] == ["mine-1"] and left == 0


def test_the_models_pages_own_list_leaves_out_a_dashed_name(make_client, monkeypatch):
    from app.api import providers as api

    client, _ = make_client([])
    one = local(client)

    async def own(provider, providers):
        return ["-x", "fine-1"], None, False

    monkeypatch.setattr(api, "_own_list", own)
    got = client.get(f"/api/providers/{one['id']}/models").json()["models"]
    assert "fine-1" in got and "-x" not in got
    with client.app.state.session_factory() as session:
        listed, _ = asyncio.run(api._listed_by(session.get(Provider, one["id"]), None))
    assert listed == ["fine-1"]


def test_a_role_listing_a_provider_with_only_old_rows_is_told_why(make_client):
    client, _ = make_client([])
    one = local(client)
    with client.app.state.session_factory() as session:
        row = session.get(Provider, one["id"])
        row.for_agents, row.models = True, [{"name": "-x", "agents": True}]
        session.commit()
    role = next(r["id"] for r in client.get("/api/roles").json() if r["name"] == "Reviewer")
    refused = client.patch(
        f"/api/roles/{role}",
        headers=OWN,
        json={"models": [{"provider_id": one["id"], "model_id": "fine-1"}]},
    )
    assert refused.status_code == 422 and "no model" in refused.json()["detail"], refused.text


def test_a_role_post_refuses_a_dashed_model(make_client):
    client, _ = make_client([])
    one = local(client)
    made = client.post(
        "/api/roles",
        headers=OWN,
        json={**CHECKER, "provider_id": one["id"], "model_id": "-x", "inside_cli": False},
    )
    assert made.status_code == 422 and SAYS in made.json()["detail"], made.text


def test_the_guide_passes_over_an_old_dashed_row(make_client):
    client, _ = make_client([])
    one = local(client)
    with client.app.state.session_factory() as session:
        row = session.get(Provider, one["id"])
        row.for_agents = True
        row.default_model = "-dflt"
        row.models = [
            {"name": "-x", "agents": True, "tier": "strongest", "order": 0},
            {"name": "next-1", "agents": True, "tier": "strongest", "order": 1},
        ]
        session.commit()
        entries = guide([row])
        assert [name for name, _note in entries[0].models] == ["next-1"]
        assert entries[0].default is None and entries[0].must_name
        assert "-x" not in describe(entries) and "-dflt" not in describe(entries)
        assert [name for name, _tier in entries[0].tiers] == ["next-1"]
        with pytest.raises(ValueError):
            choose(entries, entries[0].name, "-x")


def test_knowledge_learn_with_refuses_a_dashed_model(make_client, project_dir):
    client, _ = make_client([])
    one = local(client)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    bad = client.post(
        f"/api/projects/{pid}/knowledge",
        headers=OWN,
        json={
            "topic": "x",
            "sources": ["research: x"],
            "learn_with": {"provider_id": one["id"], "model_id": "-x"},
        },
    )
    assert bad.status_code == 422 and SAYS in bad.json()["detail"], bad.text
