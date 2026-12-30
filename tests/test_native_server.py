"""A server that is to stay on, for a CLI run Native: start_server on KOLONİ's bridge is run_command
with keep_running - its row, judge, limits and Previews -, with command_output and stop_command.
(Live, 25 Dec 2026: haiku's own died with its answer, then one it detached outlived even Stop.)"""

import json
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.agent import native_mixin
from app.agent.ctx import Ctx
from app.llm.model_agy import REACH_KOLONI
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from tests.keyed import OWN
from tests.test_chat_flow import begin, text
from tests.test_claude_native import claude_app, start  # noqa: F401  (a fixture)
from tests.test_keep_running import SERVER, snap, until
from tests.test_spawn import call, step

THREE = {"start_server", "command_output", "stop_command"}


def starts(folder="site"):
    python = f'& "{sys.executable}"' if sys.platform == "win32" else f'"{sys.executable}"'
    return {
        "koloni": "start_server",
        "args": {"command": f"{python} -u serve.py", "folder": folder},
    }


def test_a_server_a_native_cli_starts_outlives_its_answer_and_is_yours_to_stop(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    (project_dir / "site").mkdir()
    (project_dir / "site" / "serve.py").write_text(SERVER)
    client, provider, _ = claude_app(
        [
            starts(),
            {"koloni": "command_output", "args": {"id": "none"}},
            starts(folder="nowhere"),
            {"say": "It is up."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    done = wait_run(client, cid, run_id, timeout=60)
    try:
        assert done["runs"][0]["status"] == "completed", done["runs"][0]["error"]
        assert set(claude_app.record()["tools"]) >= THREE
        (row,) = done["commands"]
        assert (row["status"], row["keep_running"], row["cwd"]) == ("running", True, "site")
        assert row["preview_url"].startswith("http://127.0.0.1:")
        up, read, refused = claude_app.record()["results"]
        assert f"keeps running as command {row['id']}, serving" in json.dumps(up)
        assert row["id"] in json.dumps(read)  # (what runs here is named: it is read by its id)
        assert "is not a folder" in json.dumps(refused)
        assert [t["name"] for t in done["tool_calls"]].count("run_command") == 2
    finally:
        for row in done["commands"]:
            client.post(f"/api/commands/{row['id']}/stop", headers=OWN)
    until(lambda: {c["status"] for c in snap(client, cid)["commands"]} == {"killed"}, 30)


def test_who_runs_commands_is_told_kolonis_own_port(
    claude_app,  # noqa: F811
    make_client,
    wait_run,
    project_dir,
):
    """Live, 30 Dec 2026: a Native agent put the server of the app it wrote on port 8790."""
    client, provider, _ = claude_app([{"say": "Done."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id, timeout=60)
    assert "Port 8790 is KOLON" in claude_app.record()["stdin"]
    # (the port it runs on, and the same at each step: the prompt cache)
    client, model = make_client([step(call("list_dir", {"path": "."})), text("done")])
    runner = client.app.state.runner
    runner.settings = replace(runner.settings, port=9123)
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    first, second = (one[0]["content"] for one in model.calls[:2])
    assert first == second and "Port 9123 is KOLONİ's\nown: no server" in first


def test_a_fourth_is_refused(claude_app, wait_run, project_dir):  # noqa: F811
    (project_dir / "site").mkdir()
    (project_dir / "site" / "serve.py").write_text(SERVER)
    client, provider, _ = claude_app([*[starts() for _ in range(4)], {"say": "Three are up."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    done = wait_run(client, cid, run_id, timeout=120)
    try:
        assert done["runs"][0]["status"] == "completed", done["runs"][0]["error"]
        assert [row["status"] for row in done["commands"]] == ["running"] * 3
        *_up, fourth = claude_app.record()["results"]
        assert "at most three commands keep running" in json.dumps(fourth), fourth
    finally:
        for row in done["commands"]:
            client.post(f"/api/commands/{row['id']}/stop", headers=OWN)
    until(lambda: {c["status"] for c in snap(client, cid)["commands"]} == {"killed"}, 30)


def test_no_other_argument_passes():
    from app.agent.native_mixin import server_asked

    asked = json.loads(
        server_asked('{"command": "vite", "timeout_seconds": 5, "keep_running": false}')
    )
    # (no folder named: run_command's own way, the part of the project it works in)
    assert asked == {"command": "vite", "keep_running": True}
    assert json.loads(server_asked("[]")) == {"command": None, "keep_running": True}
    assert json.loads(server_asked('{"command": "vite", "folder": "web"}'))["cwd"] == "web"


@pytest.mark.parametrize(
    "change, given",
    [
        ({}, True),
        ({"depth": 1, "root": "a"}, True),  # (a sub-agent with no copy: it goes with its work)
        ({"model": SimpleNamespace(reads=True)}, False),
        ({"answering": True}, False),
        ({"tools": ("spawn_agent",)}, False),  # (a role that runs no command, a plan's turn)
        ({"model": SimpleNamespace(collaborates=False)}, False),
    ],
)
def test_only_one_at_its_own_work_is_given_it(client, monkeypatch, change, given):
    told = {"run_id": "r", "cid": "c", "root": ".", "agent_id": "a", "role": "Orchestrator"}
    ctx = Ctx(**{**told, "tools": ("run_command", "spawn_agent"), "depth": 0, **change})
    monkeypatch.setattr(client.app.state.runner, "_works_in", lambda ctx: None)
    offered = client.app.state.runner._servers_offered(ctx)
    assert {one["function"]["name"] for one in offered} == (THREE if given else set())


@pytest.mark.parametrize("why", ["in a copy", "switched off"])
def test_none_is_given_in_a_copy_or_with_commands_switched_off(client, monkeypatch, why):
    runner = client.app.state.runner
    if why == "in a copy":
        monkeypatch.setattr(runner, "_works_in", lambda ctx: ctx.agent_id)
    else:
        monkeypatch.setattr(runner, "_off", lambda: frozenset({"run_command"}))
    ctx = Ctx("r", "c", ".", "a", "Orchestrator", ("run_command",), 0)
    assert runner._servers_offered(ctx) == []
    # (A sub-agent serves what it made in its copy; a long command would outlive its work.)
    names = {one["function"]["name"] for one in runner._servers_offered(replace(ctx, depth=1))}
    assert names == (THREE if why == "in a copy" else set())


def test_none_is_given_to_one_started_read_only(claude_app, wait_run, project_dir, monkeypatch):  # noqa: F811
    monkeypatch.setattr(native_mixin, "reads_only", lambda *_: True)
    client, provider, _ = claude_app([{"say": "Looked."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id, timeout=60)
    tools = claude_app.record()["tools"]
    assert "spawn_agent" in tools and "start_server" not in tools


@pytest.mark.parametrize(
    "client_class", [ClaudeNativeClient, CodexNativeClient, CopilotNativeClient]
)
def test_a_native_cli_is_told_to_start_a_server_so(client_class):
    from app.llm.model_native import CLAUDE_RULES

    rules = CLAUDE_RULES if client_class is ClaudeNativeClient else client_class.rules
    assert "start_server" in REACH_KOLONI  # (agy's)
    assert "start_server" in rules and "never" in rules.split("start_server")[1][:160].lower()
