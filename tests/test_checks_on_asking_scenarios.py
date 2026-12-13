"""0.1.14, step 5 (S2): at the end of a plain chat answer - the user's message and the answers its
work wakes (`TakeInMixin._takes_in`) - KOLONİ runs nothing by itself; the Orchestrator runs the
project's main check with run_checks when the work is together, and an answer whose change no
check ran on says "Not checked". run_checks checks the message's chain: what it wrote and what it
took in - an approved plan's work's too (`test_plan_take_in`). The holdouts (a recipe, a To-do
task, a story, a ☾ Away job) keep their end check as before."""

import pytest

from app.agent.review_mixin import REVIEWERS, ReviewMixin
from app.checked import checks_now
from app.llm.model_client import StepResult, ToolCallRequest
from tests.fakes import ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_proof_end_scenarios import PASS, begin, checked, failing, proof_calls, texts, told
from tests.test_proof_review_scenarios import BIG, MERGE, hold
from tests.test_spawn import call, step
from tests.test_take_in_scenarios import RUNS, edit, own_test
from tests.test_take_in_tool import SPAWN, again, model_of, result_of, run, take

GREEN = [step(edit("two", "TWO-agent")), own_test("TWO-agent"), text("Done.")]
SHELL = "import subprocess\n\n\ndef go(x):\n    subprocess.run(x, shell=True)\n"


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
    assert result_of(model, "t2").startswith("MERGED")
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
    """A holdout - a recipe's, a To-do task's, a story's or a ☾ Away job's turn, which `_takes_in`
    keeps out of a plain answer - runs KOLONİ's end check as before."""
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
    assert result_of(model, "t2").startswith("MERGED")
    said = [row["text"] for row in checked_of(snap, snap["runs"][-1]["id"])]
    assert checks_now.NOT_AGAIN_ASKED in said, said


def checked_of(snap, run_id):
    (one,) = [m for m in snap["messages"] if m["role"] == "checked" and m["run_id"] == run_id]
    return one["checked"]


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


# --- S4: run_checks measures; a review is an agent the Orchestrator opens --------------------

LOOK = ReviewMixin._proof_review  # (the real look: `_no_review` puts a stand-in in this module)


def reviewers(snap):
    return sorted(a["role_name"] for a in snap["agents"] if a["role_name"] in REVIEWERS)


