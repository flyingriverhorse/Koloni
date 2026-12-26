"""What a chat's /candidates and /evolve found out stays in the project's memory (0.2.3): the
Orchestrator is asked once, with the last order, for one sentence of its own, and KOLONİ puts what it
measured of each way under it (`chat_candidates.tried`, `around.Around.ways`)."""

import json

from app import memory as kept
from app.agent import chat_candidates
from app.db.models import Project
from tests.conftest import Gate, set_settings
from tests.test_candidates_evidence import _this_python_first  # noqa: F401  (a fixture: autouse)
from tests.test_chat_candidates import (
    OWN,
    back,
    cards,
    chat,
    coder,
    lead_saw,
    opened,
    said,
    send,
    spawns,
    three,
)
from tests.test_chat_candidates_facts import round_of
from tests.test_chat_flow import text
from tests.test_learned import memory, remember
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_outlive_scenarios import until_true
from tests.test_spawn import begin, role_id, step
from tests.test_take_in_scenarios import needs_git
from tests.test_wake_scenarios import settled

pytestmark = needs_git
SAID = "a.py's length: three were tried; Coder 2's 30 characters came out first."
ASKED = "keep what came out for the next chats: call remember once with one short sentence"


def keeps(id="k", said=SAID, about="length of a.py", kind="tried"):
    return step(remember(id, said, about, kind=kind))


def short(ways):
    return [(one["round"], one["place"], one["name"], one["score"]) for one in ways]


def test_the_sentence_is_asked_for_once_and_koloni_puts_its_own_facts_under_it(
    make_client, wait_run, project_dir
):
    also = keeps("w", "a.py holds one line.", "a.py", "works")
    client, model, cid, _run = three(
        make_client, wait_run, project_dir, [also, keeps(), text("kept"), text("a later chat")]
    )
    saw = lead_saw(model)
    assert saw.count(f"Before your last message, {ASKED}") == 1
    assert not any(ASKED in line for line in said(client, cid))  # (the user is not told of it)
    assert "KOLONİ put each way's score, place and branch under it" in saw
    pid = client.get("/api/projects").json()[0]["id"]
    works, note = sorted(memory(client, pid)["journal"], key=lambda one: one["kind"], reverse=True)
    assert works["ways"] == [] and note["text"] == SAID
    assert short(note["ways"]) == [
        (1, 1, "Coder 2", 30),
        (1, 2, "Coder 3", 12),
        (1, 3, "Coder", 5),
    ]
    first = note["ways"][0]
    assert first["branch"] == cards(client, cid)["Coder 2"].branch["name"]
    assert (first["tied"], first["why"], first["change"]) == (False, None, "1 file, +1 −1")
    # corrected by the user it is theirs, over the same facts
    fixed = client.patch(f"/api/memory/{note['id']}", json={"about": "a.py size"}, headers=OWN)
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["ways"] == note["ways"]
    words = {"text": "a.py's length: the longest of three came out first."}
    fixed = client.patch(f"/api/memory/{fixed.json()['id']}", json=words, headers=OWN).json()
    assert (fixed["ways"], fixed["kind"], fixed["origin"]) == (note["ways"], "tried", "user")
    # the next chat is given the sentence as any other
    with client.app.state.session_factory() as session:
        given, _ids = kept.briefing(session, session.get_one(Project, pid), "x", lead=True)
    assert words["text"] in given


