"""A turn an agent takes to answer another's message: only a finished agent asked by one not
above it takes one since F640 (the owner, 15 Dec 2026) - one at work, waiting for its
sub-agents too, is handed the message at its next step. Moved from test_memory (its size).
"""

import json

from app.toolbox.tools import ASK_USER_SCHEMA
from tests.test_chat_flow import text
from tests.test_memory import FACT, remember, results
from tests.test_spawn import begin, call, step

# message_agent's words before F640, and now (`test_memory.without_memory`,
# `test_team_guide.before` put them back for their snapshots).
MESSAGE_WAS = (
    "Send a message to another agent of this turn and get its reply. It takes a turn in "
    "its own context while you wait; it remembers its own work, not yours, so say what "
    "it needs to know."
)
MESSAGE_NOW = (
    "Send a message to another agent of this turn. One that has finished takes a turn on it "
    "in its own context and replies while you wait; one at work is handed it at its next "
    "step and acts on it there with all its tools - it replies by messaging you, if it "
    "does. Its report comes to you by itself when it is done: asking it how far it is stops it "
    "and leaves its work half done. It remembers its own work, not yours, so say what it needs "
    "to know."
)
# What ask_user is for, now and before 0.2.1.
_SAID = ASK_USER_SCHEMA["function"]["description"]
ASKED = (
    _SAID[_SAID.index("Use it only where") :],
    "Use it when the request is ambiguous, when you need a decision only they can make, or before "
    "a step that is hard to undo. Do not ask what you can find out yourself with the other tools.",
)
ANSWERED_WAS = "it answers from what it knows and can read files; it changes nothing"


def test_an_agent_answering_may_look_things_up_and_keep_a_note(make_client, wait_run, project_dir):
    # (a finished agent asked by a sibling: an answer turn - one at work, waiting for its
    # sub-agents too, is handed a note at its next step since F640). Its note lands: it was
    # refused there until 0.2.1 - a note is seen on the Memory page and can be removed.
    client, model = make_client(
        {
            "Lead": [
                step(remember("a", about="greeting")),
                step(call("spawn_agent", {"role": "Coder", "task": "Fix it"}, "sp")),
                step(call("spawn_agent", {"role": "Reviewer", "task": "Look"}, "sp2")),
                text("done"),
            ],
            "Coder": [
                text("fixed"),
                step(
                    call("recall", {"query": "greeting"}, "rc"),
                    remember("b", text="the reviewer asked about the greeting", about="asked"),
                ),
                text("merhaba"),
            ],
            "Reviewer": [
                step(call("message_agent", {"to": "Coder", "message": "Spelled how?"}, "m")),
                text("looked"),
            ],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    first, in_answer = results(snap, "remember")
    assert first[0] == "succeeded"
    assert in_answer[0] == "succeeded", in_answer
    ((status, found),) = results(snap, "recall")
    assert status == "succeeded" and json.dumps(FACT) in found and "no source" in found
    told, answering = next(
        (request[0]["content"], tools)
        for request, tools in zip(model.calls, model.tool_args, strict=True)
        if "are answering one message" in request[0]["content"]
    )
    # (a finished agent's reply, never taken for its own state: what it may not do there)
    assert "You have finished your work" in told and "must send you on" in told
    assert {t["function"]["name"] for t in answering} == {
        "list_dir",
        "read_file",
        "search",
        "recall",
        "remember",
    }
    pid = client.get("/api/projects").json()[0]["id"]
    journal = client.get(f"/api/projects/{pid}/memory").json()["journal"]
    assert len(journal) == 2, journal
