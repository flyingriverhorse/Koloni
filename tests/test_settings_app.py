"""The app's settings (Settings in one place, slices 2 and 3): How agents work, When you're
asked, When the work is done, Limits and money, Memory and web and Notifications, the same in every
project and chat - `GET` / `PATCH /api/settings`, changed from the app's own page only, checked as
a project's were; every open chat is told."""

import pytest
from pydantic import ValidationError

import app.toolbox.web
from app.db.settings_models import app_settings
from app.shapes.schemas_settings import CHECKS_GONE_SAID, COMMIT_GONE_SAID, AppSettingsPatch
from tests.keyed import NO_ORIGIN, OWN

ONE_EACH = {
    "full_auto_judge": False,
    "judge_risky": "ask",
    "when_away": "waits",
    "away_minutes": 30,
    "spawn_approval": "always",
    "disposable_deletes": True,
    "longest_command": 45,
    "hide_secrets": False,
    "canary": False,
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
    "search_url": "http://127.0.0.1:9/search",
    "search_order": "builtin",
    "search_agy": True,
    "notify_desktop": True,
    # (slice 4: the model's two are tried with a provider, which a test makes: test_new_chat_start)
    "new_chat_mode": "full_auto",
    "new_chat_plan_first": True,
}
# Slice 2's (How agents work, When you're asked): slice 3's are the rest of ONE_EACH.
SLICE_2 = {
    "full_auto_judge",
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


def test_a_settings_row_with_the_scouts_follow_up_tasks_loads_and_says_nothing_of_them(client):
    """A row of the old shape (before 0.2.0): the Scout's follow-up tasks on, from a tier - read
    by nothing now, and refused if a script still sends them."""
    with client.app.state.session_factory() as session:
        own = app_settings(session)
        own.suggest_tasks, own.suggest_tier = True, "strongest"
        session.commit()
    got = client.get("/api/settings").json()
    assert "suggest_tasks" not in got and "suggest_tier" not in got
    sent = client.patch("/api/settings", json={"suggest_tasks": False}, headers=OWN)
    assert sent.status_code == 422


def test_a_new_app_has_a_projects_defaults(client):
    got = client.get("/api/settings").json()
    assert got == {
        "full_auto_judge": True,
        "judge_risky": "refuse",
        "when_away": "lead",
        "away_minutes": 5,
        "spawn_approval": "auto",
        "disposable_deletes": False,
        "longest_command": 0,
        "hide_secrets": True,
        "canary": True,
        "check_kinds": {},
        "monthly_budget": None,
        "turn_token_limit": None,
        "max_agents": None,
        "spawn_max_parallel": 2,
        "spawn_max_depth": 2,
        "spawn_max_agents": 6,
        "discussion_budget": None,
        "candidates_most": 3,
        "evolve_rounds": 4,
        "search_url": None,
        "search_order": "cli",
        "search_agy": False,
        "notify_desktop": False,
        "new_chat_mode": "full_auto",
        "new_chat_plan_first": False,
        "new_chat_provider_id": None,
        "new_chat_model_id": None,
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
        # (Check what I said first, gone in 0.2.0, and a project's own setting are not of these)
        {"full_auto_check": "judge"},
        {"judge_words": True},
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
        {"search_url": "ftp://x/"},
        {"search_url": "http://u:p@h/"},
        {"search_url": "x" * 501},
        {"check_kinds": {"nope": True}},
        {"after_change": "x"},
        {"search_order": "x"},
        # (null where there is no none: refused, never a 200 that kept the old value)
        {"after_change": None},
        {"spawn_max_parallel": None},
        {"check_kinds": None},
        {"lead_work": None},
        {"new_chat_mode": None},
        {"new_chat_mode": "yolo"},
        {"new_chat_plan_first": None},
        {"new_chat_provider_id": "x" * 33},
    ],
)
def test_values_are_checked_as_a_projects_were(client, body):
    before = client.get("/api/settings").json()
    refused = client.patch("/api/settings", json={**body, "canary": False}, headers=OWN)
    assert refused.status_code == 422, refused.text
    assert client.get("/api/settings").json() == before


def test_who_changes_the_files_is_gone_and_refused_by_name(client):
    """0.2.1: the Orchestrator's Tools tiles say whether it writes - "Who changes the files" is
    gone; a page left open from before is told so, never a 200 that wrote nothing."""
    assert "lead_work" not in client.get("/api/settings").json()
    for value in ("itself", "delegates"):
        sent = client.patch("/api/settings", json={"lead_work": value}, headers=OWN)
        assert sent.status_code == 422 and "Tools tiles" in sent.text, sent.text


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
        client.patch("/api/settings", json={"when_away": "waits"}, headers=OWN)
    with client.app.state.session_factory() as session:
        assert app_settings(session).when_away == "lead"


