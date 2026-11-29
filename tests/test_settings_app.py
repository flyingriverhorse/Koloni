"""The app's settings (Settings in one place, slice 2): How agents work and When you're asked,
the same in every project and chat - `GET` / `PATCH /api/settings`, changed from the app's own
page only, checked as a project's were; every open chat is told; what migration 0200 merged is
said until the user's OK."""

import pytest
from pydantic import ValidationError

from app.db.settings_models import app_settings
from tests.keyed import NO_ORIGIN, OWN

ONE_EACH = {
    "lead_work": "itself",
    "suggest_tasks": False,
    "suggest_tier": "balanced",
    "full_auto_judge": False,
    "judge_words": True,
    "judge_risky": "ask",
    "when_away": "waits",
    "away_minutes": 30,
    "spawn_approval": "always",
    "disposable_deletes": True,
    "longest_command": 45,
    "hide_secrets": False,
    "canary": False,
}


def test_a_new_app_has_a_projects_defaults_and_nothing_merged(client):
    got = client.get("/api/settings").json()
    assert got == {
        "lead_work": "delegates",
        "suggest_tasks": True,
        "suggest_tier": "fast",
        "full_auto_check": "ask",
        "full_auto_judge": True,
        "judge_words": False,
        "judge_risky": "refuse",
        "when_away": "lead",
        "away_minutes": 5,
        "spawn_approval": "auto",
        "disposable_deletes": False,
        "longest_command": 10,
        "hide_secrets": True,
        "canary": True,
        "merged": {},
        "merged_seen_at": None,
    }


@pytest.mark.parametrize(("name", "value"), ONE_EACH.items())
def test_only_the_apps_own_page_changes_a_setting(client, name, value):
    before = client.get("/api/settings").json()
    for headers in (None, NO_ORIGIN, {"Origin": "http://evil.example"}):
        refused = client.patch("/api/settings", json={name: value}, headers=headers)
        assert refused.status_code == 403, (headers, refused.text)
    assert client.get("/api/settings").json() == before
    saved = client.patch("/api/settings", json={name: value}, headers=OWN)
    assert saved.status_code == 200, saved.text
    assert saved.json()[name] == value
    assert client.get("/api/settings").json() == {**before, name: value}


def test_the_merged_note_is_seen_from_the_apps_own_page_only(client):
    assert client.post("/api/settings/merged/seen").status_code == 403
    assert client.post("/api/settings/merged/seen", headers=NO_ORIGIN).status_code == 403
    assert client.get("/api/settings").json()["merged_seen_at"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"lead_work": "x"},
        {"suggest_tier": "x"},
        {"judge_risky": "run"},
        {"when_away": "never"},
        {"spawn_approval": "sometimes"},
        {"away_minutes": -1},
        {"away_minutes": 1441},
        {"away_minutes": True},
        {"away_minutes": "10"},
        {"longest_command": 9},
        {"longest_command": 61},
        {"longest_command": True},
        {"longest_command": 30.5},
        # (the old carrier is read only; a project's own setting is not one of these)
        {"full_auto_check": "judge"},
        {"pass_env": "X"},
        {"merged": {}},
        {"merged_seen_at": None},
        {"spawn_max_agents": 3},
    ],
)
def test_values_are_checked_as_a_projects_were(client, body):
    before = client.get("/api/settings").json()
    refused = client.patch("/api/settings", json={**body, "canary": False}, headers=OWN)
    assert refused.status_code == 422, refused.text
    assert client.get("/api/settings").json() == before


def test_every_chat_is_told(client, project_dir, monkeypatch):
    told = []
    monkeypatch.setattr(
        client.app.state.bus,
        "emit_transient",
        lambda cid, kind, payload: told.append((cid, kind, payload)),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    in_project = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    plain = client.post("/api/conversations", headers=OWN).json()["id"]
    put_away = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{put_away}", json={"archived": True}, headers=OWN
        ).status_code
        == 200
    )
    # (refused, empty or the same as saved: nobody is told)
    client.patch("/api/settings", json={"spawn_approval": "always"})
    client.patch("/api/settings", json={"spawn_approval": "often"}, headers=OWN)
    client.patch("/api/settings", json={}, headers=OWN)
    client.patch("/api/settings", json={"spawn_approval": "auto"}, headers=OWN)
    assert told == []
    saved = client.patch("/api/settings", json={"spawn_approval": "always"}, headers=OWN)
    assert sorted((cid, kind, payload["spawn_approval"]) for cid, kind, payload in told) == sorted(
        [(in_project, "settings.changed", "always"), (plain, "settings.changed", "always")]
    )
    assert all(payload == saved.json() for _cid, _kind, payload in told)


