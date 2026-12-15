"""A test of `test_native_agent` left on the old order (conftest's switch: no take_in) as it was,
until `k-yeni-duzen` settles F4 (K3a): under take_in a file a sub-agent's command made reaches the
project with no change row - on a branch after take_in, as in the project itself (B-324's own
record)."""

from tests.test_chat_flow import text
from tests.test_native_agent import _roles_on, native_app, start, wait_run  # noqa: F401


def test_what_a_sub_agents_command_made_is_not_put_down_to_its_native_parent(
    native_app, wait_run, project_dir
):
    from tests.test_spawn import call, step

    client, provider, default = native_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "make files"}},
            {"say": "Done."},
        ],
        default_steps=[
            step(call("run_command", {"command": "echo x > side.txt"}, "c")),
            step(call("write_file", {"path": "made.txt", "content": "new\n"}, "w")),
            text("made them"),
        ],
    )
    local = client.get("/api/providers").json()[0]
    _roles_on(client, local, "Coder")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "side.txt").exists()
    by = {a["id"]: a["name"] for a in snap["agents"]}
    # Both are the Coder's, taken in from its copy. side.txt has a diff since B-324: `>` in
    # Windows PowerShell wrote UTF-16, taken in whole with no diff and so with no record.
    assert [(c["path"], c["origin"], by[c["agent_id"]]) for c in snap["file_changes"]] == [
        ("made.txt", "koloni", "Coder"),
        ("side.txt", "koloni", "Coder"),
    ]
