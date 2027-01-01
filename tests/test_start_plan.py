"""The user's yes in words to a plan that waits, with Plan first on (K313): the Orchestrator reads it
and calls start_plan, and KOLONİ does what the card's Approve does. Seen live: "Yes, but take the
double-click start out. Then go ahead." only made the plan anew, and "Go ahead." was told to press
Approve. Whether a message is a yes is the model's to judge; the limits are held here."""

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest

from app.agent import plan_document
from app.agent.merge import recover_interrupted
from app.agent.planning_mixin import (
    ANSWERED,
    CHANGED,
    ENDING,
    NEVER_BEGAN,
    NONE_WAITS,
    NOT_ASKED,
    NOT_SEEN,
    STARTED,
    STARTED_ALREADY,
    STARTED_BY,
    WORDS_MOST,
    PlanningMixin,
)
from app.db.models import Message, Run, now
from app.told.orchestrator import PLAN_GO, PLAN_TURN
from tests.conftest import Gate, scaled
from tests.fakes import ScriptedModel
from tests.test_agree_first import said_by
from tests.test_budget import over
from tests.test_chat_flow import text
from tests.test_loaded_first import listed  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import until_true
from tests.test_plain_chat_scenarios import OWN, say
from tests.test_plan_document import approve, documents, lines_of
from tests.test_plan_list import SIX, calling
from tests.test_plan_turned_down import reject, told
from tests.test_plan_waits import plans
from tests.test_session_resume import (
    EVERY,
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import begin, call, step
from tests.test_spec_and_plan import switch
from tests.test_team import team  # noqa: F401  (a fixture)

PLAN = "The shop exports.\n\n1. Add the export\n2. Start it by a double click\n3. Test it"
SMALLER = "The shop exports.\n\n1. Add the export\n2. Test it\n\n## Details\n\nexport.py"
YES = "Yes, but take the double-click start out. Then go ahead."


def start(**args):
    return step(call("start_plan", args, "s"))


def first_plan(make_client, wait_run, project_dir, *then, plan=PLAN):
    """A chat on Plan first whose plan waits on its card: what `then` answers comes after."""
    client, model = make_client({"Lead": [text(plan), *then]})
    cid, first = begin(client, project_dir, content="add an export", plan_first="plan")
    wait_run(client, cid, first)
    return client, model, cid, first


def held_writing(monkeypatch):
    """The plan's document, written and not told of till the second event is set."""
    writing, go = threading.Event(), threading.Event()
    real = plan_document.written

    def written(*args):
        done = real(*args)
        writing.set()
        assert go.wait(scaled(10))
        return done

    monkeypatch.setattr(plan_document, "written", written)
    return writing, go


def offered(model, at):
    return "start_plan" in {one["function"]["name"] for one in model.tool_args[at]}


def started(snap):
    return [one for one in snap["runs"] if not one["plan_turn"]]


def answered(client, wait_run, cid, words):
    """The user's next message, answered - and the work it started, if any."""
    wait_run(client, cid, say(client, cid, words))
    last = client.get(f"/api/conversations/{cid}").json()["runs"][-1]["id"]
    return wait_run(client, cid, last)


@pytest.mark.parametrize("args", [{}, {"plan": SMALLER}], ids=["a yes", "a yes with a change"])
def test_a_yes_in_words_does_what_the_button_does(make_client, wait_run, project_dir, caplog, args):
    write = step(call("write_file", {"path": "made.txt", "content": "x"}, "w"))
    then = [start(**args), text("It starts."), write, text("Exported.")]
    client, model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    snap = answered(client, wait_run, cid, YES)
    assert said_by(snap, "start_plan") == [("succeeded", STARTED)]
    (_old, yes, work), wanted = snap["runs"], args.get("plan", PLAN)
    old, kept, none = plans(client, cid)
    assert (old, none) == (None, None)  # (its plan is the answer's whose message approved it)
    assert (kept["status"], kept["text"], kept["proposed"]) == ("approved", wanted, PLAN)
    assert kept["of"] == first and yes["plan"]["status"] == "approved"
    asked = next(one for one in snap["messages"] if one["run_id"] == yes["id"])
    assert (kept["by_message"], asked["content"]) == (asked["id"], YES)
    assert yes["plan"]["changed"] is bool(args)  # (what the card shows open)
    # The work: a turn of its own, once that answer is over, that carries the plan and may write.
    assert work["status"] == "completed" and (project_dir / "made.txt").exists()
    assert (work["plan_turn"], work["by_user"]) == (False, False)
    with client.app.state.session_factory() as session:
        told = session.query(Message).filter_by(run_id=work["id"], role="user").one()
        assert told.content.endswith(wanted) and told.typed == "add an export"
    # Its document, its steps and KOLONİ's line, with the user's own words.
    ((name, document),) = documents(project_dir).items()
    assert name.startswith("plans/") and "1. Add the export" in document
    assert ("double click" in document) is not bool(args)
    line = STARTED_BY.format(words=f'"{YES}"', what="plan", changed=CHANGED if args else "")
    assert line in lines_of(snap)
    # Offered only to that answer, all through it: not to the first, which had no plan yet.
    assert [offered(model, at) for at in range(5)] == [False, True, True, False, False]
    assert PLAN_TURN in model.calls[1][0]["content"]
    # The plan carried on left none on the first answer: what waits is still read past it.
    assert "no continuation note" not in caplog.text and "of the turn before" not in caplog.text


@pytest.mark.parametrize("answer", [SMALLER, "Two days, I think."], ids=["a change", "a question"])
def test_without_a_yes_it_stays_as_it_was(make_client, wait_run, project_dir, answer):
    client, model, cid, first = first_plan(make_client, wait_run, project_dir, text(answer))
    snap = answered(client, wait_run, cid, "how long will it take?")
    assert started(snap) == [] and offered(model, 1)
    old, now = plans(client, cid)
    assert now["status"] == "proposed" and "by_message" not in now
    wanted = (None, PLAN, first) if answer != SMALLER else (old, SMALLER, None)
    assert (old, now["text"], now.get("of")) == wanted
    assert approve(client, snap["runs"][-1]["id"]) and documents(project_dir)


def test_a_plan_that_went_on_waiting_past_a_question_starts_too(make_client, wait_run, project_dir):
    then = [text("Two days."), start(), text("It starts."), text("Exported.")]
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    answered(client, wait_run, cid, "how long will it take?")
    snap = answered(client, wait_run, cid, "go ahead")
    assert len(started(snap)) == 1 and plans(client, cid)[2]["of"] == first


def test_a_yes_written_before_the_plan_was_on_its_card_starts_nothing(
    make_client, wait_run, project_dir
):
    gate = Gate()
    client, _model = make_client({"Lead": [gate.step(text(PLAN)), start(), text("Look first.")]})
    cid, first = begin(client, project_dir, content="add an export", plan_first="plan")
    gate.wait_partial()
    early = say(client, cid, "go ahead")
    sent = now()
    until_true(lambda: now() > sent, 5)  # (the plan's end is another tick of the clock)
    gate.release()
    wait_run(client, cid, first)
    snap = wait_run(client, cid, early)
    ((status, why),) = said_by(snap, "start_plan")
    assert status == "failed" and NOT_SEEN in why and started(snap) == []
    assert plans(client, cid)[-1]["status"] == "proposed" and documents(project_dir) == {}


def test_it_starts_once(make_client, wait_run, project_dir):
    twice = step(call("start_plan", {}, "a"), call("start_plan", {"plan": SMALLER}, "b"))
    then = [twice, start(), text("It starts."), text("Exported.")]
    client, _model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    snap = answered(client, wait_run, cid, "go ahead")
    done, *again = said_by(snap, "start_plan")
    assert done[0] == "succeeded" and len(again) == 2
    assert all(one == "failed" and STARTED_ALREADY in why for one, why in again)
    assert len(started(snap)) == 1 and len(documents(project_dir)) == 1


def test_with_no_plan_waiting_there_is_nothing_to_start(make_client, wait_run, project_dir):
    client, model = make_client({"Lead": [start(), text(PLAN)]})
    cid, first = begin(client, project_dir, content="add an export", plan_first="plan")
    snap = wait_run(client, cid, first)
    ((status, why),) = said_by(snap, "start_plan")
    assert status == "failed" and NONE_WAITS in why and not offered(model, 0)
    assert plans(client, cid)[0]["status"] == "proposed" and started(snap) == []


def test_rejected_on_the_card_meanwhile_the_click_stands(make_client, wait_run, project_dir):
    gate = Gate()
    then = [gate.step(start()), text("You turned it down.")]
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead")
    gate.wait_partial()
    no = client.post(f"/api/runs/{first}/plan/reject", json={}, headers=OWN)
    assert no.status_code == 200, no.text
    gate.release()
    snap = wait_run(client, cid, run_id)
    ((status, why),) = said_by(snap, "start_plan")
    assert status == "failed" and NONE_WAITS in why and started(snap) == []
    assert plans(client, cid)[0]["status"] == "rejected"


def test_a_click_as_the_document_is_written_wins_and_none_stays(
    make_client, wait_run, project_dir, monkeypatch
):
    """The one moment between the tool's look and its commit."""
    writing, go = held_writing(monkeypatch)
    then = [start(), text("You turned it down.")]
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead")
    assert writing.wait(scaled(10))
    # (Approve is held back as ever while a later answer is at work; Reject is not.)
    yes = client.post(f"/api/runs/{first}/plan/approve", json={}, headers=OWN)
    no = client.post(f"/api/runs/{first}/plan/reject", json={}, headers=OWN)
    go.set()
    assert (yes.status_code, no.status_code) == (409, 200)
    snap = wait_run(client, cid, run_id)
    ((status, why),) = said_by(snap, "start_plan")
    assert status == "failed" and NONE_WAITS in why
    assert started(snap) == [] and documents(project_dir) == {}


def test_after_the_word_the_card_has_nothing_to_decide(
    make_client, wait_run, project_dir, monkeypatch
):
    gate, sent = Gate(), []
    then = [start(), gate.step(text("It starts.")), text("Exported.")]
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    bus = client.app.state.bus
    real = bus.emit

    def emit(cid, run_id, kind, payload):
        sent.append((run_id, kind, payload.get("plan")))
        return real(cid, run_id, kind, payload)

    monkeypatch.setattr(bus, "emit", emit)
    run_id = say(client, cid, "go ahead")
    gate.wait_partial()
    for one in (first, run_id):
        for decided in ("approve", "reject"):
            late = client.post(f"/api/runs/{one}/plan/{decided}", json={}, headers=OWN)
            assert late.status_code == 409, (one == first, decided)
    # (An open page is told of both: else the old card stays on it, "not decided".)
    assert (first, "run.updated", None) in sent
    gate.release()
    wait_run(client, cid, run_id)
    assert len(client.get(f"/api/conversations/{cid}").json()["runs"]) == 3


@pytest.mark.parametrize("how", ["its own", "everything", "by KOLONİ"])
def test_that_answer_stopped_the_work_it_started_does_not_begin(
    make_client, wait_run, project_dir, how
):
    gate = Gate()
    then = [start(), gate.step(text("It starts.")), start(), text("ok"), text("Exported.")]
    client, model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead?")
    gate.wait_partial()
    if how == "by KOLONİ":
        client.portal.call(client.app.state.runner.cancel, run_id)
    else:
        url = f"/api/runs/{run_id}/cancel" if how == "its own" else "/api/hold"
        assert client.post(url, headers=OWN).status_code in (200, 202)
    wait_run(client, cid, run_id)
    (work,) = started(client.get(f"/api/conversations/{cid}").json())
    assert (work["status"], work["started_at"]) == ("cancelled", None)
    waits_again(client, wait_run, cid, model, work["id"])


def waits_again(client, wait_run, cid, model, work):
    """The plan of `work`, which never began, is on its card as it was: a yes starts it, and so
    would the button."""
    assert [plan for plan in plans(client, cid)[:-1] if plan] == []
    plan = plans(client, cid)[-1]
    assert (plan["text"], plan["status"], "changed" in plan) == (PLAN, "proposed", False)
    (row,) = client.get("/api/board").json()["conversations"]
    assert (row["turn"]["id"], row["turn"]["plan_waits"]) == (work, True)
    at = len(model.calls)
    snap = answered(client, wait_run, cid, "ok, now go ahead")
    # Told once, before their word, that what start_plan said there did not come to be - and in
    # each later step in the same place, its plan gone from that work.
    first, *later = [[one["content"] for one in sent] for sent in model.calls[at:]]
    its = first.index(NEVER_BEGAN)
    assert any(one.startswith("ok, now go ahead") for one in first[its:])
    assert all(one[1 : its + 1] == first[1 : its + 1] for one in later)
    assert [one.count(NEVER_BEGAN) for one in (first, *later)] == [1, 1, 1]
    assert offered(model, at) and said_by(snap, "start_plan")[-1] == ("succeeded", STARTED)
    assert snap["runs"][-1]["status"] == "completed" and plans(client, cid)[-2]["text"] == PLAN


def test_the_work_taken_out_of_the_queue_leaves_the_plan_waiting(
    make_client, wait_run, project_dir
):
    """The Stop KOLONİ's line speaks of may be pressed on the work, before that answer ends."""
    gate = Gate()
    then = [start(plan=SMALLER), gate.step(text("It starts.")), start(), text("ok"), text("Done.")]
    client, model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead?")
    gate.wait_partial()
    (work,) = started(client.get(f"/api/conversations/{cid}").json())
    assert client.post(f"/api/runs/{work['id']}/cancel", headers=OWN).status_code == 202
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][1]["status"] == "completed"
    waits_again(client, wait_run, cid, model, work["id"])


