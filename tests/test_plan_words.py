"""Whose words a plan's work rests on (0.1.14, T6's fix round): the request the user typed that the
plan answers (`Message.typed` of the work's message, `runs.start_work`) - as in a plain chat, both
keys still needed - and never the plan's text, the model's words, though it repeats theirs; nor
an edit they made to the plan before approving it (it is not typed as a request is)."""

import pytest

from app.db.models import Message, Run
from tests.fakes import Script
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said, waiting
from tests.test_full_auto_judge_classes import measured  # noqa: F401  (a fixture)
from tests.test_judge_scenarios import (  # noqa: F401
    begin,
    carded,
    judging,
    old_choice,
    verdict_line,
)
from tests.test_parallel import until
from tests.test_push_judge import pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import asked_of, day, day_on, origin_has  # noqa: F401  (a fixture)
from tests.test_take_in_scenarios import needs_git
from tests.test_take_in_tool import LONG
from tests.test_wake_scenarios import settled, take_in_on  # noqa: F401  (autouse)
from tests.test_woken_push import PUSH, commands_of

PR = "Then open a pull request for it."
MERGE = "Then merge the pull request."


def approve(client, run_id, **body):
    got = client.post(f"/api/runs/{run_id}/plan/approve", json=body, headers=OWN)
    assert got.status_code == 200, got.text
    return got.json()["run_id"]


def planned(client, cid, words):
    """Plan first on, and the user's message `words`, typed from the page: its plan, proposed."""
    on = client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    assert on.status_code == 200, on.text
    run_id = client.post(
        f"/api/conversations/{cid}/messages", json={"content": words, "pasted": []}, headers=OWN
    ).json()["run"]["id"]
    until(client, cid, lambda s: (s["runs"][-1]["plan"] or {}).get("status") == "proposed", LONG)
    return run_id


# --- "Check what I said first": a pull request or a merge on the user's sentence ------------------


@pytest.mark.judge
@pytest.mark.parametrize(
    ("line", "sentence"), [("gh pr create --fill", PR), ("gh pr merge 1", MERGE)]
)
@pytest.mark.parametrize("plan_repeats", [True, False], ids=["the plan repeats it", "it does not"])
def test_an_earlier_messages_sentence_is_no_word_for_a_plans_work(
    judging, wait_run, project_dir, line, sentence, plan_repeats
):
    """The reviewer's case: an older typed message asks for it; the plan of a later request repeats
    it (the model's words) - its work's line waits on its card, as it does where the plan does not
    repeat it."""
    plan = f"PLAN: 1. add a CSV export. 2. {sentence if plan_repeats else 'say done.'}"
    client, _lead, _judge, executor = judging(
        [text("noted"), text(plan), cmd(line), text("done")],
        [verdict_line("run", sentence, why="It asks for it.")],
        [Script([])],
    )
    _pid, cid, first = begin(client, project_dir, sentence)
    wait_run(client, cid, first)
    work = approve(client, planned(client, cid, "Add a CSV export."))
    asked = carded(client, cid, work, wait_run)
    assert asked["command"] == line and executor.started == []


@pytest.mark.judge
def test_the_users_typed_request_is_their_word_in_the_plans_work(judging, wait_run, project_dir):
    """The request they typed asks for the pull request, the plan does not repeat it: the line runs
    on their sentence, as in a plain chat."""
    client, _lead, _judge, executor = judging(
        [
            text("hi"),
            text("PLAN: 1. add a CSV export. 2. say done."),
            cmd("gh pr create --fill"),
            text("done"),
        ],
        [verdict_line("run", PR, why="It asks for it.")],
        [Script([])],
    )
    request = f"Add a CSV export. {PR}"
    _pid, cid, _none = begin(client, project_dir, "hello")
    wait_run(client, cid, _none)
    work = approve(client, planned(client, cid, request))
    snap = wait_run(client, cid, work)
    (row,) = [one for one in snap["commands"] if one["command"] == "gh pr create --fill"]
    assert row["status"] == "exited" and row["judged"]["source"] == "message", row["judged"]


# --- the push's second key at Full auto: the day's question --------------------------------------


def plan_first_chat(measured, lead, judged, pushed):  # noqa: F811
    client, lead_model, judge_model, _ex = measured(lead, judged, [Script([])])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    old_choice(client, pid, "ask")
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    setting = {"permission_mode": "full_auto", "lead_hands_code": False}
    assert client.patch(f"/api/conversations/{cid}", json=setting, headers=OWN).status_code == 200
    return client, lead_model, judge_model, cid


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
def test_a_push_the_request_asked_for_goes_on_their_sentence(measured, day_on, pushed):  # noqa: F811
    words = "Add a CSV export and push it to origin."
    lead = [text("PLAN: 1. add the export. 2. say done."), PUSH, text("pushed"), text("x")]
    judged = [said("fine"), day("yes", words)]
    client, _lead, judge_model, cid = plan_first_chat(measured, lead, judged, pushed)
    work = approve(client, planned(client, cid, words))
    settled(client, cid, 30)
    assert origin_has(pushed)
    (row,) = commands_of(client, work)
    assert (row.status, row.judged["quote"]) == ("exited", words), row.judged
    (_risk, (asked,)) = asked_of(judge_model)
    assert "[may ask]" in asked and words in asked and "PLAN:" not in asked, asked


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize(
    "edited", [False, True], ids=["the plan says it", "the user's edit says it"]
)
def test_a_push_only_the_plan_asks_for_waits_on_its_card(measured, day_on, pushed, edited):  # noqa: F811
    """The request asks for no push; the plan says "push it" - the model's words, or the user's own
    edit of the plan before approving it (an edit is no typed request: it is not their word for a
    push here; say it in the chat)."""
    push = "Then push it to origin."
    lead = [
        text(f"PLAN: 1. add the export. {'' if edited else push}"),
        PUSH,
        text("waits"),
        text("x"),
    ]
    judged = [said("fine"), day("yes", push)]
    client, _lead, judge_model, cid = plan_first_chat(measured, lead, judged, pushed)
    planning = planned(client, cid, "Add a CSV export.")
    body = {"text": f"PLAN: 1. add the export. {push}"} if edited else {}
    work = approve(client, planning, **body)
    card = waiting(client, cid, LONG)
    assert client.post(f"/api/commands/{card['id']}/reject", headers=OWN).status_code == 200
    settled(client, cid, 30)
    assert not origin_has(pushed)
    with client.app.state.session_factory() as session:
        (typed,) = (
            session.query(Message.typed)
            .filter(Message.run_id == work, Message.role == "user")
            .all()
        )
        assert typed == ("Add a CSV export.",)
        assert session.get_one(Run, work).by_user is False
    for asked in asked_of(judge_model)[1]:  # (its words shown: the request, never the plan's)
        assert push not in asked, asked
