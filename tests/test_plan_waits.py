"""While a plan waits for the user's word on its card, nothing starts an answer by itself (0.2.3):
an agent's report, the end of GitHub's checks or of a long command is kept and goes into the answer
the user starts - the plan's work, or their next message. A turn in between would leave the plan
behind, and could begin its work before their yes."""

import pytest

from app.agent.living_mixin import WAKE_PLANNED
from app.db.models import Run
from tests.test_agree_first import CARD, PLAN, said_by
from tests.test_board_scenarios import board, on_board
from tests.test_chat_candidates import said
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_long_command import begins, slow  # noqa: F401  (a fixture)
from tests.test_long_command import notes as command_notes
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import (
    a_repository,  # noqa: F401  (a fixture: each agent's branch)
    outlived,
    until_true,
)
from tests.test_plain_chat_scenarios import OWN, say
from tests.test_spawn import begin, call, step
from tests.test_spec_and_plan import switch
from tests.test_take_in_scenarios import needs_git
from tests.test_wake_scenarios import LEAD, settled, woken_runs
from tests.test_watch_ci import GREEN, PENDING, asked, gh, notes  # noqa: F401  (a fixture)

BY = pytest.mark.parametrize("by", ["agree_first", "Plan first"])


def planned(client, wait_run, cid, by):
    """The next answer, over, its plan on its card; its id."""
    if by == "Plan first":
        assert switch(client, cid, "plan").status_code == 200
    run_id = say(client, cid, "now add an export, but a plan first")
    run = wait_run(client, cid, run_id, 30)["runs"][-1]
    assert run["plan"] and (run["plan"]["text"], run["plan"]["status"]) == (PLAN, "proposed"), run
    return run_id


def plan_steps(by):
    if by == "Plan first":
        return [text(PLAN)]
    return [step(call("agree_first", CARD, "a")), text("On its card.")]


def approved(client, wait_run, cid, run_id):
    """The plan is still the user's to approve, and its work the only answer since."""
    done = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN)
    assert done.status_code == 200, done.text
    wait_run(client, cid, done.json()["run_id"], 30)
    settled(client, cid, 30)
    assert woken_runs(client, cid) == []


@BY
def test_an_agents_report_goes_into_the_plans_work(make_client, wait_run, project_dir, by):
    lead = [*LEAD[:2], *plan_steps(by), text("Exported."), text("x")]
    client, model, cid, _first, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    run_id = planned(client, wait_run, cid, by)  # (a Coder at work keeps no plan off its card)
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    assert woken_runs(client, cid) == []
    approved(client, wait_run, cid, run_id)
    assert "A done" in str(model.calls_of["Lead"][-1])


def test_a_report_kept_goes_into_the_answer_to_the_next_message(make_client, wait_run, project_dir):
    lead = [*LEAD[:2], *plan_steps("agree_first"), text("Read."), text("x")]
    client, model, cid, _first, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    run_id = planned(client, wait_run, cid, "agree_first")
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    no = client.post(f"/api/runs/{run_id}/plan/reject", json={}, headers=OWN)
    assert no.status_code == 200 and woken_runs(client, cid) == []
    wait_run(client, cid, say(client, cid, "leave it then"), 30)
    assert "A done" in str(model.calls_of["Lead"][-1]) and woken_runs(client, cid) == []


@needs_git
@BY
def test_githubs_checks_end_goes_into_the_plans_work(make_client, wait_run, gh, repo, by):  # noqa: F811
    gh.answer((8, PENDING))
    lead = [*plan_steps(by), text("Exported.")]
    client, model, cid, _first = asked(make_client, wait_run, repo, {}, lead=lead)
    run_id = planned(client, wait_run, cid, by)
    gh.answer((0, GREEN))
    until_true(lambda: notes(client, cid) and said(client, cid) == [WAKE_PLANNED], 60)
    assert woken_runs(client, cid) == []
    approved(client, wait_run, cid, run_id)
    assert "CI: green - pull request #7" in str(model.calls_of["Lead"][-1])


@BY
def test_a_long_commands_end_goes_into_the_plans_work(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
    slow,  # noqa: F811
    by,
):
    client, provider, _ = native_app([slow(), {"say": "I will tell you when it ends."}])
    cid, _first, _command = begins(client, provider, project_dir, wait_run)
    if by == "agree_first":
        native_app.rescript([{"koloni": "agree_first", "args": CARD}, {"say": "On its card."}])
        run_id = planned(client, wait_run, cid, by)
    else:  # (as a plan turn leaves it: this stand-in runs none)
        native_app.rescript([{"say": PLAN}])
        run_id = say(client, cid, "a plan first")
        wait_run(client, cid, run_id, 30)
        with client.app.state.session_factory() as session:
            run = session.get_one(Run, run_id)
            of_model = {"model_id": run.model_id, "strongest": False}
            run.plan_turn, run.plan = True, {"text": PLAN, "status": "proposed", **of_model}
            session.commit()
    slow.go()
    until_true(lambda: command_notes(client, cid) and said(client, cid) == [WAKE_PLANNED], 30)
    assert woken_runs(client, cid) == []
    native_app.rescript([{"say": "Exported."}])
    approved(client, wait_run, cid, run_id)
    assert "41 checks passed" in str(native_app.record()["stdin"])


@pytest.mark.parametrize("ended", ["cancelled", "failed", "interrupted"])
def test_a_plan_put_on_its_card_before_a_stop_waits_everywhere(
    make_client, wait_run, project_dir, ended
):
    client, _model = make_client([*plan_steps("agree_first"), text("Exported.")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        session.get_one(Run, run_id).status = ended
        session.commit()
    pid = client.get(f"/api/conversations/{cid}").json()["conversation"]["project_id"]
    assert on_board(board(client, pid), cid)["turn"]["plan_waits"] is True
    approved(client, wait_run, cid, run_id)


def test_its_steps_may_be_shown_while_it_waits(make_client, wait_run, project_dir):
    shown = {"steps": [{"step": "Add the export", "status": "pending"}]}
    client, _model = make_client(
        [step(call("agree_first", CARD, "a")), step(call("update_plan", shown, "u")), text("Ok.")]
    )
    cid, run_id = begin(client, project_dir)
    ((status, result),) = said_by(wait_run(client, cid, run_id), "update_plan")
    assert status == "succeeded", result
