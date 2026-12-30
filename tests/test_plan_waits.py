"""While a plan waits for the user's word on its card, nothing starts an answer by itself (0.2.3):
an agent's report, the end of GitHub's checks or of a long command is kept and goes into the answer
the user starts - the plan's work, or their next message. A turn in between would leave the plan
behind, and could begin its work before their yes."""

import pytest
from sqlalchemy import select

from app.agent import chat_candidates
from app.agent.living_mixin import PLAN_REFUSED, WAKE_LEFT, WAKE_PLANNED
from app.db.models import Message, Run
from app.llm.model_client import StepResult
from tests.conftest import Gate, set_settings
from tests.test_agree_first import CARD, PLAN, said_by
from tests.test_background_spawn import bg
from tests.test_board_scenarios import board, on_board
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import chat as in_git
from tests.test_chat_candidates import coder, opened, said, send, spawns
from tests.test_chat_flow import text
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_long_command import begins, slow  # noqa: F401  (a fixture)
from tests.test_long_command import notes as command_notes
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import (
    a_repository,  # noqa: F401  (a fixture: each agent's branch)
    coder_of,
    gone,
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


def rejected(client, run_id):
    no = client.post(f"/api/runs/{run_id}/plan/reject", json={}, headers=OWN)
    assert no.status_code == 200, no.text


def read_by_one(client, model, cid):
    """The report is read, by one answer it woke."""
    until_true(lambda: len(woken_runs(client, cid)) == 1, 30)
    settled(client, cid, 30)
    assert "A done" in str(model.calls_of["Lead"][-1]) and len(woken_runs(client, cid)) == 1
    # The user's no is told, once, where they gave one.
    plans = [one["plan"] for one in client.get(f"/api/conversations/{cid}").json()["runs"]]
    refused = any(plan and plan["status"] == "rejected" for plan in plans)
    assert str(model.calls_of["Lead"][-1][0]["content"]).count(PLAN_REFUSED) == refused


@pytest.mark.parametrize("restarted", [False, True])
@BY
def test_rejected_what_waited_wakes_an_answer(make_client, wait_run, project_dir, by, restarted):
    lead = [*LEAD[:2], *plan_steps(by), text("Read."), text("x")]
    client, model, cid, _first, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    run_id = planned(client, wait_run, cid, by)
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    if restarted:  # (as a new start leaves it: only the record is there)
        client.app.state.runner._wake_due.clear()
    assert woken_runs(client, cid) == []
    rejected(client, run_id)
    read_by_one(client, model, cid)


def test_a_rejected_plans_steps_are_not_given_to_go_on_with(make_client, wait_run, project_dir):
    marks = [{"step": one, "status": "pending"} for one in ("Drop the table", "Write a new one")]
    lead = [
        step(bg("Coder", "look at A", "s1")),
        step(call("update_plan", {"steps": marks}, "u1")),
        *plan_steps("agree_first"),
        text("Read."),
        text("x"),
    ]
    client, model, cid, run_id, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    rejected(client, run_id)
    read_by_one(client, model, cid)
    assert "Your own list of steps" not in str(model.calls_of["Lead"][-1][0]["content"])


def not_woken(client, cid, run_id):
    """The plan is turned down and nothing starts by itself."""
    rejected(client, run_id)
    settled(client, cid, 30)
    assert woken_runs(client, cid) == []


@pytest.mark.parametrize("restarted", [False, True])
@BY
def test_rejected_an_agent_the_user_stopped_wakes_none(
    make_client, wait_run, project_dir, by, restarted
):
    lead = [*LEAD[:2], *plan_steps(by), text("never"), text("x")]
    client, _model, cid, first, _gate = outlived(make_client, wait_run, project_dir, lead=lead)
    run_id = planned(client, wait_run, cid, by)
    coder_id = coder_of(client.get(f"/api/conversations/{cid}").json())["id"]
    assert client.post(f"/api/agents/{coder_id}/stop", headers=OWN).status_code == 204
    gone(client, first)
    if restarted:
        client.app.state.runner._wake_due.clear()
    with client.app.state.session_factory() as session:  # (KOLONİ's word of it does wait)
        left = client.app.state.runner._waiting_notes(session, cid, None)
        assert any("the user stopped Coder" in one.content for one in left)
    not_woken(client, cid, run_id)


def test_rejected_what_a_stopped_answer_left_waits_for_the_next_message(
    make_client, wait_run, project_dir
):
    hold = Gate()
    lead = [LEAD[0], hold.step(text("long")), text(PLAN), text("Read."), text("x")]
    gate = Gate()
    client, model = make_client({"Lead": lead, "Coder": [gate.step(text("A done"))]})
    cid, first = begin(client, project_dir, mode="full_auto")
    hold.wait_partial()
    gate.release()
    until_true(lambda: client.app.state.runner._wake_due, 30)
    assert client.post(f"/api/runs/{first}/cancel", headers=OWN).status_code == 202
    wait_run(client, cid, first, 30)
    until_true(lambda: said(client, cid) == [WAKE_LEFT], 30)
    run_id = planned(client, wait_run, cid, "Plan first")
    not_woken(client, cid, run_id)
    assert switch(client, cid, "off").status_code == 200
    wait_run(client, cid, say(client, cid, "go on"), 30)
    assert "A done" in str(model.calls_of["Lead"][-1])


def test_a_report_kept_goes_into_the_answer_to_the_next_message(make_client, wait_run, project_dir):
    lead = [*LEAD[:2], *plan_steps("agree_first"), text("Read."), text("x")]
    client, model, cid, _first, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    planned(client, wait_run, cid, "agree_first")
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    wait_run(client, cid, say(client, cid, "leave it then"), 30)
    settled(client, cid, 30)
    assert "A done" in str(model.calls_of["Lead"][-1]) and woken_runs(client, cid) == []
    assert not client.app.state.runner._wake_due


@pytest.mark.parametrize("then", ["reject", "reject, restarted", "approve", "no plan"])
def test_with_plan_first_on_it_waits_for_the_next_plan_too(
    make_client, wait_run, project_dir, then
):
    second = StepResult("", [], 1, 1) if then == "no plan" else text(PLAN)
    lead = [*LEAD[:2], text(PLAN), second, text("Read."), text("x")]
    client, model, cid, _first, gate = outlived(make_client, wait_run, project_dir, lead=lead)
    planned(client, wait_run, cid, "Plan first")
    gate.release()
    until_true(lambda: said(client, cid) == [WAKE_PLANNED], 30)
    run_id = say(client, cid, "plan it otherwise")
    snap = wait_run(client, cid, run_id, 30)
    if then == "no plan":  # (nothing written instead: the first one goes on waiting)
        assert next(run for run in snap["runs"] if run["id"] == run_id)["plan"]["text"] == PLAN
    assert woken_runs(client, cid) == [] and "A done" not in str(model.calls_of["Lead"][-1])
    if then == "approve":
        approved(client, wait_run, cid, run_id)
        assert "A done" in str(model.calls_of["Lead"][-1])
        return None
    if then == "reject, restarted":  # (the report came before this second plan's answer)
        client.app.state.runner._wake_due.clear()
    rejected(client, run_id)
    return read_by_one(client, model, cid)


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


@needs_git
@pytest.mark.parametrize("goes_on", [True, False])
@pytest.mark.parametrize("how", ["approve", "message", "reject"])
def test_an_evolves_round_over_while_a_plan_waits_goes_on_in_the_answer_that_reads_it(
    make_client, wait_run, project_dir, how, goes_on
):
    gates = [Gate(), Gate()]
    second = [step(*spawns(2, 2, round_why="one more try")), text("at work"), text("x"), text("y")]
    then = second if goes_on else [text("It is long enough."), text("x")]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), *plan_steps("agree_first"), *then],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(30, gates[1]),
            "Coder 3": [text("x")],
            "Coder 4": [text("x")],
        }
    )
    cid = in_git(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for gate in gates:
        gate.wait_partial()
    run_id = planned(client, wait_run, cid, "agree_first")
    for gate in gates:
        gate.release()
    until_true(lambda: any("order of the 2" in line for line in said(client, cid)), 60)
    until_true(lambda: WAKE_PLANNED in said(client, cid), 30)
    if how == "approve":
        done = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers=OWN).json()
        wait_run(client, cid, done["run_id"], 60)
    elif how == "message":
        wait_run(client, cid, say(client, cid, "go on"), 60)
    else:
        rejected(client, run_id)
        until_true(lambda: woken_runs(client, cid), 30)
    line = (
        "Evolve: round 2 of 3 opened by the Orchestrator - one more try."
        if goes_on
        else "Evolve ended after round 1 of 3 by the Orchestrator - It is long enough."
    )
    until_true(lambda: line in said(client, cid), 60)
    # (the second round wrote nothing, so no score tells it: the evolve is over, never silent)
    until_true(lambda: not chat_candidates._wishes(client.app.state.runner), 60)
    settled(client, cid, 60)
    # The answer that reads the round has round_why, and what is asked of it, from its first step on.
    at = next(at for at, sent in enumerate(model.calls) if "Yours to decide" in str(sent))
    (spawn,) = [t for t in model.tool_args[at] if t["function"]["name"] == "spawn_agent"]
    assert "round_why" in spawn["function"]["parameters"]["properties"]
    assert str(model.calls[at]).count("/evolve waits for your word after round 1 of 3") == 1
    orders = [one for one in said(client, cid) if "order of the 2" in one]
    assert len(orders) == 1 + goes_on, said(client, cid)


