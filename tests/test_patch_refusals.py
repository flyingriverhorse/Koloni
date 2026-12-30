"""What `PATCH /api/conversations/{id}` and `PATCH /api/projects/{id}` refuse, and in which
order: a request that breaks two rules is refused for the first one. Written before the two
handlers were split by groups of fields (C901), to hold the split to what they did."""

import pytest

import app.git
import app.toolbox.web
from app.shapes.schemas_settings import (
    CHECKS_GONE_SAID,
    DOCKER_GONE_SAID,
    GONE_SAID,
    HIDE_SECRETS_GONE_SAID,
    JUDGE_RISKY_GONE_SAID,
    MEASURE_GONE_SAID,
    NOT_OWN,
    SPAWN_ASK_GONE_SAID,
    TEAMS_GONE_SAID,
    WAY_GONE_SAID,
)

OWN = {"Origin": "http://127.0.0.1:8790"}  # as the app's own page says where it is from
NO_ORIGIN = (403, "origin not allowed")
NO_PARTS = (422, "a chat with no folder has no parts")
LINKS = (422, "a project to look in is another project of this KOLONİ")


def answer(client, url: str, body: dict, own: bool = True) -> tuple[int, object]:
    # (`request`: the test client's own `patch` sends a chat's project-wide fields elsewhere.)
    r = client.request("PATCH", url, json=body, headers=OWN if own else {"Origin": None})
    return r.status_code, r.json().get("detail") if r.status_code != 200 else r.json()


def not_own(said: tuple[int, object], name: str) -> bool:
    """Refused as no chat's or project's own (`schemas._refused`): 422, naming it."""
    status, detail = said
    return status == 422 and f"{name}: {NOT_OWN['said']}" in str(detail)


@pytest.fixture
def plain(client) -> str:
    return f"/api/conversations/{client.post('/api/conversations', json={}).json()['id']}"


@pytest.fixture
def pid(client, project_dir) -> str:
    return client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]


@pytest.fixture
def chat(client, pid) -> str:
    return f"/api/conversations/{client.post(f'/api/projects/{pid}/conversations').json()['id']}"


@pytest.fixture
def missing(tmp_path) -> tuple[str, tuple[int, str]]:
    """A folder that is not there, and how it is refused."""
    folder = str(tmp_path / "not-there")
    return folder, (422, f"{folder} is not an existing folder")


def test_a_chat_takes_each_group_of_fields(client, plain, tmp_path):
    (tmp_path / "other").mkdir()
    sent = {
        "title": "  a   new \n name ",
        "permission_mode": "full_auto",
        "plan_first": "plan",
        "page_scripts": True,
        "lead_effort": "low",
        "also_in": [str(tmp_path / "other")],
        "part": ".",
        "archived": True,
    }
    status, out = answer(client, plain, sent)
    assert status == 200, out
    want = {
        **sent,
        "title": "a new name",
        "also_in": [str((tmp_path / "other").resolve())],
        "part": None,
    }
    del want["archived"]
    assert {name: out[name] for name in want} == want and out["archived_at"]
    # (And back out of the archive.)
    status, out = answer(client, plain, {"archived": False})
    assert (status, out["archived_at"]) == (200, None)


@pytest.mark.parametrize(
    "body",
    [
        {"permission_mode": "full_auto"},
        {"page_scripts": True},
        {"lead_effort": None},
        {"part": None},
        {"archived": True},
        {"archived": False},
    ],
)
def test_a_chat_takes_these_only_from_the_apps_own_page(client, plain, body):
    # (With a choice of model nobody has: asked where it is from before that is looked at.)
    assert answer(client, plain, {**body, "provider_id": "nope"}, own=False) == NO_ORIGIN
    assert answer(client, plain, body)[0] == 200


