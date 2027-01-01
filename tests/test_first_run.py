"""The first steps (`app.api.first_run`): how a CLI stands, the default a fresh install takes once,
the sign-in in a terminal, and a new folder to work in."""

import ntpath
import os
import shlex
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from fastapi import HTTPException
from sqlalchemy import delete, select

import app.api.projects as projects
from app.config import load_settings
from app.db.models import Conversation, Flag, Provider
from app.llm import catalog, terminal
from app.llm.model_cli import CliStepClient
from app.llm.model_client import ModelInfo, OpenAICompatClient
from app.llm.providers import FRESH, seed_providers
from app.main import create_app
from app.workspace import opening
from tests.keyed import NO_ORIGIN, OWN, TestClient
from tests.test_chat_flow import text


@pytest.fixture
def fresh(settings_env):
    """KOLONİ as first started: its Local's address answers nobody."""
    with TestClient(
        create_app(load_settings(settings_env)), base_url="http://127.0.0.1:8790"
    ) as client:
        yield client


@pytest.fixture
def clis(monkeypatch):
    """What each CLI kind's own status says (True, False, None); a kind not in it is not there."""
    says: dict[str, bool | None] = {}

    async def status(kind, executable, home=None):
        return says[kind], None

    monkeypatch.setattr(catalog, "installed", lambda kind, executable: kind in says)

    async def info(self):  # (its own looks for the real program: GitHub's machines have none)
        return ModelInfo("its default", True)

    monkeypatch.setattr(CliStepClient, "info", info)
    monkeypatch.setattr(catalog, "status", status)
    return says


def add(client, name, kind):
    made = client.post("/api/providers", json={"name": name, "kind": kind}, headers=OWN)
    assert made.status_code == 201, made.text
    return made.json()["id"]


def steps(client):
    told = client.post("/api/first-steps", headers=OWN)
    assert told.status_code == 200, told.text
    return told.json()


def order(client):
    return [one["name"] for one in client.get("/api/providers").json()]


def states(told):
    return {one["name"]: one["state"] for one in told["providers"]}


def test_a_cli_has_four_states_and_health_says_the_one_last_read(fresh, clis):
    claude = add(fresh, "Claude Code", "claude_cli")

    def health():
        return fresh.get(f"/api/health?provider_id={claude}").json()["state"]

    clis["claude_cli"] = True
    assert health() == "unknown"  # (installed: nobody asked it yet, and /health does not)
    for said, state in ((False, "signed_out"), (None, "unknown"), (True, "ready")):
        clis["claude_cli"] = said
        assert (states(steps(fresh))["Claude Code"], health()) == (state, state)
    clis.clear()
    assert (states(steps(fresh))["Claude Code"], health()) == ("not_installed", "not_installed")


def test_a_fresh_install_takes_the_first_ready_cli_as_its_default_once(fresh, clis):
    add(fresh, "Claude Code", "claude_cli")
    add(fresh, "Codex", "codex_cli")
    clis.update(claude_cli=False, codex_cli=None)
    told = steps(fresh)
    assert (told["only_seeded"], order(fresh)[0]) == (True, "Local")  # (none is ready)
    clis.update(codex_cli=True)
    told = steps(fresh)
    assert told["providers"][0]["name"] == "Codex" and told["only_seeded"] is False
    assert order(fresh) == ["Codex", "Local", "Claude Code"]
    # Once: the user's way back is kept, whoever looks again.
    local = next(one["id"] for one in told["providers"] if one["name"] == "Local")
    fresh.post(f"/api/providers/{local}/default", headers=OWN)
    clis.update(claude_cli=True)
    steps(fresh)
    assert order(fresh)[0] == "Local"


def test_a_first_message_that_failed_leaves_the_question_and_takes_no_default(
    fresh, clis, wait_run
):
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    cid = fresh.post("/api/conversations", json={}, headers=OWN).json()["id"]
    sent = fresh.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    (run,) = wait_run(fresh, cid, sent.json()["run"]["id"])["runs"]
    assert run["status"] == "failed"
    assert steps(fresh)["only_seeded"] is True
    assert order(fresh)[0] == "Local"


def test_a_default_the_user_chose_is_not_changed(fresh, clis):
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    local = fresh.get("/api/providers").json()[0]["id"]
    fresh.post(f"/api/providers/{local}/default", headers=OWN)
    assert steps(fresh)["only_seeded"] is False
    assert order(fresh)[0] == "Local"


def test_a_local_the_user_set_up_is_not_changed(fresh, clis):
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    local = fresh.get("/api/providers").json()[0]["id"]
    fresh.patch(f"/api/providers/{local}", json={"default_model": "mine"}, headers=OWN)
    steps(fresh)
    assert order(fresh)[0] == "Local"


