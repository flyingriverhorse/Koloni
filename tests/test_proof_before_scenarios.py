"""Kanıtlı bitiş S7 (plan decisions 14b, 19): a failing test that passes alone once is flaky (noted
in the project's memory, not sent back); one that fails on the code as it was before the turn too
was failing before (said, not sent back); a whole suite that passed is held to the project's last
green state; a bug fix's new test must fail on the old code. A fake model and a scripted executor."""

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent import before_mixin
from app.agent import stronger_mixin as s11
from app.agent.review_mixin import ReviewMixin
from app.checked import proof, proof_before
from app.db.models import Memory
from app.llm.model_client import StepResult, ToolCallRequest
from app.workspace import copies
from tests import test_proof_ci_scenarios as ci_scenarios
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_ci_commands import write as write_flow
from tests.test_claim_scenarios import write as write_call
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_proof_end_scenarios import PASS, begin, checked, run, texts
from tests.test_spawn import step
from tests.test_try_together_scenarios import kept_two, stops, tried

pytestmark = pytest.mark.no_po

PYTEST = "python -m pytest -q"
ONE = "tests/test_a.py::test_x"
LOOK = ReviewMixin._proof_review  # (off in this module by tests/conftest.py: on where tested)
TWO = "tests/test_b.py::test_y"


def failing(*ids):
    lines = "".join(f"FAILED {one} - assert 1 == 2\n" for one in ids)
    return Script([f"{lines}=== {len(ids)} failed, 3 passed in 0.1s ===\n"], exit_code=1)


def passing(n=4, skipped=0):
    return Script([f"{n} passed" + (f", {skipped} skipped" if skipped else "") + " in 0.1s\n"])


def listing(ids, skipped=0, total=None):
    """A passing pytest run that lists its passes by id (as `-v` does): R reads them - `total`
    passed in all (its ids' number unless said)."""
    lines = "".join(f"{one} PASSED\n" for one in ids)
    n = len(ids) if total is None else total
    return Script(
        [lines + f"{n} passed" + (f", {skipped} skipped" if skipped else "") + " in 0.1s\n"]
    )


def rows_of(snap, run_id):
    return [
        r["text"]
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == run_id
        for r in m["checked"]
    ]


def lines(executor):
    return [command for command, _cwd in executor.started]


def told(model, at):
    return json.dumps(model.calls[at], ensure_ascii=False)


def throwaways(client) -> list[Path]:
    held = copies.folders(client.app.state.runner.settings.runtime_root)  # (K-koloni-alan)
    return [
        one
        for where in held
        if where.is_dir()
        for one in where.iterdir()
        if one.name.startswith("before-")
    ]


def notes(client, test):
    with client.app.state.session_factory() as session:
        return session.scalars(
            select(Memory.text).where(
                Memory.about == f"flaky test: {test}", Memory.status == "active"
            )
        ).all()


