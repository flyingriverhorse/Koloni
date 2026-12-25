"""A server that is to stay on, for a CLI run Native: start_server on KOLONİ's bridge is run_command
with keep_running - its row, judge, limits and Previews -, with command_output and stop_command.
(Live, 25 Dec 2026: haiku's own died with its answer, then one it detached outlived even Stop.)"""

import json
import sys
from types import SimpleNamespace

import pytest

from app.agent.ctx import Ctx
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from app.shell.command_runner import MAX_SERVING
from tests.keyed import OWN
from tests.test_claude_native import claude_app, start  # noqa: F401  (a fixture)
from tests.test_keep_running import SERVER, snap, until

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


def test_no_more_than_three_are_started_and_no_other_argument_passes(client):
    from app.agent.native_mixin import server_asked

    asked = json.loads(
        server_asked('{"command": "vite", "timeout_seconds": 5, "keep_running": false}')
    )
    assert asked == {"command": "vite", "cwd": ".", "keep_running": True}
    assert json.loads(server_asked("[]")) == {"command": None, "cwd": ".", "keep_running": True}
    assert MAX_SERVING == 3  # (`CommandRunner._may_serve`, for every keep_running alike)


@pytest.mark.parametrize(
    "change, given",
    [
        ({}, True),
        ({"depth": 1}, False),  # (an agent the Orchestrator opened: it works in a copy)
        ({"answering": True}, False),
        ({"tools": ("spawn_agent",)}, False),  # (a role that runs no command, a plan's turn)
        ({"model": SimpleNamespace(collaborates=False)}, False),
    ],
)
def test_only_the_orchestrator_at_its_own_work_is_given_it(client, change, given):
    told = {"run_id": "r", "cid": "c", "root": ".", "agent_id": "a", "role": "Orchestrator"}
    ctx = Ctx(**{**told, "tools": ("run_command", "spawn_agent"), "depth": 0, **change})
    offered = client.app.state.runner._servers_offered(ctx)
    assert {one["function"]["name"] for one in offered} == (THREE if given else set())


@pytest.mark.parametrize(
    "client_class", [ClaudeNativeClient, CodexNativeClient, CopilotNativeClient]
)
def test_a_native_cli_is_told_to_start_a_server_so(client_class):
    from app.llm.model_native import CLAUDE_RULES

    rules = CLAUDE_RULES if client_class is ClaudeNativeClient else client_class.rules
    assert "start_server" in rules and "never" in rules.split("start_server")[1][:160].lower()
