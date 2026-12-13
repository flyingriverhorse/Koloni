"""0.1.14, step 5 (S3): with the fix ladder gone, every red input of run_checks' verdict still reads
red end to end - a real asked pass in a plain chat answer, its answer and the push's tests fact
(`push_ask.tests_fact`, all a "when the tests pass" is read from): a failing test, one failing
before this turn too, a fallen test count, a deleted test file and a failed check of a kind.
The "failing before" and count checks (`tests/conftest.BEFORE_ON`) and the kinds' checks
(`KINDS_ON`) are on in this module."""

from types import SimpleNamespace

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
RED = "- its verdict, as the Checked section shows it: red"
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
    "fewer tests": "Tests went from 4 to 3 (1 removed)",
    "deleted test": "Test removed: tests/test_old.py",
    "failed kind": "gone.md",
}


@pytest.mark.parametrize("case", list(WHY))
def test_every_red_verdict_input_still_reads_red(case, make_client, wait_run, project_dir):
    facts: list[str] = []
    holder: list = []

    async def push_fact(_on_delta):  # (what a push now would be told, read while the turn lives)
        runner = holder[0].app.state.runner
        (rid,) = [rid for rid, held in runner._proofs.items() if held.answered]
        with runner._factory() as session:
            facts.append(runner._tests_fact(session, SimpleNamespace(run_id=rid), "c" * 40))
        return text("done")

    steps, runs = _case(case, holder, project_dir)
    client, _model = make_client([*steps, push_fact], executor=ScriptedExecutor(runs))
    holder.append(client)
    cid, run_id = begin(client, project_dir, check_command=PYTEST)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (said,) = [c["result"] for c in snap["tool_calls"] if c["provider_call_id"] == "k1"]
    assert said.startswith("CHECKS: red\n") and WHY[case] in said, said
    (fact,) = facts
    assert RED in fact, fact