def test_the_button_starts_the_plan_a_stop_put_back(make_client, wait_run, project_dir):
    gate = Gate()
    then = [start(), gate.step(text("It starts.")), text("Done.")]
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead?")
    gate.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    wait_run(client, cid, run_id)
    (work,) = started(client.get(f"/api/conversations/{cid}").json())
    again = client.post(f"/api/runs/{work['id']}/plan/approve", json={}, headers=OWN)
    assert again.status_code == 200, again.text
    assert wait_run(client, cid, again.json()["run_id"])["runs"][-1]["status"] == "completed"
    assert plans(client, cid)[2]["of"] == first


def test_turned_down_after_a_stop_put_it_back_that_is_told_too(make_client, wait_run, project_dir):
    gate = Gate()
    then = [start(), gate.step(text("It starts.")), text("Ok.")]
    client, model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead?")
    gate.wait_partial()
    client.post(f"/api/runs/{run_id}/cancel", headers=OWN)
    wait_run(client, cid, run_id)
    (work,) = started(client.get(f"/api/conversations/{cid}").json())
    reject(client, work["id"])
    wait_run(client, cid, say(client, cid, "what now?"))
    said = [one["content"] for one in model.calls[-1]]
    assert said.index(told()) == said.index(NEVER_BEGAN) + 1


