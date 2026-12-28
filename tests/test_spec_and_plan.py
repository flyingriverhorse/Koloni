"""Spec and plan (0.2.2): the third choice beside Plan first. Its answers are ordinary ones - no plan
turn - whose Orchestrator is told how to agree on the work first, the same whatever runs it (its
design's card and document: test_plan_document.py). And `/plan <job>`, `/spec <job>` (0.2.3)."""

from datetime import date

import pytest

from app.agent.words import SPEC_AND_PLAN
from app.llm.kept_sessions import RESUMED
from tests.keyed import NO_ORIGIN
from tests.test_chat_flow import text
from tests.test_plain_chat_scenarios import plain, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, spawn

OWN = {"Origin": "http://127.0.0.1:8790"}
SAID = "The user turned Spec and plan on in this chat"
WAYS = pytest.mark.parametrize(
    ("kind", "native"),
    [(kind, native) for kind in ("claude", "codex", "copilot") for native in (True, False)],
)


def switch(client, cid, to, headers=OWN):
    return client.patch(f"/api/conversations/{cid}", json={"plan_first": to}, headers=headers)


def test_its_orchestrator_is_told_and_no_plan_turn_is_made(make_client, wait_run, project_dir):
    client, model = make_client(
        {"Lead": [spawn("Coder", "look"), text("Done.")], "Coder": [text("Looked.")]}
    )
    days = [date.today()]
    cid, run_id = begin(client, project_dir, plan_first="spec")
    snap = wait_run(client, cid, run_id)
    run = snap["runs"][-1]
    assert (run["status"], run["plan_turn"], run["plan"]) == ("completed", False, None), run
    assert snap["conversation"]["plan_first"] == "spec"
    lead = [call[0]["content"] for call in model.calls_of["Lead"]]
    # (with today's date, which its files are named by: no model knows it)
    told = {SPEC_AND_PLAN.format(today=day) for day in (*days, date.today())}
    assert lead and all(any(text_ in one for text_ in told) for one in lead)
    assert all(one.count(SAID) == 1 for one in lead)
    assert all(SAID not in call[0]["content"] for call in model.calls_of["Coder"])


@WAYS
def test_switched_in_a_kept_session_the_next_answer_is_told(chat):  # noqa: F811
    client, cid, stand = chat.client, chat.cid, chat.stand
    assert SAID not in stand.record()["stdin"]
    assert switch(client, cid, "spec").status_code == 200
    chat("now the tests")
    told = stand.record()["stdin"]
    assert RESUMED in told and told.count(SAID) == 1
    assert switch(client, cid, "off").status_code == 200
    chat("and the docs")
    told = stand.record()["stdin"]
    assert RESUMED in told and SAID not in told


def test_with_no_folder_it_is_kept_and_not_told(make_client, wait_run):
    client, model = make_client([text("Just an answer.")])
    cid = plain(client, plan_first="spec")
    run = wait_run(client, cid, say(client, cid))["runs"][0]
    assert (run["status"], run["plan_turn"]) == ("completed", False)
    assert SAID not in model.calls[0][0]["content"]
    assert client.get(f"/api/conversations/{cid}").json()["conversation"]["plan_first"] == "spec"


def test_only_leaving_plan_first_needs_the_apps_own_page(make_client, project_dir):
    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    # (as it was sent before 0.2.2 too)
    assert switch(client, cid, True, {}).json()["plan_first"] == "plan"
    assert switch(client, cid, "spec", {}).status_code == 403
    assert switch(client, cid, False).json()["plan_first"] == "off"
    assert switch(client, cid, "spec", {}).json()["plan_first"] == "spec"
    assert switch(client, cid, "sometimes").status_code == 422
    # a chat made from elsewhere takes only Plan first, over what Settings says
    made = {"project_id": pid, "plan_first": "spec"}
    start = client.patch("/api/settings", json={"new_chat_plan_first": "plan"}, headers=OWN)
    assert start.status_code == 200, start.text
    assert client.post("/api/conversations", json=made).json()["plan_first"] == "plan"
    assert client.post("/api/conversations", json=made, headers=OWN).json()["plan_first"] == "spec"


def test_slash_plan_with_a_job_plans_that_job_alone(make_client, wait_run, project_dir):
    client, model = make_client([text("1. Add it"), text("Hello."), text("Mine.")])
    cid, run_id = begin(client, project_dir, content="/Plan add an export")
    snap = wait_run(client, cid, run_id)
    (run,) = snap["runs"]
    assert (run["plan_turn"], run["plan"]["status"]) == (True, "proposed")
    assert snap["conversation"]["plan_first"] == "off"
    for words in ("hello", "/planning is hard"):
        run = wait_run(client, cid, say(client, cid, words))["runs"][-1]
        # (not a plan turn: the plan only goes on waiting under it)
        assert (run["plan_turn"], run["plan"]["text"]) == (False, "1. Add it")
    assert "This turn is for a plan only" not in model.calls[-1][0]["content"]


def test_slash_spec_with_a_job_turns_it_on(make_client, wait_run, project_dir):
    client, model = make_client([text("For whom?")])
    cid, run_id = begin(client, project_dir, content="/spec\nadd an export")
    snap = wait_run(client, cid, run_id)
    assert snap["conversation"]["plan_first"] == "spec" and not snap["runs"][0]["plan_turn"]
    assert SAID in model.calls[0][0]["content"]


def test_a_job_agreed_on_first_never_goes_into_the_answer_at_work(
    make_client, wait_run, project_dir, gate
):
    """Sent now, `/plan <job>` waits for an answer of its own: the one at work may change files."""
    client, _model = make_client([gate.step(text("Working."), partial="W"), text("1. Add it")])
    cid, run_id = begin(client, project_dir)
    gate.wait_partial()
    sent = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "/plan add an export", "now": True},
        headers=OWN,
    ).json()["run"]
    assert (sent["status"], sent["plan_turn"], sent["id"] != run_id) == ("queued", True, True)
    gate.release()
    assert wait_run(client, cid, sent["id"])["runs"][-1]["plan"]["status"] == "proposed"


def test_leaving_plan_first_by_slash_spec_needs_the_apps_own_page(
    make_client, wait_run, project_dir
):
    client, _model = make_client([text("For whom?")])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert switch(client, cid, "plan").status_code == 200
    url, words = f"/api/conversations/{cid}/messages", {"content": "/spec add an export"}
    assert client.post(url, json=words, headers=NO_ORIGIN).status_code == 403
    assert client.get(f"/api/conversations/{cid}").json()["conversation"]["plan_first"] == "plan"
    run = client.post(url, json=words, headers=OWN).json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert snap["conversation"]["plan_first"] == "spec" and not snap["runs"][-1]["plan_turn"]
