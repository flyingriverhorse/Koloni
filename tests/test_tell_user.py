"""tell_user: the Orchestrator's words to the user while it works - in the chat at once and word for
word, never its report (`app.agent.tell_user`)."""

from datetime import timedelta

import pytest

from app.agent.questions_mixin import ANSWER_NOW
from app.agent.tell_user import SHOWN
from app.api import board
from app.db.models import now
from app.told.orchestrator import asked_in_words
from app.toolbox.tools_at_work import NOT_OPEN
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_claude_native import start as claude_start
from tests.test_parallel import until
from tests.test_spawn import call, spawn, step

BLUE = "> which colour\n\nIt is **blue**."


def tell(words, id="t1"):
    return call("tell_user", {"words": words}, id)


def begun(client, project_dir, words, **chat):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    if chat:
        client.patch(f"/api/conversations/{cid}", json=chat, headers=OWN)
    return cid, said_to(client, cid, words)


def said_to(client, cid, words):
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": words}, headers=OWN)
    return sent.json()["run"]["id"]


def told(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]


def test_it_is_in_the_chat_at_once_and_is_no_report(make_client, wait_run, project_dir):
    last = Gate()
    client, model = make_client([step(tell(BLUE), tell(" ", "t2")), last.step(text("All done."))])
    cid, run_id = begun(client, project_dir, "Build it. Which colour is it?")
    snap = until(client, cid, lambda s: told(s))
    assert snap["runs"][0]["status"] == "running"
    assert told(snap)[0] == BLUE
    last.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert told(snap)[-1] == "All done."
    rows = [c["status"] for c in snap["tool_calls"] if c["name"] == "tell_user"]
    assert rows == ["succeeded", "failed"] and not snap["questions"]
    # The model has it as its call, once: its next request ends on those calls' results.
    sent = model.calls[1]
    assert [tool_result(sent, one) for one in ("t1", "t2")] == [
        SHOWN,
        "error: missing required argument: words",
    ]
    assert not [m for m in sent if m["role"] == "assistant" and m["content"]]
    with client.app.state.session_factory() as session:
        runner = client.app.state.runner
        (lead,) = [a["id"] for a in snap["agents"]]
        between = [m["id"] for m in snap["messages"] if m["content"].startswith("> ")]
        assert runner.last_answer(session, run_id, lead, between).content == "All done."


def asked_in(client, cid):
    (row,) = [c for c in client.get("/api/board").json()["conversations"]]
    assert row["conversation_id"] == cid
    return row["asked"]


def test_the_board_has_its_question_till_the_user_writes(
    make_client, wait_run, project_dir, monkeypatch
):
    """What the bell and the chat list say of it in another chat (K398)."""
    asks = {"words": f"> how is it?\n\nOn time. **Which colour?** {'Say it. ' * 20}"}
    last = Gate()
    steps = [
        step(tell("Is it blue?"), call("tell_user", asks | {"question": True}, "t2")),
        last.step(text("All done.")),
        text("Red it is."),
    ]
    client, _model = make_client(steps)
    cid, run_id = begun(client, project_dir, "Build it")
    snap = until(client, cid, lambda s: len(told(s)) == 2)
    asked = asked_in(client, cid)  # (the work goes on meanwhile; a "?" alone is no question)
    assert asked["message_id"] == next(
        m["id"] for m in snap["messages"] if "On time" in m["content"]
    )
    assert asked["words"].startswith("On time. Which colour? Say it.")
    assert len(asked["words"]) <= 100 and asked["words"].endswith("…")
    last.release()
    wait_run(client, cid, run_id)
    assert asked_in(client, cid) == asked
    for away in (True, False):
        client.patch(f"/api/conversations/{cid}", json={"archived": away}, headers=OWN)
        assert asked_in(client, cid) == (None if away else asked)
    for days in (6, 8):  # (a week at most, as work cut short by a limit)
        monkeypatch.setattr(board, "now", lambda days=days: now() + timedelta(days=days))
        assert asked_in(client, cid) == (None if days == 8 else asked)
    monkeypatch.undo()
    wait_run(client, cid, said_to(client, cid, "red"))
    assert asked_in(client, cid) is None


def test_a_card_answered_after_it_answers_its_question(make_client, wait_run, project_dir):
    asks = call("tell_user", {"words": "Which colour?", "question": True}, "t1")
    card = call("ask_user", {"question": "Which colour?"}, "q1")
    client, _model = make_client([step(asks), step(card), text("Red it is.")])
    cid, run_id = begun(client, project_dir, "Build it")
    snap = until(client, cid, lambda s: s["questions"])
    assert asked_in(client, cid)
    url = f"/api/questions/{snap['questions'][0]['id']}/answer"
    assert client.post(url, json={"answer": "red"}, headers=OWN).status_code < 300
    wait_run(client, cid, run_id)
    assert asked_in(client, cid) is None


def test_a_sub_agent_is_not_offered_it_and_is_refused(make_client, wait_run, project_dir):
    client, model = make_client(
        [spawn("Reviewer", "look"), step(tell("hello")), text("Looked."), text("done")]
    )
    cid, run_id = begun(client, project_dir, "Have it looked at")
    snap = wait_run(client, cid, run_id)
    offered = [{t["function"]["name"] for t in tools or []} for tools in model.tool_args]
    assert "tell_user" in offered[0] and "tell_user" not in offered[1]
    assert tool_result(model.calls[2], "t1") == f"error: tell_user is not available: {NOT_OPEN}"
    assert "hello" not in told(snap)


def test_a_plan_turn_has_it_not_and_is_not_told_of_it(make_client, wait_run, project_dir):
    client, model = make_client([text("# A plan\n\n1. Do it")])
    cid, run_id = begun(client, project_dir, "plan it", plan_first=True)
    wait_run(client, cid, run_id)
    assert "tell_user" not in str(model.tool_args[0]) + model.calls[0][0]["content"]
    assert asked_in_words(False) in model.calls[0][0]["content"]


@pytest.mark.parametrize("words", [ANSWER_NOW, asked_in_words(True)])
def test_the_told_words_name_the_tool(words):
    assert "with tell_user" in words


def test_a_native_cli_tells_the_user_too(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _model = claude_app(
        [
            {"koloni": "tell_user", "args": {"words": "Which colour?", "question": True}},
            {"say": "All done."},
        ]
    )
    cid, run_id = claude_start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert told(snap) == ["Which colour?", "All done."] and not snap["questions"]
    assert asked_in(client, cid)["words"] == "Which colour?"