def test_a_restart_before_that_answer_ends_leaves_the_plan_waiting(
    make_client, wait_run, project_dir
):
    gate = Gate()
    then = [start(), gate.step(text("It starts."))]
    client, _model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    run_id = say(client, cid, "go ahead")
    gate.wait_partial()
    recover_interrupted(client.app.state.session_factory)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert [run["status"] for run in snap["runs"][1:]] == ["interrupted", "interrupted"]
    assert [(plan or {}).get("status") for plan in plans(client, cid)] == [None, None, "proposed"]
    gate.release()
    wait_run(client, cid, run_id)


def test_work_that_began_and_was_stopped_keeps_its_approval(make_client, wait_run, project_dir):
    gate = Gate()
    then = [start(), text("It starts."), gate.step(text("At it."))]
    client, model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    wait_run(client, cid, say(client, cid, "go ahead"))
    gate.wait_partial()
    (work,) = started(client.get(f"/api/conversations/{cid}").json())
    client.post(f"/api/runs/{work['id']}/cancel", headers=OWN)
    wait_run(client, cid, work["id"])
    assert [(plan or {}).get("status") for plan in plans(client, cid)] == [None, "approved", None]
    model.steps[:] = [text("Ok.")]
    wait_run(client, cid, say(client, cid, "what now?"))
    assert NEVER_BEGAN not in str(model.calls[-1])


