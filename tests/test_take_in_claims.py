"""0.1.14, file claims with take_in on: a finished agent's work waits on its card, not in the
project - so each file the card offers stays held ("this file has a change by Coder that is not in
the project yet"), for that card, until the card has it no more (taken in, discarded) or the turn is
over. Nobody ever waits on a card: an agent that wants such a file is told at once
(`CARD_HOLDS`) - and one already waiting when its holder's work became a card, at that moment.
Waiting stays what it was: only for an agent still at work."""

import pytest

from app.agent.claims_mixin import CARD_HOLDS
from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, setup, two, waits, write
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_tool import result_of, take

LONG = 20.0


@pytest.fixture(autouse=True)
def one_answer(monkeypatch):
    """This module's subject is the file claims of one answer's cards, whose Orchestrator waits for
    its background agents and takes each in as it is back - as a recipe's or a To-do task's answer
    still waits. Since 0.1.14 a plain chat answer does not wait for them (`_outlives`); how their
    claims hold past it: `test_outlive_scenarios.test_a_living_coder_keeps_its_files_after_its_answer`."""
    from app.agent import AgentRunner

    monkeypatch.setattr(AgentRunner, "_outlives", lambda self, ctx, child: False)


def holds(path="shared.txt", name="Coder"):
    return "error: " + CARD_HOLDS.format(name=name, path=path)


READ = step(call("read_file", {"path": "shared.txt"}, "r"))
APPEND = step(
    call("edit_file", {"path": "shared.txt", "old_string": "one", "new_string": "one two"}, "e")
)
# The Coder writes two files and is kept on one card.
BOTH = [step(write("x.txt", "x1"), write("y.txt", "y1", "w2")), text("A done")]


def shared(project_dir, path="shared.txt"):
    target = project_dir / path
    return target.read_text(encoding="utf-8") if target.exists() else None


def ended(client, cid, run_id, wait_run):
    """The turn waited for; one left running says who waits for what - a turn held without end
    is this module's failure to see (on CI too)."""
    try:
        return wait_run(client, cid, run_id, timeout=LONG)
    except AssertionError as exc:
        snap = client.get(f"/api/conversations/{cid}").json()
        agents = [(a["name"], a["status"], a.get("waiting_for")) for a in snap["agents"]]
        merges = [m["status"] for m in snap["merges"]]
        raise AssertionError(f"{exc}: {agents}, {merges}, {snap['claims']}") from exc


def card(client, cid):
    snap = until(
        client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], timeout=LONG
    )
    return snap, snap["merges"][0]


def test_one_already_waiting_when_the_holders_work_becomes_a_card_is_told_at_once(
    make_client, wait_run, project_dir
):
    """It waited for an agent at work; that agent's work now waits on a card - nobody waits on
    a card: it is told so and goes on, and its Orchestrator takes the card in later."""
    first, second = Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [two(), take("Coder"), text("done")],
            "Coder": [step(write("shared.txt", "one")), first.step(text("A done"))],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), text("B done")],
        },
    )
    first.wait_partial()
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") == ("Coder", "shared.txt"), timeout=LONG)
    first.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert calls(snap, "Coder 2", "write_file") == [("failed", holds())]
    assert shared(project_dir) == "one"  # (taken in after; Coder 2 wrote nothing over it)
    assert snap["claims"] == [] and waits(snap, "Coder 2") is None


def test_after_the_take_in_the_file_is_free_and_the_next_agent_builds_on_it(
    make_client, wait_run, project_dir
):
    """The honest flow: the Orchestrator takes the first card in; the second agent, asking for
    the file only after that, reads it with the change in and adds its own - both are in."""
    second = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                text("both at work"),
                take("Coder"),
                text("one in"),
                take("Coder 2", id="t2"),
                text("both in"),
            ],
            "Coder": [step(write("shared.txt", "one")), text("A done")],
            "Coder 2": [second.step(READ), APPEND, text("B done")],
        },
    )
    second.wait_partial()
    until(client, cid, lambda s: shared(project_dir) == "one", timeout=LONG)
    second.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert result_of(model, "t2").startswith("TAKEN"), result_of(model, "t2")
    assert shared(project_dir) == "one two"
    assert snap["claims"] == []