def test_the_merged_note_is_said_until_seen(client):
    line = {"kept": True, "why": "safer", "projects": {"a1": True, "b2": False}}
    with client.app.state.session_factory() as session:
        app_settings(session).merged = {"full_auto_judge": line}
        session.commit()
    got = client.get("/api/settings").json()
    assert (got["merged"], got["merged_seen_at"]) == ({"full_auto_judge": line}, None)
    first = client.post("/api/settings/merged/seen", headers=OWN)
    assert first.status_code == 200, first.text
    seen = first.json()["merged_seen_at"]
    assert seen is not None
    # (a second OK keeps the first time; what was merged stays - going back needs it)
    again = client.post("/api/settings/merged/seen", headers=OWN).json()
    assert (again["merged_seen_at"], again["merged"]) == (seen, {"full_auto_judge": line})


def test_a_real_migration_0200_recorded_is_said(client):
    """2.5 in a project's switch was recorded as read: the answer carries it, and a PATCH too."""
    line = {"kept": True, "why": "safer", "projects": {"a1": 2.5, "b2": False}}
    with client.app.state.session_factory() as session:
        app_settings(session).merged = {"full_auto_judge": line}
        session.commit()
    assert client.get("/api/settings").json()["merged"] == {"full_auto_judge": line}
    saved = client.patch("/api/settings", json={"canary": False}, headers=OWN)
    assert (saved.status_code, saved.json()["merged"]) == (200, {"full_auto_judge": line})


@pytest.mark.parametrize("call", ["patch", "seen"])
def test_an_answer_that_cannot_be_made_saves_nothing(client, call):
    """The answer is made before the commit: where it cannot be (a `merged` not as 0200 writes
    it), the change is not kept - never saved and then a failure."""
    with client.app.state.session_factory() as session:
        app_settings(session).merged = {"lead_work": {"kept": "itself", "why": "?", "projects": {}}}
        session.commit()
    with pytest.raises(ValidationError):
        if call == "patch":
            client.patch("/api/settings", json={"lead_work": "itself"}, headers=OWN)
        else:
            client.post("/api/settings/merged/seen", headers=OWN)
    with client.app.state.session_factory() as session:
        own = app_settings(session)
        assert (own.lead_work, own.merged_seen_at) == ("delegates", None)


@pytest.mark.parametrize(
    ("name", "value"),
    [("lead_work", "itself"), ("when_away", "lead"), ("spawn_approval", "never")]
    + [("full_auto_judge", False), ("disposable_deletes", True), ("hide_secrets", False)],
)
def test_a_chat_or_a_project_cannot_set_them(client, project_dir, name, value):
    """Refused (422) - never a 200 that wrote nothing - from the app's own page too; and a
    project's PATCH with one of them changes nothing else either."""
    before = client.get("/api/settings").json()
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    chat = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    plain = client.post("/api/conversations", headers=OWN).json()["id"]
    # (`request`: past keyed.py, which sends these where Settings sends them)
    for url in (
        f"/api/conversations/{chat}",
        f"/api/conversations/{plain}",
        f"/api/projects/{pid}",
    ):
        for headers in (OWN, None):
            sent = client.request("PATCH", url, json={name: value, "title": "t"}, headers=headers)
            assert sent.status_code == 422 and name in sent.text, (url, sent.text)
    refused = client.request(
        "PATCH", f"/api/projects/{pid}", json={name: value, "search_agy": True}, headers=OWN
    )
    assert refused.status_code == 422
    assert client.get(f"/api/projects/{pid}").json()["search_agy"] is False
    assert client.get(f"/api/conversations/{plain}").json()["conversation"]["title"] != "t"
    assert client.get("/api/settings").json() == before


def test_a_chat_with_no_folder_follows_the_app(make_client):
    """Q4 (the user's yes): a plain chat follows the app - a sub-agent asks as the app says, and
    the Orchestrator answers for the user after the app's minutes (it always waited before)."""
    from tests.test_agent_writes import wait_status
    from tests.test_chat_flow import text
    from tests.test_lead_decides import CODER, held, lead_timers

    client, _model = make_client([CODER, text("never reached")])
    clock = held(client)
    app = {"spawn_approval": "always", "when_away": "lead", "away_minutes": 10}
    assert client.patch("/api/settings", json=app, headers=OWN).status_code == 200
    cid = client.post("/api/conversations", headers=OWN).json()["id"]
    level = {"permission_mode": "auto_edit"}
    assert client.patch(f"/api/conversations/{cid}", json=level, headers=OWN).status_code == 200
    client.post(f"/api/conversations/{cid}/messages", json={"content": "sort it"}, headers=OWN)
    # (Always ask: opening the Coder waits for the user - at Auto-edit "Ask when it matters" would not)
    wait_status(client, cid, "waiting_approval")
    # (the Orchestrator may answer it once it waited the app's 10 minutes)
    assert len(lead_timers(client.app.state.runner.call_later, 600.0)) == 1, clock.set