def test_the_line_shows_the_answer_to_what_it_asked_first(make_client, wait_run, project_dir):
    """Their message was no yes: the answer was. A long one says that it was cut."""
    ask = step(call("ask_user", {"question": "Shall I start?", "options": ["Yes", "No"]}, "q"))
    then = [ask, start(), text("It starts."), text("Exported.")]
    client, _model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    why = "why is there a step 3? " * 20
    run_id = say(client, cid, why)

    def asked():
        return client.get(f"/api/conversations/{cid}").json()["questions"]

    until_true(lambda: bool(asked()), 10)
    url = f"/api/questions/{asked()[0]['id']}/answer"
    assert client.post(url, json={"answer": "Yes"}, headers=OWN).status_code == 200
    wait_run(client, cid, run_id)
    work = client.get(f"/api/conversations/{cid}").json()["runs"][-1]["id"]
    snap = wait_run(client, cid, work)
    cut = f'"{why[:WORDS_MOST]}…"'
    words = ANSWERED.format(words=cut, answer='"Yes"', question='"Shall I start?"')
    assert STARTED_BY.format(words=words, what="plan", changed="") in lines_of(snap)


def test_that_answer_failed_its_work_begins_all_the_same(make_client, wait_run, project_dir):
    """The yes was given."""
    then = [start(), RuntimeError("broken"), text("Exported.")]
    client, _model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    snap = answered(client, wait_run, cid, "go ahead")
    assert [one["status"] for one in snap["runs"][1:]] == ["failed", "completed"]


