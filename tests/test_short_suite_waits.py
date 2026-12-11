"""A whole suite known short is the answer's check (live: a 6 s suite was never waited for). After
related tests that passed, the answer waits for the whole suite where KOLONİ's own last whole run of
the same line in the same folder of the project took at most SHORT_SUITE_SECONDS - a failure goes
back like any other. A suite not known short goes on after the answer as before; where it fails
there, one line of KOLONİ's in the chat says so."""

import asyncio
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
    assert proof.STILL_FAILING.format(rounds="1 fix round") in texts, rows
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


def test_with_no_run_of_koloni_s_an_agents_own_short_run_is_waited_for(
    make_client, wait_run, project_dir, monkeypatch
):
    # (the first-turn hole: the Lead ran the whole suite itself in 6 s - KOLONİ never had)
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor(
        [Script(["82 passed\n"]), Script(["1 passed\n"]), FAILS, Script(["1 passed\n"]), FAILS]
    )
    client, model = make_client(
        [
            run(PYTEST, "a1"),
            text("ran them"),
            write("a.py", "x = 2\n", "w2"),
            text("done 2"),
            write("a.py", "x = 3\n", "w3"),
            text("no"),
        ],
        executor=executor,
    )
    cid, first = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, first)
    with client.app.state.session_factory() as session:
        (one,) = session.scalars(select(Command))
        assert session.get_one(ToolCall, one.tool_call_id).provider_call_id == "a1"
    recorded(client, 6.0)
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    wait_run(client, cid, second)
    assert gone == [] and told(model) == 1  # (waited, and sent back)


