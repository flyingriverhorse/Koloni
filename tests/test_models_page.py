"""What the Models page alone asks: one model's row changed by itself, its last jobs with why it
was picked, and the last full reading of a provider given back with nobody asked."""

import pytest

from app.api import providers as api
from app.db.models import Conversation, Project, Provider
from app.llm import catalog, own_models
from tests.kept_helpers import WHY, spawn
from tests.keyed import NO_ORIGIN
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_claim_scenarios import ORIGIN
from tests.test_handoff import ended
from tests.test_spawn import begin, step
from tests.test_team import results, team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import tiered
from tests.test_topics import db

pytestmark = pytest.mark.no_po


def fast_of(client):
    return next(p for p in client.get("/api/providers").json() if p["name"] == "Fast")


def change(client, provider, headers=None, **row):
    return client.patch(
        f"/api/providers/{provider['id']}/model", json=row, headers=headers or {"Origin": ORIGIN}
    )


def test_one_model_s_change_leaves_every_other_row_as_it_is_kept_now(team):  # noqa: F811
    client, _default, _fast = team([])
    fast = fast_of(client)
    # (Changed elsewhere since a page was read: nothing of it is sent by the other row's change.)
    assert change(client, fast, name="deep", tier="strongest", note="from the chat").is_success
    assert change(client, fast, name="quick", note="only small things").is_success
    assert change(client, fast, name="quick", tier="fast").is_success
    rows = {m["name"]: m for m in fast_of(client)["models"]}
    assert (rows["deep"]["tier"], rows["deep"]["note"]) == ("strongest", "from the chat")
    assert (rows["quick"]["tier"], rows["quick"]["note"]) == ("fast", "only small things")
    # An empty note takes it away.
    assert change(client, fast, name="quick", note=None).is_success
    assert fast_of(client)["models"][0]["note"] is None


def test_a_model_added_or_taken_off_in_an_old_window_leaves_the_others_as_they_are_now(team):  # noqa: F811
    client, _default, _fast = team([])
    fast = fast_of(client)

    def send(**what):
        said = client.patch(f"/api/providers/{fast['id']}", json=what, headers={"Origin": ORIGIN})
        assert said.is_success, said.text
        return {m["name"]: m for m in said.json()["models"]}

    # Another window since this one was read: a tier, an Agents switch, and a model of its own.
    send(changed=[{"name": "deep", "tier": "strongest", "agents": False}, {"name": "theirs"}])
    rows = send(changed=[{"name": "mine"}], removed=["quick"])
    assert list(rows) == ["deep", "theirs", "mine"]
    assert (rows["deep"]["tier"], rows["deep"]["agents"]) == ("strongest", False)
    # (One added says of agents what its provider does; one added twice keeps what it has.)
    assert rows["mine"]["agents"] is True
    assert send(changed=[{"name": "deep"}])["deep"]["tier"] == "strongest"
    # Its last model for agents taken off, the provider is closed to them.
    send(removed=["theirs", "mine", "gone"])
    assert fast_of(client)["for_agents"] is False
    # "Only these models" still needs one.
    client.patch(f"/api/providers/{fast['id']}", json={"only_listed": True})
    refused = client.patch(f"/api/providers/{fast['id']}", json={"removed": ["deep"]})
    assert refused.status_code == 422 and fast_of(client)["models"][0]["name"] == "deep"


def test_one_model_s_change_is_the_user_s_own_page_s_and_of_a_model_on_the_list(team):  # noqa: F811
    client, _default, _fast = team([])
    fast = fast_of(client)
    assert change(client, fast, headers=NO_ORIGIN, name="quick", tier="fast").status_code == 403
    assert change(client, fast, name="gone", tier="fast").status_code == 404
    assert change(client, fast, name="quick", note="x" * 500).status_code == 422
    # KOLONİ's own word for an off is never taken from the page.
    off = change(client, fast, name="quick", enabled=False, off_why="made up").json()["models"][0]
    assert (off["enabled"], off["off_why"]) == (False, None)


def test_agents_on_one_model_opens_the_provider_for_that_one_alone(team):  # noqa: F811
    client, _default, _fast = team([])
    codex = team.providers["Paid Api"]
    rows = {"models": [{"name": "gold", "agents": True}, {"name": "tin", "agents": True}]}
    client.patch(f"/api/providers/{codex['id']}", json=rows, headers={"Origin": ORIGIN})
    client.patch(
        f"/api/providers/{codex['id']}", json={"for_agents": False}, headers={"Origin": ORIGIN}
    )
    told = change(client, codex, name="gold", agents=True).json()
    assert told["for_agents"] and [m["agents"] for m in told["models"]] == [True, False]
    told = change(client, codex, name="gold", agents=False).json()
    assert not told["for_agents"]