@pytest.mark.parametrize(
    ("name", "value"),
    [("lead_work", "itself"), ("when_away", "lead"), ("spawn_approval", "never")]
    + [("full_auto_judge", False), ("disposable_deletes", True), ("hide_secrets", False)]
    + [(name, value) for name, value in ONE_EACH.items() if name not in SLICE_2]
    + [("monthly_budget", None)],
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
    """Q4 (the user's yes): a plain chat follows the app - a sub-agent asks as the app says. (Since
    k-soru the card is the user's alone: the Orchestrator no longer answers it after the minutes.)"""
    from tests.test_agent_writes import wait_status
    from tests.test_chat_flow import text
    from tests.test_spawn import spawn
    from tests.turn_helpers import held, lead_timers

    client, _model = make_client([spawn("Coder", "sort the list"), text("never reached")])
    clock = held(client)
    app = {"spawn_approval": "always", "when_away": "lead", "away_minutes": 10}
    assert client.patch("/api/settings", json=app, headers=OWN).status_code == 200
    cid = client.post("/api/conversations", headers=OWN).json()["id"]
    level = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=level, headers=OWN).status_code == 200
    client.post(f"/api/conversations/{cid}/messages", json={"content": "sort it"}, headers=OWN)
    # (Always ask: opening the Coder waits for the user - at Auto-edit "Ask when it matters" would not)
    wait_status(client, cid, "waiting_approval")
    # (nothing is armed for the Orchestrator to answer it: the minutes open nothing any more)
    assert lead_timers(client.app.state.runner.call_later, 600.0) == [], clock.set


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


def test_check_kinds_are_merged(client):
    client.patch("/api/settings", json={"check_kinds": {"ui": True}}, headers=OWN)
    done = client.patch("/api/settings", json={"check_kinds": {"docs": False}}, headers=OWN)
    assert done.json()["check_kinds"] == {"ui": True, "docs": False}
    done = client.patch("/api/settings", json={"check_kinds": {"ui": False}}, headers=OWN)
    assert done.json()["check_kinds"] == {"ui": False, "docs": False}


def test_old_settings_with_after_change_load(client):
    """A row saved before 0.2.0 at Nothing, its old switch turned off (0162): the app reads it, GET
    says nothing of After a change, and the rest still saves - the column stays, read by nothing."""
    with client.app.state.session_factory() as session:
        own = app_settings(session)
        own.finish_tests, own.after_change = False, "nothing"
        session.commit()
    got = client.get("/api/settings")
    assert got.status_code == 200 and not {"after_change", "after_change_from_off"} & set(
        got.json()
    )
    assert client.patch("/api/settings", json={"canary": False}, headers=OWN).status_code == 200


def test_the_search_address_is_trimmed_and_emptied(client):
    sent = {"search_url": " http://127.0.0.1:9/search "}
    assert client.patch("/api/settings", json=sent, headers=OWN).json()["search_url"] == (
        "http://127.0.0.1:9/search"
    )
    assert (
        client.patch("/api/settings", json={"search_url": ""}, headers=OWN).json()["search_url"]
        is None
    )


def test_a_desktop_notification_needs_a_desktop(client, monkeypatch):
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: False)
    before = client.get("/api/settings").json()
    no_desktop = client.patch("/api/settings", json={"notify_desktop": True}, headers=OWN)
    assert (no_desktop.status_code, no_desktop.json()["detail"]) == (
        422,
        app.toolbox.web.NO_DESKTOP,
    )
    assert client.get("/api/settings").json() == before
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    on = client.patch("/api/settings", json={"notify_desktop": True}, headers=OWN)
    assert on.status_code == 200, on.text
    off = client.patch("/api/settings", json={"notify_desktop": False}, headers=OWN)
    assert off.status_code == 200, off.text


@pytest.mark.parametrize("value", ["check", "tests", "nothing", None])
def test_after_change_patch_is_refused_with_why(client, value):
    """0.2.0: After a change is gone - whether to run the project's tests and have a change
    reviewed is the Orchestrator's. A page left open from before sends it with its section's Save:
    a 422 that names it and says why, and nothing of that Save is kept."""
    before = client.get("/api/settings").json()
    sent = client.patch("/api/settings", json={"after_change": value, "canary": False}, headers=OWN)
    assert sent.status_code == 422 and f"after_change: {CHECKS_GONE_SAID}" in sent.text, sent.text
    assert client.get("/api/settings").json() == before


@pytest.mark.parametrize("value", [True, False, None])
def test_git_commit_patch_is_refused_with_why(client, project_dir, value):
    """0.2.0: Save each sub-agent's work as a git commit is gone with its section - an agent works
    on a branch and taking its work in is a commit. A page left open from before sends it: a 422
    naming it and saying why, from Settings, a project and a chat alike, and nothing of that Save
    is kept."""
    before = client.get("/api/settings").json()
    sent = client.patch("/api/settings", json={"git_commit": value, "canary": False}, headers=OWN)
    assert sent.status_code == 422 and f"git_commit: {COMMIT_GONE_SAID}" in sent.text, sent.text
    assert client.get("/api/settings").json() == before and "git_commit" not in before
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    chat = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    for url in (f"/api/projects/{pid}", f"/api/conversations/{chat}"):
        sent = client.request("PATCH", url, json={"git_commit": value}, headers=OWN)
        assert sent.status_code == 422 and f"git_commit: {COMMIT_GONE_SAID}" in sent.text, sent.text