@pytest.mark.parametrize("cut", [True, False], ids=["the call is cut", "the call comes back"])
def test_stopped_as_the_document_is_written_nothing_starts_and_none_stays(
    make_client, wait_run, project_dir, monkeypatch, cut
):
    """`cut` False: a CLI's call is no part of the turn's own task, so a Stop leaves it at work."""
    writing, go = held_writing(monkeypatch)
    then = [start(), text("never")]
    client, _model, cid, _first = first_plan(make_client, wait_run, project_dir, *then)
    runner = client.app.state.runner
    if not cut:
        real, calls = runner._start_plan, []

        async def apart(ctx, args):
            calls.append(asyncio.ensure_future(real(ctx, args)))
            return await asyncio.shield(calls[0])

        monkeypatch.setattr(runner, "_start_plan", apart)
    run_id = say(client, cid, "go ahead")
    assert writing.wait(scaled(10))
    assert client.post(f"/api/runs/{run_id}/cancel", headers=OWN).status_code == 202
    if not cut:  # (the turn ends without it)
        wait_run(client, cid, run_id)
    go.set()
    if not cut:
        until_true(lambda: calls[0].done(), 10)
        assert ENDING in str(calls[0].exception())
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][-1]["status"] == "cancelled" and started(snap) == []
    until_true(lambda: documents(project_dir) == {}, 10)
    # (the plan waits on: on its own card, or on this answer's)
    assert "proposed" in [plan["status"] for plan in plans(client, cid) if plan]


def test_over_the_budget_the_card_asks_so_it_starts_nothing(make_client, wait_run, project_dir):
    lead = [text(PLAN, 1, 1), start(), text("Press Approve.", 1, 1), text("done", 1, 1)]
    client, _pid, cid, _run = over(make_client, wait_run, project_dir, lead)
    assert switch(client, cid, "plan").status_code == 200
    for words in ("add an export", "go ahead"):
        sent = {"content": words, "over_budget": True}  # (their word for this message alone)
        posted = client.post(f"/api/conversations/{cid}/messages", json=sent, headers=OWN)
        snap = wait_run(client, cid, posted.json()["run"]["id"])
    ((status, why),) = said_by(snap, "start_plan")
    assert status == "failed" and "month's budget" in why and "Approve on its card" in why
    assert plans(client, cid)[-1]["status"] == "proposed" and len(snap["runs"]) == 3
    refused = client.post(f"/api/runs/{snap['runs'][-1]['id']}/plan/approve", json={}, headers=OWN)
    assert refused.status_code == 409


@pytest.mark.parametrize(
    ("turn", "its"),
    [
        ({"by_user": True, "plan_turn": True}, True),
        ({"plan_turn": True}, False),
        ({"by_user": True}, False),
        ({"by_user": True, "plan_turn": True, "woken": True}, False),
        ({"by_user": True, "plan_turn": True, "users_click": True}, False),
        ({"by_user": True, "plan_turn": True, "task_id": "t"}, False),
        ({"by_user": True, "plan_turn": True, "unattended": True}, False),
    ],
    ids=lambda one: " ".join(one) if isinstance(one, dict) else "",
)
def test_only_an_answer_to_the_users_own_message_may(make_client, wait_run, project_dir, turn, its):
    """Whatever it was offered - and never a sub-agent, an answer to one or a discussion."""
    client, _model, cid, first = first_plan(make_client, wait_run, project_dir)
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        topic = session.get_one(Run, first).topic_id
        run = Run(conversation_id=cid, topic_id=topic, status="completed", **turn)
        session.add(run)
        session.commit()
        lead = {"run_id": run.id, "cid": cid, "root": "/p", "answering": False, "discussion": None}
        ctx = SimpleNamespace(**lead, depth=0)
        assert runner._start_open(ctx) is its
        others = [{"depth": 1}, {"depth": 0, "answering": True}, {"depth": 0, "discussion": "d"}]
        for other in others:
            assert runner._start_open(SimpleNamespace(**{**lead, **other})) is False
        if not its:
            tool = runner._start_plan(ctx, {})
            with pytest.raises(Exception, match=NOT_ASKED.format(tool="start_plan")[:40]):
                tool.send(None)