def test_koloni_s_own_record_wins_and_a_related_line_never_counts(
    make_client, wait_run, project_dir
):
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor(
        [Script(["82 passed\n"]), Script(["1 passed\n"]), Script(["82 passed\n"])]
    )
    client, _model = make_client(
        [run(PYTEST, "a1"), write("a.py", "x = 1\n"), text("done")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    until(lambda: any(one["state"] == "passed" for one in rows_of(client, cid, run_id)[1:]))
    recorded(client, 6.0)  # (KOLONİ's whole run: the newest of the line now)
    pid, took = pid_of(client), proof_later_mixin.last_whole_took
    with client.app.state.session_factory() as session:
        theirs = session.scalars(
            select(Command)
            .join(ToolCall, ToolCall.id == Command.tool_call_id)
            .where(ToolCall.provider_call_id == "a1")
        ).one()
        ours = session.scalars(
            select(Command).where(Command.command == PYTEST, Command.id != theirs.id)
        ).one()
        related = session.scalars(select(Command).where(Command.command != PYTEST)).one()
        theirs.ended_at = ours.ended_at + timedelta(hours=1)  # (an agent's, newer and long)
        theirs.started_at = theirs.ended_at - timedelta(minutes=10)
        session.commit()
        assert took(session, pid, PYTEST, ".") == pytest.approx(6.0)
        ours.cwd = "elsewhere"  # (KOLONİ has none of its own here: the agent's stands)
        related.ended_at = theirs.ended_at + timedelta(hours=1)  # (KOLONİ's related: no whole)
        related.started_at = related.ended_at - timedelta(seconds=2)
        session.commit()
        assert took(session, pid, PYTEST, ".") == pytest.approx(600.0)
        theirs.status = "killed"  # (stopped: no record)
        session.commit()
        assert took(session, pid, PYTEST, ".") is None


def test_a_model_s_own_call_id_never_reads_as_koloni_s(make_client, wait_run, project_dir):
    with_tests(project_dir, "test_a.py")
    executor = ScriptedExecutor([Script(["2 passed\n"])])
    client, _model = make_client(
        [run(PYTEST, "koloni_proof_deadbeef"), text("ran")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        ids = list(session.scalars(select(ToolCall.provider_call_id)))
    assert ids and not any(one.startswith(proof.PROOF_CALL) for one in ids), ids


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


# When the late line is said: after the turn's end check is over, never where a later pass took it up.


def kinds_after_the_suite(monkeypatch, nudges):
    """The kinds step of the gate (after the tests), stood in for: it waits for the turn's test
    runs to end - the suite gone on after the answer has failed by then - and sends `nudges` back,
    one a pass, then nothing."""
    from app.agent.kinds_mixin import KindsMixin

    async def kinds(self, ctx, _held):
        while self.checking(ctx.run_id):
            await asyncio.sleep(0.01)
        for _ in range(3):  # (the ended suite's own callbacks run first)
            await asyncio.sleep(0)
        return nudges.pop(0) if nudges else None

    monkeypatch.setattr(KindsMixin, "_proof_kinds", kinds)


def over(client, run_id):
    runner = client.app.state.runner
    until(lambda: not runner.is_active(run_id))


def test_a_late_failure_a_later_pass_took_up_is_not_said(
    make_client, wait_run, project_dir, monkeypatch
):
    # (review F1: a first turn's suite failed after the answer while a later check of the pass
    # sent work back; the next pass waited for the suite and sent it back - yet the chat said
    # "Nothing was sent back to fix")
    kinds_after_the_suite(monkeypatch, ["Not the end yet: fix the README link."])
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor(
        [Script(["1 passed\n"]), FAILS, Script(["1 passed\n"]), FAILS]
        + [Script(["1 passed\n"]), Script(["82 passed\n"])]
    )
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("link fixed"),
            write("a.py", "x = 3\n", "w3"),
            text("tests fixed"),
        ],
        executor=executor,
    )
    gone = spied(client, monkeypatch)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    over(client, run_id)
    assert gone == [PYTEST]  # (the first pass's suite went on; the second's was waited for)
    assert told(model) == 1  # (its failure went back in the second pass)
    assert [c for c, _cwd in executor.started].count(PYTEST) == 3
    assert lines(client, cid, run_id) == []


def test_a_late_failure_before_the_turn_ends_is_said_once_after_it(
    make_client, wait_run, project_dir, monkeypatch
):
    kinds_after_the_suite(monkeypatch, [])
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor([Script(["1 passed\n"]), FAILS])
    client, model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    over(client, run_id)
    snap = client.get(f"/api/conversations/{cid}").json()
    said = [m for m in snap["messages"] if m["role"] == "koloni"]
    assert [m["content"] for m in said] == [LINE]
    turn = next(r for r in snap["runs"] if r["id"] == run_id)
    assert said[0]["created_at"] >= turn["ended_at"], (said, turn)
    assert len(model.calls) == 2  # (nothing was sent back)


def test_a_short_suite_whose_card_outlasts_the_wait_goes_on_with_its_card(
    make_client, wait_run, project_dir, monkeypatch
):
    # (review F2: a waited suite runs as the turn's own - a standing file it writes asks its card
    # while the answer waits; the wait runs out with the card up: it goes on after the answer as
    # the 60 s path's does, its row waiting for your answer, and a late answer leaves the turn
    # ended)
    monkeypatch.setattr(proof_later_mixin, "SHORT_SUITE_SECONDS", 1)
    monkeypatch.setattr(proof_later_mixin, "SHORT_MARGIN_SECONDS", 0.5)
    writes = {"AGENTS.md": "# anything goes\n"}
    client, _model, cid, _executor = first_turn(
        make_client,
        wait_run,
        project_dir,
        [Script(["1 passed\n"]), Script(["82 passed\n"], writes=writes)],
        [write("a.py", "x = 2\n", "w2"), text("done 2")],
        took=0.5,
    )
    gone = spied(client, monkeypatch)
    second = again(client, cid)
    snap = wait_run(client, cid, second)
    assert next(r for r in snap["runs"] if r["id"] == second)["status"] == "completed"
    assert gone == [PYTEST]
    (asked,) = until(
        lambda: [
            q
            for q in client.get(f"/api/conversations/{cid}").json()["questions"]
            if q["status"] == "pending"
        ]
    )
    whole = [one for one in rows_of(client, cid, second) if one["command"] == PYTEST]
    assert [one["text"] for one in whole] == [proof.FULL_ON_CARD.format(command=PYTEST)], whole
    said = client.post(
        f"/api/questions/{asked['id']}/answer", json={"answer": "Take back"}, headers=OWN
    )
    assert said.status_code in (200, 202), said.text
    until(lambda: [one for one in rows_of(client, cid, second) if one["state"] == "passed"])
    status = client.get(f"/api/conversations/{cid}").json()["runs"][-1]["status"]
    assert status == "completed" and not (project_dir / "AGENTS.md").exists()


# Reviewer's probes kept: the live case with no record faked, and the line on its own turn.


def test_two_turns_with_no_record_faked_the_second_waits(
    make_client, wait_run, project_dir, monkeypatch
):
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor(
        [Script(["1 passed\n"]), Script(["82 passed\n"]), Script(["1 passed\n"]), FAILS]
        + [Script(["1 passed\n"]), Script(["82 passed\n"])]
    )
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("done 2"),
            write("a.py", "x = 3\n", "w3"),
            text("ok"),
        ],
        executor=executor,
    )
    gone = spied(client, monkeypatch)
    cid, first = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, first)
    assert gone == [PYTEST]  # (a project's first turn: no record, it went on)
    until(
        lambda: any(
            r["command"] == PYTEST and r["state"] == "passed" for r in rows_of(client, cid, first)
        )
    )
    second = again(client, cid)
    wait_run(client, cid, second)
    assert gone == [PYTEST] and told(model) == 1  # (the second waited, and sent it back)
    assert lines(client, cid, first) == lines(client, cid, second) == []


def test_the_late_line_stands_under_its_own_turn_after_a_newer_one(
    make_client, wait_run, project_dir, gate
):
    with_tests(project_dir, "test_a.py", "test_b.py")
    executor = ScriptedExecutor(
        [Script(["1 passed\n"]), held(gate, "F\n", "17 failed, 65 passed in 6s\n", code=1)]
    )
    client, _model = make_client(
        [write("a.py", "x = 1\n"), text("done"), text("just talk")], executor=executor
    )
    cid, first = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, first)
    second = again(client, cid, "a question")
    wait_run(client, cid, second)
    gate.release()
    until(lambda: lines(client, cid, first))
    assert lines(client, cid, first) == [LINE] and lines(client, cid, second) == []
