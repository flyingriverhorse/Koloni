"""0.1.14, step 5 (S2): at the end of a plain chat answer - the user's message and the answers its
work wakes (`TakeInMixin._takes_in`) - KOLONİ runs nothing by itself; the Orchestrator runs the
project's main check with run_checks when the work is together, and an answer whose change no
check ran on says "Not checked". run_checks checks the message's chain: what it wrote and what it
took in. The holdouts (a recipe, a To-do task, a story, a ☾ Away job, a plan's work) keep their
end check as before."""

from tests.test_chat_flow import text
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