@pytest.mark.no_po  # (the Scout's own request would take a scripted step)
@pytest.mark.parametrize("plain", [True, False], ids=["plain answer", "holdout"])
def test_run_checks_runs_no_reviewer(plain, make_client, wait_run, project_dir, monkeypatch):
    """A big change under Test and review: run_checks runs the tests and opens no Reviewer - green
    means the tests and the checks passed. A holdout's end gate (a recipe's turn) still
    has its Reviewer look after it, and sends its hold back, exactly as before."""
    from app.agent import AgentRunner

    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    if not plain:
        monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    lead = [write("a.py", BIG), asked(), text("done")]
    fixed = [write("a.py", BIG + "y = 1\n", "w2"), text("fixed")]
    client, _model = make_client(
        {
            "Lead": lead + ([] if plain else fixed),
            "Reviewer": [hold("a.py names nothing")],
            "Reviewer 2": [MERGE],
        },
        executor=ScriptedExecutor([PASS] * 4),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert said.startswith("CHECKS: green\n") and "Review" not in said, said
    if plain:  # (no look of KOLONİ's at all: the Orchestrator was told to open one where it fits)
        review = [(r["state"], r["text"]) for r in checked(snap) if r["kind"] == "review"]
        assert reviewers(snap) == [] and review == [("note", checks_now.NO_REVIEW_ASKED)], review
        return
    assert reviewers(snap) == ["Reviewer", "Reviewer"], reviewers(snap)
    rows = texts(snap)
    assert any("Sent back to fix" in one and "1 blocking finding" in one for one in rows), rows
    assert any(one.endswith("MERGE, no findings after 1 round") for one in rows), rows


@pytest.mark.no_po
@pytest.mark.parametrize("after", [True, False], ids=["looked after the change", "changed after"])
def test_run_checks_names_the_orchestrators_reviewer_that_looked_after_the_last_change(
    after, make_client, wait_run, project_dir
):
    """Seen live: "No review: run_checks runs none" beside a Security reviewer the Orchestrator
    had opened, which reported - read as no review at all. The row names who looked after the
    work's last change (an earlier run_checks' row replaced); what it found is not KOLONİ's to
    judge. A look before the last change leaves the row as it was."""
    spawn = step(call("spawn_agent", {"role": "Security reviewer", "task": "look at a.py"}, "s"))
    change = write("a.py", "x = 1\n")
    lead = [change, asked("k1"), spawn, asked("k2")] if after else [spawn, change, asked("k2")]
    client, _model = make_client(
        {"Lead": [*lead, text("done")], "Security reviewer": [text("Findings: none")]},
        executor=ScriptedExecutor([PASS] * 2),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert reviewers(snap) == ["Security reviewer"]
    review = [(r["state"], r["text"]) for r in checked(snap) if r["kind"] == "review"]
    looked = checks_now.REVIEWED_ASKED.format(who="Security reviewer")
    assert review == [("note", looked if after else checks_now.NO_REVIEW_ASKED)], review


@pytest.mark.no_po
def test_run_checks_after_the_ends_hold_reads_its_tests_alone(
    make_client, wait_run, project_dir, monkeypatch
):
    """A holdout: the end gate's Reviewer holds and sends the work back; the Orchestrator calls
    run_checks before it fixes - green on its tests, the end's hold no row of that answer. The end
    then looks again for itself."""
    from app.agent import AgentRunner

    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    lead = [write("a.py", BIG), text("done"), asked()]
    lead += [write("a.py", BIG + "y = 1\n", "w2"), text("fixed")]
    client, _model = make_client(
        {"Lead": lead, "Reviewer": [hold("a.py names nothing")], "Reviewer 2": [MERGE]},
        executor=ScriptedExecutor([PASS] * 4),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert said.startswith("CHECKS: green\n") and "names nothing" not in said, said
    assert reviewers(snap) == ["Reviewer", "Reviewer"], reviewers(snap)
    assert any(one.endswith("MERGE, no findings after 1 round") for one in texts(snap))


@pytest.mark.no_po
def test_a_gate_holds_findings_stand_after_run_checks(
    make_client, wait_run, project_dir, monkeypatch
):
    """A holdout: the end gate's Reviewer holds and sends the work back, the Orchestrator calls
    run_checks, then its turn fails. The turn's Checked still has the hold's Review and Blocking
    lines, and Fix it still gets its findings (`review_held`): run_checks' answer leaves the
    turn's own rows as they were."""
    from app.agent import AgentRunner
    from app.agent.review_mixin import review_held
    from app.db.models import Message

    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    lead = [write("a.py", BIG), text("done"), asked(), RuntimeError("the model went away")]
    client, _model = make_client(
        {"Lead": lead, "Reviewer": [hold("a.py names nothing")]},
        executor=ScriptedExecutor([PASS] * 4),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "failed", snap["runs"][0]
    rows = texts(snap)
    assert any(one.startswith("Review: Reviewer") and "HOLD" in one for one in rows), rows
    assert "Blocking: a.py names nothing" in rows, rows
    with client.app.state.session_factory() as session:
        (message,) = session.query(Message).filter_by(run_id=run_id, role="checked").all()
        said = review_held(message)
    assert said is not None and "a.py names nothing" in said, said


@pytest.mark.no_po
def test_the_ends_security_reviewer_opens_for_a_change_after_a_green_run_checks(
    make_client, wait_run, project_dir, monkeypatch
):
    """A holdout: run_checks is green on a big change, then the Orchestrator writes a shell call -
    the end gate's Reviewer and Security reviewer both look, as before (run_checks stands for no
    review)."""
    from app.agent import AgentRunner

    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    monkeypatch.setattr(AgentRunner, "_takes_in", lambda self, run_id: False)
    lead = [write("a.py", BIG), asked(), write("tool.py", SHELL, "w2"), text("done")]
    client, _model = make_client(
        {"Lead": lead, "Reviewer": [MERGE], "Security reviewer": [MERGE]},
        executor=ScriptedExecutor([PASS] * 4),
    )
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    assert said.startswith("CHECKS: green\n"), said
    assert reviewers(snap) == ["Reviewer", "Security reviewer"], reviewers(snap)


@pytest.mark.parametrize("deleted", [True, False], ids=["a test deleted", "none deleted"])
def test_a_deleted_test_file_is_no_green(deleted, make_client, wait_run, project_dir):
    """A plain answer that deleted a test file: run_checks is not green and names it, and the
    push's tests fact says it; an answer that deleted none reads as before."""
    from types import SimpleNamespace

    from app.checked import proof
    from app.db.models import Agent, FileChange

    old = "def test_old():\n    assert True\n"
    (project_dir / "tests").mkdir()
    (project_dir / "tests" / "test_old.py").write_text(old)
    facts: list[str] = []
    holder: list = []

    async def deletes(_on_delta):  # (as a CLI's delete is recorded: on disk and on record)
        runner = holder[0].app.state.runner
        (project_dir / "tests" / "test_old.py").unlink()
        with runner._factory() as session:
            lead = session.query(Agent).filter_by(depth=0).one()
            session.add(
                FileChange(
                    run_id=lead.run_id,
                    agent_id=lead.id,
                    path="tests/test_old.py",
                    kind="delete",
                    before_content=old,
                    after_content="",
                    after_sha="0" * 64,
                    status="applied",
                )
            )
            session.commit()
        return asked()

    async def push_fact(_on_delta):
        runner = holder[0].app.state.runner
        (rid,) = [rid for rid, held in runner._proofs.items() if held.answered]
        with runner._factory() as session:
            facts.append(runner._tests_fact(session, SimpleNamespace(run_id=rid), "c" * 40))
        return text("done")

    first = [deletes] if deleted else [write("a.py", "x = 1\n"), asked()]
    client, _model = make_client([*first, push_fact], executor=ScriptedExecutor([PASS]))
    holder.append(client)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [one["result"] for one in snap["tool_calls"] if one["name"] == "run_checks"]
    (fact,) = facts
    if not deleted:
        assert said.startswith("CHECKS: green\n") and "deleted" not in fact, (said, fact)
        return
    assert said.startswith("CHECKS: red\n"), said
    assert proof.TEST_REMOVED.format(path="tests/test_old.py") in said, said
    assert "- in this work: 1 test deleted" in fact, fact


@pytest.mark.parametrize(("after", "told"), [("check", True), ("tests", False)])
def test_the_review_sentence_is_told_under_test_and_review(
    after, told, make_client, wait_run, project_dir
):
    """Test and review in a plain chat: the tests, the kinds, and one sentence to the
    Orchestrator that a big or security-touching change is read by a Reviewer it opens."""
    from app.agent.words import CHECKS_YOURS, REVIEW_YOURS

    client, model = make_client([text("nothing to change")])
    cid, run_id = begin(client, project_dir, check_command="python check.py", after_change=after)
    wait_run(client, cid, run_id)
    lead = str(model.calls[0][0]["content"])
    assert CHECKS_YOURS in lead and (REVIEW_YOURS in lead) == told


@pytest.mark.no_po
def test_push_green_needs_no_review(make_client, wait_run, project_dir, monkeypatch):
    """A big change that touches security, under Test and review: run_checks is green with no
    Reviewer, and the push's tests fact - all a "when the tests pass" is read from - is that green
    pass with no Reviewer's word in it. A sentence that asks for a review ("push it if nothing is
    wrong") is the push question's own reading: a condition KOLONİ cannot check - its card."""
    from types import SimpleNamespace

    from app.judge import push_ask
    from tests.test_push_ask import PUSH, answer, now

    monkeypatch.setattr(ReviewMixin, "_proof_review", LOOK)
    facts: list[str] = []
    holder: list = []

    async def push_fact(_on_delta):  # (what a push now would be told, read while the turn lives)
        runner = holder[0].app.state.runner
        (rid,) = [rid for rid, held in runner._proofs.items() if held.answered]
        with runner._factory() as session:
            facts.append(runner._tests_fact(session, SimpleNamespace(run_id=rid), "c" * 40))
        return text("done")

    client, _model = make_client(
        {
            "Lead": [write("a.py", BIG), write("tool.py", SHELL, "w2"), asked(), push_fact],
            "Reviewer": [hold("tool.py runs a shell with what it is given")],
            "Security reviewer": [hold("tool.py runs a shell with what it is given")],
        },
        executor=ScriptedExecutor([PASS] * 2),
    )
    holder.append(client)
    cid, run_id = begin(client, project_dir, check_command="python check.py")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert reviewers(snap) == []
    (fact,) = facts
    assert "- its verdict, as the Checked section shows it: green" in fact, fact
    assert "Reviewer" not in fact, fact
    leave, _why = push_ask.says(
        answer(quote="Push it when the tests pass.", condition="tests"),
        {**PUSH, "tests": fact},
        now("Push it when the tests pass."),
        set(),
    )
    assert leave is not None and leave.condition == "tests" and leave.tests == fact
    wrong = "Push it if nothing is wrong."
    assert push_ask.says(answer(quote=wrong, condition="other"), PUSH, now(wrong), set()) == (
        None,
        push_ask.OTHER_CONDITION,
    )
