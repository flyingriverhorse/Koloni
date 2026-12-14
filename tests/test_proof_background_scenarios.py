"""KOLONİ's own test runs for run_checks (0.2.0: nothing runs after an answer by itself - the whole
suite that went on after it went with the end check): each run is a check of its own the user may
stop ("Stop this check"), one at a time as Settings › When the work is done says, with the test
processes it may start; a project is not deleted under one; a row an older KOLONİ left running is
settled at a restart. The helpers here (`until`, `rows_of`, `held`) are other modules' too."""

import time

import pytest

from app.agent import check_runs_mixin
from app.checked import proof
from app.db.models import Message
from tests.conftest import scaled
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import OWN, PASS, asked, begin, proof_calls, run

PYTEST = "python -m pytest -q"


def until(read, seconds=10.0):
    deadline = time.monotonic() + scaled(seconds)
    while not (found := read()):
        assert time.monotonic() < deadline, "never came"
        time.sleep(0.02)
    return found


def rows_of(client, cid, run_id):
    snap = client.get(f"/api/conversations/{cid}").json()
    found = [
        m["checked"] for m in snap["messages"] if m["role"] == "checked" and m["run_id"] == run_id
    ]
    return found[0] if found else []


def held(gate, *chunks, code=0):
    return Script(list(chunks) or ["....\n"], exit_code=code, hold=gate)


@pytest.mark.skipif(__import__("shutil").which("git") is None, reason="git is not installed")
def test_put_back_waits_for_the_turns_test_run_to_end(
    make_client, wait_run, project_dir, monkeypatch, gate
):
    # (review of CL-336 L: a click while a run of the turn still goes on was undone by it at once)
    from tests.test_proof_end_scenarios import _git_project

    (project_dir / "data.txt").write_bytes(b"as it was\n")
    _git_project(project_dir, monkeypatch)
    rewrites = {"data.txt": "rewritten by the tests\n"}
    executor = ScriptedExecutor([Script(["1 passed\n"], writes=rewrites), held(gate, "2 passed\n")])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            asked(),
            write("a.py", "x = 2\n", "w2"),
            asked("k2"),
            text("ok"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    until(lambda: len(executor.started) == 2)  # (the second run_checks' run is held)
    put = client.post(f"/api/runs/{run_id}/check/put-back", headers=OWN)
    assert put.status_code == 409 and "still goes on" in put.json()["detail"]
    gate.release()
    wait_run(client, cid, run_id)
    put = client.post(f"/api/runs/{run_id}/check/put-back", headers=OWN)
    assert put.json() == {"put_back": ["data.txt"], "refused": []}


def test_a_later_pass_keeps_put_back_to_before_the_first_run(make_client):
    # (review of CL-336 L: each pass has its own look - one taken after an earlier pass's run
    # rewrote a file would put it back to what that run made)
    import hashlib
    from types import SimpleNamespace

    client, _model = make_client([])
    runner = client.app.state.runner
    ctx = SimpleNamespace(run_id="r-later", folder="x")
    made, again = b"made by the first run\n", b"and by the next\n"

    def digest(data):
        return hashlib.sha256(data).hexdigest()

    runner._keep_changed(ctx, proof.Before("abc", {}), {"data.txt": digest(made)})
    runner._keep_changed(ctx, proof.Before("abc", {"data.txt": made}), {"data.txt": digest(again)})
    assert runner._changed_state("r-later")["files"]["data.txt"] == {
        "after": digest(again),
        "before": None,
        "secret": False,
    }
    # (one changed by someone else between the passes: put back to that)
    runner._keep_changed(
        ctx, proof.Before("abc", {"data.txt": b"yours\n"}), {"data.txt": digest(made)}
    )
    kept = runner._changed_state("r-later")["files"]["data.txt"]["before"]
    assert (runner._changed_place("r-later") / kept).read_bytes() == b"yours\n"


def test_stopped_while_waiting_for_the_machine_it_says_so(make_client, wait_run, project_dir):
    # (Review item 3: its clock is from its start - and one that never started says that.)
    client, _model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=ScriptedExecutor([])
    )
    runner = client.app.state.runner
    slot = runner._test_slot
    client.portal.call(slot.acquire)  # (another run holds the machine)
    try:
        cid, run_id = begin(client, project_dir, check_command="python check.py")
        until(lambda: runner.checking(run_id))
        assert client.post(f"/api/runs/{run_id}/check/stop", headers=OWN).status_code == 200
        snap = wait_run(client, cid, run_id)
    finally:
        client.portal.call(slot.release)
    row = rows_of(client, cid, run_id)[0]
    assert row["text"] == "Tests stopped by you before they started - not checked", row
    assert snap["runs"][0]["status"] == "completed"


