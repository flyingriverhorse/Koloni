"""A whole suite known short is the answer's check (live: a 6 s suite was never waited for). After
related tests that passed, the answer waits for the whole suite where KOLONİ's own last whole run of
the same line in the same folder of the project took at most SHORT_SUITE_SECONDS - a failure goes
back like any other. A suite not known short goes on after the answer as before; where it fails
there, one line of KOLONİ's in the chat says so."""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent import proof_later_mixin
from app.checked import proof
from app.db.models import Command, Message, ToolCall
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_background_scenarios import PYTEST, held, rows_of, until, with_tests
from tests.test_proof_end_scenarios import OWN, begin, run, told

FAILS = Script(["F\nFAILED tests/test_b.py::test_it\n17 failed, 65 passed in 6s\n"], exit_code=1)
LINE = proof_later_mixin.LATE_FAILED.format(command=PYTEST, counts=" - 65 passed, 17 failed")


def first_turn(make_client, wait_run, project_dir, later, steps=(), took=6.0, **project):
    """A project whose first turn's whole suite (`PYTEST`) passed after its answer - on record as
    KOLONİ's run that took `took` seconds; `later`: the scripts of the turns after it."""
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor([Script(["1 passed\n"]), Script(["2 passed\n"]), *later])
    client, model = make_client([write("a.py", "x = 1\n"), text("done"), *steps], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST, **project)
    wait_run(client, cid, run_id)
    until(
        lambda: any(
            one["command"] == PYTEST and one["state"] == "passed"
            for one in rows_of(client, cid, run_id)
        )
    )
    if took is not None:
        recorded(client, took)
    return client, model, cid, executor


def recorded(client, took, status="exited"):
    """The newest whole run of `PYTEST` on record took `took` seconds and ended as `status`."""
    with client.app.state.session_factory() as session:
        one = session.scalars(
            select(Command).where(Command.command == PYTEST).order_by(Command.ended_at.desc())
        ).first()
        one.started_at, one.status = one.ended_at - timedelta(seconds=took), status
        session.commit()


def pid_of(client):
    (one,) = client.get("/api/projects").json()
    return one["id"]


def again(client, cid, content="and again"):
    return client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()[
        "run"
    ]["id"]


def spied(client, monkeypatch):
    """The suites that went on after their answer from here on."""
    runner, gone = client.app.state.runner, []
    real = runner._go_on_later
    monkeypatch.setattr(runner, "_go_on_later", lambda *a: gone.append(a[2].command) or real(*a))
    return gone


def lines(client, cid, run_id):
    snap = client.get(f"/api/conversations/{cid}").json()
    return [
        m["content"] for m in snap["messages"] if m["role"] == "koloni" and m["run_id"] == run_id
    ]


def test_a_short_suite_that_fails_is_waited_for_and_sent_back(
    make_client, wait_run, project_dir, monkeypatch
):
    client, model, cid, executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), FAILS, Script(["1 passed\n"]), Script(["82 passed\n"])],
        [
            write("a.py", "x = 2\n", "w2"),
            text("done 2"),
            write("a.py", "x = 3\n", "w3"),
            text("ok"),
        ],
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    snap = wait_run(client, cid, second)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    assert told(model) == 1  # (the failure went back: a fix round's prompt was sent)
    assert gone == []  # (never went on after the answer)
    rows = rows_of(client, cid, second)
    assert all(one["state"] != "running" for one in rows), rows
    tests = [one["text"] for one in rows if one["kind"] == "tests"]
    assert tests[-1] == f"Tests passed: {PYTEST} - 82 passed", rows
    assert "Sent back to fix: 1 of 2 rounds" in [one["text"] for one in rows]
    assert [c for c, _cwd in executor.started[2:]] == [
        f"{PYTEST} tests/test_a.py",
        PYTEST,
        f"{PYTEST} tests/test_a.py",
        PYTEST,
    ]
    assert lines(client, cid, second) == []


