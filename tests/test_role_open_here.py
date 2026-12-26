"""K43: a CLI may read a tool's description only once it reaches for the tool, so that a role the
user switched off stands open in the chat is said in the answer's own instructions."""

import json

import pytest

from app.toolbox.tools_at_work import ROLE_CLOSED_HERE, ROLE_OPEN_HERE
from tests.test_agents_page import OWN, _translator_off
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_session_agent import (
    session_app,  # noqa: F401  (a fixture)
    start,
)
from tests.test_spawn import begin, call, step

OPEN = ROLE_OPEN_HERE.format(role="Translator")


@pytest.mark.parametrize("mode", ["native", "session"])
def test_an_answer_is_told_the_role_that_is_open_there_until_it_is_closed(
    request, wait_run, project_dir, tmp_path, mode
):
    app = request.getfixturevalue("claude_app" if mode == "native" else "session_app")
    client, provider, _ = app([{"say": "ok"}])
    _translator_off(client)
    plan = tmp_path / "plan.json"
    call = {"koloni" if mode == "native" else "call": "close_role", "args": {"role": "Translator"}}
    cid = None
    told = []
    for words, script in (
        ("fix the greeting", [{"say": "ok"}]),
        ("ask the Translator", [{"say": "ok"}]),
        ("do not use the Translator any more", [call, {"say": "ok"}]),
        ("go on", [{"say": "ok"}]),
    ):
        kept = json.loads(plan.read_text(encoding="utf-8")) | {"script": script}
        plan.write_text(json.dumps(kept), encoding="utf-8")
        if cid is None:
            cid, run_id = start(client, project_dir, provider, content=words)
        else:
            said = {"content": words}
            sent = client.post(f"/api/conversations/{cid}/messages", json=said, headers=OWN)
            run_id = sent.json()["run"]["id"]
        snap = wait_run(client, cid, run_id)
        assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
        told.append(OPEN in json.dumps(app.record()))
    closings = [c["status"] for c in snap["tool_calls"] if c["name"] == "close_role"]
    assert closings == ["succeeded"]
    assert told == [False, True, True, False]


@pytest.mark.parametrize(
    "words, kept",
    [
        ("do not use the Translator any more", False),
        ("do not use it any more", False),
        ("in this project never use the Translator", True),
    ],
)
def test_words_that_close_a_role_in_a_chat_are_no_wish_of_the_project_unless_it_judges_so(
    make_client, wait_run, project_dir, words, kept
):
    """Seen live, 26 Dec 2026: kept for the project too, so other chats were told not to use it."""
    wish = {"line": words, "quote": words, "standing": True, "scope": "project"}
    calls = [
        step(call("close_role", {"role": "Translator"}, "x")),
        *(step(call("suggest_preference", wish, f"p{n}")) for n in range(2 if kept else 1)),
        text("closed"),
    ]
    client, _model = make_client({"Lead": [text("ok"), *calls]})
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content="ask the Translator")
    snap = wait_run(client, cid, run_id)
    sent = client.post(f"/api/conversations/{cid}/messages", json={"content": words}, headers=OWN)
    snap = wait_run(client, cid, sent.json()["run"]["id"])
    wishes = [c for c in snap["tool_calls"] if c["name"] == "suggest_preference"]
    assert ROLE_CLOSED_HERE in wishes[0]["result"]
    pid = snap["conversation"]["project_id"]
    read = client.get(f"/api/projects/{pid}/memory").json()["from_words"]
    assert [one["text"] for one in read] == ([words] if kept else []), wishes


ENGLISH = "From now on always answer in English."


@pytest.mark.parametrize(
    "words, quote, closes",
    [
        ("From now on always have the Translator check the page.", None, False),
        ("Always say on the page who the translator of the book is.", None, False),
        (f"Do not use the Translator any more. {ENGLISH}", ENGLISH, False),
        (f"Do not use the Translator any more. {ENGLISH}", ENGLISH, True),
    ],
)
def test_an_ordinary_wish_is_kept_though_the_message_names_a_role_that_is_off(
    make_client, wait_run, project_dir, words, quote, closes
):
    quote = quote or words
    wish = {"line": quote, "quote": quote, "standing": True, "scope": "project"}
    calls = [step(call("suggest_preference", wish, f"p{n}")) for n in range(2 if closes else 1)]
    if closes:
        calls.insert(0, step(call("close_role", {"role": "Translator"}, "x")))
    client, _model = make_client({"Lead": [*calls, text("ok")]})
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content=words)
    snap = wait_run(client, cid, run_id)
    ended = [c["status"] for c in snap["tool_calls"] if c["name"] == "suggest_preference"]
    assert ended == (["failed", "succeeded"] if closes else ["succeeded"]), snap["tool_calls"]
    pid = snap["conversation"]["project_id"]
    read = client.get(f"/api/projects/{pid}/memory").json()["from_words"]
    assert [one["text"] for one in read] == [quote]
