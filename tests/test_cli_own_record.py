"""What a CLI that works with its own tools leaves on KOLONİ's record: not what its commands put in
`.koloni/`, and how a command that a Stop cut off ended."""

import json

import pytest

from tests.test_claude_native import calls_by_name, claude_app  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app, start, wait_run  # noqa: F401  (fixtures)


def test_what_a_command_leaves_in_kolonis_folder_is_not_the_agents_work(
    native_app, wait_run, project_dir
):
    """Live (2 Jan 2027): a browser's profile in `.koloni/tries/` was "110 files, +528"."""
    profile = {f".koloni/tries/welcome/edge/{n}.json": "{}\n" for n in range(3)}
    client, provider, _ = native_app(
        [
            {
                "run": "node look.mjs",
                "output": "",
                "exit": 0,
                "touches": {**profile, ".koloni/specs/page.md": "A page\n", "made.txt": "new\n"},
            },
            # (What its own write tool wrote is on its step list, and not in the project's line.)
            {"write": ".koloni/tries/welcome/a.html", "content": "<p>a</p>\n"},
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    own = ".koloni/tries/welcome/a.html"
    assert {c["path"] for c in snap["file_changes"]} == {".koloni/specs/page.md", "made.txt", own}
    written = [json.loads(t["arguments"])["path"] for t in snap["tool_calls"][1:]]
    assert sorted(written) == [".koloni/specs/page.md", own, "made.txt"]
    (line,) = [m["content"] for m in snap["messages"] if m["role"] == "landed"]
    assert "made.txt" in line and "page.md" in line and "tries" not in line


@pytest.mark.parametrize("stop", [None, "stopped by the user"])
def test_a_command_a_stop_cut_off_is_stopped_not_failed(
    claude_app, wait_run, project_dir, monkeypatch, stop
):
    """Its CLI says of both only that it failed, with no exit code."""
    bash = {"tool": "Bash", "input": {"command": "python serve.py"}, "error": "it ended"}
    client, provider, _ = claude_app([bash, {"say": "Done."}])
    monkeypatch.setattr(client.app.state.runner, "_stop_of", lambda _agent: stop)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    (command,), call = snap["commands"], calls_by_name(snap)["run_command"]
    if stop:
        assert (command["status"], call["status"]) == ("killed", "interrupted")
        assert call["result"].startswith(stop)
    else:
        assert (command["status"], call["status"]) == ("exited", "failed")