def test_an_install_with_a_message_and_a_local_that_answers_keep_their_default(
    make_client, wait_run, clis
):
    client, _ = make_client([text("hi")])  # (its Local answers)
    add(client, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    steps(client)
    assert order(client)[0] == "Local"
    cid = client.post("/api/conversations", json={}, headers=OWN).json()["id"]
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"})
    wait_run(client, cid, sent.json()["run"]["id"])
    from app.api import first_run

    async def closed(request, provider):
        return False

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(first_run, "_answers", closed)
        steps(client)
    assert order(client)[0] == "Local"


def switch(client, name, enabled):
    pid = next(one["id"] for one in client.get("/api/providers").json() if one["name"] == name)
    changed = client.patch(f"/api/providers/{pid}", json={"enabled": enabled}, headers=OWN)
    assert changed.status_code == 200, changed.text


def test_a_local_switched_off_is_no_question_and_gives_no_default_away(fresh, clis):
    switch(fresh, "Local", False)
    told = steps(fresh)  # (nothing else is on)
    assert (told["providers"], told["only_seeded"]) == ([], False)
    mine = {
        "name": "Mine",
        "kind": "openai_compat",
        "base_url": "http://127.0.0.1:9/v1",
        "default_model": "m",
    }
    assert fresh.post("/api/providers", json=mine, headers=OWN).status_code == 201
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    assert steps(fresh)["only_seeded"] is False
    assert order(fresh) == ["Local", "Mine", "Claude Code"]


def test_an_install_from_before_is_never_taken_for_a_new_one(fresh, clis):
    """Its chats may all be deleted and its Local as it was put there: no run says nothing."""
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    with fresh.app.state.session_factory() as session:
        session.delete(session.get_one(Flag, FRESH))  # (a database of before the record)
        session.commit()
    assert steps(fresh)["only_seeded"] is False
    assert order(fresh)[0] == "Local"


def test_only_the_first_start_of_a_new_database_is_recorded_as_new(fresh):
    settings = fresh.app.state.settings
    with fresh.app.state.session_factory() as session:
        session.delete(session.get_one(Flag, FRESH))
        session.commit()
        seed_providers(session, settings, lambda name: None)
        assert session.get(Flag, FRESH) is None  # (providers are there: nothing is put there)
        session.execute(delete(Provider))
        session.add(Conversation())
        session.commit()
        seed_providers(session, settings, lambda name: None)
        assert session.scalar(select(Provider.name)) == "Local"
        assert session.get(Flag, FRESH) is None  # (its chats are there)


def test_the_first_start_adds_each_cli_it_finds_but_agy_and_copilot_on_its_cheap_model(fresh):
    settings = replace(fresh.app.state.settings, detect_cli=True)
    with fresh.app.state.session_factory() as session:
        session.execute(delete(Provider))
        session.commit()
        seed_providers(session, settings, lambda name: name)
        rows = session.scalars(select(Provider).order_by(Provider.position)).all()
    assert [(one.kind, one.default_model) for one in rows[1:]] == [
        ("claude_cli", None),
        ("codex_cli", None),
        ("copilot_cli", "fusion"),
    ]


@pytest.mark.parametrize(
    "status,page,first",
    [
        (200, "<html>", "Claude Code"),  # another program's page
        (404, "", "Claude Code"),
        (200, '{"data": []}', "Claude Code"),  # nothing there to run
        (503, '{"error": {"message": "Loading model"}}', "Local"),  # llama-server, loading
        (401, "", "Local"),  # (its key is asked for)
    ],
)
def test_only_an_address_with_no_model_server_loses_local_the_default(
    fresh, clis, monkeypatch, status, page, first
):
    served = httpx2.MockTransport(lambda request: httpx2.Response(status, text=page))
    monkeypatch.setattr(
        OpenAICompatClient,
        "_client",
        lambda self, timeout, connect=5.0: httpx2.AsyncClient(transport=served),
    )
    add(fresh, "Claude Code", "claude_cli")
    clis["claude_cli"] = True
    assert steps(fresh)["only_seeded"] is False
    assert order(fresh)[0] == first


# --- the sign-in in a terminal -------------------------------------------------------------------


@pytest.fixture
def opened(monkeypatch):
    """What would have opened a terminal: nothing is."""
    calls: list = []
    monkeypatch.setattr(opening, "popen", lambda opens, **how: calls.append((opens, how)))
    return calls


def test_the_terminal_runs_the_kinds_own_command_and_nothing_of_the_request(
    fresh, opened, monkeypatch
):
    claude = add(fresh, "Claude Code", "claude_cli")
    program = os.path.join(os.sep, "tools", "claude")
    monkeypatch.setattr(terminal, "find_cli", lambda name: program if name == "claude" else None)
    monkeypatch.setattr(terminal, "sys", SimpleNamespace(platform="win32"))
    at = f"/api/first-steps/sign-in/{claude}"
    evil = {"command": "calc", "executable": "calc", "kind": "calc"}
    assert fresh.post(at, json=evil, params=evil, headers=OWN).status_code == 204
    (opens, how) = opened[0]
    assert opens.endswith(f'cmd.exe" /d /s /k ""{program}" auth login"') and "calc" not in opens
    assert not [name for name in how["env"] if name.startswith("KOLONI_")]
    assert fresh.post(at, headers=NO_ORIGIN).status_code == 403
    assert fresh.post(at, headers={"Origin": "http://evil.test"}).status_code == 403
    assert len(opened) == 1


def test_no_terminal_is_said_and_none_is_opened(fresh, opened, monkeypatch):
    local = fresh.get("/api/providers").json()[0]["id"]
    monkeypatch.setattr(terminal, "find_cli", lambda name: None)
    claude = add(fresh, "Claude Code", "claude_cli")
    for one in (local, claude):
        assert fresh.post(f"/api/first-steps/sign-in/{one}", headers=OWN).status_code == 409
    assert opened == []


@pytest.mark.parametrize("path", ["C:\\a&calc\\claude.cmd", "C:\\%x%\\claude.exe", 'C:\\a"b.exe'])
def test_a_path_cmd_would_act_on_opens_no_terminal(path):
    assert terminal.command(path, ["auth", "login"], {}, "win32") is None


def test_each_system_opens_its_own_terminal(monkeypatch):
    program, rest = "/opt/my tools/claude", ["auth", "login"]
    windows = terminal.command("C:\\my tools\\claude.cmd", rest, {}, "win32")
    assert isinstance(windows, str)
    assert ntpath.isabs(windows[1:]) and windows.endswith('""C:\\my tools\\claude.cmd" auth login"')
    mac = terminal.command(program, rest, {"CLAUDE_CONFIG_DIR": "/a b"}, "darwin", lambda n: n)
    assert mac is not None and shlex.split(mac[-1]) == [
        "CLAUDE_CONFIG_DIR=/a b",
        program,
        *rest,
    ]
    monkeypatch.setenv("DISPLAY", ":0")
    linux = terminal.command(program, rest, {}, "linux", {"xterm": "/usr/bin/xterm"}.get)
    assert linux is not None and linux[:4] == ["/usr/bin/xterm", "-e", "sh", "-c"]
    assert shlex.split(linux[4])[:3] == [program, "auth", "login;"]
    monkeypatch.delenv("DISPLAY")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert terminal.command(program, rest, {}, "linux", lambda n: n) is None  # (no screen)


# --- a new folder --------------------------------------------------------------------------------


def test_a_new_folder_is_made_where_the_page_said_and_never_over_one(fresh, monkeypatch):
    monkeypatch.setattr(projects, "FIRST_ON_ADD", True)
    documents = Path.home() / "Documents"  # (the test's own home)
    documents.mkdir(parents=True)
    assert steps(fresh)["make_in"] == str(documents)

    def make(name, headers=OWN):
        return fresh.post("/api/first-steps/folder", json={"name": name}, headers=headers)

    made = make(" my app ")
    assert made.status_code == 201, made.text
    assert Path(made.json()["root_path"]) == (documents / "my app").resolve()
    assert (documents / "my app" / ".git").is_dir(), made.json()
    (documents / "my app" / "kept.txt").write_text("mine", encoding="utf-8")
    assert make("my app").status_code == 409
    assert (documents / "my app" / "kept.txt").read_text(encoding="utf-8") == "mine"
    for name in ("", "..", "../x", "a/b", "a\\b", "C:x", ".hidden", "x.", "CON", "nul.txt"):
        assert make(name).status_code == 422, name
    assert make("other", NO_ORIGIN).status_code == 403
    assert [one.name for one in documents.iterdir()] == ["my app"]


def test_a_folder_that_could_not_be_opened_leaves_none_and_its_name_free(fresh, monkeypatch):
    from app.api import first_run

    (Path.home() / "Documents").mkdir(parents=True)
    made = Path.home() / "Documents" / "shop"

    def refuses(*_):
        assert made.is_dir()
        raise HTTPException(422, "it leads to a network path")

    with monkeypatch.context() as patch:
        patch.setattr(first_run, "create_project", refuses)
        at = "/api/first-steps/folder"
        assert fresh.post(at, json={"name": "shop"}, headers=OWN).status_code == 422
        assert not made.exists()
    assert fresh.post(at, json={"name": "shop"}, headers=OWN).status_code == 201


def test_the_home_folder_is_said_to_be_no_project_before_it_is_pressed(fresh):
    home = Path.home()
    (home / "Documents").mkdir(parents=True)
    told = fresh.post("/api/folders/browse", json={}, headers=OWN).json()
    assert told["blocked"] and told["shortcuts"][0]["name"] == "Documents"
    there = fresh.post(
        "/api/folders/browse", json={"path": str(home / "Documents")}, headers=OWN
    ).json()
    assert there["blocked"] is None
