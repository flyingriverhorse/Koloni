"""Kanıtlı bitiş S9: where the project already measures coverage, the end check's whole suite gets
report flags only - its row keeps its own command - and the share of the changed lines run is said;
flags its runner does not know are dropped and it runs again; one gone on after the answer is read
as it ends. A fake model, and an executor that writes the report where the flags say."""

import json
import re
from pathlib import Path

import pytest

from app.agent import coverage_mixin
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import PASS, begin, checked, texts

pytestmark = pytest.mark.no_po

PYTEST = "python -m pytest -q"
_OUT = re.compile(r"--cov-report=json:(?:\"([^\"]+)\"|'([^']+)'|(\S+))")


class Measuring(ScriptedExecutor):
    """As pytest-cov would: the report written where the run's flags say, its lines as given."""

    def __init__(self, scripts, ran: dict[str, tuple[list[int], list[int]]]):
        super().__init__(scripts)
        self.ran = ran

    async def start(self, command_id, command, cwd, *args, **kwargs):
        if found := _OUT.search(command):
            # (from the folder it runs in, as pytest-cov reads it)
            out = Path(cwd) / next(one for one in found.groups() if one)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(
                json.dumps(
                    {
                        "files": {
                            path: {"executed_lines": yes, "missing_lines": no}
                            for path, (yes, no) in self.ran.items()
                        }
                    }
                ),
                encoding="utf-8",
            )
        return await super().start(command_id, command, cwd, *args, **kwargs)


def with_cov(project_dir):
    (project_dir / "pyproject.toml").write_text(
        '[project.optional-dependencies]\ndev = ["pytest", "pytest-cov"]\n', encoding="utf-8"
    )


THREE = "x = 1\ny = 2\nz = 3\n"


def test_the_whole_suite_says_the_share_of_the_changed_lines_run(
    make_client, wait_run, project_dir
):
    with_cov(project_dir)
    executor = Measuring([PASS], {"a.py": ([1, 2], [3])})
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    ((line, _cwd),) = executor.started
    assert line.startswith(f"{PYTEST} --cov=. --cov-report=json:") and ".koloni" in line
    assert rows == [
        f"Tests passed: {PYTEST} - 4 passed in 0.1s",  # (its own name, no flags)
        coverage_mixin.MEASURED.format(p=67, tool="pytest-cov"),
    ], rows
    assert not list((project_dir / ".koloni" / "tmp").glob("coverage-*"))  # (read, then gone)