def test_asking_for_a_cards_file_is_answered_at_once_and_the_turn_ends(
    make_client, wait_run, project_dir
):
    """Its Orchestrator went on beside both and could still take the card in - the second is
    told at once all the same (it never waits on a card), goes on, and the turn ends; the card
    waits for the user."""
    second = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                text("both at work"),
                text("A is back, I leave it"),
                text("done"),
                text("done again"),
            ],
            "Coder": [step(write("shared.txt", "one")), text("A done")],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), text("B gave up")],
        },
    )
    second.wait_partial()
    card(client, cid)
    second.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert calls(snap, "Coder 2", "write_file") == [("failed", holds())]
    assert shared(project_dir) is None and [m["status"] for m in snap["merges"]] == ["kept"]
    assert snap["claims"] == []


def test_the_orchestrator_writing_a_cards_file_is_told_the_same(make_client, wait_run, project_dir):
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s1")),
                step(write("shared.txt", "lead", "w2")),
                text("done"),
            ],
            "Coder": [step(write("shared.txt", "one")), text("A done")],
        },
        lead_work="itself",
    )
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert calls(snap, "Lead", "write_file") == [("failed", holds())]
    assert shared(project_dir) is None and [m["status"] for m in snap["merges"]] == ["kept"]


def two_files(make_client, project_dir, coder2):
    """A Coder kept on one card holding x.txt and y.txt; a second, in the background, held by
    `coder2`'s gate until the card is decided."""
    return setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                text("both at work"),
                text("one back"),
                text("done"),
                text("done again"),
            ],
            "Coder": BOTH,
            "Coder 2": coder2,
        },
    )


def test_taking_in_one_file_of_a_card_frees_that_file_alone(make_client, wait_run, project_dir):
    """The claim is the card's, file by file: x taken in is free; y, still on the card, is not."""
    go = Gate()
    after = [
        go.step(step(write("x.txt", "x2", "a"))),
        step(write("y.txt", "y2", "b")),
        text("B done"),
    ]
    client, model, cid, run_id = two_files(make_client, project_dir, after)
    go.wait_partial()
    _snap, kept = card(client, cid)
    took = client.post(f"/api/merges/{kept['id']}/approve", json={"files": ["x.txt"]})
    assert took.status_code == 200, took.text
    assert shared(project_dir, "x.txt") == "x1" and shared(project_dir, "y.txt") is None
    go.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((first, _said), second) = calls(snap, "Coder 2", "write_file")
    assert (first, second) == ("succeeded", ("failed", holds("y.txt")))
    assert snap["claims"] == []


def test_a_discard_frees_every_file_of_its_card(make_client, wait_run, project_dir):
    go = Gate()
    after = [go.step(step(write("y.txt", "y2"))), text("B done")]
    client, model, cid, run_id = two_files(make_client, project_dir, after)
    go.wait_partial()
    _snap, kept = card(client, cid)
    assert client.post(f"/api/merges/{kept['id']}/reject").status_code == 200
    go.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one[0] for one in calls(snap, "Coder 2", "write_file")] == ["succeeded"]
    assert snap["claims"] == []


def test_a_failure_after_the_card_closed_still_frees_its_files(
    make_client, wait_run, project_dir, monkeypatch
):
    """The commit offered after Take in breaks: the card is closed all the same, and so is its
    hold on the files (released however the decision ended)."""
    go = Gate()
    after = [go.step(step(write("y.txt", "y2"))), text("B done")]
    client, model, cid, run_id = two_files(make_client, project_dir, after)
    go.wait_partial()
    _snap, kept = card(client, cid)
    runner = client.app.state.runner

    async def broken(*_args, **_more):
        raise RuntimeError("the commit offer broke")

    monkeypatch.setattr(runner, "_offer", broken)
    with pytest.raises(RuntimeError):
        client.post(f"/api/merges/{kept['id']}/approve", json={})
    assert shared(project_dir, "y.txt") == "y1"
    go.release()
    snap = ended(client, cid, run_id, wait_run)
    assert [one[0] for one in calls(snap, "Coder 2", "write_file")] == ["succeeded"]
    assert snap["claims"] == []


def test_stop_while_a_card_holds_files_lets_everything_go(make_client, wait_run, project_dir):
    """The turn's end bounds the hold: Stop, the card stays, nothing is held."""
    busy = Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [step(bg("Coder", "do A", "s1")), busy.step(text("at work"))],
            "Coder": [step(write("shared.txt", "one")), text("A done")],
        },
    )
    snap, _kept = card(client, cid)
    assert {"path": "shared.txt", "agent_id": agent(snap, "Coder")["id"]} in snap["claims"]
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    busy.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["claims"] == []
    assert "kept" in [m["status"] for m in snap["merges"]]
