"""The app's settings (Settings in one place, slices 2 and 3): How agents work, When you're
asked, When the work is done, Limits and money, Memory and web and Notifications, the same in every
project and chat - `GET` / `PATCH /api/settings`, changed from the app's own page only, checked as
a project's were; every open chat is told."""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

import app.toolbox.web
from app.db.models import Project, now
from app.db.settings_models import app_settings
from app.nights.clock import local_day
from app.shapes.schemas_settings import AppSettingsPatch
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
    "after_change": "tests",
    "fix_rounds": 3,
    "stronger_model": False,
    "git_commit": True,
    "check_kinds": {"ui": True},
    "monthly_budget": 12.5,
    "turn_token_limit": 5000,
    "max_agents": 3,
    "spawn_max_parallel": 4,
    "spawn_max_depth": 3,
    "spawn_max_agents": 10,
    "discussion_budget": 9000,
    "candidates_most": 5,
    "evolve_rounds": 2,
    "auto_notes": True,
    "search_url": "http://127.0.0.1:9/search",
    "search_order": "cli",
    "search_agy": True,
    "notify_desktop": True,
    # (slice 4: the model's two are tried with a provider, which a test makes: test_new_chat_start)
    "new_chat_mode": "full_auto",
    "new_chat_plan_first": True,
    "new_chat_lead_auto": True,
}
# Slice 2's (How agents work, When you're asked): slice 3's are the rest of ONE_EACH.
SLICE_2 = {
    "lead_work",
    "suggest_tasks",
    "suggest_tier",
    "full_auto_judge",
    "judge_words",
    "judge_risky",
    "when_away",
    "away_minutes",
    "spawn_approval",
    "disposable_deletes",
    "longest_command",
    "hide_secrets",
    "canary",
}
# Those that may be none, and what null leaves (none; fix rounds: until it passes). The search
# address too: GET says null for none, and what GET said is sent back as it is.
NULL_CLEARS = (
    "monthly_budget",
    "turn_token_limit",
    "max_agents",
    "discussion_budget",
    "search_url",
)


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)


def test_a_new_app_has_a_projects_defaults(client):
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
        "longest_command": 0,
        "hide_secrets": True,
        "canary": True,
        "after_change": "check",
        "fix_rounds": None,
        "stronger_model": True,
        "git_commit": False,
        "check_kinds": {},
        "review_lines": 80,
        "review_files": 3,
        "after_change_from_off": False,
        "monthly_budget": None,
        "turn_token_limit": None,
        "max_agents": None,
        "spawn_max_parallel": 2,
        "spawn_max_depth": 2,
        "spawn_max_agents": 6,
        "discussion_budget": None,
        "candidates_most": 3,
        "evolve_rounds": 4,
        "auto_notes": False,
        "search_url": None,
        "search_order": "builtin",
        "search_agy": False,
        "notify_desktop": False,
        "day_note_at": None,
        "new_chat_mode": "ask",
        "new_chat_plan_first": False,
        "new_chat_provider_id": None,
        "new_chat_model_id": None,
        "new_chat_lead_auto": False,
    }


@pytest.mark.parametrize(("name", "value"), ONE_EACH.items())
def test_only_the_apps_own_page_changes_a_setting(client, desktop, name, value):
    before = client.get("/api/settings").json()
    for headers in (None, NO_ORIGIN, {"Origin": "http://evil.example"}):
        refused = client.patch("/api/settings", json={name: value}, headers=headers)
        assert refused.status_code == 403, (headers, refused.text)
    assert client.get("/api/settings").json() == before
    saved = client.patch("/api/settings", json={name: value}, headers=OWN)
    assert saved.status_code == 200, saved.text
    assert saved.json()[name] == value
    assert client.get("/api/settings").json() == {**before, name: value}


