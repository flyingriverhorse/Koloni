"""Secret files and variables are kept from commands (slices 103-105, the user's decision of
24 October: a project setting, on by default). Written before the code.

A command that was approved, or ran at Full auto, may read a file it never names
(`python x.py` opening `.env`) and sees its environment (`GITHUB_TOKEN`). The card sees only
the command's text: secret variables are not handed on at all. (The files were denied in the sandbox
KOLONİ gave Copilot run Native, until 0.2.1.)
"""

import asyncio
import json
import sqlite3

import pytest
from alembic import command

from app import workspace
from app.db.models import Project
from app.executors import executor_for
from app.executors.host import HostExecutor
from app.llm.model_agy import AgyClient
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from app.shell import commands
from tests.conftest import set_settings
from tests.fakes import Script, ScriptedExecutor
from tests.keyed import NO_ORIGIN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import start_in_mode, text
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_host_executor import py
from tests.test_migration_0002 import _config

OWN = {"Origin": "http://127.0.0.1:8790"}
AT = "2026-10-24 00:00:00"


def made(root, *paths):
    for path in paths:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("x", encoding="utf-8")


# --- which files: one walk ------------------------------------------------------------------


def test_the_secret_files_are_each_one_in_the_folder_and_a_secret_folder_as_itself(tmp_path):
    made(
        tmp_path,
        ".env",
        "config/.env.local",
        "keys/id_rsa",
        ".ssh/id_ed25519",
        ".ssh/known_hosts",
        "node_modules/pkg/.env",
        ".venv/lib/x.pem",
        ".git/config",
        "src/.env.example",
        "app.py",
        # a CA bundle installed in a venv by any name is no secret: denied, HTTPS breaks
        "venv/Lib/site-packages/certifi/cacert.pem",
        "env/lib/site-packages/x/cacert.pem",
    )
    workspace._held.clear()
    root = tmp_path.resolve()
    assert sorted(commands.secret_files(root)) == [
        ".env",
        ".ssh",
        "config/.env.local",
        "keys/id_rsa",
    ]


# --- which variables ----------------------------------------------------------------------------


def test_a_secret_variable_is_known_by_its_name():
    names = ["GITHUB_TOKEN", "OPENAI_API_KEY", "DB_PASSWORD", "AUTH_URL", "PATH", "APP_ID"]
    assert [name for name in names if commands.secret_name(name)] == [
        "GITHUB_TOKEN",
        "OPENAI_API_KEY",
        "DB_PASSWORD",
    ]


def test_every_secret_variable_is_held_back_but_those_the_user_passes_and_never_kolonis():
    env = {"GITHUB_TOKEN": "a", "OPENAI_API_KEY": "b", "KOLONI_MODEL_API_KEY": "c", "PATH": "d"}
    assert commands.held_back(env) == ["GITHUB_TOKEN", "OPENAI_API_KEY"]
    assert commands.held_back(env, " github_token , ") == ["OPENAI_API_KEY"]
    assert commands.held_back(env, "KOLONI_MODEL_API_KEY") == ["GITHUB_TOKEN", "OPENAI_API_KEY"]


def test_a_session_a_file_or_a_helper_is_named_not_held_back_though_its_value_is_masked():
    held = ["AWS_SESSION_TOKEN", "GITHUB_TOKEN", "NPM_TOKEN", "OPENAI_API_KEY"]
    named = [
        "DBUS_SESSION_BUS_ADDRESS",
        "SESSION_MANAGER",
        "XDG_SESSION_TYPE",
        "WT_SESSION",
        "DB_PASSWORD_FILE",
        "GIT_CREDENTIAL_HELPER",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GIT_CONFIG_KEY_0",  # (git's settings by number: held back, every git command failed)
    ]
    assert commands.held_back(dict.fromkeys(held + named, "x" * 20)) == held
    assert commands.secret_name("WT_SESSION")  # (what such a one prints is still masked)


def test_a_way_into_a_program_the_user_is_signed_in_to_is_held_back_whatever_its_name():
    # KOLONİ started from a VS Code or Claude Code terminal: `$GIT_ASKPASS` or `git credential
    # fill` over the IPC handle would hand an injected command the user's GitHub credential
    handles = [
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_SSE_PORT",
        "COPILOT_DEBUG_NONCE",
        "GIT_ASKPASS",
        "SSH_ASKPASS",
        "SSH_AUTH_SOCK",
        "VSCODE_GIT_ASKPASS_MAIN",
        "VSCODE_GIT_ASKPASS_NODE",
        "VSCODE_GIT_IPC_HANDLE",
        "VSCODE_INJECTION",
    ]
    env = dict.fromkeys([*handles, "PATH", "GIT_CREDENTIAL_HELPER", "DOCKER_HOST"], "x")
    assert commands.held_back(env) == handles
    assert commands.held_back(env, "SSH_AUTH_SOCK") == [h for h in handles if h != "SSH_AUTH_SOCK"]


@pytest.mark.anyio
async def test_a_command_on_this_machine_gets_no_secret_variable_but_one_passed(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_not_for_a_command")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-passed-on-purpose")
    script = py(
        "import os; print(sorted(k for k in os.environ if k in "
        "('GITHUB_TOKEN', 'OPENAI_API_KEY')), bool(os.environ.get('PATH')))",
        tmp_path,
    )
    for passed, seen in ((None, "[] True"), ("OPENAI_API_KEY", "['OPENAI_API_KEY'] True")):
        running = await HostExecutor(passed).start("k1", script, tmp_path)
        output = "".join([chunk async for chunk in running])
        await asyncio.wait_for(running.wait(), 20)
        assert output.strip() == seen


