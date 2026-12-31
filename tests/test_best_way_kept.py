"""What a chat's /best found out stays in the project's memory (0.2.3): the
Orchestrator is asked once, with the last order, for one sentence of its own."""

import json

from app import memory as kept
from app.agent import best_way
from app.db.models import Message, Project
from app.told.best_way import KEEP, KEEP_IF_OVER
from tests.conftest import Gate, set_settings
from tests.test_best_way import (
    OWN,
    back,
    chat,
    coder,
    lead_saw,
    measured,
    said,
    send,
    spawns,
    three,
)
from tests.test_best_way_facts import PLAIN, round_of
from tests.test_chat_flow import text
from tests.test_learned import memory, remember
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import role_id, step
from tests.test_take_in_scenarios import needs_git
from tests.test_wake_scenarios import settled
from tests.test_way_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)

pytestmark = needs_git
SAID = "a.py's length: three were tried; Coder 2's 30 characters came out first."
ASKED = "keep what came out for the next chats: call remember once with one short sentence"


def keeps(id="k", said=SAID, about="length of a.py", kind="tried"):
    return step(remember(id, said, about, kind=kind))


def test_the_sentence_is_asked_for_once_and_stands_as_it_was_said(
    make_client, wait_run, project_dir
):
    also = keeps("w", "a.py holds one line.", "a.py", "works")
    client, model, cid, _run = three(
        make_client, wait_run, project_dir, [also, keeps(), text("kept"), text("a later chat")]
    )
    saw = lead_saw(model)
    assert saw.count(f"{KEEP_IF_OVER} {ASKED}") == 1
    assert not any(ASKED in line for line in said(client, cid))  # (the user is not told of it)
    pid = client.get("/api/projects").json()[0]["id"]
    works, note = sorted(memory(client, pid)["journal"], key=lambda one: one["kind"], reverse=True)
    assert (works["kind"], note["kind"], note["text"]) == ("works", "tried", SAID)
    # the next chat is given the sentence as any other
    with client.app.state.session_factory() as session:
        given, _ids = kept.briefing(session, session.get_one(Project, pid), "x", lead=True)
        # A line kept before 0.2.5 has the ways under its sentence on record: it opens as any.
        line = next(one for one in session.query(Message) if note["id"] in str(one.blocks))
        assert line.blocks == {"memory": [note["id"]]}
        line.blocks = {**line.blocks, "ways": [{"round": 1, "name": "Coder", "score": 78}]}
        session.commit()
    assert SAID in given
    assert "ways" not in str([one.keys() for one in memory(client, pid)["journal"]])
    assert client.get(f"/api/conversations/{cid}").status_code == 200


def test_a_cli_orchestrator_is_asked_too(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    gates = [Gate(), Gate()]
    spawn = {"koloni": "spawn_agent", "args": {"role": "Coder", "task": "write a.py"}}
    client, provider, _default = native_app(
        [spawn, spawn, {"say": "at work"}],
        default_steps={"Coder": coder(5, gates[0]), "Coder 2": coder(30, gates[1])},
    )
    local = next(one for one in client.get("/api/providers").json() if one["name"] != "Codex")
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": local["id"]})
    cid = chat(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=OWN)
    wait_run(client, cid, send(client, cid, most=2), 60)
    native_app.rescript([{"say": "one back"}])
    gates[0].wait_partial()
    back(client, cid, gates[0], 1)
    args = {"text": SAID, "about": "length of a.py", "kind": "tried"}
    native_app.rescript([{"koloni": "remember", "args": args}, {"say": "kept"}])
    gates[1].wait_partial()
    back(client, cid, gates[1], 2)
    assert json.dumps(ASKED)[1:-1] in native_app.record()["stdin"]
    pid = client.get("/api/projects").json()[0]["id"]
    (note,) = memory(client, pid)["journal"]
    assert note["text"] == SAID


def test_a_cli_candidate_has_no_remember_either_and_is_told_so(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    args = {"text": SAID, "about": "length of a.py", "kind": "tried"}
    client, provider, _default = native_app(
        [{"koloni": "remember", "args": args}, {"say": "What I learned: none."}],
        default_steps={"Lead": [measured(2), text("at work"), text("one back"), text("two back")]},
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid = chat(client, project_dir)
    wait_run(client, cid, send(client, cid, most=2), 60)
    settled(client, cid, 60)
    stdin = native_app.record()["stdin"]
    assert stdin.count("end your report with it") == 1
    assert "call remember with it" not in stdin
    pid = client.get("/api/projects").json()[0]["id"]
    assert memory(client, pid)["journal"] == []


def test_the_orchestrator_keeps_a_sentence_and_the_ways_keep_none(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]
    own = keeps("c", "Writing a.py twice did not help.", "writing a.py")
    # (kept after round 1, against what it is told, on a subject of its own)
    early = remember("e", "a.py: 12 characters came out first.", "round one", kind="tried")
    client, model = make_client(
        {
            "Lead": [
                measured(2),
                text("at work"),
                text("one back"),
                step(early, *spawns(2, 2, round_why="longer")),
                text("round 2 at work"),
                text("one back"),
                keeps(),
                text("done"),
            ],
            "Coder": coder(12, gates[0]) + [own, *coder(30, gates[2])],
            "Coder 2": coder(5, gates[1]) + coder(20, gates[3]),
        }
    )
    cid = chat(client, project_dir)
    set_settings(client, evolve_rounds=2)
    wait_run(client, cid, send(client, cid, 2), 30)
    for at, gate in enumerate(gates[:2], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert f"{KEEP_IF_OVER} {ASKED}" in "\n".join(str(one) for sent in model.calls for one in sent)
    for at, gate in enumerate(gates[2:], 3):
        gate.wait_partial()
        back(client, cid, gate, at)
    pid = client.get("/api/projects").json()[0]["id"]
    # A candidate keeps nothing itself: it is told to end its report with what it learned.
    notes = {one["text"] for one in memory(client, pid)["journal"]}
    assert notes == {SAID, "a.py: 12 characters came out first."}
    for name in ("Coder", "Coder 2"):
        for sent in model.calls_of[name]:
            at = next(at for at, one in enumerate(model.calls) if one == sent)
            tools = {one["function"]["name"] for one in model.tool_args[at]}
            assert "remember" not in tools and "recall" in tools
            assert str(sent).count("end your report with it") == 1
            assert "Then call remember with it" not in str(sent)
    assert "where a report ends with what its agent learned" in str(model.calls)
    # The order is read: nothing of the wish is held for the chat's life.
    until_true(lambda: not best_way._ordered(client.app.state.runner), 30)


def test_it_is_asked_only_of_one_that_can_keep_it_and_not_after_a_stop(monkeypatch):
    monkeypatch.setattr(best_way, "_count", lambda _runner, _wish: "2")
    for keeps_, stopped, asked in ((True, False, True), (False, False, False), (True, True, False)):
        wish_said = round_of({"A": PLAIN, "B": PLAIN}, keeps=keeps_, stopped=stopped)[0]
        assert (KEEP[7:60] in wish_said) is asked, (keeps_, stopped)