def test_only_the_apps_own_page_changes_the_new_chats_model(client):
    """ONE_EACH's rule for the two it cannot hold: a new chat's provider and model are saved only
    with a provider that is there, which this test makes first."""
    from tests.test_new_chat_start import _provider

    prov = _provider(client)
    before = client.get("/api/settings").json()
    for body in ({"new_chat_provider_id": prov}, {"new_chat_model_id": "big"}):
        for headers in (None, NO_ORIGIN, {"Origin": "http://evil.example"}):
            refused = client.patch("/api/settings", json=body, headers=headers)
            assert refused.status_code == 403, (body, headers, refused.text)
        assert client.get("/api/settings").json() == before
        saved = client.patch("/api/settings", json=body, headers=OWN)
        assert saved.status_code == 200, saved.text
        before = {**before, **body}
        assert client.get("/api/settings").json() == before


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
        {"longest_command": -1},
        {"longest_command": 1441},
        {"longest_command": True},
        {"longest_command": 30.5},
        # (the old carrier is read only; a project's own setting is not one of these)
        {"full_auto_check": "judge"},
        {"pass_env": "X"},
        {"merged": {}},
        {"merged_seen_at": None},
        {"after_change_from_off": True},
        {"finish_tests": False},
        {"budget_told": None},
        {"continue_steps": 5},
        {"monthly_budget": 0},
        {"monthly_budget": -1},
        {"monthly_budget": True},
        {"monthly_budget": "5"},
        {"monthly_budget": 2**53 + 2},
        {"max_agents": 0},
        {"max_agents": 1001},
        {"max_agents": 2.5},
        {"turn_token_limit": 0},
        {"discussion_budget": "9000"},
        {"spawn_max_parallel": 0},
        {"spawn_max_parallel": 33},
        {"spawn_max_depth": 5},
        {"spawn_max_agents": 21},
        {"spawn_max_agents": True},
        {"candidates_most": 1},
        {"candidates_most": 6},
        {"candidates_most": True},
        {"candidates_most": "3"},
        {"candidates_most": 3.5},
        {"candidates_most": None},
        {"evolve_rounds": 1},
        {"evolve_rounds": 7},
        {"evolve_rounds": "4"},
        {"evolve_rounds": True},
        {"evolve_rounds": 4.5},
        {"evolve_rounds": None},
        {"fix_rounds": 0},
        {"fix_rounds": 11},
        {"fix_rounds": "x"},
        {"day_note_at": "25:00"},
        {"day_note_at": "9:00"},
        {"search_url": "ftp://x/"},
        {"search_url": "http://u:p@h/"},
        {"search_url": "x" * 501},
        {"check_kinds": {"nope": True}},
        {"after_change": "x"},
        {"search_order": "x"},
        # (null where there is no none: refused, never a 200 that kept the old value)
        {"stronger_model": None},
        {"after_change": None},
        {"spawn_max_parallel": None},
        {"check_kinds": None},
        {"lead_work": None},
        {"new_chat_mode": None},
        {"new_chat_mode": "yolo"},
        {"new_chat_plan_first": None},
        {"new_chat_lead_auto": None},
        {"new_chat_provider_id": "x" * 33},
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


def test_an_answer_that_cannot_be_made_saves_nothing(client):
    """The answer is made before the commit: where it cannot be (a value in the row the answer
    does not take), the change is not kept - never saved and then a failure."""
    with client.app.state.session_factory() as session:
        app_settings(session).judge_risky = "?"
        session.commit()
    with pytest.raises(ValidationError):
        client.patch("/api/settings", json={"lead_work": "itself"}, headers=OWN)
    with client.app.state.session_factory() as session:
        assert app_settings(session).lead_work == "delegates"


@pytest.mark.parametrize(
    ("name", "value"),
    [("lead_work", "itself"), ("when_away", "lead"), ("spawn_approval", "never")]
    + [("full_auto_judge", False), ("disposable_deletes", True), ("hide_secrets", False)]
    + [(name, value) for name, value in ONE_EACH.items() if name not in SLICE_2 | {"after_change"}]
    + [("day_note_at", "18:00"), ("fix_rounds", None), ("monthly_budget", None)],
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
        "PATCH", f"/api/projects/{pid}", json={name: value, "measure_command": "x"}, headers=OWN
    )
    assert refused.status_code == 422
    assert client.get(f"/api/projects/{pid}").json()["measure_command"] is None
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


@pytest.mark.parametrize("body", [{"candidates_most": 2}, {"evolve_rounds": 6}])
def test_the_other_end_of_each_range_is_taken(client, body):
    """`ONE_EACH` saves 5 Candidates and 2 rounds: the other end of each range is a value too."""
    saved = client.patch("/api/settings", json=body, headers=OWN)
    assert saved.status_code == 200, saved.text
    assert client.get("/api/settings").json().items() >= body.items()


@pytest.mark.parametrize("name", NULL_CLEARS)
def test_null_takes_a_limit_away(client, name):
    """A null takes it away - none - where today's projects kept it; left out (an empty PATCH, or
    another field) it is kept. Never a 200 that kept the old budget."""
    set_to = {"monthly_budget": 12.5, "search_url": "http://127.0.0.1:9/search"}.get(name, 7)
    assert client.patch("/api/settings", json={name: set_to}, headers=OWN).json()[name] == set_to
    assert client.patch("/api/settings", json={}, headers=OWN).json()[name] == set_to
    assert client.patch("/api/settings", json={"canary": False}, headers=OWN).json()[name] == set_to
    cleared = client.patch("/api/settings", json={name: None}, headers=OWN)
    assert (cleared.status_code, cleared.json()[name]) == (200, None)
    assert client.get("/api/settings").json()[name] is None


def test_what_get_says_is_taken_back_as_it_is(client):
    """GET, then the same values sent back: a round trip the page may make - every null in it too."""
    said = client.get("/api/settings").json()
    sent = {name: value for name, value in said.items() if name in AppSettingsPatch.model_fields}
    answer = client.patch("/api/settings", json=sent, headers=OWN)
    assert answer.status_code == 200, answer.text


