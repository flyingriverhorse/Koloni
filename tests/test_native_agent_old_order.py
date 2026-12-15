"""Two tests of `test_native_agent` (slice 9: a Codex Lead's Coders at the same time) left on the
old order - conftest's switch, no take_in - until a finding of the new one is settled: with take_in
on, a Codex Lead's second Coder stays "proposed" while the Lead is "running" (K3a). Moved here
as they were, `test_native_agent`'s size."""

from tests.test_native_agent import _names, _roles_on, native_app, start, wait_run  # noqa: F401
from tests.test_parallel import until


def test_a_codex_leads_two_spawns_on_codex_work_at_the_same_time(
    native_app, wait_run, project_dir, tmp_path
):
    # B-199 (live, 29 Oct): a Codex Lead's Coders on Codex ran one after another, each call
    # lasting till its Coder was done. The stand-in calls KOLONİ's tools one after another.
    go = tmp_path / "go"
    client, provider, _default = native_app(
        [
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "task-1"}},
            {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "task-2"}},
            {"say": "Both at work."},
        ],
        task_scripts={
            f"task-{n}": [{"wait_for": str(go)}, {"say": f"kid-{n} done"}] for n in (1, 2)
        },
        later_script=[{"say": "Both done."}],
        later_when="Message from Coder",
    )
    _roles_on(client, provider, "Coder")
    cid, run_id = start(client, project_dir, provider)
    until(
        client,
        cid,
        lambda s: _names(s) == {"Lead": "waiting", "Coder": "running", "Coder 2": "running"},
        timeout=20,
    )
    go.write_text("")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    coder, other = (next(x for x in snap["agents"] if x["name"] == n) for n in ("Coder", "Coder 2"))
    assert other["started_at"] < coder["ended_at"] and coder["started_at"] < other["ended_at"]
    assert snap["messages"][-1]["content"] == "Both done."


def test_a_third_codex_coder_waits_in_line_at_the_chats_two(
    native_app, wait_run, project_dir, tmp_path
):
    go = tmp_path / "go"
    client, provider, _default = native_app(
        [
            *(
                {"koloni": "spawn_agent", "args": {"role": "Coder", "task": f"task-{n}"}}
                for n in (1, 2, 3)
            ),
            {"say": "All at work."},
        ],
        task_scripts={
            f"task-{n}": [{"wait_for": str(go)}, {"say": f"kid-{n} done"}] for n in (1, 2, 3)
        },
        later_script=[{"say": "All done."}],
        later_when="Message from Coder",
    )
    _roles_on(client, provider, "Coder")
    cid, run_id = start(client, project_dir, provider)
    until(
        client,
        cid,
        lambda s: (
            _names(s)
            == {"Lead": "waiting", "Coder": "running", "Coder 2": "running", "Coder 3": "queued"}
        ),
        timeout=20,
    )
    go.write_text("")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert set(_names(snap).values()) == {"completed"}