def test_a_short_suite_still_failing_at_the_last_round_says_so_and_is_no_pass(
    make_client, wait_run, project_dir, monkeypatch
):
    client, model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), FAILS, Script(["1 passed\n"]), FAILS],
        [
            write("a.py", "x = 2\n", "w2"),
            text("done 2"),
            write("a.py", "x = 3\n", "w3"),
            text("no"),
        ],
        fix_rounds=1,
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    wait_run(client, cid, second)
    assert gone == []
    rows = rows_of(client, cid, second)
    texts = [one["text"] for one in rows]
    assert f"Tests failed: {PYTEST} - 17 failed, 65 passed in 6s" in texts, rows
    assert proof.STILL_FAILING.format(most=1) in texts, rows
    assert told(model) == 1
    assert proof.tests_state(rows) == "failed"
    assert all(one["state"] != "running" for one in rows), rows
    with client.app.state.session_factory() as session:
        note = session.scalar(
            select(Message).where(Message.run_id == second, Message.role == "checked")
        )
        # (the related row stays as it was - the whole suite's failure is the pass's result)
        assert f"✗ Tests failed: {PYTEST} - 17 failed" in note.content, note.content
        assert note.passes and all(one.get("tests") == "failed" for one in note.passes), note.passes


def test_a_short_suite_that_passes_is_one_passed_row_and_the_answer_waited(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), Script(["82 passed\n"])],
        [write("a.py", "x = 2\n", "w2"), text("done 2")],
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    snap = wait_run(client, cid, second)
    assert gone == []
    whole = [one for one in rows_of(client, cid, second) if one["command"] == PYTEST]
    assert [(one["state"], one["text"]) for one in whole] == [
        ("passed", f"Tests passed: {PYTEST} - 82 passed")
    ]
    # (the answer came after the suite ended)
    (ran,) = [c for c in snap["commands"] if c["run_id"] == second and c["command"] == PYTEST]
    turn = next(r for r in snap["runs"] if r["id"] == second)
    assert turn["ended_at"] >= ran["ended_at"], (turn, ran)


@pytest.mark.parametrize("ends", ["failed", "passed"])
def test_a_long_suite_goes_on_and_a_late_failure_is_said_once_in_the_chat(
    make_client, wait_run, project_dir, monkeypatch, gate, ends
):
    script = held(gate, "F\n", "17 failed, 65 passed in 600s\n", code=1)
    if ends == "passed":
        script = held(gate, "82 passed in 600s\n")
    client, model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), script],
        [write("a.py", "x = 2\n", "w2"), text("done 2")],
        took=600.0,
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    wait_run(client, cid, second)
    assert gone == [PYTEST]  # (detached at once)
    until(lambda: any(one["state"] == "running" for one in rows_of(client, cid, second)))
    assert lines(client, cid, second) == []
    gate.release()
    (row,) = until(
        lambda: [
            one
            for one in rows_of(client, cid, second)
            if one["command"] == PYTEST and one["state"] != "running"
        ]
    )
    assert row["state"] == ends, row
    if ends == "failed":
        until(lambda: lines(client, cid, second))
        assert lines(client, cid, second) == [LINE]
        assert len(model.calls) == 4  # (nothing was sent back)
    else:
        assert lines(client, cid, second) == []


def test_no_record_detaches_at_once_as_before(
    make_client, wait_run, project_dir, monkeypatch, gate
):
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor([Script(["1 passed\n"]), held(gate, "82 passed\n")])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    gone = spied(client, monkeypatch)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)  # (a project's first turn)
    wait_run(client, cid, run_id)
    assert gone == [PYTEST]
    until(lambda: any(one["state"] == "running" for one in rows_of(client, cid, run_id)))
    gate.release()


def test_a_short_suite_slower_this_time_goes_on_after_the_answer(
    make_client, wait_run, project_dir, monkeypatch, gate
):
    monkeypatch.setattr(proof_later_mixin, "SHORT_SUITE_SECONDS", 1)
    monkeypatch.setattr(proof_later_mixin, "SHORT_MARGIN_SECONDS", 0.5)
    client, _model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), held(gate, "F\n", "17 failed, 65 passed in 6s\n", code=1)],
        [write("a.py", "x = 2\n", "w2"), text("done 2")],
        took=0.5,
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    snap = wait_run(client, cid, second)  # (the answer was not held past the bound)
    assert gone == [PYTEST]
    turn = next(r for r in snap["runs"] if r["id"] == second)
    assert turn["status"] == "completed"
    gate.release()
    until(lambda: lines(client, cid, second) == [LINE])


