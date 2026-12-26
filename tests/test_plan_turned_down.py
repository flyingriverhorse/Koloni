"""The chat's next answer is told that the user turned its plan down, and why (0.2.3). Seen live, 26
Dec 2026: they wrote what to change, rejected, then said "show me the plan again with that fixed",
and the model had "no rejection in my records"."""

import json

import pytest

from app.agent.planning_mixin import IN_THEIR_WORDS, NO_WHY, TURNED_DOWN, TURNED_DOWN_TOO
from app.db.models import Run
from tests.conftest import Gate
from tests.test_agree_first import CARD, PLAN, WAYS
from tests.test_chat_flow import text
from tests.test_plain_chat_scenarios import OWN, say
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, step
from tests.test_spec_and_plan import switch

WHY = "ticking must keep the number an item was added with"


def told(why=WHY, what="plan"):
    said = IN_THEIR_WORDS.format(why=json.dumps(why)) if why else NO_WHY
    return TURNED_DOWN.format(what=what, why=said)


def reject(client, run_id, why=WHY):
    done = client.post(f"/api/runs/{run_id}/plan/reject", json={"why": why}, headers=OWN)
    assert done.status_code == 200, done.text


def on_card(id="a"):
    return step(call("agree_first", CARD, id))


def test_the_next_answer_reads_it_once_after_its_own_last_word(make_client, wait_run, project_dir):
    client, model = make_client(
        [on_card(), text("On its card."), on_card("b"), text("Again."), text("Hello.")]
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    reject(client, run_id, f"  {WHY}\n")
    wait_run(client, cid, say(client, cid, "Show me the plan again with that fixed"))
    said = [one["content"] for one in model.calls[2]]
    assert said.index("On its card.") < said.index(told())
    assert said.index(told()) < next(at for at, one in enumerate(said) if "with that fixed" in one)
    wait_run(client, cid, say(client, cid, "hello"))
    # (each step's history holds it in its place, and once)
    assert [sum(one["content"] == told() for one in sent) for sent in model.calls] == [
        0,
        0,
        1,
        1,
        1,
    ]


@pytest.mark.parametrize("why", [None, "   "])
def test_a_design_turned_down_with_no_reason(make_client, wait_run, project_dir, why):
    client, model = make_client([on_card(), text("On its card."), text("Ok.")])
    cid, first = begin(client, project_dir)
    client.app.state.runner.cancel(first)
    wait_run(client, cid, first)
    assert switch(client, cid, "spec").status_code == 200
    model.steps[:] = [on_card("d"), text("On its card."), text("Ok.")]
    run_id = say(client, cid, "a design first")
    wait_run(client, cid, run_id)
    reject(client, run_id, why)
    wait_run(client, cid, say(client, cid, "go on"))
    assert told(None, "design") in [one["content"] for one in model.calls[-1]]


def test_turned_down_after_a_later_message_the_answer_after_that_one_is_told(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, model = make_client(
        [on_card(), text("On its card."), gate.step(text("Something else.")), text("Ok.")]
    )
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    later = say(client, cid, "first something else")
    gate.wait_partial()
    reject(client, run_id)
    gate.release()
    wait_run(client, cid, later)
    wait_run(client, cid, say(client, cid, "now the plan"))
    said = [one["content"] for one in model.calls[-1]]
    assert said.index("Something else.") < said.index(told())


def test_an_older_plan_turned_down_beside_a_newer_one_is_not_said(
    make_client, wait_run, project_dir
):
    """Said after the newer plan, it would read as that one's."""
    client, model = make_client(
        [on_card(), text("One."), on_card("b"), text("Two."), text("Built."), text("Ok.")]
    )
    cid, older = begin(client, project_dir)
    wait_run(client, cid, older)
    newer = say(client, cid, "plan it another way")
    wait_run(client, cid, newer)
    reject(client, older)
    approved = client.post(f"/api/runs/{newer}/plan/approve", json={}, headers=OWN)
    assert approved.status_code in (200, 201), approved.text
    wait_run(client, cid, approved.json()["run_id"])
    assert "Two." in [one["content"] for one in model.calls[-1]]
    assert told() not in [one["content"] for one in model.calls[-1]]


@pytest.mark.parametrize("newer_first", [False, True])
def test_an_older_plan_turned_down_is_told_with_a_newer_turned_down_too(
    make_client, wait_run, project_dir, newer_first
):
    client, model = make_client(
        [on_card(), text("One."), on_card("b"), text("Two."), text("Hello."), text("Ok.")]
    )
    cid, older = begin(client, project_dir)
    wait_run(client, cid, older)
    newer = say(client, cid, "plan it another way")
    wait_run(client, cid, newer)
    for run_id, why in ((newer, "too long"), (older, WHY))[:: 1 if newer_first else -1]:
        reject(client, run_id, why)
    wait_run(client, cid, say(client, cid, "go on"))
    said = [one["content"] for one in model.calls[-1]]
    words = IN_THEIR_WORDS.format(why=json.dumps(WHY))
    earlier = TURNED_DOWN_TOO.format(what="plan", why=words)
    assert said.index("Two.") < said.index(earlier) < said.index(told("too long"))


def test_a_secret_in_it_is_masked_on_record(make_client, wait_run, project_dir):
    key = "sk-" + "a1B2" * 10
    client, _model = make_client([on_card(), text("On its card.")])
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    reject(client, run_id, f"use {key} for it")
    with client.app.state.session_factory() as session:
        plan = session.get_one(Run, run_id).plan
    assert key not in str(plan) and plan["why"].startswith("use ")


@WAYS
def test_a_clis_session_is_sent_it_with_the_next_message_once(chat, kind, native):  # noqa: F811
    run_id = leads_run(chat)
    with chat.db() as session:  # (as its agree_first leaves it; not every stand-in can call it)
        session.get_one(Run, run_id).plan = {
            **{"text": PLAN, "status": "proposed", "model_id": None, "strongest": False},
            "why": None,
        }
        session.commit()
    reject(chat.client, run_id)
    sent = json.dumps(told())[1:-1]
    chat("show me the plan again with that fixed")
    seen = chat.stand.record()["stdin"]
    assert chat.stand.resumed() and (sent in seen or told() in seen), seen
    chat("and the docs")
    assert WHY not in chat.stand.record()["stdin"]


def leads_run(chat):  # noqa: F811
    return chat.client.get(f"/api/conversations/{chat.cid}").json()["runs"][-1]["id"]
