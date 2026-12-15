"""Two tests of `test_mcp_review` left on the old order (conftest's switch: no take_in) as they were
(K3a): what a sub-agent is told of its copy's path pins the lazily made plain copy - "until it has a
copy it works in the project; from the step after, in the copy" and the note of the copy on its first
write (`THE_COPY`). An agent the Orchestrator opens has its branch's worktree before its first step
now; a lazily made plain copy is still made by the routes `_merge` serves, and nothing else pins
this. They go, or move, with that path.
"""

import json

from app.workspace import copies
from tests.test_chat_flow import text
from tests.test_mcp_review import THE_COPY, THE_FOLDER, WRITES, copy_of
from tests.test_mcp_scenarios import LONG, calls, events, give, server
from tests.test_session_agent import _begin as begin_on
from tests.test_session_agent import session_app  # noqa: F401  (a fixture)
from tests.test_spawn import begin, call, role_id, spawn, step


def test_a_sub_agent_in_a_copy_is_told_its_copys_path_and_a_lead_the_projects(
    make_client, wait_run, project_dir, tmp_path
):
    """A sub-agent that has changed a file works in a copy of its own from then on. Told
    the project's path, a server's tool it points at that file would read it as it was -
    and one that writes would write past the copy, into the project itself."""
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder", "do it"),
                step(call("fake__echo", {"text": "hi"}, "e")),
                text("done"),
            ],
            "Coder": [
                step(call("write_file", WRITES, "w")),
                step(call("fake__where", {}, "m")),
                text("did it"),
            ],
        }
    )
    _made, record, _ = server(client, tmp_path, free=True)
    give(client, "Lead", "fake")
    give(client, "Coder", "fake")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    copy = copy_of(client, snap, "Coder")
    # git that the Coder's server runs in its copy runs no hook of the repository there, as its
    # commands' does (`copies.git_env`); the Lead's, in the project, is given nothing of it
    told = sorted(
        (e["env"].get("GIT_CONFIG_PARAMETERS") or "" for e in events(record, "start")), key=bool
    )
    assert (
        len(told) == 2
        and told[0] == ""
        and told[1].startswith(f"'core.hooksPath={copy.parent / copies.NO_HOOKS}'")
    )
    before, *after = (request[0]["content"] for request in model.calls_of["Coder"])
    # until it has a copy it works in the project; from the step after, in the copy
    assert THE_FOLDER.format(project_dir) in before and str(copy) not in before
    for told in after:
        assert THE_FOLDER.format(copy) in told and THE_FOLDER.format(project_dir) not in told
    # and with the change that made the copy, where the rest of it is said
    assert calls(snap)["write_file"][1].endswith(THE_COPY.format(copy))
    # the lead works in the project, also after its sub-agent has a copy
    for request in model.calls_of["Lead"]:
        assert THE_FOLDER.format(project_dir) in request[0]["content"]
        assert str(copy) not in request[0]["content"]


def test_a_cli_session_in_a_copy_is_told_its_copys_path_when_the_copy_is_made(
    session_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    """Its instructions are written once, before it has a copy: the copy's path follows with
    the note of the copy. (What an agent without a server is told there is pinned whole in
    tests/test_copy_runner.py: nothing of a path.)"""
    client, provider, _ = session_app(
        [
            {"call": "write_file", "args": WRITES},
            {"call": "fake__where", "args": {}},
            {"say": "did it"},
        ],
        default_steps={"Lead": [spawn("Coder", "do it"), text("done")]},
    )
    server(client, tmp_path, free=True)
    give(client, "Lead", "fake")
    give(client, "Coder", "fake")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid, run_id = begin_on(client, project_dir, None, "full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    wrote = calls(snap)["write_file"][1]
    assert "From here on you work in a copy of the project of your own" in wrote
    assert wrote.endswith(THE_COPY.format(copy_of(client, snap, "Coder")))
    seen = session_app.record()
    assert seen["results"][0]["content"][0]["text"] == wrote and "fake__where" in seen["tools"]
    told = json.loads(seen["stdin"][seen["stdin"].index("\n\n{") + 2 :])["instructions"]
    assert THE_FOLDER.format(project_dir) in told  # where it worked when they were written