def test_a_lower_limit_holds_new_runs_until_enough_going_end():
    # (Review item 4: the ones going under the old limit still count.)
    import asyncio

    async def go() -> list[str]:
        slots, said = check_runs_mixin.Slots(2), []
        await slots.acquire()
        await slots.acquire()
        slots.limit = 1

        async def third():
            await slots.acquire()
            said.append("third")

        waiting = asyncio.ensure_future(third())
        slots.release()
        await asyncio.sleep(0.05)
        said.append("one released")
        slots.release()
        await asyncio.wait_for(waiting, 5)
        return said

    assert asyncio.run(go()) == ["one released", "third"]


def test_koloni_s_variables_reach_the_command_on_the_host_and_in_docker(tmp_path):
    import asyncio
    import sys

    from app.executors.docker import docker_argv
    from app.executors.host import HostExecutor

    argv = docker_argv(
        "c", "img", tmp_path, tmp_path, False, "pytest", env={"PYTEST_XDIST_AUTO_NUM_WORKERS": "2"}
    )
    assert argv[argv.index("PYTEST_XDIST_AUTO_NUM_WORKERS=2") - 1] == "-e"

    async def printed() -> str:
        command = (
            f'"{sys.executable}" -c "import os; '
            f"print(os.environ['PYTEST_XDIST_AUTO_NUM_WORKERS'])\""
        )
        running = await HostExecutor().start(
            "k",
            command if sys.platform != "win32" else f"& {command}",
            tmp_path,
            env={"PYTEST_XDIST_AUTO_NUM_WORKERS": "3"},
        )
        said = "".join([chunk async for chunk in running])
        await running.wait()
        await running.close()
        return said

    assert asyncio.run(printed()).strip() == "3"


def test_stop_this_check_stops_a_running_check(make_client, wait_run, project_dir, gate):
    executor = ScriptedExecutor([held(gate)])
    client, model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    until(
        lambda: [
            c
            for c in client.get(f"/api/conversations/{cid}").json()["commands"]
            if c["status"] == "running"
        ]
    )
    assert client.post(f"/api/runs/{run_id}/check/stop", headers=OWN).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    row = rows_of(client, cid, run_id)[0]
    assert row["state"] == "not_run" and row["text"].startswith("Tests stopped by you at 0:"), row
    assert row["text"].endswith(" - not checked")
    assert snap["commands"][0]["status"] == "killed" and len(executor.killed) == 1
    assert proof_calls(snap)[0]["status"] != "succeeded"
    assert client.post(f"/api/runs/{run_id}/check/stop", headers=OWN).status_code == 409
    assert len(model.calls) == 3  # (the turn went on: run_checks answered, the Lead ended)


def test_stop_this_check_is_the_users_from_the_apps_page(make_client, wait_run, project_dir):
    client, _model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=ScriptedExecutor([PASS])
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    assert client.post(f"/api/runs/{run_id}/check/stop").status_code == 403
    assert client.post(f"/api/runs/{run_id}/check/stop", headers=OWN).status_code == 409