STEPS = "The export:\n\n1. Write export.py\n2. Test it"


def plan_answer(by, plan=STEPS):
    if by == "Plan first":
        return [text(plan)]
    return [step(call("agree_first", {**CARD, "plan": plan}, "a")), text("On its card.")]


def plans(client, cid):
    with client.app.state.session_factory() as session:
        turns = select(Run.plan).where(Run.conversation_id == cid).order_by(Run.created_at)
        return list(session.scalars(turns))


@BY
def test_a_plan_goes_on_waiting_past_an_answer_that_is_neither_work_nor_a_plan(
    make_client, wait_run, project_dir, by
):
    """Seen live (28 Dec 2026): half a sentence sent by mistake, and "Go on, I'm listening" stood on
    the card as the plan to approve; the plan itself could only be rejected."""
    lead = [*plan_answer(by), text("Go on, I'm listening."), text("Yes?"), text("Exported.")]
    client, model = make_client({"Lead": lead})
    mode = {"plan_first": "plan"} if by == "Plan first" else {}
    cid, first = begin(client, project_dir, content="add an export", **mode)
    wait_run(client, cid, first)
    for words in ("half a thou", "sorry"):
        last = say(client, cid, words)
        wait_run(client, cid, last)
        *before, plan = plans(client, cid)
        assert not any(before), before
        assert (
            plan["text"].startswith(STEPS) and plan["status"] == "proposed" and plan["of"] == first
        )
    work = client.post(f"/api/runs/{last}/plan/approve", json={}, headers=OWN).json()["run_id"]
    wait_run(client, cid, work)
    with client.app.state.session_factory() as session:
        asked = session.scalar(select(Message).where(Message.run_id == work))
        assert asked.typed == "add an export"  # (its request, not the stray words)


