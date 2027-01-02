"""Full auto's judge, its record and settings (0.1.9): the app's switch (0.1.11), on by default; the user's
Judge model, chosen from what may be asked now (`/api/judge`); a judge's card counted as its own
family; the lines not asked about again gone with their project; and the check of the user's words
(K-yargıç) asking the chosen model too."""

import pytest
from sqlalchemy import select

from app.config import load_settings
from app.db.models import OwnRequest
from app.llm.providers import looked_down
from app.main import create_app
from app.teams.roles import LEAD, find_role
from app.teams.team import would_run
from tests.fakes import ScriptedModel
from tests.keyed import NO_ORIGIN, OWN, TestClient
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_judge_pick import RISKY, provider
from tests.test_judge_scenarios import begin, refused_one


def test_the_app_has_the_judge_on_until_the_user_turns_it_off(client):
    assert client.get("/api/settings").json()["full_auto_judge"] is True
    off = {"full_auto_judge": False}
    assert client.patch("/api/settings", json=off, headers=NO_ORIGIN).status_code == 403
    assert client.patch("/api/settings", json=off, headers=OWN).json()["full_auto_judge"] is False
    assert client.get("/api/settings").json()["full_auto_judge"] is False


def test_the_judge_model_is_the_fast_tiers_first_until_the_user_chooses(client):
    assert client.get("/api/judge").json() == {
        "provider_id": None,
        "model_id": None,
        "now": None,
        "first": None,
        "closed_too": False,
        "choices": [],
    }
    fast = provider(client, "Fast", [{"name": "quick", "tier": "fast"}])
    big = provider(client, "Big", [{"name": "deep", "tier": "balanced"}, {"name": "plain"}])
    first = {
        "provider_id": fast["id"],
        "provider_name": "Fast",
        "model_id": "quick",
        "cli": False,
    }
    deep = {
        "provider_id": big["id"],
        "provider_name": "Big",
        "model_id": "deep",
        "cli": False,
    }
    said = client.get("/api/judge").json()
    assert said["now"] == first and said["provider_id"] is None
    assert said["choices"] == [{**first, "tier": "fast"}, {**deep, "tier": "balanced"}]
    chosen = {"provider_id": big["id"], "model_id": "deep"}
    # (the user's alone, and only of what is listed)
    assert client.put("/api/judge", json=chosen, headers=NO_ORIGIN).status_code == 403
    for wrong in ({**chosen, "model_id": "plain"}, {"provider_id": big["id"], "model_id": None}):
        assert client.put("/api/judge", json=wrong, headers=OWN).status_code == 422
    said = client.put("/api/judge", json=chosen, headers=OWN).json()
    assert (said["provider_id"], said["model_id"], said["now"]) == (big["id"], "deep", deep)
    # Review Focus 5: its provider closed to agents - the Fast tier's first, and the screen says so
    assert client.patch(
        f"/api/providers/{big['id']}", json={"for_agents": False}, headers=OWN
    ).is_success
    said = client.get("/api/judge").json()
    assert said["provider_id"] == big["id"] and said["now"] == first
    none = client.put("/api/judge", json={"provider_id": None, "model_id": None}, headers=OWN)
    assert none.json()["provider_id"] is None and none.json()["now"] == first
    # (the user's preferences untouched by it)
    assert client.get("/api/preferences").json()["text"] is None


@pytest.mark.no_po
@pytest.mark.judge
def test_full_auto_s_judge_asks_the_chosen_model(settings_env, wait_run, project_dir):
    lead = ScriptedModel([cmd("python gen.py"), text("left it")])
    quick = ScriptedModel([], model_id="quick")
    deep = ScriptedModel([RISKY], model_id="deep")
    app = create_app(load_settings(settings_env), model=lead, clients={"Fast": quick, "Big": deep})
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        provider(client, "Fast", [{"name": "quick", "tier": "fast"}])
        big = provider(client, "Big", [{"name": "deep", "tier": "strongest"}])
        chosen = {"provider_id": big["id"], "model_id": "deep"}
        assert client.put("/api/judge", json=chosen, headers=OWN).status_code == 200
        _, cid, run_id = begin(client, project_dir, "tidy up")
        refused_one(client, cid, run_id, wait_run)
        assert quick.calls == [] and len(deep.calls) == 1
        with client.app.state.session_factory() as session:
            (own,) = session.scalars(select(OwnRequest).where(OwnRequest.run_id == run_id)).all()
            assert (own.provider_name, own.model_id) == ("Big", "deep")