def test_a_restart_settles_a_running_checked_row(make_client, wait_run, project_dir):
    # (an older KOLONİ's whole suite gone on after its answer, its process ended under it)
    from app.agent import recover_interrupted

    client, _model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("done")], executor=ScriptedExecutor([PASS])
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    factory = client.app.state.session_factory
    with factory() as session:  # (as a process that ended under its background run left it)
        note = session.query(Message).filter_by(run_id=run_id, role="checked").one()
        rows = [
            {
                **note.blocks["rows"][0],
                "state": "running",
                "text": "Full tests running: x",
                "started_at": "2026-11-22T10:00:00+00:00",
            },
        ]
        note.blocks, note.content = {"rows": rows}, proof.checked_text(rows)
        session.commit()
    recover_interrupted(factory)
    (row,) = rows_of(client, cid, run_id)
    assert (row["state"], row["text"]) == ("not_run", "Tests not finished: KOLONİ restarted")
    with factory() as session:
        assert session.query(Message).filter_by(run_id=run_id, role="checked").one().content == (
            "– Tests not finished: KOLONİ restarted"
        )


def test_test_load_get_put_bounds(client):
    assert client.get("/api/test-load").json() == {"runs_at_once": 1, "workers": 2}
    for wrong in (
        {"runs_at_once": 0},
        {"runs_at_once": 5},
        {"workers": 0},
        {"workers": 17},
        {"workers": "3"},
    ):
        assert client.put("/api/test-load", json=wrong, headers=OWN).status_code == 422, wrong
    assert client.put("/api/test-load", json={"workers": 4}, headers=OWN).json() == {
        "runs_at_once": 1,
        "workers": 4,
    }
    assert client.put("/api/test-load", json={"runs_at_once": 2}).status_code == 403


def test_workers_reach_koloni_runs_only(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([PASS, PASS, PASS])
    client, _model = make_client(
        [
            run("python other.py"),
            write("a.py", "x = 1\n"),
            asked(),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            asked("k2"),
            text("done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    assert executor.extra_envs == [{}, {"PYTEST_XDIST_AUTO_NUM_WORKERS": "2"}]
    client.put("/api/test-load", json={"workers": 5}, headers=OWN)
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, again["run"]["id"])
    assert executor.extra_envs[-1] == {"PYTEST_XDIST_AUTO_NUM_WORKERS": "5"}


def test_runs_at_once_lets_two_runs_go_together(make_client, wait_run, tmp_path, gate):
    executor = ScriptedExecutor([held(gate, "4 passed\n"), held(gate, "4 passed\n")])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            asked(),
            write("a.py", "x = 1\n", "w2"),
            asked("k2"),
            text("done"),
            text("done"),
        ],
        executor=executor,
    )
    assert client.put("/api/test-load", json={"runs_at_once": 2}, headers=OWN).status_code == 200
    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir()
    second.mkdir()
    cid1, run1 = begin(client, first, check_command="python check.py")
    until(lambda: len(executor.started) == 1)
    cid2, run2 = begin(client, second, check_command="python check.py")
    until(lambda: len(executor.started) == 2)  # (both at once, the first still held)
    gate.release()
    for cid, run_id in ((cid1, run1), (cid2, run2)):
        wait_run(client, cid, run_id)
        assert rows_of(client, cid, run_id)[0]["state"] == "passed"


def test_two_suites_of_one_pass_do_not_unmake_each_others_pass(make_client, wait_run, project_dir):
    # (Another of KOLONİ's own test runs is no change beneath a run: it said "the project changed
    # while they ran" of the first suite's pass every time.)
    (project_dir / "web").mkdir()
    (project_dir / "web" / "package.json").write_text('{"name": "web"}', encoding="utf-8")
    (project_dir / "api").mkdir()
    (project_dir / "api" / "pom.xml").write_text("<project/>", encoding="utf-8")
    executor = ScriptedExecutor([Script(["4 passed\n"]), Script(["4 passed\n"])])
    client, _model = make_client(
        [write("web/a.js", "x\n"), write("api/A.java", "class A {}\n", "w2"), asked(), text("ok")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, parts={"web/": "python w.py", "api/": "python a.py"})
    wait_run(client, cid, run_id)
    rows = [one for one in rows_of(client, cid, run_id) if one["kind"] == "tests"]
    assert [row["state"] for row in rows] == ["passed", "passed"], rows
