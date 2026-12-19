"""0.2.0, step 5 (S3): with the fix ladder gone, every red input of run_checks' verdict still reads
red end to end - a real asked pass in a plain chat answer, and its answer: a failing test, one
failing before this turn too and a failed check of a kind. A fallen test count and a deleted test
file are facts since 16 Dec 2026: green, said in the answer. (The push's tests fact went in 0.2.1:
"when the tests pass" is the Orchestrator's own reading of this answer.)
The "failing before" and count checks (`tests/conftest.BEFORE_ON`) and the kinds' checks
(`KINDS_ON`) are on in this module."""

import pytest

from app.db.models import Agent, FileChange
from tests.fakes import Script, ScriptedExecutor
from tests.test_agent_writes import write
from tests.test_chat_flow import text
from tests.test_checks_on_asking_scenarios import asked
from tests.test_proof_end_scenarios import begin

pytestmark = pytest.mark.no_po

PYTEST = "python -m pytest -q"
ONE = "tests/test_a.py::test_x"
OLD_TEST = "def test_old():\n    assert True\n"
BROKEN = "# Readme\n\nSee [the guide](docs/gone.md).\n"


def failing():
    return Script([f"FAILED {ONE} - assert 1 == 2\n=== 1 failed, 3 passed in 0.1s ===\n"], 1)


def passing(n=4):
    return Script([f"{n} passed in 0.1s\n"])


def _deletes(holder, project_dir):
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
                    before_content=OLD_TEST,
                    after_content="",
                    after_sha="0" * 64,
                    status="applied",
                )
            )
            session.commit()
        return asked()

    return deletes


def _case(case, holder, project_dir):
    """The Lead's steps before the push fact is read, and the runs the executor answers."""
    if case == "failing test":
        return [write("a.py", "x = 1\n"), asked()], [failing(), failing()]
    if case == "failing before":  # (the suite, alone, the old code: it failed before the turn)
        return [write("a.py", "x = 1\n"), asked()], [failing(), failing(), failing()]
    if case == "fewer tests":  # (green at 4, then 3: the count fell)
        steps = [write("a.py", "x = 1\n"), asked("k0"), write("a.py", "x = 2\n", "w2"), asked()]
        return steps, [passing(4), passing(3)]
    if case == "deleted test":
        (project_dir / "tests").mkdir()
        (project_dir / "tests" / "test_old.py").write_text(OLD_TEST)
        return [_deletes(holder, project_dir)], [passing()]
    (project_dir / "docs").mkdir()  # (a failed kind: a broken link in what it wrote)
    (project_dir / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    return [write("README.md", BROKEN), asked()], []


# (each case's own words in the answer: red for that input, not another)
WHY = {
    "failing test": "1 failed, 3 passed",
    "failing before": "1 was failing before this turn, 0 new",
    "failed kind": "gone.md",
}
# (each fact's own words, in the answer)
FACTS = {
    "fewer tests": "4 → 3: 1 fewer tests ran than at the last passing run",
    "deleted test": "Test file removed: tests/test_old.py",
}


@pytest.mark.parametrize("case", list(WHY))
def test_every_red_verdict_input_still_reads_red(case, make_client, wait_run, project_dir):
    holder: list = []
    steps, runs = _case(case, holder, project_dir)
    client, _model = make_client([*steps, text("done")], executor=ScriptedExecutor(runs))
    holder.append(client)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [c["result"] for c in snap["tool_calls"] if c["provider_call_id"] == "k1"]
    assert said.startswith("CHECKS: red\n") and WHY[case] in said, said


@pytest.mark.parametrize("case", list(FACTS))
def test_a_fallen_count_and_a_deleted_test_file_are_green_facts(
    case, make_client, wait_run, project_dir
):
    """16 Dec 2026 (the owner): a suite that passes with fewer tests than at the last passing run,
    or work that deleted a test file, is no red - run_checks answers green and says the fact."""
    holder: list = []
    steps, runs = _case(case, holder, project_dir)
    client, _model = make_client([*steps, text("done")], executor=ScriptedExecutor(runs))
    holder.append(client)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [c["result"] for c in snap["tool_calls"] if c["provider_call_id"] == "k1"]
    assert said.startswith("CHECKS: green\n") and FACTS[case] in said, said
    assert "Put back" not in said and "removed)" not in said, said
