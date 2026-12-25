"""Claude Code run natively, a command of its own Bash in the background (`run_in_background`).
Measured on 2.1.358 (24 Dec 2026): its tool returns at once and the turn ends with a first result;
with stdin open a task_notification says how the command ended, and it takes one more turn on that,
with its own result. The answer stays open till then - never for ever (a server), and never shut to
the user's word or Stop."""

import pytest

from tests.keyed import OWN
from tests.test_claude_native import (
    FIRST,
    LAUNCHED,
    NOTIFIED,
    calls_by_name,
    claude_app,  # noqa: F401  (a fixture)
    start,
)
from tests.test_parallel import until
from tests.test_send_now import now
from tests.test_send_now_cli import started

SERVE = {
    "tool": "Bash",
    "id": "toolu_bg",
    "input": {"command": "npm test", "run_in_background": True},
    "open": True,
}


def in_background(use_id="toolu_bg", task="b9wk1tvuj"):
    """The events of its launch, in their order, as measured."""
    listed = [{"task_id": task, "task_type": "local_bash"}]
    begun = {"task_id": task, "tool_use_id": use_id, "is_backgrounded": True}
    begun |= {"subtype": "task_started", "task_type": "local_bash"}
    return [
        {"system": {"subtype": "background_tasks_changed", "tasks": listed}},
        {"system": begun},
        {"result_for": use_id, "result": f"Command running in background with ID: {task}."},
    ]


def command_over(status="completed", said="completed (exit code 0)", use_id="toolu_bg"):
    """How it says the command ended, then what is left at work: nothing."""
    summary = f'Background command "exit code 7 is fine" {said}'
    ended = {"subtype": "task_notification", "task_id": "b9wk1tvuj", "tool_use_id": use_id}
    return [
        {"system": {**ended, "status": status, "summary": summary}},
        {"system": {"subtype": "background_tasks_changed", "tasks": []}},
    ]


def said_of(snap):
    return "".join(m["content"] or "" for m in snap["messages"] if m["role"] == "assistant")


@pytest.mark.parametrize(
    "status, said, code",
    [("completed", "completed (exit code 0)", 0), ("failed", "failed with exit code 3", 3)],
)
def test_a_command_in_the_background_holds_the_answer_till_it_ended(
    claude_app, wait_run, project_dir, tmp_path, status, said, code
):
    gate = tmp_path / "ended"
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            {"say": "The tests run."},
            FIRST,
            {"wait_for": str(gate)},
            *command_over(status, said),
            {"say": "They are over."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = until(client, cid, lambda s: "The tests run." in said_of(s), 20)
    assert (snap["commands"][0]["status"], snap["runs"][0]["status"]) == ("running", "running")
    gate.write_text("x")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "They are over." in said_of(snap)
    (row,) = snap["commands"]
    assert (row["command"], row["status"], row["exit_code"]) == ("npm test", "exited", code)
    assert calls_by_name(snap)["run_command"]["result"].startswith(f"exit code {code}")
    assert snap["runs"][0]["input_tokens"] == 700  # (both turns')


@pytest.mark.parametrize("ends", ["it is silent", "it is gone", "another ending", "off its list"])
def test_a_command_never_said_to_have_ended_is_not_known_and_the_answer_stands(
    claude_app, wait_run, project_dir, ends
):
    over = {
        "it is silent": [{"hang": True}],  # (a dev server: past the CLI's silence, 3 s here)
        "it is gone": [{"die": 0}],
        "another ending": command_over("killed", "was stopped"),
        "off its list": command_over()[1:],
    }[ends]
    client, provider, _ = claude_app(
        [SERVE, *in_background(), {"say": "The server runs."}, FIRST, *over],
        timeout=3 if ends == "it is silent" else 30,
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "The server runs." in said_of(snap)
    assert (snap["commands"][0]["status"], snap["commands"][0]["exit_code"]) == ("unknown", None)
    assert calls_by_name(snap)["run_command"]["status"] == "unknown"


def test_a_command_over_before_its_tool_returned_ends_once_as_it_was_said(
    claude_app, wait_run, project_dir
):
    *launched, returned = in_background()
    client, provider, _ = claude_app(
        [SERVE, *launched, *command_over("failed", "failed with exit code 3"), returned]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(c["status"], c["exit_code"]) for c in snap["commands"]] == [("exited", 3)]


def test_a_cli_that_says_nothing_of_a_background_command_ends_as_before(
    claude_app, wait_run, project_dir
):
    client, provider, _ = claude_app([SERVE, in_background()[2], {"say": "It runs."}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert [c["status"] for c in snap["commands"]] == ["exited"]


def test_you_can_write_and_stop_while_a_command_in_the_background_holds_the_answer(
    claude_app, wait_run, project_dir
):
    client, provider, _ = claude_app(
        [
            SERVE,
            *in_background(),
            {"say": "The server runs."},
            FIRST,
            {"await_steer": 60},
            {"say": "Yes, it still runs."},
            FIRST,
            {"hang": True},
        ],
        version="2.1.358",
        # (measured: one it cuts off as its input closes, it says to have failed)
        on_interrupt=[
            {"type": "system", **one["system"]}
            for one in command_over("failed", "failed with exit code 1")
        ],
    )
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "The server runs." in said_of(s), 20)
    now(client, cid, "does it run?")
    snap = until(client, cid, lambda s: "Yes, it still runs." in said_of(s), 30)
    assert [r["status"] for r in snap["runs"]] == ["running"]  # (read in the answer at work)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["commands"][0]["status"] == "unknown"


def test_you_can_write_while_a_sub_agent_of_its_own_works_in_the_background(
    claude_app, wait_run, project_dir
):
    script = [*LAUNCHED, {"say": "It is at work."}, FIRST, {"await_steer": 60}]
    script += [{"say": "It looks still."}, FIRST, NOTIFIED, {"say": "It prints hi."}]
    client, provider, _ = claude_app(script, version="2.1.358")
    cid, run_id = started(client, project_dir, provider)
    until(client, cid, lambda s: "It is at work." in said_of(s), 20)
    now(client, cid, "how far is it?")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert [r["status"] for r in snap["runs"]] == ["completed"], snap["runs"][0]["error"]
    assert "It looks still." in said_of(snap) and "It prints hi." in said_of(snap)
    assert calls_by_name(snap)["claude__Agent"]["status"] == "succeeded"