def test_a_chat_takes_these_from_anybody(client, plain, tmp_path):
    (tmp_path / "other").mkdir()
    assert answer(client, plain, {"also_in": [str(tmp_path / "other")]}, own=False) == NO_ORIGIN
    assert answer(client, plain, {"read_in": [str(tmp_path / "other")]}, own=False) == NO_ORIGIN
    assert answer(client, plain, {"read_in": [str(tmp_path / "other")]})[0] == 200
    for body in (
        {"title": "named"},
        {"permission_mode": "full_auto"},
        {"plan_first": True},
        {"page_scripts": False},
        {"also_in": []},
    ):
        assert answer(client, plain, body, own=False)[0] == 200, body
    # (Planning switched off, and a folder to read in taken off, are leave given; which model
    # leads, its choice too - 0.1.11: where its words go.)
    assert answer(client, plain, {"plan_first": False}, own=False) == NO_ORIGIN
    assert answer(client, plain, {"read_in": []}, own=False) == NO_ORIGIN
    assert answer(client, plain, {"provider_id": None}, own=False) == NO_ORIGIN


@pytest.mark.parametrize("name", sorted(NOT_OWN["chat"]))
def test_what_a_chat_follows_is_never_its_own(client, plain, chat, pid, name):
    # (0.1.10: one PATCH moving a plain chat into a project wrote its own limit on its row - read by
    # nothing then: a silent second value. 0.1.11: no chat has these - refused, never dropped.)
    value = {"when_away": "lead"}.get(name, 3)
    for url, body in ((chat, {}), (plain, {}), (plain, {"project_id": pid})):
        assert not_own(answer(client, url, {**body, name: value}), name)
    assert client.get(plain).json()["conversation"]["project_id"] is None


def test_a_chat_is_refused_for_the_first_rule_it_breaks(client, plain, chat, missing):
    # (0.2.1: no level is below Full auto - the refusal of a level lowered while a CLI works with
    # its own tools went with Auto-edit)
    folder, not_there = missing
    empty, moved = {"title": " \n "}, {"project_id": "nope"}
    folders, part, choice = {"also_in": [folder]}, {"part": "core/"}, {"provider_id": "nope"}
    # Each alone, as it is refused; then each with the next one: the first one's refusal.
    assert not_own(answer(client, chat, {**empty, "spawn_max_depth": 2}), "spawn_max_depth")
    assert not_own(answer(client, chat, {"lead_hands_code": True}, own=False), "lead_hands_code")
    assert answer(client, plain, empty) == (422, "title is empty")
    assert answer(client, plain, {**empty, "permission_mode": "full_auto"}, own=False) == (
        422,
        "title is empty",
    )
    assert answer(client, plain, {**empty, **moved}) == (422, "title is empty")
    assert answer(client, plain, moved) == (404, "project not found")
    assert answer(client, plain, moved, own=False) == NO_ORIGIN
    assert answer(client, plain, {"project_id": None}, own=False)[0] == 200  # (where it is)
    assert answer(client, plain, {**moved, **folders}) == (404, "project not found")
    assert answer(client, plain, folders) == not_there
    assert answer(client, plain, {"read_in": [folder]}) == not_there
    assert answer(client, plain, {**folders, **part}) == not_there
    assert answer(client, plain, part) == NO_PARTS
    assert answer(client, plain, {**part, **choice}) == NO_PARTS
    assert answer(client, plain, choice) == (422, "unknown provider")
    status, why = answer(client, chat, {"part": "no-such-part/"})
    assert status == 422 and "is not one of the project's parts" in why, why


def test_a_project_takes_each_group_of_fields(client, pid, tmp_path, monkeypatch):
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    (tmp_path / "other").mkdir()
    sent = {
        "memory_links": [],
        "also_in": [str(tmp_path / "other")],
        "read_in": [],
        "pass_env": " A_KEY ",
    }
    status, out = answer(client, f"/api/projects/{pid}", sent)
    assert status == 200, out
    want = {
        **sent,
        "pass_env": "A_KEY",
        "also_in": [str((tmp_path / "other").resolve())],
    }
    assert {name: out[name] for name in want} == want
    # (What an empty text and a null take away again.)
    status, out = answer(
        client,
        f"/api/projects/{pid}",
        {"pass_env": ""},
    )
    assert status == 200 and out["pass_env"] is None, out


