"""0.1.14, step 5 (S2): at the end of a plain chat answer - the user's message and the answers its
work wakes (`TakeInMixin._takes_in`) - KOLONİ runs nothing by itself; the Orchestrator runs the
project's main check with run_checks when the work is together, and an answer whose change no
check ran on says "Not checked". run_checks checks the message's chain: what it wrote and what it
took in. The holdouts (a recipe, a To-do task, a story, a ☾ Away job, a plan's work) keep their
end check as before."""

import pytest

from app.checked import proof
from app.llm.model_client import StepResult, ToolCallRequest
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import PASS, begin, checked, failing, proof_calls, texts, told
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import RUNS, edit, own_test
from tests.test_take_in_tool import SPAWN, again, model_of, result_of, run, take

GREEN = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Done.")]


def checks(id="k"):
    return step(call("run_checks", {}, id))


def test_run_checks_in_a_later_answer_checks_the_work_it_took_in(
    make_client, wait_run, project_dir
):
    """The second session's G7: turn 1 the work waits on its card; turn 2 take_in, then
    run_checks - which said "KOLONİ found nothing of this turn to check": the work taken in is on
    the record of the turn that made it."""
    client, cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("it waits")],
        coder=GREEN,
        project={"check_command": RUNS},
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), checks(), text("in, and checked")]
    again(client, cid, "take it in and run the tests", wait_run)
    assert result_of(model, "t2").startswith("TAKEN")
    said = result_of(model, "k")
    assert said.startswith("CHECKS: green"), said


# --- a plain answer's end runs nothing ----------------------------------------------------------


def asked(id="k1"):
    return StepResult("", [ToolCallRequest(id, "run_checks", "{}")], 1, 1)


def test_a_plain_answer_ends_with_no_check_run_and_says_not_checked(
    make_client, wait_run, project_dir
):
    """The Orchestrator changes a file and answers: KOLONİ runs no test, sends nothing back, and
    the Checked line says plainly that no check ran on the change."""
    executor = ScriptedExecutor([PASS])
    client, model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert executor.started == [] and proof_calls(snap) == []
    assert texts(snap) == [proof.NOT_CHECKED_ASKED]
    assert len(model.calls) == 2  # (nothing more was asked of the Lead)


def test_a_red_run_checks_sends_nothing_back(make_client, wait_run, project_dir):
    """run_checks fails: its answer says so and the Orchestrator judges - KOLONİ sends no round,
    runs no second pass at the end; the Checked line is the asked pass's."""
    executor = ScriptedExecutor([failing()])
    client, model = make_client(
        [write("a.py", "x = 1\n"), asked(), text("a test fails - shall I fix it?")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert said.startswith("CHECKS: red"), said
    # (its words send nothing back: what failed, as data - no "Not the end yet", no next round)
    assert "Not the end yet" not in said and "runs them once more" not in said, said
    assert "What failed (data):" in said and "1 failed, 3 passed" in said, said
    assert [command for command, _cwd in executor.started] == ["python check.py"]
    assert len(model.calls) == 3 and told(model) == 0
    row = checked(snap)[0]
    assert (row["kind"], row["state"]) == ("tests", "failed")


def test_a_turn_that_is_no_plain_answer_still_runs_its_end_check(
    make_client, wait_run, project_dir, monkeypatch
):
    """A holdout - a recipe's, a To-do task's, a story's, a ☾ Away job's or a plan's turn, which
    `_takes_in` keeps out of a plain answer - runs KOLONİ's end check as before."""
    from app.agent import AgentRunner

    monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    executor = ScriptedExecutor([PASS])
    client, _model = make_client([write("a.py", "x = 1\n"), text("done")], executor=executor)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert [command for command, _cwd in executor.started] == ["python check.py"]
    assert texts(snap)[0] == "Tests passed: python check.py - 4 passed in 0.1s"


@pytest.mark.parametrize("plain", [True, False], ids=["plain answer", "holdout"])
def test_who_runs_the_checks_is_told_as_it_is(
    plain, make_client, wait_run, project_dir, monkeypatch
):
    """A plain answer's Orchestrator is told the main check is its run_checks and KOLONİ runs
    nothing at its end; a holdout's keeps the end check's old words. Every agent is told to run
    the tests of its own change and give their counts."""
    from app.agent import AgentRunner
    from app.agent.words import CHECKS_YOURS, PROOF_LEAD

    if not plain:
        monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    client, model = make_client([text("nothing to change")])
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    told = model.calls[0][0]["content"]
    assert (CHECKS_YOURS in told, PROOF_LEAD in told) == (plain, not plain)
    assert "run the tests that cover it and give their counts" in told