@pytest.mark.parametrize("until", [None, "until"])
def test_fix_rounds_until_it_passes(client, until):
    assert (
        client.patch("/api/settings", json={"fix_rounds": 4}, headers=OWN).json()["fix_rounds"] == 4
    )
    assert client.patch("/api/settings", json={}, headers=OWN).json()["fix_rounds"] == 4
    done = client.patch("/api/settings", json={"fix_rounds": until}, headers=OWN)
    assert (done.status_code, done.json()["fix_rounds"]) == (200, None)


def test_the_summarys_time_is_taken_away_by_null(client, desktop):
    on = {"notify_desktop": True, "day_note_at": "18:00"}
    assert client.patch("/api/settings", json=on, headers=OWN).json()["day_note_at"] == "18:00"
    assert client.patch("/api/settings", json={}, headers=OWN).json()["day_note_at"] == "18:00"
    done = client.patch("/api/settings", json={"day_note_at": None}, headers=OWN)
    assert (done.status_code, done.json()["day_note_at"]) == (200, None)


def test_check_kinds_are_merged(client):
    client.patch("/api/settings", json={"check_kinds": {"ui": True}}, headers=OWN)
    done = client.patch("/api/settings", json={"check_kinds": {"docs": False}}, headers=OWN)
    assert done.json()["check_kinds"] == {"ui": True, "docs": False}
    done = client.patch("/api/settings", json={"check_kinds": {"ui": False}}, headers=OWN)
    assert done.json()["check_kinds"] == {"ui": False, "docs": False}


def test_after_change_says_no_more_of_the_old_switch(client):
    with client.app.state.session_factory() as session:
        own = app_settings(session)
        own.finish_tests, own.after_change = False, "nothing"
        session.commit()
    assert client.get("/api/settings").json()["after_change_from_off"] is True
    done = client.patch("/api/settings", json={"after_change": "nothing"}, headers=OWN)
    assert done.json()["after_change_from_off"] is False


def test_the_search_address_is_trimmed_and_emptied(client):
    sent = {"search_url": " http://127.0.0.1:9/search "}
    assert client.patch("/api/settings", json=sent, headers=OWN).json()["search_url"] == (
        "http://127.0.0.1:9/search"
    )
    assert (
        client.patch("/api/settings", json={"search_url": ""}, headers=OWN).json()["search_url"]
        is None
    )


def test_the_day_summary_needs_a_desktop_notification(client, monkeypatch):
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: False)
    before = client.get("/api/settings").json()
    no_desktop = client.patch("/api/settings", json={"notify_desktop": True}, headers=OWN)
    assert (no_desktop.status_code, no_desktop.json()["detail"]) == (
        422,
        app.toolbox.web.NO_DESKTOP,
    )
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    alone = client.patch("/api/settings", json={"day_note_at": "18:00"}, headers=OWN)
    assert alone.status_code == 422 and "desktop notification" in alone.text
    assert client.get("/api/settings").json() == before
    on = {"notify_desktop": True, "day_note_at": "18:00"}
    assert client.patch("/api/settings", json=on, headers=OWN).status_code == 200
    off = client.patch("/api/settings", json={"notify_desktop": False}, headers=OWN)
    assert off.status_code == 422 and "desktop notification" in off.text
    both = client.patch(
        "/api/settings", json={"notify_desktop": False, "day_note_at": None}, headers=OWN
    )
    assert both.status_code == 200, both.text


def test_switching_the_summary_on_sends_no_late_note_in_any_project(client, desktop, tmp_path):
    """Switched on, every project's last day counts as yesterday: a day it was off is no day to
    send late - in no project."""
    pids = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        pids.append(
            client.post("/api/projects", json={"root_path": str(tmp_path / name)}).json()["id"]
        )
    with client.app.state.session_factory() as session:
        session.get_one(Project, pids[0]).day_note_sent = date(2026, 6, 1)
        session.commit()
    on = {"notify_desktop": True, "day_note_at": "18:00"}
    assert client.patch("/api/settings", json=on, headers=OWN).status_code == 200
    yesterday = local_day(now(), client.app.state.clock.zone) - timedelta(days=1)
    with client.app.state.session_factory() as session:
        assert [session.get_one(Project, pid).day_note_sent for pid in pids] == [yesterday] * 2


def test_a_chat_keeps_its_own_test_and_review(client, project_dir):
    """S10: a chat's own Test and review changes ("on" / "off") stays the chat's - though After a
    change is the app's now, and a project's PATCH is refused it."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    chat = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    own = client.request(
        "PATCH", f"/api/conversations/{chat}", json={"after_change": "on"}, headers=OWN
    )
    assert own.status_code == 200 and own.json()["after_change"] == "on", own.text
    refused = client.request(
        "PATCH", f"/api/projects/{pid}", json={"after_change": "check"}, headers=OWN
    )
    assert refused.status_code == 422 and "after_change" in refused.text
    assert client.get("/api/settings").json()["after_change"] == "check"
