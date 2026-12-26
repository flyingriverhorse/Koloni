"""What /candidates or /evolve asks reaches the Orchestrator as words of its answer, not only on
spawn_agent. Live (26 Dec 2026): Claude Code loads KOLONİ's tools late, so haiku saw spawn_agent's
name alone, opened none and did the work itself, 2 of 2; with the words after the message it
opened two."""

import json

from tests.conftest import Gate, set_settings
from tests.test_candidates_chat import offered
from tests.test_candidates_chat_bridge import sent
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import OWN, back, coder, opened, repository, send, spawns
from tests.test_chat_candidates import chat as in_git
from tests.test_chat_flow import text
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_session_resume import (
    chat,  # noqa: F401  (a fixture)
    native,  # noqa: F401  (a fixture)
    users_home,  # noqa: F401  (a fixture)
)
from tests.test_spawn import role_id, step
from tests.test_spec_and_plan import WAYS
from tests.test_take_in_scenarios import needs_git

pytestmark = needs_git
ASKED = "the user asked for /candidates in this message"
AT_WORK = "the user's candidates are at work (Coder, Coder 2)"
NEXT = "the user's /evolve waits for your word after round 1 of 3"


def lead(model) -> list[list[dict]]:
    """What the Orchestrator was sent, by its step."""
    return [sent for sent in model.calls if "Your name here is" not in str(sent[0]["content"])]


def words(messages, start="/") -> str:
    """The user's command as the Orchestrator was sent it."""
    (one,) = [m["content"] for m in messages if m["role"] == "user" and m["content"][:1] == start]
    return one


def test_it_stands_after_the_users_words_and_changes_as_they_are_opened(
    make_client, wait_run, project_dir
):
    gates = [Gate(), Gate()]
    client, model = make_client(
        {
            "Lead": [opened(2), text("at work"), text("one back"), text("both back"), text("hi")],
            "Coder": coder(5, gates[0]),
            "Coder 2": coder(12, gates[1]),
        }
    )
    cid = in_git(client, project_dir)
    run_id = send(client, cid, most=2)
    wait_run(client, cid, run_id, 30)
    first, then = lead(model)[:2]
    assert words(first).startswith("/candidates make a.py long\n\n(KOLONİ, for this answer only: ")
    assert ASKED in words(first) and "open 2 (the user's number)" in words(first)
    assert AT_WORK in words(then) and ASKED not in words(then)
    # Said in one place: neither on spawn_agent nor in its instructions, and not in the user's chat.
    assert not any(ASKED in one or AT_WORK in one for _props, one in offered(model))
    assert not any(ASKED in one[0]["content"] for one in (first, then))
    (mine,) = [
        one["content"]
        for one in client.get(f"/api/conversations/{cid}").json()["messages"]
        if one["role"] == "user"
    ]
    assert mine == "/candidates make a.py long"
    for at, gate in enumerate(gates, 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    # Over: the next message has none of it, nor does the old one.
    wait_run(client, cid, sent(client, cid, "thanks"), 30)
    assert "for this answer only" not in str(lead(model)[-1])


def test_an_answer_a_report_woke_is_told_of_the_next_round(make_client, wait_run, project_dir):
    gates = [Gate() for _ in range(4)]
    client, model = make_client(
        {
            "Lead": [
                opened(2),
                *(text("at work"), text("one back")),
                step(*spawns(2, 2, round_why="longer")),
                *(text("round 2 at work"), text("one back"), text("done")),
            ],
            "Coder": coder(5, gates[0]) + coder(20, gates[2]),
            "Coder 2": coder(12, gates[1]) + coder(30, gates[3]),
        }
    )
    cid = in_git(client, project_dir)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates[:2], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    steps = lead(model)
    told = [at for at, one in enumerate(steps) if NEXT in one[0]["content"]]
    assert told, [one[0]["content"][-400:] for one in steps]  # (nobody wrote: its instructions)
    assert not any("for this answer only" in words(one) for one in (steps[at] for at in told))
    properties, description = offered(model)[told[0]]
    assert "round_why" in properties and NEXT not in description
    for at, gate in enumerate(gates[2:], 3):
        gate.wait_partial()
        back(client, cid, gate, at)


def test_a_cli_orchestrator_is_told_of_the_next_round_too(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    gates = [Gate(), Gate()]
    spawn = {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "write a.py"}}
    client, provider, _default = native_app(
        [spawn, spawn, {"say": "at work"}],
        default_steps={"Coder": coder(5, gates[0]), "Coder 2": coder(12, gates[1])},
    )
    local = next(one for one in client.get("/api/providers").json() if one["name"] != "Codex")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid = in_git(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=OWN)
    set_settings(client, evolve_rounds=3)
    wait_run(client, cid, send(client, cid, "evolve", 2), 60)
    for at, gate in enumerate(gates, 1):
        native_app.rescript([{"say": f"{at} back"}])
        gate.wait_partial()
        back(client, cid, gate, at)
    assert native_app.record()["stdin"].count(json.dumps(NEXT)[1:-1]) == 1


def test_with_plan_first_on_it_asks_for_plans(make_client, wait_run, project_dir):
    client, model = make_client({"Lead": [text("a plan")]})
    cid = in_git(client, project_dir, measure=None)
    on = client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    assert on.status_code == 200, on.text
    wait_run(client, cid, send(client, cid, most=2), 30)
    assert "each reads the project and answers with its own plan" in words(lead(model)[0])


@WAYS
def test_every_cli_is_told_with_the_message(chat, kind, native, project_dir, wait_run):  # noqa: F811
    repository(project_dir)
    wish = {"kind": "candidates", "most": 2}
    posted = chat.client.post(
        f"/api/conversations/{chat.cid}/messages",
        json={"content": "/candidates tidy it", "candidates": wish},
        headers=OWN,
    )
    assert posted.status_code == 201, posted.text
    wait_run(chat.client, chat.cid, posted.json()["run"]["id"], 30.0)
    saw = chat.stand.record()["stdin"]
    assert saw.count(json.dumps(ASKED)[1:-1]) == 1, saw[-2000:]
    after = saw.split("/candidates tidy it", 1)[1]  # (in the message itself, not before it)
    assert after.startswith(json.dumps("\n\n(KOLONİ, for this answer", ensure_ascii=False)[1:-1])
    chat("and the docs")  # (its session goes on: what is new has no wish)
    assert ASKED not in chat.stand.record()["stdin"]