def test_the_list_sent_with_a_plan_that_moved_on_is_none_of_its_first_answers(
    make_client, wait_run, project_dir
):
    listed = call("update_plan", {"steps": [{"id": 1, "step": "Export", "status": "pending"}]}, "u")
    lead = [step(listed), *plan_answer("agree_first"), text("Go on, I'm listening.")]
    client, _model = make_client({"Lead": lead})
    cid, first = begin(client, project_dir, content="add an export")
    wait_run(client, cid, first)
    wait_run(client, cid, say(client, cid, "half a thou"))
    assert [bool(plan) for plan in plans(client, cid)] == [False, True]
    with client.app.state.session_factory() as session:
        assert client.app.state.runner._list_so_far(session, [first]) == ([], [], {})


@BY
def test_a_newer_plan_or_work_leaves_the_plan_behind(make_client, wait_run, project_dir, by):
    newer = STEPS + "\n3. Say so in the README"
    lead = [*plan_answer(by), *plan_answer(by, newer)]
    client, model = make_client({"Lead": lead})
    mode = {"plan_first": "plan"} if by == "Plan first" else {}
    cid, first = begin(client, project_dir, content="add an export", **mode)
    wait_run(client, cid, first)
    wait_run(client, cid, say(client, cid, "and the README"))
    old, new = plans(client, cid)
    assert (old["status"], new["status"], "of" in new) == ("proposed", "proposed", False)
    assert "README" in new["text"]
    if by == "agree_first":  # (a turn that wrote: what it did stands, and the plan is old)
        write = step(call("write_file", {"path": "x.txt", "content": "x"}, "w"))
        model.by_agent["Lead"] = [write, text("Did it.")]
        wait_run(client, cid, say(client, cid, "just do it"))
        assert plans(client, cid)[-1] is None


@pytest.mark.parametrize("looked", [True, False])
def test_a_plan_written_as_codex_tried_its_own_tools_is_the_plan(
    make_client, wait_run, project_dir, looked
):
    """Seen live (gpt-6-luna, 28 Dec 2026): asked on once its plan was written, it answered that it
    could not change files, and that stood on the card."""
    look = [step(call("list_dir", {}, "l"))] if looked else []
    written = StepResult(STEPS, [], 5, 2, own_tools_refused=True)
    lead = [*look, written, text("Approved, but I cannot change files here.")]
    client, model = make_client({"Lead": lead})
    cid, first = begin(client, project_dir, content="add an export", plan_first="plan")
    wait_run(client, cid, first)
    (plan,) = plans(client, cid)
    assert (plan["text"], plan["status"]) == (STEPS, "proposed")
    assert len(model.calls_of["Lead"]) == 2  # (looked: never asked on; else told once)


def test_a_newer_plan_of_one_sentence_takes_the_place_of_one_with_steps(
    make_client, wait_run, project_dir
):
    """Else "make it smaller" would leave the old plan on the card to approve."""
    small = "The shop will say when it opens.\n\n## Details\n\nREADME.md"
    client, _model = make_client({"Lead": [text(STEPS), text(small)]})
    cid, first = begin(client, project_dir, content="add an export", plan_first="plan")
    wait_run(client, cid, first)
    wait_run(client, cid, say(client, cid, "no, only the opening hours"))
    old, new = plans(client, cid)
    assert (old["text"], new["text"], new["status"]) == (STEPS, small, "proposed")