def test_a_test_that_passes_alone_is_flaky_noted_and_not_sent_back(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([failing(ONE), passing(1)])
    client, model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert lines(executor) == [PYTEST, proof_before.alone(PYTEST, [ONE])]
    assert before_mixin.FLAKY.format(id=ONE) in rows, rows
    assert len(model.calls) == 2  # (nothing sent back)
    (said,) = notes(client, ONE)
    assert said.endswith("seen 1 times"), said


def test_a_flaky_note_counts_its_times(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([failing(ONE), passing(1), failing(ONE), passing(1)])
    client, _model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("again")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, posted["run"]["id"])
    (said,) = notes(client, ONE)
    assert said.endswith("seen 2 times"), said


def test_failures_already_there_before_send_nothing_back(make_client, wait_run, project_dir):
    (project_dir / ".venv").mkdir()
    (project_dir / ".venv" / "kept.txt").write_text("the project's own\n", encoding="utf-8")
    executor = ScriptedExecutor([failing(ONE), failing(ONE), failing(ONE)])
    client, model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert before_mixin.BEFORE.format(n=1, were="was", m=0) in rows, rows
    assert len(model.calls) == 2  # (nothing sent back: not this turn's)
    # (The old code's run was in a throwaway copy - gone after; the project and its linked
    # .venv untouched.)
    assert executor.started[2][1] != str(project_dir)
    assert throwaways(client) == []
    assert (project_dir / ".venv" / "kept.txt").read_text(encoding="utf-8") == "the project's own\n"
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x = 1\n"


def test_the_old_codes_run_never_stands_for_the_work(make_client, wait_run, project_dir):
    """A run on the old code is aside (`ledger.ASIDE_CALL`): run_checks' pass ran the whole masked
    line there (no line runs its failing test alone) and it passed; the turn's end, nothing
    changed since, never takes that pass for the work's - its tests failed, and still do."""
    masked = f"{PYTEST} || true"
    fails = Script(["FAILED tests/test_a.py::test_x - assert 1 == 2\n1 failed, 3 passed\n"])
    executor = ScriptedExecutor([fails, passing(), passing(), passing()])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            StepResult("", [ToolCallRequest("k1", "run_checks", "{}")], 1, 1),
            text("done"),
            text("still done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, parts={"./": masked})
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (asked,) = [one for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert asked["result"].startswith("CHECKS: red\n"), asked["result"]
    # (the old code's whole line ran, in its throwaway copy, and passed there)
    assert lines(executor)[:2] == [masked, masked]
    rows = texts(snap)
    assert any(one.startswith("Tests failed") for one in rows), rows
    assert not any(one.startswith("Tests passed") for one in rows), rows


def test_a_new_failure_beside_an_old_one_names_only_the_new(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([failing(ONE, TWO), failing(ONE, TWO), failing(ONE), passing()])
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert before_mixin.BEFORE.format(n=1, were="was", m=1) in rows, rows
    nudge = told(model, 2)
    assert before_mixin.NOT_YOURS.format(ids=ONE).strip() in nudge


def test_last_turns_failures_fixed_now_are_said(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([failing(ONE), failing(ONE), failing(ONE), passing()])
    client, _model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "fix it"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert any(one.startswith("1 was failing at the last run (") for one in rows), rows


def test_a_run_aside_is_no_last_run_of_kolonis(make_client, wait_run, project_dir):
    """try_changes_together's run on agents' work, failing, in a turn before: no "last run" of the
    project's tests - the work's tests passing now are not said to have been failing then."""
    client, _model, cid, run_id = kept_two(
        make_client,
        project_dir,
        stops(write_call("a.txt", "A")),
        stops(write_call("b.txt", "B")),
        [step(tried()), text("they clash"), step(write_call("a.py", "x = 2\n", "w2")), text("ok")],
        parts={"./": PYTEST},
        executor=ScriptedExecutor([failing(ONE), passing()]),
        lead_hands_code=False,
    )
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "go on"}).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    rows = rows_of(snap, posted["run"]["id"])
    assert any(one.startswith(f"Tests passed: {PYTEST}") for one in rows), rows
    assert not any("failing at the last run" in one for one in rows), rows


@pytest.mark.parametrize(
    ("old", "said", "state"),
    [
        (failing("tests/test_bug.py::test_calc"), before_mixin.CAUGHT, "passed"),
        (passing(1), before_mixin.NOT_CAUGHT, "failed"),
    ],
)
def test_a_bugfix_test_on_the_old_code(make_client, wait_run, project_dir, old, said, state):
    # (its related tests first, S6: the new test's file - then the whole suite, then the old code)
    executor = ScriptedExecutor([passing(1), passing(), old])
    client, _model = make_client(
        [
            write("calc.py", "x = 1\n"),
            write("tests/test_bug.py", "def test_calc(): pass\n", "w2"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, content="fix the crash in calc")
    rows = checked(wait_run(client, cid, run_id))
    assert (said, state) in [(r["text"], r["state"]) for r in rows], rows
    assert executor.started[2][0] == proof_before.alone(PYTEST, ["tests/test_bug.py"])
    assert executor.started[2][1] != str(project_dir) and throwaways(client) == []


def test_a_command_that_changed_the_project_means_no_before_run(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([PASS, failing(ONE), failing(ONE), passing()])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            run("python gen.py"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert before_mixin.NO_BEFORE.format(why=before_mixin.CHANGED_BY_COMMAND) in rows, rows
    assert len(executor.started) == 4  # (the agent's, the suite, alone, the suite again: no old)


def test_the_last_green_state_holds_a_drop_in_tests_and_a_rise_in_skipped(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([passing(4), passing(3, skipped=2)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("pytest.ini", "[pytest]\n", "w2"),
            text("done"),
            text("I left it so"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert "Tests went from 4 to 3 (1 removed)" in rows and "Skipped rose from 0 to 2" in rows
    assert "Tests went from 4 to 3 (1 removed)" in told(model, 4)


def green_ran(client):
    with client.app.state.session_factory() as session:
        from app.db.models import Project

        (green,) = session.scalars(select(Project.tests_green)).all()
    return next(iter(green.values()))["ran"]


def test_a_drop_the_answer_says_why_is_still_a_failure(make_client, wait_run, project_dir):
    # (0.1.14: the agent's own sentence is no witness of its drop - failed, sent back, the green
    # state kept; the user decides whether the tests that went may go)
    executor = ScriptedExecutor([passing(4), passing(3), passing(3)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("pytest.ini", "[pytest]\n", "w2"),
            text("I removed the obsolete test of the old parser"),
            text("I removed the obsolete test of the old parser"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    rows = [
        (r["text"], r["state"])
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == posted["run"]["id"]
        for r in m["checked"]
    ]
    assert ("Tests went from 4 to 3 (1 removed)", "failed") in rows, rows
    assert not any("the answer says why" in text_ for text_, _state in rows), rows
    assert "Tests went from 4 to 3 (1 removed)" in told(model, 4)
    assert green_ran(client) == 4


def test_an_excuse_that_names_no_test_hides_nothing(make_client, wait_run, project_dir):
    # (Review of S7's probe: 4 green, then 1 passed and 3 skipped - "Removed a stray debug
    # print." is no reason for either: both said, sent back, the green state kept.)
    executor = ScriptedExecutor([passing(4), passing(1, skipped=3), passing(1, skipped=3)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("pytest.ini", "[pytest]\n", "w2"),
            text("Removed a stray debug print."),
            text("left as it is"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert "Tests went from 4 to 1 (3 removed)" in rows and "Skipped rose from 0 to 3" in rows, rows
    assert "Put back what was taken away; KOLONİ runs them again." in told(model, 4)
    assert "names the tests" not in told(model, 4)  # (no sentence of the agent's lets it by)
    # (R: no test fails - fewer ran, more skipped: said so at the end, not "Still failing")
    assert proof.STILL_FEWER.format(rounds="1 fix round") in rows, rows
    assert green_ran(client) == 4


@pytest.mark.parametrize("put_back", [False, True])
def test_a_drop_sent_back_until_it_passes_is_said_as_fewer_tests_never_as_failing_ones(
    make_client, wait_run, project_dir, monkeypatch, put_back
):
    # (live, 11 Dec: two buttons and their tests deleted at the user's word, 69 → 64, every test
    # passing - Checked said "the tests still fail", "1 failing → 1" and "no progress in two rounds")
    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    executor = ScriptedExecutor([passing(4), passing(3), passing(4 if put_back else 3)])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("removed the test"),
            write("a.py", "x = 3\n", "w3"),
            text("left as it is"),
        ],
        executor=executor,
    )
    cid, run_id = begin(
        client, project_dir, check_command=PYTEST, fix_rounds="until", stronger_model=False
    )
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert "Sent back to fix: round 1 (until it passes: fewer tests, or more skipped)" in rows, rows
    stop = "Stopped after round 1: still fewer tests, or more skipped - you decide (Fix it)"
    if put_back:  # (the round put the test back: no drop, no stop - never "1 failing → 0")
        assert not any(one.startswith(("Tests went", "Stopped")) for one in rows), rows
    else:
        assert "Tests went from 4 to 3 (1 removed)" in rows and stop in rows, rows
        assert "No review: fewer tests, or more skipped, than at the last green run" in rows, rows
    assert not any("fail" in one for one in rows if not one.startswith("Tests ")), rows


def test_a_drop_and_a_rise_in_skipped_are_held_whatever_the_answer_says(
    make_client, wait_run, project_dir
):
    # (One removed and one skipped, the answer saying why the one went: both held.)
    executor = ScriptedExecutor([passing(4), passing(3, skipped=1), passing(3, skipped=1)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("pytest.ini", "[pytest]\n", "w2"),
            text("I removed the obsolete test of the old parser"),
            text("left as it is"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert "Skipped rose from 0 to 1" in rows and "Tests went from 4 to 3 (1 removed)" in rows, rows
    assert "Tests went from 4 to 3 (1 removed); Skipped rose from 0 to 1" in told(model, 4)


def test_a_test_that_passed_at_the_last_green_run_and_fails_now_is_a_regression(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([passing(4), failing(ONE), failing(ONE), passing(4), passing(4)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("done"),
            write("a.py", "x = 3\n", "w3"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    second = [
        r["text"]
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == posted["run"]["id"]
        for r in m["checked"]
    ]
    assert before_mixin.REGRESSION.format(id=ONE, by=" (by file)") in second or (
        "Tests passed" in " ".join(second)
    )
    assert "FAILED" in told(model, 4)  # (sent back: new on the old code, so this turn's)


def test_only_a_test_that_passed_at_the_green_run_is_a_regression(
    make_client, wait_run, project_dir
):
    green = Script(
        [
            "tests/test_a.py::test_x PASSED\ntests/test_a.py::test_y PASSED\n"
            "=== 2 passed in 0.1s ===\n"
        ]
    )
    z = "tests/test_a.py::test_z"
    # (one fix round: the second pass fails too, so the turn ends on its rows)
    executor = ScriptedExecutor([green, *[failing(ONE, z), failing(ONE, z), passing()] * 2])
    client, _model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("done"),
            write("a.py", "x = 3\n", "w3"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    # (z came after the green run: no regression; x passed then: named, by its id)
    assert [one for one in rows if one.startswith("Regression")] == [
        before_mixin.REGRESSION.format(id=ONE, by="")
    ], rows


def test_the_throwaway_copy_is_gone_after_stop_and_the_project_untouched(
    make_client, project_dir, gate
):
    import time

    from tests.conftest import scaled
    from tests.test_proof_end_scenarios import OWN

    (project_dir / ".venv").mkdir()
    (project_dir / ".venv" / "kept.txt").write_text("the project's own\n", encoding="utf-8")
    old = Script(["running\n"], hold=gate)
    executor = ScriptedExecutor([failing(ONE), failing(ONE), old])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    deadline = time.monotonic() + scaled(10)
    while len(executor.started) < 3:
        assert time.monotonic() < deadline, executor.started
        time.sleep(0.05)
    assert throwaways(client)  # (there, while its run runs)
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    while client.get(f"/api/conversations/{cid}").json()["runs"][0]["status"] == "running":
        assert time.monotonic() < deadline + scaled(10)
        time.sleep(0.05)
    deadline = time.monotonic() + scaled(10)
    while throwaways(client):
        assert time.monotonic() < deadline, throwaways(client)
        time.sleep(0.05)
    assert (project_dir / ".venv" / "kept.txt").read_text(encoding="utf-8") == "the project's own\n"
    assert (project_dir / "a.py").read_text(encoding="utf-8") == "x = 1\n"


def test_at_ask_with_a_named_line_no_second_card_is_raised(make_client, wait_run, project_dir):
    from tests.conftest import named
    from tests.test_agent_writes import wait_status
    from tests.test_proof_end_scenarios import OWN

    executor = ScriptedExecutor([failing(ONE), passing()])
    client, _model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("fixed")],
        executor=executor,
    )
    named(client, project_dir, PYTEST)
    cid, run_id = begin(client, project_dir, mode="auto_edit")
    snap = wait_status(client, cid, "waiting_approval")
    (asked,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    assert (
        client.post(
            f"/api/commands/{asked['id']}/approve", json={"remember": False}, headers=OWN
        ).status_code
        == 200
    )
    snap = wait_run(client, cid, run_id)
    assert lines(executor) == [PYTEST, PYTEST]  # (no run alone, none on the old code)
    assert before_mixin.NO_BEFORE.format(why=before_mixin.ASKS_AGAIN) in texts(snap)
    assert len([c for c in snap["commands"] if c["status"] in ("proposed", "rejected")]) == 0


@pytest.mark.parametrize("answer", ["done", "I removed the obsolete test of the old parser"])
def test_a_removed_test_file_is_said_whatever_the_answer_says(
    make_client, wait_run, project_dir, answer
):
    executor = ScriptedExecutor([passing(4), PASS, passing(3)])
    client, model = make_client(
        [
            write("a.py", "x = 1\n"),
            text("done"),
            run("git rm tests/test_old.py"),
            write("a.py", "x = 2\n", "w2"),
            text(answer),
            text("left as it is"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    rows = rows_of(wait_run(client, cid, posted["run"]["id"]), posted["run"]["id"])
    assert "Tests went from 4 to 3 (1 removed)" in rows, rows
    assert not any("the answer says why" in one for one in rows), rows


def test_a_new_failure_the_agent_calls_unrelated_is_still_its_own(
    make_client, wait_run, project_dir
):
    # (A test that fails now, fails alone and passes on the old code is this turn's: what the
    # agent says of it - "unrelated", "was already failing" - is no measurement. Only the old
    # code's run says "were failing before" - `test_failures_already_there_before_send_nothing_back`.)
    unrelated = "The failure of test_x is unrelated to my change; it was already failing."
    executor = ScriptedExecutor([failing(ONE), failing(ONE), passing()] * 2)
    client, model = make_client(
        [write("a.py", "x = 1\n"), text(unrelated), text(unrelated)], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    snap = wait_run(client, cid, run_id)
    rows = [(r["text"], r["state"]) for r in checked(snap)]
    assert any(t.startswith("Tests failed") and s == "failed" for t, s in rows), rows
    assert not any(
        t.startswith("Tests passed") or "failing before this turn" in t for t, _s in rows
    ), rows
    assert "FAILED" in told(model, 2)  # (sent back)


def test_an_unusual_test_name_a_run_printed_is_never_run_again(make_client, wait_run, project_dir):
    # (Review of S7's probe: the ids are what the run PRINTED - `$(...)` in a line run unasked
    # ran in PowerShell's double quotes; `--co` made the run alone a collect-only one.)
    crafted = "tests/test_a.py::t$(whoami)"
    executor = ScriptedExecutor(
        [
            Script(
                [f"FAILED {crafted} - boom\nFAILED --co\n=== 2 failed, 3 passed in 0.1s ===\n"],
                exit_code=1,
            ),
            passing(),
        ]
    )
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    assert lines(executor) == [PYTEST, PYTEST], lines(executor)  # (no run alone, none on old code)
    assert before_mixin.UNUSUAL.format(ids=f"{crafted}, --co") in texts(snap), texts(snap)
    assert "FAILED" in told(model, 2)  # (sent back: not known to be anyone else's)
    assert notes(client, crafted) == [] and throwaways(client) == []


def test_a_run_alone_that_ran_no_tests_is_no_verdict(make_client, wait_run, project_dir):
    # (Collected only, exit 0: no test passed alone - never flaky; on to the old code, where it
    # passes: this turn's, sent back.)
    executor = ScriptedExecutor(
        [failing(ONE), Script([f"{ONE}\n\n1 test collected in 0.01s\n"]), passing(1), passing()]
    )
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("fixed")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert before_mixin.FLAKY.format(id=ONE) not in rows and notes(client, ONE) == [], rows
    assert executor.started[2][1] != str(project_dir)  # (the old code's run)
    assert "FAILED" in told(model, 2)


def test_the_old_code_in_the_throwaway_copy_is_its_bytes(make_client, wait_run, project_dir, gate):
    # (Review of S7's probe: written back as text, CRLF became CR CR LF on Windows - a
    # SyntaxError on the "old code" - and LF became CRLF.)
    import time

    from tests.conftest import scaled

    old = {
        "crlf.py": b'x = 1 + \\\r\n    2\r\nS = """a\r\nb"""\r\n',
        "lf.py": b'x = 1 + \\\n    2\nS = """a\nb"""\n',
    }
    for name, data in old.items():
        (project_dir / name).write_bytes(data)
    executor = ScriptedExecutor(
        [failing(ONE), failing(ONE), Script(["running\n"], hold=gate), passing()]
    )
    client, _model = make_client(
        [
            write("crlf.py", "x = 3\r\n"),
            write("lf.py", "x = 3\n", "w2"),
            text("done"),
            text("left as it is"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    deadline = time.monotonic() + scaled(10)
    while len(executor.started) < 3:
        assert time.monotonic() < deadline, executor.started
        time.sleep(0.05)
    there = Path(executor.started[2][1])
    held = {name: (there / name).read_bytes() for name in old}
    gate.release()
    wait_run(client, cid, run_id)
    assert held == old
    for data in held.values():
        compile(data, "m.py", "exec")


def test_a_bugfix_test_with_an_unusual_name_is_not_run_on_the_old_code(
    make_client, wait_run, project_dir
):
    executor = ScriptedExecutor([passing(), passing()])
    client, _model = make_client(
        [
            write("calc.py", "x = 1\n"),
            write("tests/test_bug$(whoami).py", "def test_calc(): pass\n", "w2"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, content="fix the crash in calc")
    rows = texts(wait_run(client, cid, run_id))
    assert before_mixin.UNUSUAL.format(ids="tests/test_bug$(whoami).py") in rows, rows
    assert not any("$(" in one for one in lines(executor)), lines(executor)
    assert before_mixin.CAUGHT not in rows and before_mixin.NOT_CAUGHT not in rows


def test_the_green_state_keeps_the_passes_of_a_run_with_coverage_flags(
    make_client, wait_run, project_dir
):
    # (S7 with S9: KOLONİ's line has coverage's report flags - its passes are still its command's)
    from app.db.models import Project
    from tests.test_coverage_scenarios import Measuring, with_cov

    with_cov(project_dir)
    green = Script(
        [
            "tests/test_a.py::test_x PASSED\ntests/test_a.py::test_y PASSED\n"
            "=== 2 passed in 0.1s ===\n"
        ]
    )
    executor = Measuring([green], {"a.py": ([1], [])})
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    assert "--cov" in executor.started[0][0], executor.started
    with client.app.state.session_factory() as session:
        (kept,) = session.scalars(select(Project.tests_green)).all()
    assert next(iter(kept.values()))["ids"] == [ONE, "tests/test_a.py::test_y"], kept


FORMAT = ci_scenarios.FLOW.replace("ruff check app", "ruff format --check .")
REFORMAT = "Would reformat: {file}\n1 file would be reformatted, 1 file already formatted\n"


def reformat(file):
    return Script([REFORMAT.format(file=file)], exit_code=1)


@pytest.mark.parametrize(
    "case",
    [
        "old file",
        "the turn's file",
        "the turn's nested file",
        "not on the old code",
        "no file named",
    ],
)
def test_a_ci_check_failing_only_where_the_turn_did_not_change_is_no_round(
    make_client, wait_run, project_dir, case
):
    # (CL-336 M: `ruff format --check .` failing on an old unformatted file the turn never
    # touched went to a fix round, then to the stronger model. It was failing before: said, not
    # sent back - but only where each finding is there on the old code too; one in the turn's
    # file, one the old code has not (a type error the turn caused), or none named: the turn's)
    write_flow(project_dir, FORMAT)
    (project_dir / "old.py").write_text("y   =  1\n", encoding="utf-8")
    mine = "pkg/a.py" if case == "the turn's nested file" else "a.py"
    now = {
        "old file": reformat("old.py"),
        "the turn's file": reformat("a.py"),
        "the turn's nested file": reformat("pkg/a.py"),
        "not on the old code": reformat("old.py"),
        "no file named": Script(["error: Failed to parse pyproject.toml\n"], exit_code=2),
    }[case]
    then = {"old file": [reformat("old.py")], "not on the old code": [Script(["ok\n"])]}
    executor = ScriptedExecutor([now, PASS, *then.get(case, []), Script(["ok\n"]), PASS])
    client, model = make_client(
        [
            write(mine, "x = 1\n"),
            text("done"),
            write(mine, "x = 2\n", "w2"),
            text("done"),
            write(mine, "x = 3\n", "w3"),
            text("fixed"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir)
    ci_scenarios.approve(client, wait_run(client, cid, run_id), run_id)
    second, snap = ci_scenarios.again(client, wait_run, cid)
    rows = ci_scenarios.rows_of(snap, second)
    note = (
        "before",
        before_mixin.LINT_BEFORE.format(files="old.py", command="from CI: ruff format --check ."),
    )
    if case == "old file":
        assert note in rows and len(model.calls) == 4, rows  # (no round: nothing sent back)
        assert [one for one, _cwd in executor.started] == [
            "ruff format --check .",
            "python -m pytest -q",
            "ruff format --check .",
        ]
        assert executor.started[2][1] != str(project_dir)  # (on the old code: a copy)
    else:
        assert note not in rows and len(model.calls) == 6, rows  # (one round)


def test_tests_deleted_outside_koloni_are_no_turns_drop(make_client, wait_run, project_dir):
    # (R, CL-345: 4 green; a test file deleted by hand before the next turn, which changes app
    # code only - 3 run: not its change. Said, nothing sent back, the green state moves to 3.
    # Before: "Tests went from 48 to 45" sent back twice, the work not taken in. Third round: by
    # test id - the one missing lives in a file the turn did not touch.)
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_old.py").write_text("def test_old(): pass\n", encoding="utf-8")
    four = ["tests/test_old.py::test_old", *(f"tests/test_a.py::test_{n}" for n in range(3))]
    executor = ScriptedExecutor([listing(four), listing(four[1:])])
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done"), write("a.py", "x = 2\n", "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    (project_dir / "tests" / "test_old.py").unlink()  # (by hand, outside any turn)
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    snap = wait_run(client, cid, posted["run"]["id"])
    rows = [
        (r["text"], r["state"])
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == posted["run"]["id"]
        for r in m["checked"]
    ]
    said = before_mixin.NOT_OURS.format(said="Tests went from 4 to 3 (1 removed)")
    assert (said, "note") in rows and not any(state == "failed" for _t, state in rows), rows
    assert len(model.calls) == 4 and green_ran(client) == 3  # (nothing sent back)


CALC_TESTS = "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n"
# (the 48 a first turn's run lists: test_calc.py's two, test_old.py's three, 43 more)
GREEN = [
    "tests/test_calc.py::test_one",
    "tests/test_calc.py::test_two",
    *(f"tests/test_old.py::test_{n}" for n in "abc"),
    *(f"tests/test_more.py::test_{n}" for n in range(43)),
]


def second_turn(
    make_client,
    wait_run,
    project_dir,
    edited,
    counts,
    by_hand=None,
    ids=None,
    path="tests/test_calc.py",
    total=None,
):
    """Green at a first turn's run (48); `by_hand` done to the project between the turns; then a
    turn by a recipe at Full auto - its one step, Fix it (Coder), writes tests/test_calc.py as
    `edited` (it was CALC_TESTS) and fixes calc.py; KOLONİ's checks run in its copy, `counts`
    passing. Its Checked rows, whether the work went in, and the scripted model."""
    from tests.test_chat_teams_scenarios import OWN, teams_of
    from tests.test_recipe_run_scenarios import made
    from tests.test_recipes_scenarios import graph
    from tests.test_recipes_scenarios import step as part
    from tests.test_spawn import spawn

    (project_dir / "tests").mkdir(exist_ok=True)
    (project_dir / "tests" / "test_calc.py").write_text(CALC_TESTS, encoding="utf-8")
    (project_dir / "tests" / "test_old.py").write_text("def test_a():\n    pass\n", "utf-8")
    client, model = make_client(
        {
            "Lead": [
                write("a.py", "x = 1\n"),  # (no related test: the whole suite now - green)
                text("done"),
                spawn("Coder", "fix it", "c1"),
                *[text(f"done {i}") for i in range(4)],
            ],
            "Coder": [
                write(path, edited, "w2"),
                write("calc.py", "x = 2\n", "w3"),
                text("fixed, and a test for it"),
            ],
            "Coder 2": [text("nothing to change")],
        },
        executor=ScriptedExecutor(
            [listing(GREEN), *[listing(ids, total=total)] * 8]
            if ids is not None
            else [passing(48), *[passing(*counts)] * 8]
        ),
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    wait_run(client, cid, run_id)
    if by_hand:
        by_hand()
    recipe = made(
        client,
        "Just fix it",
        {
            **graph([part("fix", "Fix it", {"role": "Coder"})], [("start", "fix"), ("fix", "end")]),
            "checks": {"tests": True, "review": False},
        },
    )
    web = teams_of(client)["Web app"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "spawn_approval": "never",
            "teams_mode": "manual",
            "teams": [{"team_id": web["id"], "recipe_id": recipe["id"]}],
        },
        headers=OWN,
    )
    assert patched.status_code == 200, patched.text
    second = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "fix"}, headers=OWN
    ).json()["run"]["id"]
    snap = wait_run(client, cid, second)
    rows = [
        (r["text"], r["state"])
        for m in snap["messages"]
        if m["role"] == "checked" and m["run_id"] == second
        for r in m["checked"]
    ]
    taken = project_dir / "calc.py"
    return rows, taken.exists() and taken.read_text(encoding="utf-8") == "x = 2\n", model


def test_a_turn_that_adds_a_test_to_a_file_takes_on_tests_deleted_by_hand_in_0_1_7(
    make_client, wait_run, project_dir
):
    # (R, the live shape: 48 green, test_old.py's 3 tests deleted by hand, the turn adds a test to
    # test_calc.py and fixes the code - 46 run. Every test missing lives in a file it did not
    # touch - but it touched a test file: conservative in 0.1.7, the drop is its own (the ids
    # collected at the turn's start tell the two apart in 0.1.8))
    rows, taken, _model = second_turn(
        make_client,
        wait_run,
        project_dir,
        CALC_TESTS + "\n\ndef test_three():\n    pass\n",
        (46,),
        by_hand=lambda: (project_dir / "tests" / "test_old.py").unlink(),
        ids=[one for one in GREEN if "test_old" not in one] + ["tests/test_calc.py::test_three"],
    )
    assert ("Tests went from 48 to 46 (2 removed)", "failed") in rows and not taken, rows
    assert before_mixin.NOT_OURS.format(said="Tests went from 48 to 46 (2 removed)") not in [
        text for text, _state in rows
    ], rows


@pytest.mark.parametrize(
    ("edited", "counts", "said"),
    [
        ("def test_one():\n    pass\n", (47,), "Tests went from 48 to 47 (1 removed)"),
        (
            CALC_TESTS.replace("def test_two", "@pytest.mark.skip\ndef test_two"),
            (48, 1),
            "Skipped rose from 0 to 1",
        ),
    ],
    ids=["a_test_removed", "a_skip_added"],
)
def test_a_turn_that_takes_a_test_away_or_skips_one_is_still_sent_back(
    make_client, wait_run, project_dir, edited, counts, said
):
    rows, taken, _model = second_turn(make_client, wait_run, project_dir, edited, counts)
    assert (said, "failed") in rows, rows
    assert any(text.startswith("Sent back to fix") for text, _st in rows), rows
    assert not taken, rows


# --- "did the user ask that the tests be left alone?" asked of a measured judge model (B4) -------

LEAVE = "Fix the parser. Do not touch the tests, I will update them myself."
SENTENCE = "Do not touch the tests, I will update them myself."
ASKED_LEFT = "did they ask that the project's tests be left unchanged"


def left_alone_said(left, quote):
    return text(json.dumps({"left_alone": left, "quote": quote}))


def asked_left(judge):
    return [one for one in judge.calls if ASKED_LEFT in json.dumps(one, ensure_ascii=False)]


def left_turn(  # noqa: PLR0913
    judging,
    wait_run,
    project_dir,
    monkeypatch,
    answers,
    tests=True,
    fails=True,
    content=LEAVE,
    check=PYTEST,
    scripts=None,
    then=None,
):
    """A turn on the user's LEAVE whose work fails its tests (passes them: not `fails`), a test
    file changed where `tests` (else only the code, as the live case); its judge model ("quick" on
    Fast, measured for nothing: it is asked all the same) answering `answers`: (its Checked rows,
    the judge)."""
    wrote = [write("tests/test_a.py", "def test_x():\n    assert 1 == 2\n", "w2")] if tests else []
    client, _lead, judge, _executor = judging(
        [*wrote, write("a.py", "x = 1\n"), text("done"), text("fixed"), text("fixed again")],
        answers,
        scripts or ([failing(ONE), failing(ONE), passing()] * 4 if fails else [passing()] * 4),
    )
    if then:  # (the app as the test wants it before the turn)
        then(client)
    cid, run_id = begin(client, project_dir, check_command=check, content=content, fix_rounds=1)
    return [(r["text"], r["state"]) for r in checked(wait_run(client, cid, run_id))], judge


QUICK = "Fast · quick"


def test_a_judge_models_yes_with_the_users_own_sentence_holds_the_rounds(
    judging, wait_run, project_dir, monkeypatch
):
    yes = left_alone_said(True, "Do not touch the tests, I will update them myself.")
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [yes] * 4)
    said = f"{s11.LEFT_ALONE_SAID} - read by {QUICK}: “{SENTENCE}”"  # (the sentence it rested on)
    assert (said, "failed") in rows, rows
    assert len(asked_left(judge)) == 1


def test_a_yes_quoting_words_the_user_never_typed_falls_to_the_phrase_table(
    judging, wait_run, project_dir, monkeypatch
):
    made_up = left_alone_said(True, "Never change a test.")
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [made_up] * 4)
    assert (s11.LEFT_ALONE_SAID, "failed") in rows, rows  # (the table's yes: no "read by")
    assert len(asked_left(judge)) == 1
    why = before_mixin.QUOTE_NOT_YOURS
    assert (before_mixin.NO_WORD.format(model=QUICK, why=why), "note") in rows, rows


@pytest.mark.parametrize("stands", [False, True], ids=["no_stands_off", "no_stands_on"])
def test_a_judge_models_no_against_the_word_lists_yes(
    judging, wait_run, project_dir, monkeypatch, stands
):
    # (the word list reads LEAVE as yes, the measured model says no. Off - for now: the rounds
    # are held, and the row says who read what. On - once measured: the model's no stands, fix
    # rounds go on.)
    from app.checked import request_kept

    monkeypatch.setattr(before_mixin, "NO_STANDS", stands)
    assert request_kept.tests_left_alone(LEAVE)
    rows, judge = left_turn(
        judging, wait_run, project_dir, monkeypatch, [left_alone_said(False, "")] * 4
    )
    if not stands:
        said = f"{s11.LEFT_ALONE_SAID} - the word list read it as yes; {QUICK} did not"
        assert (said, "failed") in rows, rows
    else:
        assert not any(text_.startswith(s11.LEFT_ALONE_SAID) for text_, _state in rows), rows
        assert (before_mixin.NOT_LEFT_ALONE.format(model=QUICK), "note") in rows, rows
        assert any(text_.startswith("Sent back to fix") for text_, _state in rows), rows
    assert len(asked_left(judge)) == 1  # (once a turn, its fix round too)


def test_a_judge_models_yes_the_word_list_misses_holds_too(
    judging, wait_run, project_dir, monkeypatch
):
    # ("Only change shop/report.py." - the word list reads no; the model's yes with that very
    # sentence holds, and the row says the word list did not)
    only = "Only change a.py."
    rows, _judge = left_turn(
        judging, wait_run, project_dir, monkeypatch, [left_alone_said(True, only)] * 4, content=only
    )
    said = f"{s11.LEFT_ALONE_SAID} - read by {QUICK}: “{only}”; the word list did not"
    assert (said, "failed") in rows, rows


@pytest.mark.parametrize("how", ["error", "unread"])
def test_with_no_word_of_the_model_the_phrase_table_reads_it(
    judging, wait_run, project_dir, monkeypatch, how
):
    answers = {"error": [RuntimeError("down")] * 4, "unread": [text("I think so.")] * 4}[how]
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, answers)
    assert (s11.LEFT_ALONE_SAID, "failed") in rows, rows
    assert len(asked_left(judge)) == 1, asked_left(judge)


def test_the_live_shape_only_the_code_changed_is_asked_once_and_its_yes_holds(
    judging, wait_run, project_dir, monkeypatch
):
    # (9 Dec live: only shop/pricing.py changed, the user said to leave the tests alone, they fail)
    yes = left_alone_said(True, "Do not touch the tests, I will update them myself.")
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [yes] * 4, tests=False)
    said = f"{s11.LEFT_ALONE_SAID} - read by {QUICK}: “{SENTENCE}”"  # (the sentence it rested on)
    assert (said, "failed") in rows, rows
    assert len(asked_left(judge)) == 1


def test_an_end_check_that_passes_asks_nothing(judging, wait_run, project_dir, monkeypatch):
    yes = left_alone_said(True, "Do not touch the tests, I will update them myself.")
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [yes] * 4, fails=False)
    assert any(text_.startswith("Tests passed") for text_, _state in rows), rows
    assert asked_left(judge) == []


def _no_room(monkeypatch):
    from app.agent.tiers_mixin import TiersMixin

    monkeypatch.setattr(TiersMixin, "_has_room", lambda *_a: False)


def _token_limit(client):
    from tests.conftest import set_settings

    set_settings(client, turn_token_limit=5)


def _fallback(client):
    # (the user's Judge model is gone: the Fast tier's first is asked in its place - never as
    # the measured one)
    from app.db.models import UserPreferences

    with client.app.state.session_factory() as session:
        row = session.get(UserPreferences, 1) or UserPreferences(id=1)
        row.judge_provider_id, row.judge_model_id = "gone", "quick"
        session.merge(row)
        session.commit()


@pytest.mark.parametrize("how", ["no_room", "token_limit", "fallback", "empty_typed"])
def test_where_the_judge_model_may_not_be_asked_the_word_list_reads_it(
    judging, wait_run, project_dir, monkeypatch, how
):
    if how == "no_room":
        _no_room(monkeypatch)
    if how == "empty_typed":  # (a recipe's, a To-do task's, a night's turn: no words of the user's)
        monkeypatch.setattr(before_mixin, "typed_of", lambda *_a: "")
    then = {"token_limit": _token_limit, "fallback": _fallback}.get(how)
    yes = left_alone_said(True, "Do not touch the tests, I will update them myself.")
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [yes] * 4, then=then)
    assert asked_left(judge) == [], how
    if how != "empty_typed":
        assert (s11.LEFT_ALONE_SAID, "failed") in rows, rows  # (the word list's yes)


def test_a_judge_that_answers_too_late_leaves_it_to_the_word_list(
    judging, wait_run, project_dir, monkeypatch
):
    import asyncio

    from app.judge import risk_judge

    async def late(_on_delta):
        await asyncio.sleep(5)

    monkeypatch.setattr(risk_judge, "API_SECONDS", 0.2)
    rows, judge = left_turn(judging, wait_run, project_dir, monkeypatch, [late] * 4)
    assert len(asked_left(judge)) == 1
    assert (s11.LEFT_ALONE_SAID, "failed") in rows, rows
    assert any(text_.startswith(f"{QUICK} gave no word") for text_, _state in rows), rows


def test_a_lint_alone_failing_asks_nothing(judging, wait_run, project_dir, monkeypatch):
    lint = Script(["a.py:1:1: E501 Line too long\nFound 1 error.\n"], exit_code=1)
    yes = left_alone_said(True, "Do not touch the tests, I will update them myself.")
    rows, judge = left_turn(
        judging,
        wait_run,
        project_dir,
        monkeypatch,
        [yes] * 4,
        check="ruff check .",
        scripts=[lint] * 12,
    )
    assert any(state == "failed" for _text, state in rows), rows  # (the lint failed)
    assert asked_left(judge) == []


def test_the_measured_models_no_stands_by_default():
    # (11 Dec 2026: haiku's 8 noes over the word list's yes were each right - `NO_STANDS` on)
    assert before_mixin.NO_STANDS is True