def test_a_file_too_large_to_compare_is_said_never_counted(
    make_client, wait_run, project_dir, monkeypatch
):
    # W4: its lines are compared in bounded time - one past it is left out of the share, said
    from app.checked import proof

    real = proof.changed_lines
    monkeypatch.setattr(
        proof, "changed_lines", lambda a, b: None if b == "big = 1\n" else real(a, b)
    )
    with_cov(project_dir)
    executor = Measuring([PASS], {"a.py": ([1, 2], [3]), "big.py": ([], [1])})
    client, _model = make_client(
        [write("a.py", THREE), write("big.py", "big = 1\n", "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert rows[1:] == [
        coverage_mixin.MEASURED.format(p=67, tool="pytest-cov"),
        coverage_mixin.NOT_COUNTED.format(paths="big.py"),
    ], rows


def test_no_tool_no_row_and_no_flags(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([PASS])
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert executor.started[0][0] == PYTEST
    assert not any(one.startswith("Coverage") for one in rows), rows


def test_flags_the_runner_does_not_know_run_it_again_without(make_client, wait_run, project_dir):
    with_cov(project_dir)
    unknown = Script(
        ["ERROR: usage: pytest [options]\npytest: error: unrecognized arguments: --cov=.\n"],
        exit_code=4,
    )
    executor = ScriptedExecutor([unknown, PASS])
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert executor.started[1][0] == PYTEST
    assert rows == [
        f"Tests passed: {PYTEST} - 4 passed in 0.1s",
        coverage_mixin.NOT_MEASURED.format(why=coverage_mixin.FLAGS_FAILED),
    ], rows


def test_a_run_with_its_report_cut_at_the_limit_runs_once_again_without_the_flags(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    """0.1.11: KOLONİ's flags may slow the suite past a Longest command the user set: the run they
    cut is taken as theirs - once again without them, at the same limit, and remembered."""
    from app.shell import command_runner
    from tests.test_proof_background_scenarios import rows_of

    monkeypatch.setattr(command_runner, "longest_seconds", lambda _session: 1)  # (one second)
    with_cov(project_dir)
    executor = ScriptedExecutor([Script(["....\n"], hold=gate), PASS, PASS])
    client, _model = make_client(
        [write("a.py", THREE), text("done"), write("a.py", "x = 2\n", "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    started = [one for one, _cwd in executor.started]
    assert "--cov" in started[0] and started[1:] == [PYTEST], started  # (one run more, only)
    assert [c["timeout_seconds"] for c in snap["commands"]] == [1, 1]  # (the same limit)
    assert texts(snap) == [
        f"Tests passed: {PYTEST} - 4 passed in 0.1s",
        "Coverage: not measured (the run with its report did not finish in the time a command "
        "may take)",
    ], texts(snap)
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, again["run"]["id"])
    assert [one for one, _cwd in executor.started][2:] == [PYTEST]  # (remembered: no flags)
    rows = [one["text"] for one in rows_of(client, cid, again["run"]["id"])]
    assert coverage_mixin.NOT_MEASURED.format(why=coverage_mixin.FAILED_BEFORE) in rows, rows


def test_a_suite_gone_on_after_the_answer_is_measured_as_it_ends(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    from app.agent import proof_later_mixin
    from tests.test_proof_background_scenarios import held, rows_of, until

    monkeypatch.setattr(proof_later_mixin, "DETACH_SECONDS", 0.2)
    with_cov(project_dir)
    executor = Measuring([held(gate, "4 passed in 9s\n")], {"a.py": ([1, 2, 3], [])})
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    until(lambda: rows_of(client, cid, run_id)[0]["started_at"])
    gate.release()
    rows = until(lambda: (r := rows_of(client, cid, run_id)) and r[0]["state"] != "running" and r)
    assert [r["text"] for r in rows] == [
        f"Tests passed: {PYTEST} - 4 passed in 9s",
        coverage_mixin.MEASURED.format(p=100, tool="pytest-cov"),
    ]


def test_the_rows_command_is_the_run_without_its_flags(make_client, wait_run, project_dir):
    # (S1's reuse and S7's green state know the run by it: never by its flags)
    with_cov(project_dir)
    executor = Measuring([PASS], {"a.py": ([1, 2, 3], [])})
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    (row, cover) = checked(wait_run(client, cid, run_id))
    assert (row["command"], cover["command"], cover["kind"]) == (PYTEST, PYTEST, "coverage")


def test_a_flagged_run_stands_for_its_command_when_nothing_changed_since(
    make_client, wait_run, project_dir
):
    # (S1's reuse knows KOLONİ's run with coverage flags as the command itself: not run again)
    from app.checked import proof
    from tests.test_proof_end_scenarios import failing

    with_cov(project_dir)
    executor = Measuring([failing()], {"a.py": ([1, 2, 3], [])})
    client, _model = make_client(
        [write("a.py", THREE), text("done"), text("left as it is")], executor=executor
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST, fix_rounds=1)
    rows = texts(wait_run(client, cid, run_id))
    assert (
        len(executor.started) == 1 and proof.STILL_FAILING.format(rounds="1 fix round") in rows
    ), rows
    assert coverage_mixin.MEASURED.format(p=100, tool="pytest-cov") in rows, rows  # (said again)


def test_your_own_command_keeps_its_leave_with_the_flags(make_client, wait_run, project_dir):
    # (Auto-edit: your test command runs unasked - with coverage's report flags too, no card)
    with_cov(project_dir)
    executor = Measuring([PASS], {"a.py": ([1, 2, 3], [])})
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, mode="auto_edit", check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert rows[1] == coverage_mixin.MEASURED.format(p=100, tool="pytest-cov"), rows


def test_a_threshold_the_flags_turned_on_runs_it_again_without(make_client, wait_run, project_dir):
    with_cov(project_dir)
    below = Script(
        [
            "....\n4 passed\nFAIL Required test coverage of 90% not reached. "
            "Total coverage: 67.00%\n"
        ],
        exit_code=1,
    )
    executor = ScriptedExecutor([below, PASS])
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    rows = texts(wait_run(client, cid, run_id))
    assert [one for one, _cwd in executor.started][1:] == [PYTEST]
    assert rows == [
        f"Tests passed: {PYTEST} - 4 passed in 0.1s",
        coverage_mixin.NOT_MEASURED.format(why=coverage_mixin.FLAGS_FAILED),
    ], rows


def test_a_part_is_measured_from_its_own_folder(make_client, wait_run, project_dir):
    # (coverage.py names a part's files from the part's folder: the project's paths are matched)
    web = project_dir / "web"
    web.mkdir()
    with_cov(web)
    executor = Measuring([PASS], {"a.py": ([1, 2], [3])})
    client, _model = make_client([write("web/a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, parts={"web/": PYTEST})
    rows = texts(wait_run(client, cid, run_id))
    ((line, _cwd),) = executor.started
    assert "/.koloni/tmp/coverage-" in line and "../" not in line, line  # (never ../.koloni)
    assert coverage_mixin.MEASURED.format(p=67, tool="pytest-cov") in rows, rows


def test_a_parts_run_under_a_folder_with_a_space_and_parentheses_is_known_by_its_command(
    make_client, wait_run, tmp_path
):
    # (S9 re-check: the part's report path is whole and quoted - "My Project (copy)" - and the run
    # is still known by its command, from what KOLONİ built it from, never read back from it)
    from sqlalchemy import select

    from app.checked import proof
    from app.db.models import Command

    project_dir = tmp_path / "My Project (copy)"
    web = project_dir / "web"
    web.mkdir(parents=True)
    with_cov(web)
    executor = Measuring([PASS], {"a.py": ([1, 2], [3])})
    client, _model = make_client([write("web/a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, parts={"web/": PYTEST})
    rows = texts(wait_run(client, cid, run_id))
    ((line, _cwd),) = executor.started
    assert "My Project (copy)" in line and "/.koloni/tmp/coverage-" in line, line
    assert coverage_mixin.MEASURED.format(p=67, tool="pytest-cov") in rows, rows
    with client.app.state.session_factory() as session:
        (ran,) = session.scalars(select(Command).where(Command.run_id == run_id)).all()
        assert ran.command == line and proof._known_as(session, ran) == PYTEST


def test_flags_that_failed_are_not_tried_each_turn_till_the_settings_change(
    make_client, wait_run, project_dir
):
    # (S9 review: a threshold the flags turned on ran the whole suite twice every turn)
    with_cov(project_dir)
    below = Script(
        [
            "....\n4 passed\nFAIL Required test coverage of 90% not reached. "
            "Total coverage: 67.00%\n"
        ],
        exit_code=1,
    )
    executor = ScriptedExecutor([below, PASS, PASS, PASS, PASS])
    client, _model = make_client(
        [
            write("a.py", THREE),
            text("done"),
            write("a.py", "x = 2\n", "w2"),
            text("done"),
            write("a.py", "x = 3\n", "w3"),
            text("done"),
        ],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    assert [one for one, _cwd in executor.started][1:] == [PYTEST]  # (once again, without)

    def turn():
        from tests.test_proof_background_scenarios import rows_of

        posted = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"})
        made = posted.json()["run"]["id"]
        wait_run(client, cid, made)
        return [one["text"] for one in rows_of(client, cid, made)]

    rows = turn()
    assert [one for one, _cwd in executor.started][2:] == [PYTEST], executor.started
    assert coverage_mixin.NOT_MEASURED.format(why=coverage_mixin.FAILED_BEFORE) in rows, rows
    with_cov(project_dir)  # (the same settings: still not tried)
    (project_dir / ".coveragerc").write_text("[report]\nfail_under = 0\n", encoding="utf-8")
    turn()
    assert "--cov" in executor.started[3][0], executor.started  # (they changed: tried again)


def test_one_gone_on_after_the_answer_and_cut_at_the_limit_is_remembered_not_run_again(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    """In a turn you watch the suite goes on after the answer before a set limit can cut it (a
    minute at least): cut, its flags are remembered as too slow - the next run goes without."""
    from app.agent import proof_later_mixin
    from app.shell import command_runner
    from tests.test_proof_background_scenarios import rows_of, until

    # (whole seconds: the next turn says "they ran past 0:01" of it - `proof.clock`)
    monkeypatch.setattr(proof_later_mixin, "DETACH_SECONDS", 1)
    monkeypatch.setattr(command_runner, "longest_seconds", lambda _session: 2)
    with_cov(project_dir)
    executor = ScriptedExecutor([Script(["....\n"], hold=gate), PASS])
    client, _model = make_client(
        [write("a.py", THREE), text("done"), write("a.py", "x = 2\n", "w2"), text("done")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    rows = until(lambda: [one for one in rows_of(client, cid, run_id) if one["kind"] == "coverage"])
    assert [one["text"] for one in rows] == [
        coverage_mixin.NOT_MEASURED.format(why=coverage_mixin.SLOW_LATER)
    ]
    assert rows_of(client, cid, run_id)[0]["state"] == "timed_out"
    assert len(executor.started) == 1  # (not run again after the answer)
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "more"}).json()
    wait_run(client, cid, again["run"]["id"])
    until(lambda: len(executor.started) == 2)
    assert executor.started[1][0] == PYTEST  # (remembered: no flags)


def test_a_failed_look_after_the_answer_still_says_the_suites_row(
    make_client, wait_run, project_dir, gate, monkeypatch
):
    """Its coverage settings unreadable as it ends after the answer: the row is said, not left
    "running" (the look runs in the run's done-callback)."""
    from app.agent import proof_later_mixin
    from app.checked import coverage
    from app.shell import command_runner
    from tests.test_proof_background_scenarios import rows_of, until

    monkeypatch.setattr(proof_later_mixin, "DETACH_SECONDS", 1)
    monkeypatch.setattr(command_runner, "longest_seconds", lambda _session: 2)
    with_cov(project_dir)
    real, looks = coverage.config_mark, []

    def broken(folder):
        # (The turn's own look - its flags - is the first; the one as the cut run ends fails.
        # Patched after the answer instead, a slow runner - Python 3.14 on CI - cut the run
        # first: its look read fine and said its true "not measured" row too.)
        looks.append(folder)
        if len(looks) > 1:
            raise OSError("the folder went away")
        return real(folder)

    monkeypatch.setattr(coverage, "config_mark", broken)
    executor = ScriptedExecutor([Script(["....\n"], hold=gate)])
    client, _model = make_client([write("a.py", THREE), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    wait_run(client, cid, run_id)
    rows = until(
        lambda: (
            (now := rows_of(client, cid, run_id))
            and all(one["state"] != "running" for one in now)
            and now
        )
    )
    assert [(one["kind"], one["state"]) for one in rows] == [("tests", "timed_out")], rows
    assert len(looks) == 2, looks


def test_only_a_run_cut_at_the_limit_is_the_flags_not_one_not_waited_for():
    from app.checked import proof

    run = proof.TestRun(PYTEST, ".", False)
    cut = proof.tests_row(run, None, "", "timed_out", "", 60, 60)
    waited = proof.tests_row(run, None, "", "timed_out", "", 30, 60)  # (a watched turn's wait)
    assert cut["text"].startswith(coverage_mixin.TIMED_OUT)
    assert not waited["text"].startswith(coverage_mixin.TIMED_OUT)
