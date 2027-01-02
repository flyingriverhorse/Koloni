"""Whose words a plan's work rests on (0.2.0, T6's fix round): the request the user typed that the
plan answers (`Message.typed` of the work's message, `runs.start_work`) - as in a plain chat, both
keys still needed - and never the plan's text, the model's words, though it repeats theirs; nor
an edit they made to the plan before approving it (it is not typed as a request is)."""

import pytest

from app.db.models import Message, Run
from app.judge.risk_judge import REFUSED
from tests.conftest import Gate
from tests.fakes import Script
from tests.judged_helpers import measured  # noqa: F401  (a fixture)
from tests.keyed import OWN
from tests.test_agent_commands import cmd
from tests.test_chat_flow import text
from tests.test_full_auto_judge import said
from tests.test_judge_scenarios import begin, judging  # noqa: F401
from tests.test_parallel import until
from tests.test_push_judge import pushed  # noqa: F401  (a fixture)
from tests.test_push_leave import asked_of, day, origin_has
from tests.test_send_now import now
from tests.test_take_in_scenarios import needs_git
from tests.test_take_in_tool import LONG
from tests.test_wake_scenarios import settled  # noqa: F401  (autouse)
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


# --- a pull request or a merge a sentence of the user's names: judged, in a plan's work too -------


@pytest.mark.judge
@pytest.mark.parametrize(
    ("line", "sentence"), [("gh pr create --fill", PR), ("gh pr merge 1", MERGE)]
)
@pytest.mark.parametrize("plan_repeats", [True, False], ids=["the plan repeats it", "it does not"])
def test_an_earlier_messages_sentence_is_no_word_for_a_plans_work(
    judging, wait_run, project_dir, line, sentence, plan_repeats
):
    """The reviewer's case: an older typed message asks for it; the plan of a later request repeats
    it (the model's words) - its work's line still goes to the judge, as it does where the plan does
    not repeat it (0.2.1: no card - here the judge's "risky" refuses it)."""
    plan = f"# PLAN: 1. add a CSV export. 2. {sentence if plan_repeats else 'say done.'}"
    client, _lead, judge, executor = judging(
        [text("noted"), text(plan), cmd(line), text("done")],
        [said("risky", "Nothing in this request asks for it.")],
        [Script([])],
    )
    _pid, cid, first = begin(client, project_dir, sentence)
    wait_run(client, cid, first)
    work = approve(client, planned(client, cid, "Add a CSV export."))
    snap = wait_run(client, cid, work)
    (asked,) = snap["commands"]
    assert (asked["command"], asked["status"]) == (line, "refused") and executor.started == []
    assert [t["result"] for t in snap["tool_calls"] if t["name"] == "run_command"] == [REFUSED]
    assert len(judge.calls) == 1 and line in judge.calls[0][0]["content"]


# --- the push's second key at Full auto: the day's question --------------------------------------


def plan_first_chat(measured, lead, judged, pushed):  # noqa: F811
    client, lead_model, judge_model, _ex = measured(lead, judged, [Script([])])
    pid = client.post("/api/projects", json={"root_path": str(pushed)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    setting = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=setting, headers=OWN).status_code == 200
    return client, lead_model, judge_model, cid


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
def test_a_push_the_request_asked_for_goes_on_their_sentence(measured, pushed):  # noqa: F811
    words = "Add a CSV export and push it to origin."
    lead = [text("# PLAN: 1. add the export. 2. say done."), PUSH, text("pushed"), text("x")]
    judged = [day("yes", words)]
    client, _lead, judge_model, cid = plan_first_chat(measured, lead, judged, pushed)
    work = approve(client, planned(client, cid, words))
    settled(client, cid, 30)
    assert origin_has(pushed)
    (row,) = commands_of(client, work)
    assert (row.status, row.judged["quote"]) == ("exited", words), row.judged
    (_risk, (asked,)) = asked_of(judge_model)
    assert "[may ask]" in asked and words in asked and "PLAN:" not in asked, asked


# (the card's own line over what the user added: `chosenPlan`, frontend/src/chat/planText.ts)
ADDED = "The user added, in their own words:"


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
@pytest.mark.parametrize(
    "edited",
    ["", "# PLAN: 1. add the export. {}", "# PLAN: 1. add the export.\n\n" + ADDED + "\n- {}"],
    ids=["the plan says it", "the user's edit says it", "a line the user added says it"],
)
def test_a_push_only_the_plan_asks_for_is_refused(measured, pushed, edited):  # noqa: F811
    """The request asks for no push; the plan says "push it" - the model's words, or the user's own
    edit of the plan, or line added to its steps, before approving it (an edit is no typed request: it is not their word for a
    push here; say it in the chat). The question never shows the plan; whether anything shown asks
    is the judge's reading since 20 Dec 2026 - here its no."""
    push = "Then push it to origin."
    lead = [
        text(f"# PLAN: 1. add the export. {'' if edited else push}"),
        PUSH,
        text("waits"),
        text("x"),
    ]
    judged = [day("no")]
    client, _lead, judge_model, cid = plan_first_chat(measured, lead, judged, pushed)
    planning = planned(client, cid, "Add a CSV export.")
    body = {"text": edited.format(push)} if edited else {}
    work = approve(client, planning, **body)
    settled(client, cid, 30)
    (row,) = commands_of(client, work)
    assert row.status == "refused", row.status
    assert not origin_has(pushed)
    with client.app.state.session_factory() as session:
        (typed,) = (
            session.query(Message.typed)
            .filter(Message.run_id == work, Message.role == "user")
            .all()
        )
        assert typed == ("Add a CSV export.",)
        assert session.get_one(Run, work).by_user is False
    (kept,) = (pushed / ".koloni" / "plans").glob("*.md")  # (nor does the plan's document)
    assert push in kept.read_text(encoding="utf-8")
    for asked in asked_of(judge_model)[1]:  # (its words shown: the request, never the plan's)
        assert push not in asked, asked


@needs_git
@pytest.mark.judge
@pytest.mark.no_po
def test_push_it_typed_into_the_work_is_asked_now(measured, pushed):  # noqa: F811
    """...where it was typed: after their older "do not", though they asked in the same words before
    that one too - the request the plan answers is the work's first message alone."""
    held = Gate()
    plan = text("1. Add it.\n2. Then push it to origin.")
    lead = [text("noted"), text("left"), plan, held.step(PUSH), text("pushed")]
    judged = [day("yes", "Push it now.")]
    client, _lead, judge_model, cid = plan_first_chat(measured, lead, judged, pushed)
    for words in ("Push it now.", "No, do not push."):
        body = {"content": words, "pasted": []}
        sent = client.post(f"/api/conversations/{cid}/messages", json=body, headers=OWN)
        assert sent.status_code == 201, sent.text
        settled(client, cid, 30)
    work = approve(client, planned(client, cid, "Add a CSV export."))
    held.wait_partial()
    assert now(client, cid, "Push it now.", pasted=[]).json()["run"]["id"] == work
    held.release()
    settled(client, cid, 30)
    (ran,) = commands_of(client, work)
    assert (ran.status, ran.judged["quote"]) == ("exited", "Push it now."), ran.judged
    assert origin_has(pushed)
    (_risk, (asked,)) = asked_of(judge_model)
    assert asked.count("Push it now.") == 2 and "Then push" not in asked, asked
    asks = asked.index("[may ask] [being answered] Push it now.")
    assert asked.index("No, do not push.") < asks, asked
    with client.app.state.session_factory() as session:
        typed = [one.typed for one in session.query(Message).filter_by(run_id=work, role="user")]
        assert typed == ["Add a CSV export.", "Push it now."]