@pytest.mark.parametrize("by", ["provider", "model"])
def test_a_judge_model_closed_to_agents_is_asked_with_the_users_switch_on(client, by):
    """The switch is the Judge model's alone: no agent, no fallback and no Advisor gets it."""
    fast = provider(client, "Fast", [{"name": "quick", "tier": "fast"}])
    big = provider(client, "Big", [{"name": "deep", "tier": "fast", "agents": True}])
    chosen = {"provider_id": big["id"], "model_id": "deep"}
    assert client.put("/api/judge", json=chosen, headers=OWN).status_code == 200
    # (by its model: as the Models page closes a provider, its one model's switch off)
    closed = {
        "provider": {"for_agents": False},
        "model": {"changed": [{"name": "deep", "agents": False}]},
    }[by]
    shut = client.patch(f"/api/providers/{big['id']}", json=closed, headers=OWN).json()
    assert shut["for_agents"] is False
    said = client.get("/api/judge").json()
    assert (said["now"]["model_id"], said["closed_too"]) == ("quick", False)
    on = {"closed_too": True}
    assert client.put("/api/judge", json=on, headers=NO_ORIGIN).status_code == 403
    said = client.put("/api/judge", json=on, headers=OWN).json()
    # (the choice itself was not sent: it stays)
    assert (said["model_id"], said["now"]["model_id"], said["closed_too"]) == ("deep", "deep", True)
    assert said["first"]["model_id"] == "quick"
    assert [one["model_id"] for one in said["choices"]] == ["quick", "deep"]
    assert [one["model_id"] for one in client.get("/api/advisor").json()["choices"]] == ["quick"]
    assert client.put("/api/advisor", json=chosen, headers=OWN).status_code == 422
    with client.app.state.session_factory() as session:
        would = would_run(session, find_role(session, LEAD), None)
        assert "Big" not in [one.name for one in would.pick_from]
        # (down: passed over as any other)
        looked_down(session)[big["id"]] = ("not answering", None)
    assert client.get("/api/judge").json()["now"]["model_id"] == "quick"
    with client.app.state.session_factory() as session:
        looked_down(session).clear()
    # (none chosen: the switch gives nobody a closed model)
    client.patch(f"/api/providers/{fast['id']}", json={"enabled": False}, headers=OWN)
    none = {"provider_id": None, "model_id": None}
    said = client.put("/api/judge", json=none, headers=OWN).json()
    assert (said["now"], said["closed_too"]) == (None, True)
    said = client.put("/api/judge", json={**chosen, "closed_too": False}, headers=OWN)
    assert said.status_code == 422  # (closed again, it may not be chosen - and nothing was saved)
    assert client.get("/api/judge").json()["closed_too"] is True


@pytest.mark.no_po
@pytest.mark.judge
def test_on_a_new_install_the_judge_asks_the_fast_model_of_a_cli_with_no_list(
    settings_env, wait_run, project_dir
):
    """Claude Code as KOLONİ adds it by itself: no models, so no tier - and nobody was asked."""
    lead = ScriptedModel([cmd("python gen.py"), text("left it")])
    haiku = ScriptedModel([RISKY], model_id="haiku")
    app = create_app(load_settings(settings_env), model=lead, clients={"Claude Code": haiku})
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        found = {"name": "Claude Code", "kind": "claude_cli", "for_agents": True}
        assert client.post("/api/providers", json=found, headers=OWN).status_code == 201
        _, cid, run_id = begin(client, project_dir, "tidy up")
        refused_one(client, cid, run_id, wait_run)
        assert len(haiku.calls) == 1
        with client.app.state.session_factory() as session:
            (own,) = session.scalars(select(OwnRequest).where(OwnRequest.run_id == run_id)).all()
            assert (own.provider_name, own.model_id) == ("Claude Code", "haiku")
