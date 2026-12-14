"""A project's Longest command (0.1.8; 0.1.11: none by default, 1 to 1440 minutes where the user
sets one) - the most an agent's command may ask for, what one that asks for none gets, and how
long KOLONİ's own test run is given. No limit is truly none: no command is waited on with one."""

import json

import pytest

from app.llm.model_client import StepResult, ToolCallRequest
from app.shell.command_runner import CommandRunner
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_background_scenarios import held, until
from tests.test_proof_end_scenarios import asked, begin

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def long_run(seconds=None, id="r1"):
    args = json.dumps({"command": "pytest -q", **({"timeout_seconds": seconds} if seconds else {})})
    return StepResult("", [ToolCallRequest(id, "run_command", args)], 1, 1)


def timeout_said(tools):
    (schema,) = [t for t in tools if t["function"]["name"] == "run_command"]
    return schema["function"]["parameters"]["properties"]["timeout_seconds"]["description"]


@pytest.fixture
def waited(monkeypatch):
    """The limit each command was waited on with (`CommandRunner._through`'s; None: none)."""
    seen = []
    through = CommandRunner._through

    async def spy(self, cid, command_id, running, root, timeout, heard=None):
        seen.append(timeout)
        return await through(self, cid, command_id, running, root, timeout, heard)

    monkeypatch.setattr(CommandRunner, "_through", spy)
    return seen


def test_it_is_none_until_the_user_sets_one_from_the_apps_own_page(make_client, project_dir):
    client, _model = make_client([])
    assert client.get("/api/settings").json()["longest_command"] == 0
    for wrong in (-1, 1441, True, "30", 12.5, None):
        sent = client.patch("/api/settings", json={"longest_command": wrong}, headers=ORIGIN)
        assert sent.status_code == 422, wrong
    # (setting it is the user's, as a budget is: not a command's against the app's address)
    assert client.patch("/api/settings", json={"longest_command": 30}).status_code == 403
    for right in (1, 1440, 0):
        sent = client.patch("/api/settings", json={"longest_command": right}, headers=ORIGIN)
        assert sent.status_code == 200 and sent.json()["longest_command"] == right


def test_with_none_a_command_runs_with_no_limit_unless_it_asks_for_one(
    make_client, wait_run, project_dir, waited
):
    executor = ScriptedExecutor([Script(["2 passed\n"]), Script(["2 passed\n"])])
    client, model = make_client(
        [long_run(), long_run(7200, "r2"), long_run(86401, "r3"), text("ran")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, after_change="nothing")
    snap = wait_run(client, cid, run_id)
    # (the old cap was 600 s, and 120 where none was asked for: neither is there)
    assert waited == [None, 7200]
    assert [c["timeout_seconds"] for c in snap["commands"]] == [0, 7200]
    assert "timed out" not in json.dumps(snap["tool_calls"])
    said = [t["result"] for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert said[2].startswith("error: timeout_seconds must be between 1 and 86400, the longest")
    assert "Settings" not in said[2]  # (nothing to raise)
    assert timeout_said(model.tool_args[0]) == (
        "Optional: stop the command after this many seconds (1 to 86400). Without it there is "
        "no limit: give one where it may hang."
    )


def test_a_set_limit_is_a_commands_most_and_its_default(make_client, wait_run, project_dir, waited):
    executor = ScriptedExecutor([Script(["2 passed\n"]), Script(["2 passed\n"])])
    client, model = make_client(
        [long_run(1801), long_run(id="r2"), long_run(1800, "r3"), text("ran")], executor=executor
    )
    client.patch("/api/settings", json={"longest_command": 30}, headers=ORIGIN)
    cid, run_id = begin(client, project_dir, after_change="nothing")
    snap = wait_run(client, cid, run_id)
    said = [t["result"] for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert said[0].startswith("error: timeout_seconds must be between 1 and 1800, the longest")
    assert "the user can raise or lift it in Settings › When you’re asked" in said[0]
    assert waited == [1800, 1800]
    assert [c["timeout_seconds"] for c in snap["commands"]] == [1800, 1800]
    assert timeout_said(model.tool_args[0]) == (
        "Optional: stop the command after this many seconds (1 to 1800); 1800 without it."
    )


@pytest.mark.parametrize(("minutes", "seconds"), [(45, 45 * 60), (0, 0)])
def test_kolonis_own_test_run_is_given_the_apps_longest(
    make_client, wait_run, project_dir, gate, minutes, seconds
):
    executor = ScriptedExecutor([held(gate, "....\n")])
    client, _model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=executor
    )
    cid, run_id = begin(
        client, project_dir, check_command="python check.py", longest_command=minutes
    )
    (ran,) = until(
        lambda: [
            c
            for c in client.get(f"/api/conversations/{cid}").json()["commands"]
            if c["status"] == "running"
        ]
    )
    assert ran["timeout_seconds"] == seconds, ran
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def test_kolonis_own_wait_is_held_to_a_set_limit_never_refused_for_it():
    """A check's own wait (2 minutes for a style tool, what is left of a watched turn's) asked of
    a command where the user set a shorter Longest command: the limit, not a refusal."""
    from types import SimpleNamespace

    from app.agent.proof_mixin import ProofMixin

    runner = SimpleNamespace(commands=SimpleNamespace(longest=lambda _cid: 60))
    ctx = SimpleNamespace(cid="c1")
    assert ProofMixin._own_limit(runner, ctx, 120) == 60
    assert ProofMixin._own_limit(runner, ctx, 30) == 30
    runner.commands.longest = lambda _cid: None  # (no limit: its own wait stands)
    assert ProofMixin._own_limit(runner, ctx, 120) == 120