@pytest.mark.parametrize(
    "body",
    [
        {"pass_env": ""},
        {"memory_links": []},
        {"also_in": []},
        {"read_in": []},
    ],
)
def test_a_project_takes_these_only_from_the_apps_own_page(client, pid, body):
    assert answer(client, f"/api/projects/{pid}", body, own=False) == NO_ORIGIN
    assert answer(client, f"/api/projects/{pid}", body)[0] == 200


def test_a_project_is_refused_for_the_first_rule_it_breaks(client, pid, missing):
    folder, not_there = missing
    url = f"/api/projects/{pid}"
    secret = {"pass_env": "X"}
    links = {"memory_links": [pid]}
    # An app setting is no project's, whoever sends it: refused before anything else is looked at.
    for app_wide in (
        {"notify_desktop": True},
        {"search_url": "ftp://x/"},
    ):
        name = next(iter(app_wide))
        assert answer(client, url, {**secret, **app_wide}, own=False) == NO_ORIGIN  # (0.1.11)
        assert not_own(answer(client, url, {**links, **app_wide}), name)
    # Where each of the rest is from is asked before it is looked at: what would be refused
    # from the app's own page is, from anywhere else, refused for that.
    for later in (links,):
        assert answer(client, url, later, own=False) == NO_ORIGIN, later
        assert answer(client, url, {**secret, **later}, own=False) == NO_ORIGIN, later
    assert answer(client, url, {"also_in": [folder], "read_in": ["not absolute"]}) == not_there
    assert answer(client, url, {"read_in": [folder], **links}) == not_there
    assert answer(client, url, links) == LINKS
    assert answer(client, "/api/projects/nope", secret) == (404, "project not found")


@pytest.mark.parametrize("body", [{"judge_words": True}, {"full_auto_check": "judge"}])
def test_a_setting_gone_in_0_2_0_is_refused_by_name_never_dropped(client, chat, pid, body):
    # (Check what I said first is gone: as Settings refuses its box, so do a project and a chat -
    # a 422 naming it, never a 200 that wrote nothing; the page never sent it here)
    (name,) = body
    for url in (chat, f"/api/projects/{pid}"):
        status, detail = answer(client, url, {**body, "title": "Kept?"})
        assert status == 422 and f"{name}: {GONE_SAID}" in str(detail), detail
    assert client.get(chat).json()["conversation"]["title"] != "Kept?"


@pytest.mark.parametrize(
    "body",
    [{"exec_location": "docker"}, {"docker_image": "python:3.12"}, {"docker_network": True}],
)
def test_where_commands_run_gone_in_0_2_1_is_refused_by_name_never_dropped(client, pid, body):
    # (0.2.1: commands run on this machine alone. A page left open from before must not be told,
    # with a 200, that it set a container nothing runs in - nor is the rest of that PATCH saved.)
    (name,) = body
    url = f"/api/projects/{pid}"
    status, detail = answer(client, url, {**body, "pass_env": "KEPT"})
    assert status == 422 and f"{name}: {DOCKER_GONE_SAID}" in str(detail), detail
    assert client.get(url).json()["pass_env"] is None


@pytest.mark.parametrize(
    "body", [{"teams_mode": "none"}, {"teams": []}, {"teams_mode": "manual", "teams": []}]
)
def test_teams_gone_in_0_2_1_are_refused_by_name_never_dropped(client, chat, pid, body):
    # (0.2.1: recipes and teams are gone. A page left open from before that sends a chat's or a
    # project's teams is told so with a 422 naming them, and nothing else of that PATCH is saved.)
    names = ", ".join(sorted(body))
    for url in (chat, f"/api/projects/{pid}"):
        status, detail = answer(client, url, {**body, "title": "Kept?"} if url == chat else body)
        assert status == 422 and f"{names}: {TEAMS_GONE_SAID}" in str(detail), detail
    assert client.get(chat).json()["conversation"]["title"] != "Kept?"


