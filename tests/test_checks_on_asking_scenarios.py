"""0.1.14, step 5 (S2): at the end of a plain chat answer - the user's message and the answers its
work wakes (`TakeInMixin._takes_in`) - KOLONİ runs nothing by itself; the Orchestrator runs the
project's main check with run_checks when the work is together, and an answer whose change no
check ran on says "Not checked". run_checks checks the message's chain: what it wrote and what it
took in. The holdouts (a recipe, a To-do task, a story, a ☾ Away job, a plan's work) keep their
end check as before."""

import pytest

from app.checked import checks_now, proof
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
    assert texts(snap) == [checks_now.NOT_CHECKED_ASKED]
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
    nothing at its end, and its agents that the whole suite is the Orchestrator's, their counts
    theirs to give; a holdout's keep the end check's old words."""
    from app.agent import AgentRunner
    from app.agent.words import CHECKS_YOURS, NEAR_TESTS, OWN_TESTS, PROOF_LEAD
    from tests.test_take_in_scenarios import start

    if not plain:
        monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    client, _pid, cid, run_id = start(
        make_client, project_dir, [text("nothing to change")], lead=[SPAWN, text("done")]
    )
    wait_run(client, cid, run_id)
    model = model_of(client)
    lead, coder = (model.calls_of[name][0][0]["content"] for name in ("Lead", "Coder"))
    assert (CHECKS_YOURS in lead, PROOF_LEAD in lead) == (plain, not plain)
    assert (OWN_TESTS in coder, NEAR_TESTS in coder) == (plain, not plain)


def test_run_checks_with_nothing_changed_still_runs_the_tests(make_client, wait_run, project_dir):
    """ "Run the tests" in a later message: nothing of this message changed the project, and
    run_checks runs the project's tests all the same - it said "nothing of this turn to check"."""
    executor = ScriptedExecutor([PASS])
    client, model = make_client(
        [write("a.py", "x = 1\n"), text("done"), asked(), text("the tests pass")],
        executor=executor,
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    assert executor.started == []
    snap = again(client, cid, "run the tests", wait_run)
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert said.startswith("CHECKS: green"), said
    assert [command for command, _cwd in executor.started] == ["python check.py"]
    # (a pass that ran is said under its answer with its real result, nothing changed or not)
    rows = [row["text"] for row in checked_of(snap, snap["runs"][-1]["id"])]
    assert "Tests passed: python check.py - 4 passed in 0.1s" in rows, rows


def test_work_taken_in_after_its_run_checks_is_said_not_checked(make_client, wait_run, project_dir):
    """run_checks, then take_in: the green pass did not see the work taken in after it - the
    Checked section says the last change was not checked, never green over it."""
    (project_dir / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    client, cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("it waits")],
        coder=GREEN,
        project={"check_command": RUNS},
    )
    model = model_of(client)
    model.by_agent["Lead"] += [checks(), take(id="t2"), text("in")]
    snap = again(client, cid, "check, then take it in", wait_run)
    assert result_of(model, "k").startswith("CHECKS: green")
    assert result_of(model, "t2").startswith("TAKEN")
    said = [row["text"] for row in checked_of(snap, snap["runs"][-1]["id"])]
    assert checks_now.NOT_AGAIN_ASKED in said, said


def checked_of(snap, run_id):
    (one,) = [m for m in snap["messages"] if m["role"] == "checked" and m["run_id"] == run_id]
    return one["checked"]


# --- the push's "when the tests pass": one pass, run now, after the last landing ---------------


def push_look(client, run_id, held):
    """What `_tests_green` would read of a run_checks answer given at the end of `run_id`'s turn."""
    from app.agent.ctx import Ctx

    snap_runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        from app.db.models import Agent, Run

        run = session.get_one(Run, run_id)
        lead = session.query(Agent).filter_by(run_id=run_id, depth=0).one()
        ctx = Ctx(run_id, run.conversation_id, str(lead_root(session, run)), lead.id, "Lead", (), 0)
    snap_runner._proofs[run_id] = held
    client.portal.call(snap_runner._checks_answer, ctx, held, None)
    return held.answered


def lead_root(session, run):
    from app.db.models import Conversation, Project

    conversation = session.get_one(Conversation, run.conversation_id)
    return session.get_one(Project, conversation.project_id).root_path


@pytest.mark.parametrize("how", ["run now", "reused", "named only", "before the landing"])
def test_a_push_when_green_takes_only_a_pass_run_now_of_the_own_command_after_the_landing(
    how, make_client, wait_run, project_dir
):
    """The review of S2: a pass whose test result was reused from before the work landed, while
    another command gave the after-landing look, met "when the tests pass". Only one pass that ran
    the project's own test command now, started after the last thing landed, keeps its look."""
    from datetime import timedelta

    from app.agent.proof_mixin import Proof
    from app.db.models import now

    client, _model = make_client([write("a.py", "x = 1\n"), text("done")])
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    wait_run(client, cid, run_id)
    passed = {
        **proof.row(
            "tests", "passed", "Tests passed: python check.py - 4 passed", "python check.py"
        ),
        "counts": {"passed": 4, "failed": 0, "skipped": 0},
        "own": how != "named only",
    }
    at = now() - timedelta(hours=1) if how == "before the landing" else now()
    look = object()  # (stands for the pass's look: `tested` compares it with the commit)
    held = Proof(rows=[passed], look=(look, at), reused=how == "reused")
    verdict, kept = push_look(client, run_id, held)
    assert verdict == "green"
    assert (kept is look) is (how == "run now"), kept


def test_run_checks_scope_is_the_files_of_the_work_that_went_in_not_the_whole_old_turn(
    make_client, wait_run, project_dir
):
    """The review of S2: taking an older card in brought its whole turn's applied changes into
    the scope - here the Orchestrator's own unrelated file of that turn. The scope is this answer's
    changes and the files of each card that went in during its message's chain."""
    from app.checked import proof as proofs
    from app.db.models import Agent
    from tests.test_agent_writes import write as lead_write

    lead = [lead_write("unrelated.py", "u = 1\n"), SPAWN, text("it waits")]
    client, cid, _snap = run(
        make_client, project_dir, wait_run, lead, coder=GREEN, lead_hands_code=False
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2"), text("in")]
    snap = again(client, cid, "take it in", wait_run)
    later = snap["runs"][-1]["id"]
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        head = session.query(Agent).filter_by(run_id=later, depth=0).one()
        scope = runner._checked_scope(session, later)
        paths = {one.path for one in proofs.changes(session, later, head.id, (), scope)}
    assert paths == {"lines.txt", "test_lines.py"}, paths