def test_a_cli_orchestrator_is_asked_too_and_its_sentence_has_the_facts(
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
    assert short(note["ways"]) == [(1, 1, "Coder 2", 30), (1, 2, "Coder", 5)]


def test_a_cli_candidate_has_no_remember_either_and_is_told_so(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    args = {"text": SAID, "about": "length of a.py", "kind": "tried"}
    client, provider, _default = native_app(
        [{"koloni": "remember", "args": args}, {"say": "What I learned: none."}],
        default_steps={"Lead": [opened(2), text("at work"), text("one back"), text("two back")]},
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


def test_a_later_sentence_on_the_subject_does_not_take_the_facts_with_it(
    make_client, wait_run, project_dir
):
    later = [keeps("l", "a.py was tried once more: 40 characters did."), text("kept")]
    client, _model, _cid, _run = three(
        make_client, wait_run, project_dir, [keeps(), text("kept"), *later]
    )
    pid = client.get("/api/projects").json()[0]["id"]
    cid, run_id = begin(client, project_dir, mode="full_auto", content="once more")
    wait_run(client, cid, run_id, 30)
    page = memory(client, pid)
    ((now,), (before,)) = page["journal"], page["past"]
    assert now["supersedes_id"] == before["id"]
    assert (now["ways"], len(before["ways"])) == ([], 3)


def test_an_evolves_sentence_has_every_round_and_its_candidates_keep_none(
    make_client, wait_run, project_dir
):
    gates = [Gate() for _ in range(4)]
    own = keeps("c", "Writing a.py twice did not help.", "writing a.py")
    # (kept after round 1, against what it is told, on a subject of its own)
    early = remember("e", "a.py: 12 characters came out first.", "round one", kind="tried")
    client, model = make_client(
        {
            "Lead": [
                opened(2),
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
    wait_run(client, cid, send(client, cid, "evolve", 2), 30)
    for at, gate in enumerate(gates[:2], 1):
        gate.wait_partial()
        back(client, cid, gate, at)
    assert f"{chat_candidates.KEEP_IF_OVER} {ASKED}" in "\n".join(
        str(one) for sent in model.calls for one in sent
    )
    for at, gate in enumerate(gates[2:], 3):
        gate.wait_partial()
        back(client, cid, gate, at)
    pid = client.get("/api/projects").json()[0]["id"]
    notes = {one["text"]: one["ways"] for one in memory(client, pid)["journal"]}
    assert short(notes[SAID]) == [
        (1, 1, "Coder", 12),
        (1, 2, "Coder 2", 5),
        (2, 1, "Coder", 30),
        (2, 2, "Coder 2", 20),
    ]
    assert short(notes["a.py: 12 characters came out first."]) == short(notes[SAID])[:2]
    # A candidate keeps nothing itself: it is told to end its report with what it learned.
    assert len(notes) == 2
    for name in ("Coder", "Coder 2"):
        for sent in model.calls_of[name]:
            at = next(at for at, one in enumerate(model.calls) if one == sent)
            tools = {one["function"]["name"] for one in model.tool_args[at]}
            assert "remember" not in tools and "recall" in tools
            assert str(sent).count("end your report with it") == 1
            assert "Then call remember with it" not in str(sent)
    assert "where a report ends with what its agent learned" in str(model.calls)
    # The order is read: nothing of the wish is held for the chat's life.
    until_true(lambda: not chat_candidates._ordered(client.app.state.runner), 30)


def test_no_place_is_said_without_a_score_and_equal_scores_are_tied():
    _said, _notes, wish = round_of(
        "candidates", {"A": (62, []), "B": (None, []), "C": (62, None), "D": (10, [])}
    )
    assert [(one["name"], one["place"], one["tied"]) for one in wish.ways] == [
        ("A", 1, True),
        ("C", 2, True),
        ("D", 3, False),
        ("B", None, False),
    ]
    assert [one["why"] for one in wish.ways] == [None, None, None, "the measure did not run"]
    assert wish.ways[1]["change"] == "KOLONİ has no evidence of its change"


def test_it_is_asked_only_of_one_that_can_keep_it_and_not_after_a_stop():
    for keeps_, stopped, asked in ((True, False, True), (False, False, False), (True, True, False)):
        wish_said, _notes, _wish = round_of(
            "candidates", {"A": (62, []), "B": (10, [])}, keeps=keeps_, stopped=stopped
        )
        assert (chat_candidates.KEEP[7:60] in wish_said) is asked, (keeps_, stopped)