def test_lately_says_the_jobs_and_why_as_recorded(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team(
        [step(spawn("Coder", "balanced", WHY)), text("done")], [text("fixed")]
    )
    tiered(team, client)
    fast, model = fast_of(client), "fast-model"  # (as the stub says it answered)
    rows = {"models": [{"name": model, "tier": "balanced"}, {"name": "quick", "tier": "fast"}]}
    client.patch(f"/api/providers/{fast['id']}", json=rows)
    url = f"/api/providers/{fast['id']}/lately"
    assert client.get(url, params={"model": model}).json() == {"days": 30, "count": 0, "jobs": []}
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    told = client.get(url, params={"model": model}).json()
    (job,) = told["jobs"]
    assert (told["count"], job["conversation_id"], job["role_name"]) == (1, cid, "Coder")
    assert (job["why"], job["status"], job["taken"]) == (WHY, "completed", None)
    # Another model of the provider had none: nothing is made up for it.
    assert client.get(url, params={"model": "quick"}).json()["count"] == 0


@pytest.mark.parametrize("off", [{"agents": False}, {"enabled": False}])
def test_a_model_s_jobs_are_counted_the_same_once_it_is_closed_to_agents(client, project_dir, off):
    full = "claude-opus-5-5"
    with db(client) as session:
        rows = [{"name": name, "agents": True} for name in ("haiku", full)]
        on = {"name": "Claude", "kind": "claude_cli", "for_agents": True, "models": rows}
        session.add(claude := Provider(**on))
        session.add(project := Project(name="p", root_path=str(project_dir)))
        session.flush()
        session.add(talk := Conversation(project_id=project.id))
        session.flush()
        # (As its CLI reports it, in full, and as it was asked for.)
        for model in ("claude-haiku-5-5", "claude-haiku-5-5-20261001", "haiku", full, full):
            ended(session, talk.id, "t", provider_name="Claude", model_id=model)
        session.commit()
        provider = {"id": claude.id}

    def counts():
        url = f"/api/providers/{provider['id']}/lately"
        return [client.get(url, params={"model": m}).json()["count"] for m in ("haiku", full)]

    assert counts() == [3, 2]
    for name in ("haiku", full):
        assert change(client, provider, name=name, **off).is_success
    assert counts() == [3, 2]


def test_the_free_reading_gives_back_the_last_full_one_until_it_is_reached_otherwise(
    team,  # noqa: F811
    monkeypatch,
):
    client, _default, _fast = team([])
    fast = fast_of(client)
    asked = []

    async def listed(address, key):
        asked.append(address)
        return ["quick"]

    monkeypatch.setattr(api, "served_models", listed)
    url = f"/api/providers/{fast['id']}/availability"
    assert client.get(f"{url}?free=true").json()["models"] == []
    full = client.get(url).json()
    assert client.get(f"{url}?free=true").json() == full and len(asked) == 1
    states = {m["name"]: m["state"] for m in full["models"]}
    assert (states["quick"], states["deep"]) == ("usable", "unusable")
    moved = {"base_url": "https://moved.example.com/v1"}
    client.patch(f"/api/providers/{fast['id']}", json=moved, headers={"Origin": ORIGIN})
    assert client.get(f"{url}?free=true").json()["models"] == []


def test_each_model_s_window_is_said_with_nobody_asked_and_an_unknown_one_stays_unknown(
    team,  # noqa: F811
    monkeypatch,
):
    client, _default, _fast = team([])
    fast = fast_of(client)
    models = [{"name": "no-such-model"}]
    client.patch(
        f"/api/providers/{fast['id']}", json={"models": models}, headers={"Origin": ORIGIN}
    )
    told = client.get("/api/models/known").json()
    assert told["stock_notes"] == list(catalog.NOTES.values())
    mine = {m["name"]: m for m in told["models"] if m["provider_id"] == fast["id"]}
    assert mine["no-such-model"] == {
        "provider_id": fast["id"],
        "name": "no-such-model",
        "window": None,
        "retired": False,
    }
    # Codex's own list says its window: before models.dev's.
    codex = client.post(
        "/api/providers",
        json={
            "name": "Codex 2",
            "kind": "codex_cli",
            "default_model": "",
            "models": [{"name": "gpt-6-luna"}],
        },
        headers={"Origin": ORIGIN},
    ).json()
    kept = own_models.Kept(
        (), [{"name": "gpt-6-luna", "resolved": None, "efforts": None}], "", 0, {}
    )
    kept.windows["gpt-6-luna"] = 272_000, None
    monkeypatch.setitem(own_models._kept, codex["id"], kept)
    said = client.get("/api/models/known").json()["models"]
    assert [m["window"] for m in said if m["provider_id"] == codex["id"]] == [272_000]


def test_a_model_saved_with_its_level_is_usable_where_agy_lists_its_model(
    agy_app,  # noqa: F811
    monkeypatch,
):
    # (Whether this machine has an agy is not the test's business: the stand-in answers.)
    monkeypatch.setattr(api.catalog, "installed", lambda kind, executable: True)
    levels = [[f"gemini-a-{level}", f"Gemini A ({level})"] for level in ("low", "high")]
    saved = [{"name": "gemini-a-high"}, {"name": "gemini-b-high"}]
    client, provider, _ = agy_app([], models=levels, provider={"models": saved})
    told = client.get(f"/api/providers/{provider['id']}/availability").json()
    states = {row["name"]: row["state"] for row in told["models"]}
    assert states["gemini-a"] == states["gemini-a-high"] == "usable"
    assert states["gemini-b-high"] == "unusable"
