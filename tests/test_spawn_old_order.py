"""K3a: tests of `test_spawn` left on the old order (take_in off: `tests/conftest`'s switch), unchanged.

`test_a_coder_an_architect_opens_writes_the_file` waits for a decision (finding P1 of K3a piece 3): an
Architect has no tool that changes things, so the Orchestrator opens it with no branch
(`_gets_branch`), and the Coder it opens writes in the Architect's PLAIN copy - in a git project too -,
which the Orchestrator's take_in takes in file by file ("TAKEN", the plain take-in). That route is in no
list of who still gets a plain copy; it goes with the plain take-in code or gets a branch of its own."""

from tests.test_chat_flow import text
from tests.test_spawn import begin, call, spawn, step


def test_a_coder_an_architect_opens_writes_the_file(make_client, wait_run, project_dir):
    client, _ = make_client(
        [
            spawn("Architect"),
            spawn("Coder", id="s2"),
            step(call("write_file", {"path": "x.txt", "content": "x"}, "w1")),
            text("coded"),
            text("designed"),
            text("led"),
        ]
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        content="Architect, design it and hand the code to a Coder",
    )
    snap = wait_run(client, cid, run_id)
    assert [a["role_name"] for a in snap["agents"]] == ["Lead", "Architect", "Coder"]
    written = next(t for t in snap["tool_calls"] if t["name"] == "write_file")
    assert written["status"] == "succeeded", written["result"]
    assert (project_dir / "x.txt").read_text() == "x"
