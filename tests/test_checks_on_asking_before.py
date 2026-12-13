"""S2's G7 with the "failing before this turn" check on (`tests/conftest.BEFORE_ON`): work taken in
from an earlier turn is this message's work - its failure is not one from before."""

from tests.test_chat_flow import text
from tests.test_checks_on_asking_scenarios import checks
from tests.test_spawn import step
from tests.test_take_in_scenarios import RUNS, edit, own_test
from tests.test_take_in_tool import SPAWN, again, model_of, result_of, run, take


def test_run_checks_of_red_work_taken_in_later_is_red_and_this_turns(
    make_client, wait_run, project_dir
):
    """G7, red: work taken in on the Orchestrator's reason whose test fails in the project - the
    main check is red, and the failure is not "failing before this turn": it came in with it."""
    red = [step(edit("two", "TWO-agent")), own_test("NEVER-THERE"), text("Done.")]
    client, cid, _snap = run(
        make_client,
        project_dir,
        wait_run,
        [SPAWN, text("it waits")],
        coder=red,
        project={"check_command": RUNS},
    )
    model = model_of(client)
    model.by_agent["Lead"] += [take(id="t2", although="the user wants it in"), checks()]
    model.by_agent["Lead"] += [text("in; a test fails")]
    again(client, cid, "take it in even so and run the tests", wait_run)
    assert result_of(model, "t2").startswith("MERGED")
    said = result_of(model, "k")
    assert said.startswith("CHECKS: red"), said
    assert "before" not in said.split("What failed (data):")[0], said