@EVERY
@pytest.mark.parametrize("native", [True, False])
def test_whatever_cli_plans_it_can_start_the_plan(
    chat,  # noqa: F811
    listed,  # noqa: F811
    kind,
    native,  # noqa: F811
    wait_run,
):
    if (kind, native) == ("codex", True):
        pytest.skip("it plans a step at a time, as an API model does: the test below")
    assert switch(chat.client, chat.cid, "plan").status_code == 200
    chat.stand.plan([{"say": SIX}])
    chat("do six things")
    calls = (kind, native) != ("claude", True)  # (that stand-in makes no call to KOLONİ's server)
    chat.stand.plan([*([calling(kind, "start_plan")] if calls else []), {"say": "It starts."}])
    del listed[:]
    snap = chat("go ahead") if not calls else None
    if snap is None:
        run_id = say(chat.client, chat.cid, "go ahead")
        snap = wait_run(chat.client, chat.cid, run_id, 30.0)
        assert said_by(snap, "start_plan") == [("succeeded", STARTED)]
        work = snap["runs"][-1]["id"]
        assert work != run_id
        snap = wait_run(chat.client, chat.cid, work, 30.0)
        assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    given = [{one["function"]["name"] for one in tools} for _answer, tools in listed]
    assert given and "start_plan" in given[0]


def test_codex_native_which_plans_a_step_at_a_time_is_offered_it(
    team,  # noqa: F811
    wait_run,
    project_dir,  # noqa: F811
):
    client, _default, _fast = team([])
    codex = team.providers["Codex"]["id"]
    talker = ScriptedModel([text(PLAN), start(), text("It starts.")], model_id="codex-talk")
    team.stubs["Codex"].talker = lambda: talker
    cid, first = begin(client, project_dir, "full_auto", plan_first=True, provider_id=codex)
    wait_run(client, cid, first)
    snap = wait_run(client, cid, say(client, cid, "go ahead"))
    assert said_by(snap, "start_plan") == [("succeeded", STARTED)], offered(talker, 1)


@EVERY
@pytest.mark.parametrize("native", [True, False])
def test_the_answer_after_work_that_never_began_is_told_so_and_can_start_it(
    chat,  # noqa: F811
    listed,  # noqa: F811
    kind,
    native,  # noqa: F811
    wait_run,
    monkeypatch,
):
    if (kind, native) == ("codex", True):
        pytest.skip("it plans a step at a time, as an API model does: the tests above")
    real = PlanningMixin._start_plan

    async def let_go(self, ctx, args):
        """Its work is taken out of the queue before that answer ends."""
        said = await real(self, ctx, args)
        with self._factory() as session:
            work = session.query(Run).filter_by(users_click=True, status="queued").one()
            work.status = "cancelled"
            session.commit()
        return said

    monkeypatch.setattr(PlanningMixin, "_start_plan", let_go)
    assert switch(chat.client, chat.cid, "plan").status_code == 200
    chat.stand.plan([{"say": SIX}])
    chat("do six things")
    way = "claude-native" if (kind, native) == ("claude", True) else kind  # (its own stand-in)
    chat.stand.plan([calling(way, "start_plan"), {"say": "It starts."}])
    run_id = say(chat.client, chat.cid, "ok, start")
    snap = wait_run(chat.client, chat.cid, run_id, 30.0)
    assert said_by(snap, "start_plan") == [("succeeded", STARTED)]
    assert plans(chat.client, chat.cid)[-1]["status"] == "proposed"
    chat.stand.plan([calling(way, "start_plan"), {"say": "It starts."}])
    del listed[:]
    words = "I take the stop back, start now"
    snap = wait_run(chat.client, chat.cid, say(chat.client, chat.cid, words), 30.0)
    assert said_by(snap, "start_plan")[-1] == ("succeeded", STARTED)
    # Its session goes on, sent what is new alone: that fact, then their word - and nothing of the
    # message the work would have begun with.
    sent = chat.stand.record()["stdin"]
    assert chat.stand.resumed() and PLAN_GO not in sent
    assert sent.count(NEVER_BEGAN) == 1 and sent.index(NEVER_BEGAN) < sent.index(words)
    given = {one["name"]: one for one in json.loads(listed[0][0])["tools"]}
    assert "start_plan" in given
    assert ("_meta" in given["start_plan"]) is (kind == "claude")  # (loaded from the start)
