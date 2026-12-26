"""K43: a CLI may read a tool's description only once it reaches for the tool, so that a role the
user switched off stands open in the chat is said in the answer's own instructions."""

import json

import pytest

from app.agent.spawn_mixin import SpawnMixin
from app.db.models import Message, Run, ToolCall
from app.db.models import now as at_now
from app.toolbox.tools_at_work import ROLE_CLOSED_HERE, ROLE_OPEN_HERE
from tests.conftest import Gate
from tests.kept_helpers import spawn
from tests.test_agents_page import OWN, _translator_off
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_send_now import now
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


def test_a_role_named_in_a_message_sent_into_a_running_answer_is_open_in_it(
    make_client, wait_run, project_dir
):
    """K75: only an answer's first message counted. The order by time holds within one answer:
    named, closed, named again."""
    gates = [Gate(), Gate(), Gate()]
    shut = call("close_role", {"role": "Translator"}, "x")
    client, _model = make_client(
        {
            "Lead": [
                gates[0].step(step(spawn("Translator", id="s1"))),
                gates[1].step(step(shut)),
                step(spawn("Translator", id="s2")),
                gates[2].step(step(spawn("Translator", id="s3"))),
                text("done"),
            ],
            "Translator": [text("bonjour")],
            "Translator 2": [text("rebonjour")],
        }
    )
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content="make it French")
    for gate, words in zip(
        gates,
        ("ask the Translator", "do not use the Translator any more", "the Translator after all"),
        strict=True,
    ):
        gate.wait_partial()
        assert now(client, cid, words, pasted=[]).json()["run"]["id"] == run_id
        gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    ended = [(c["name"], c["status"]) for c in snap["tool_calls"]]
    assert ended == [
        ("spawn_agent", "succeeded"),
        ("close_role", "succeeded"),
        ("spawn_agent", "failed"),
        ("spawn_agent", "succeeded"),
    ], [(c["name"], (c["result"] or "")[:400]) for c in snap["tool_calls"]]


SAID = "ask the Translator"


@pytest.mark.parametrize(
    "row, opens",
    [
        ({"typed": SAID, "pasted": []}, True),
        ({"typed": SAID, "pasted": [[0, len(SAID)]]}, False),  # (a log they pasted)
        ({"typed": "", "pasted": []}, False),  # (the page's words around theirs)
        ({"typed": SAID}, False),  # (no marks: a decision's Change, an older page)
        ({}, False),
        ({"content": f"KOLONİ: {SAID}"}, False),
        ({"role": "agent"}, False),  # (an agent's report)
        ({"role": "trigger"}, False),
        ({"role": "koloni"}, False),
    ],
)
@pytest.mark.parametrize("woken", [False, True])
def test_only_what_the_user_surely_typed_into_a_running_answer_opens_a_role(
    make_client, wait_run, project_dir, row, opens, woken
):
    client, _model = make_client([text("one")])
    _translator_off(client)
    cid, first = begin(client, project_dir, content="hello")
    wait_run(client, cid, first)
    with client.app.state.session_factory() as session:
        run = first
        if woken:  # (an answer a report woke, made the user's by the word sent into it)
            made = Run(
                conversation_id=cid, status="completed", by_user=True, woken=True, woken_by=first
            )
            session.add(made)
            session.flush()
            run = made.id
        session.add(
            Message(
                **{"conversation_id": cid, "run_id": run, "role": "user", "content": SAID} | row
            )
        )
        session.commit()
        assert SpawnMixin._named(session, first) == ({"translator"} if opens else set())


@pytest.mark.parametrize("origin, closes", [("koloni", True), ("cli", False)])
def test_a_clis_own_tool_named_close_role_closes_nothing(
    make_client, wait_run, project_dir, origin, closes
):
    client, _model = make_client([text("one")])
    _translator_off(client)
    cid, run_id = begin(client, project_dir, content=SAID)
    snap = wait_run(client, cid, run_id)
    with client.app.state.session_factory() as session:
        session.add(
            ToolCall(
                run_id=run_id,
                agent_id=snap["agents"][0]["id"],
                message_id=snap["messages"][-1]["id"],
                seq=50,
                provider_call_id="x",
                name="close_role",
                arguments='{"role": "Translator"}',
                status="succeeded",
                origin=origin,
                ended_at=at_now(),
            )
        )
        session.commit()
        assert SpawnMixin._named(session, run_id) == (set() if closes else {"translator"})