def test_a_command_is_told_which_secret_variables_were_held_back(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setenv("SHIELD_TEST_TOKEN", "a-value-never-said")
    executor = ScriptedExecutor([Script(["ok\n"])])
    client, _ = make_client([cmd("pytest -q"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    said = wait_run(client, cid, run_id)["tool_calls"][0]["result"]
    held = said.splitlines()[-1]
    assert held.startswith("(secret variables held back from this command: ")
    assert "SHIELD_TEST_TOKEN" in held and held.endswith(
        " - the user can pass one on the Project page, under Commands)"
    )
    assert "a-value-never-said" not in said


# --- the setting ------------------------------------------------------------------------------


def test_a_new_project_passes_no_secret_variable_and_only_the_user_changes_it(
    client, project_dir, monkeypatch
):
    monkeypatch.setenv("SHIELD_TEST_TOKEN", "a-value-never-said")
    project = client.post("/api/projects", json={"root_path": str(project_dir)}).json()
    assert project["pass_env"] is None
    assert "SHIELD_TEST_TOKEN" in project["held_env"]
    assert "a-value-never-said" not in json.dumps(project)
    url = f"/api/projects/{project['id']}"
    # a command an agent runs against the app's address says nothing of where it is from
    assert client.patch(url, json={"pass_env": "X"}, headers=NO_ORIGIN).status_code == 403
    changed = client.patch(url, json={"pass_env": "SHIELD_TEST_TOKEN"}, headers=OWN).json()
    assert changed["pass_env"] == "SHIELD_TEST_TOKEN"
    assert "SHIELD_TEST_TOKEN" not in changed["held_env"]
    assert client.patch(url, json={"pass_env": " "}, headers=OWN).json()["pass_env"] is None


def test_migration_0070_hides_secrets_in_every_project_there_was_and_goes_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0069")
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO projects (id, name, root_path, created_at) "
            f"VALUES ('p', 'p', 'C:/p', '{AT}')"
        )
    command.upgrade(cfg, "0070")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT hide_secrets, pass_env FROM projects").fetchall() == [(1, None)]
    command.downgrade(cfg, "0069")
    with sqlite3.connect(db) as conn:
        names = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
        assert not {"hide_secrets", "pass_env"} & names
        assert conn.execute("SELECT id FROM projects").fetchall() == [("p",)]


def test_executor_for_hands_on_the_projects_variables(tmp_path):
    project = Project(id="p", name="p", root_path=str(tmp_path), pass_env="OPENAI_API_KEY")
    assert executor_for(project)._pass_env == "OPENAI_API_KEY"


# --- 103: the CLIs' own processes -------------------------------------------------------------


@pytest.mark.parametrize(
    ("make", "login"),
    [
        (ClaudeNativeClient, "ANTHROPIC_API_KEY"),
        (CodexNativeClient, "OPENAI_API_KEY"),
        (CopilotNativeClient, None),  # its own sign-in variables were never handed on
        (lambda: AgyClient(reads=False), None),
    ],
)
def test_each_cli_keeps_its_own_sign_in_and_none_of_the_other_secrets(make, login, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "SHIELD_TEST_TOKEN", "MY_PASSWORD"):
        monkeypatch.setenv(name, "a-value")
    monkeypatch.setenv("PLAIN_SETTING", "kept")
    env = make()._inherited()
    assert env["PLAIN_SETTING"] == "kept" and "PATH" in {name.upper() for name in env}
    assert "SHIELD_TEST_TOKEN" not in env and "MY_PASSWORD" not in env
    assert [name for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY") if name in env] == (
        [login] if login else []
    )
    assert "SHIELD_TEST_TOKEN" in make()._inherited("SHIELD_TEST_TOKEN")


def test_claude_code_keeps_its_own_settings_and_no_cli_an_editors_handle(monkeypatch):
    # (set here: conftest takes every held-back name out of a test's environment)
    for name in (
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_MESSAGING_TOKEN",
        "VSCODE_GIT_IPC_HANDLE",
        "CLAUDE_CODE_SSE_PORT",
        "CLAUDE_CODE_MESSAGING_SOCKET",
        "CLAUDE_CODE_SESSION_ID",
    ):
        monkeypatch.setenv(name, "a-value")
    claude, codex = ClaudeNativeClient()._inherited(), CodexNativeClient()._inherited()
    assert [name for name in claude if name.startswith(("CLAUDE_CODE_", "VSCODE_"))] == [
        "CLAUDE_CODE_USE_BEDROCK"
    ]
    assert not [name for name in codex if name.startswith(("CLAUDE_CODE_", "VSCODE_"))]


# --- Copilot run Native: no sandbox of KOLONİ's (0.2.1) ----------------------------------------


@pytest.mark.parametrize("level", ["full_auto", "full_access"])
def test_copilots_commands_run_in_no_sandbox_with_the_passed_secret_alone(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    level,
):
    monkeypatch.setenv("SHIELD_TEST_TOKEN", "a-value")
    monkeypatch.setenv("SHIELD_PASSED_TOKEN", "a-value")
    made(project_dir, ".env")
    client, provider = copilot_native([{"shell": "python hello.py", "output": "hi"}, {"say": "ok"}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    set_settings(client, pid, pass_env="SHIELD_PASSED_TOKEN")
    cid, run_id = start(client, project_dir, provider, mode=level)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = copilot_native.record()
    assert seen["create"]["permissions"] == {"request": True}  # (no "sandbox" among them)
    assert [call["name"] for call in snap["tool_calls"]] == ["run_command"]
    assert snap["tool_calls"][0]["result"].startswith("exit code 0\n")
    assert "SHIELD_PASSED_TOKEN" in seen["names"] and "SHIELD_TEST_TOKEN" not in seen["names"]
