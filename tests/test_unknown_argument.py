"""An argument a KOLONİ tool does not have (K86): the call runs, and its result names it and lists
the tool's own; a result of a call that gave none says nothing."""

import pytest

from app.toolbox.arguments import unknown_arguments
from tests.fakes import Script, ScriptedExecutor
from tests.test_chat_flow import text
from tests.test_spawn import begin, call, step


def results(model):
    """What the model was told of each of its calls, by the call's id."""
    return {
        one["tool_call_id"]: one["content"]
        for one in model.calls_of["Lead"][-1]
        if one["role"] == "tool"
    }


def test_an_argument_a_tool_does_not_have_is_named_in_its_result(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([Script(["built\n"]), Script(["built\n"])])
    steps = [
        step(call("run_command", {"command": "make build", "wait": False}, "odd")),
        step(call("run_command", {"command": "make build", "timeout_seconds": 60}, "own")),
        step(call("read_file", {"file": "greeting.txt"}, "missed")),
        text("done"),
    ]
    client, model = make_client({"Lead": steps}, executor=executor)
    cid, run_id = begin(client, project_dir)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    told = results(model)
    assert "built" in told["odd"]  # (it ran)
    line = told["odd"].splitlines()[-1]
    assert line.startswith('[KOLONİ: run_command has no argument "wait"; it has: command, ')
    assert "keep_running" in line and line.endswith("]")
    assert "[KOLONİ: run_command" not in told["own"]
    # (a call that failed for want of the right one says it too)
    assert '[KOLONİ: read_file has no argument "file"; it has: path, ' in told["missed"]


@pytest.mark.parametrize(
    "name, args",
    [
        ("run_command", {"command": "ls"}),
        ("spawn_agent", {"role": "Coder", "folder": "core"}),  # (taken where not offered)
        ("github__search", {"query": "x"}),  # (an MCP server's: it answers for itself)
        ("start_server", {"command": "ls", "wait": 1}),  # (never offered: not known what it has)
    ],
)
def test_nothing_is_said_where_nothing_is_odd_or_known(name, args):
    known = {"run_command": ["command"], "spawn_agent": ["role", "task"]}
    assert unknown_arguments(name, args, known) == ""


def test_a_long_name_is_cut_and_a_few_are_said():
    said = unknown_arguments("show", {f"{n}" + "x" * 500: 1 for n in range(50)}, {"show": ["path"]})
    assert len(said) < 400 and "and 45 more" in said