@pytest.mark.parametrize("value", ["ask", "refuse", None])
def test_the_judges_risky_setting_gone_in_0_2_1_is_refused_by_name_never_dropped(client, value):
    # (0.2.1: no command card - a risky command is refused, asked for again in words. A page left
    # open from before that sends it is told so, and nothing else of that PATCH is saved.)
    body = {"judge_risky": value, "full_auto_judge": False}
    status, detail = answer(client, "/api/settings", body)
    assert status == 422 and f"judge_risky: {JUDGE_RISKY_GONE_SAID}" in str(detail), detail
    assert client.get("/api/settings").json()["full_auto_judge"] is True


def test_hide_secret_files_gone_in_0_2_1_is_refused_by_name_never_dropped(client, chat, pid):
    for url in ("/api/settings", f"/api/projects/{pid}", chat):
        status, detail = answer(client, url, {"hide_secrets": True})
        assert status == 422 and f"hide_secrets: {HIDE_SECRETS_GONE_SAID}" in str(detail), detail


def test_the_measure_command_gone_in_0_2_5_is_refused_by_name(client, pid):
    # (What is measured is said with each /best: one kept here would be read by nothing.)
    sent = {"measure_command": "python measure.py", "pass_env": "KEPT"}
    status, detail = answer(client, f"/api/projects/{pid}", sent)
    assert status == 422 and f"measure_command: {MEASURE_GONE_SAID}" in str(detail), detail
    assert client.get(f"/api/projects/{pid}").json()["pass_env"] is None


@pytest.mark.parametrize("value", ["auto", "always", "never", None])
def test_opening_a_sub_agent_gone_in_0_2_1_is_refused_by_name_never_dropped(
    client, chat, pid, value
):
    # (0.2.1: no card asks before a sub-agent opens. A page left open from before that sends the
    # setting - to Settings, a project or a chat - is told so, and nothing else of it is saved.)
    for url, other in (
        ("/api/settings", {"away_minutes": 9}),
        (f"/api/projects/{pid}", {"pass_env": "KEPT"}),
        (chat, {"title": "Kept?"}),
    ):
        status, detail = answer(client, url, {"spawn_approval": value, **other})
        assert status == 422 and f"spawn_approval: {SPAWN_ASK_GONE_SAID}" in str(detail), detail
    assert client.get("/api/settings").json()["away_minutes"] != 9
    assert "spawn_approval" not in client.get("/api/settings").json()
    assert client.get(f"/api/projects/{pid}").json()["pass_env"] is None
    assert client.get(chat).json()["conversation"]["title"] != "Kept?"


@pytest.mark.parametrize("value", ["off", "on", None])
def test_a_chat_after_change_patch_is_refused(client, chat, pid, value):
    # (0.2.0: a chat's own Test and review changes is gone - whether to run the checks is the
    # Orchestrator's. A page left open from before sends it: a 422 naming it, never a 200 that
    # wrote nothing, and nothing else of that PATCH is saved.)
    for url in (chat, f"/api/projects/{pid}"):
        status, detail = answer(client, url, {"after_change": value, "title": "Kept?"})
        assert status == 422 and f"after_change: {CHECKS_GONE_SAID}" in str(detail), detail
    conversation = client.get(chat).json()["conversation"]
    assert conversation["title"] != "Kept?" and "after_change" not in conversation


@pytest.mark.parametrize("value", ["pull_request", "merge", None])
def test_finish_way_patch_is_refused_with_why(client, chat, pid, value):
    # (0.2.0: the Project page's "How a team's finished branch reaches yours" is gone - the
    # Orchestrator merges, a card's Open pull request opens one. A page left open from before sends
    # it: a 422 naming it, and nothing else of that PATCH is saved.)
    for url in (f"/api/projects/{pid}", chat):
        status, detail = answer(client, url, {"finish_way": value, "pass_env": "KEPT"})
        assert status == 422 and f"finish_way: {WAY_GONE_SAID}" in str(detail), detail
    project = next(p for p in client.get("/api/projects").json() if p["id"] == pid)
    assert project["pass_env"] is None and "finish_way" not in project