def test_stop_this_check_during_the_wait(make_client, wait_run, project_dir, monkeypatch, gate):
    client, model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), held(gate, "82 passed\n")],
        [write("a.py", "x = 2\n", "w2"), text("done 2")],
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    until(
        lambda: [
            c
            for c in client.get(f"/api/conversations/{cid}").json()["commands"]
            if c["run_id"] == second and c["command"] == PYTEST and c["status"] == "running"
        ]
    )
    assert client.post(f"/api/runs/{second}/check/stop", headers=OWN).status_code == 200
    snap = wait_run(client, cid, second)
    assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"
    assert gone == []  # (stopped while the answer waited: it never went on)
    whole = [one for one in rows_of(client, cid, second) if one["command"] == PYTEST]
    assert [one["state"] for one in whole] == ["not_run"], whole
    assert whole[0]["text"].startswith("Full tests stopped by you at 0:"), whole
    assert lines(client, cid, second) == [] and len(model.calls) == 4
    with client.app.state.session_factory() as session:  # (the stopped run is no record)
        assert proof_later_mixin.last_whole_took(session, pid_of(client), PYTEST, ".") is None


# What stands as the record: KOLONİ's own last whole run of the line in that folder of the project.


def test_an_agents_own_run_of_the_same_line_is_no_record(make_client, wait_run, project_dir, gate):
    with_tests(project_dir, "test_a.py")
    executor = ScriptedExecutor([Script(["2 passed\n"])])
    client, _model = make_client([run(PYTEST, "a1"), text("ran them")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        (one,) = session.scalars(select(Command))
        assert session.get_one(ToolCall, one.tool_call_id).provider_call_id == "a1"
        one.started_at = one.ended_at - timedelta(seconds=1)
        session.commit()
        assert proof_later_mixin.last_whole_took(session, pid_of(client), PYTEST, ".") is None


@pytest.mark.parametrize("status", ["killed", "timed_out"])
def test_a_stopped_or_superseded_newest_run_is_no_record(
    make_client, wait_run, project_dir, status
):
    client, _model, _cid, _executor = first_turn(make_client, wait_run, project_dir, [], took=6.0)
    with client.app.state.session_factory() as session:
        pid = pid_of(client)
        took = proof_later_mixin.last_whole_took
        assert took(session, pid, PYTEST, ".") == pytest.approx(6.0)
        # (another folder, another project: none)
        assert took(session, pid, PYTEST, "tests") is None
        assert took(session, "another", PYTEST, ".") is None
        # (the related tests' run, ended after it and long, is no whole run)
        related = session.scalars(select(Command).where(Command.command != PYTEST)).one()
        related.ended_at = max(session.scalars(select(Command.ended_at))) + timedelta(hours=1)
        related.started_at = related.ended_at - timedelta(minutes=10)
        session.commit()
        assert took(session, pid, PYTEST, ".") == pytest.approx(6.0)
    recorded(client, 6.0, status)
    with client.app.state.session_factory() as session:
        assert proof_later_mixin.last_whole_took(session, pid, PYTEST, ".") is None


def test_the_late_line_holds_koloni_s_counts_and_the_command_on_one_line():
    ended = proof.row("tests", "failed", "Tests failed: whatever the output said", "x")
    assert proof_later_mixin.late_failed("pytest  `x`\n-q", ended) == (
        proof_later_mixin.LATE_FAILED.format(command="pytest 'x' -q", counts="")
    )
    ended["counts"] = {"passed": 65, "failed": 17, "skipped": 0, "unit": "tests"}
    assert proof_later_mixin.late_failed(PYTEST, ended) == LINE
    # (the page keeps this line under the answer by its first words: `chatLine.ts` LATE_FAILED)
    page = Path(__file__).parent.parent / "frontend/src/chat/chatLine.ts"
    first = proof_later_mixin.LATE_FAILED.split("`")[0]
    assert f"export const LATE_FAILED = '{first}'" in page.read_text(encoding="utf-8")
