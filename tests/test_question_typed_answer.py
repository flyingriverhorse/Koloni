"""While the Orchestrator's own question waits, the plain words the user sends to that chat and
topic answer it, as its card does (`conversations._as_answer`): sent now or not, the question closes
at once and the turn goes on. (Seen live, 4 of 4: "finalWord please." was sent as a message, and
five minutes later KOLONİ wrote that the user had not answered.) What an answer cannot carry goes as
a message, as before; so does a word whose question closed meanwhile."""

from types import SimpleNamespace

import pytest

from app.api import conversations
from app.db.models import Question
from tests.conftest import Gate, asks_user
from tests.keyed import OWN
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_question_to_orchestrator import asked, made, until
from tests.test_questions import answer, ask
from tests.test_spawn import begin, spawn

WORDS = "finalWord please."


def send(client, cid, content=WORDS, **more):
    return client.post(
        f"/api/conversations/{cid}/messages", json={"content": content, **more}, headers=OWN
    )


def snap_of(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def said(snap, words=WORDS):
    return [m for m in snap["messages"] if m["role"] == "user" and m["content"] == words]


def waiting(client, cid):
    return wait_status(client, cid, "waiting_approval")["questions"][0]["id"]


@pytest.mark.parametrize("more", [{"now": True}, {"now": False}, {"now": True, "pasted": []}])
def test_words_sent_while_the_question_waits_are_its_answer(
    make_client, wait_run, project_dir, more
):
    client, model = make_client([ask(options=["lastWord", "finalWord"]), text("finalWord it is.")])
    cid, run_id = begin(client, project_dir)
    waiting(client, cid)
    sent = send(client, cid, f"  {WORDS} ", **more)
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"] is None and sent.json()["queued_why"] is None
    assert sent.json()["run"]["id"] == run_id
    (question,) = snap_of(client, cid)["questions"]  # (on record as the request comes back)
    assert (question["status"], question["answer"]) == ("answered", WORDS)
    snap = wait_run(client, cid, run_id)
    assert model.calls[1][-1]["content"] == f"The user answered: {WORDS}"
    # Once in the chat - as the question's answer - and no turn of its own.
    assert not said(snap) and [r["status"] for r in snap["runs"]] == ["completed"]


@pytest.mark.parametrize(
    "more",
    [
        {"pasted": [[0, 9]]},
        {"new_topic": True},
        {"over_budget": True},
        {"typed": "finalWord"},
        {"attachments": True},
        {"content": "x" * 4001},
    ],
    ids=lambda more: next(iter(more)),
)
def test_what_an_answer_cannot_carry_goes_as_a_message(make_client, wait_run, project_dir, more):
    client, _ = make_client([ask(), text("ok"), text("read")])
    cid, run_id = begin(client, project_dir)
    question = waiting(client, cid)
    if "attachments" in more:
        added = client.post(
            f"/api/conversations/{cid}/attachments", params={"name": "a.txt"}, content=b"hi"
        )
        more = {"attachments": [added.json()["id"]]}
    sent = send(client, cid, **more)
    assert sent.status_code == 201, sent.text
    assert sent.json()["run"]["status"] == "queued"
    snap = snap_of(client, cid)
    assert len(said(snap, more.get("content", WORDS))) == 1
    assert snap["questions"][0]["status"] == "pending"
    if "attachments" in more:
        assert snap["attachments"][0]["message_id"] == sent.json()["message"]["id"]
    assert answer(client, question, "yes").status_code == 200
    wait_run(client, cid, sent.json()["run"]["id"])


@pytest.mark.parametrize("now", [True, False])
def test_words_whose_question_closes_as_they_come_are_a_message_never_lost(
    make_client, wait_run, project_dir, now
):
    client, model = make_client([ask(), text("read")])
    cid, run_id = begin(client, project_dir)
    waiting(client, cid)
    runner = client.app.state.runner
    original = runner.answer_question

    def answer_then_stop(question_id, words):
        delivered = original(question_id, words)
        runner.cancel(run_id)
        return delivered

    runner.answer_question = answer_then_stop
    sent = send(client, cid, now=now)
    assert sent.status_code == 201, sent.text
    assert sent.json()["message"]["content"] == WORDS
    assert sent.json()["run"]["id"] != run_id
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    assert len(said(snap)) == 1 and snap["questions"][0]["answer"] is None
    assert model.calls[-1][-1]["content"] == WORDS


def test_a_sub_agents_question_is_not_answered_by_a_word_to_the_orchestrator(
    make_client, wait_run, project_dir
):
    hold = Gate()
    holder: dict = {}
    scripts = {
        "Lead": [spawn("Reviewer"), hold.step(text("hm")), text("done"), text("more")],
        "Reviewer": [ask(), text("ok")],
    }
    client, _ = made(make_client, scripts, holder)
    cid, run_id = begin(client, project_dir)
    until(asked(holder))
    sent = send(client, cid)
    assert sent.json()["message"]["content"] == WORDS and holder["runner"]._to_lead
    assert snap_of(client, cid)["questions"] == []
    client.post(f"/api/runs/{run_id}/cancel")
    hold.release()
    wait_run(client, cid, run_id)


def test_the_question_asked_first_is_the_one_answered_and_only_one_still_waited_on(
    make_client, wait_run, project_dir
):
    client, _ = make_client([ask(), text("ok")])
    cid, run_id = begin(client, project_dir)
    first = waiting(client, cid)
    runner = client.app.state.runner
    with client.app.state.session_factory() as session:
        one = session.get_one(Question, first)
        more = Question(run_id=run_id, agent_id=one.agent_id, question="And?", options=[])
        session.add(more)
        session.commit()
        second = more.id
    topic = snap_of(client, cid)["runs"][0]["topic_id"]
    assert runner.question_here(cid, topic) == first
    assert runner.question_here(cid, "another") is None
    kept = runner._answers.pop(first)
    assert runner.question_here(cid, topic) is None  # (pending rows that nothing waits on)
    runner._answers[second] = SimpleNamespace(done=lambda: False)
    assert runner.question_here(cid, topic) == second
    del runner._answers[second]
    runner._answers[first] = kept
    assert send(client, cid).json()["message"] is None
    wait_run(client, cid, run_id)


def test_the_level_shown_holds_for_words_that_answer_and_the_budget_asks_nothing(
    make_client, wait_run, project_dir, monkeypatch
):
    client, _ = make_client([asks_user(), text("ok")])
    cid, run_id = begin(client, project_dir, mode="full_access")
    waiting(client, cid)
    assert send(client, cid, shown_level="full_auto").status_code == 409
    assert snap_of(client, cid)["questions"][0]["status"] == "pending"
    # (As the card's answer: it goes on with a turn at work, and starts none.)
    monkeypatch.setattr(conversations, "over_budget", lambda *_a, **_k: "over its budget")
    assert send(client, cid, shown_level="full_access").json()["message"] is None
    wait_run(client, cid, run_id)
