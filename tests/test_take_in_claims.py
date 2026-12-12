"""0.1.14, file claims with take_in on: a finished agent's work waits on its card, not in the
project - so the file it changed stays held ("this file has a change by Coder that is not in the
project yet") until its card is decided or the turn is over. The bound: where its Orchestrator
cannot take the card in while an agent waits for the file - it waits for that agent, or was woken
for it and answered without it - the agent is told the truth and goes on, never held without end."""

from app.agent.claims_mixin import CARD_HOLDS, CARD_WAITED, CARD_YOURS
from tests.conftest import Gate
from tests.test_background_spawn import bg
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, setup, two, waits, write
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_take_in_tool import result_of, take

LONG = 20.0
HOLDS = "error: " + CARD_HOLDS.format(name="Coder", path="shared.txt")
READ = step(call("read_file", {"path": "shared.txt"}, "r"))
APPEND = step(
    call("edit_file", {"path": "shared.txt", "old_string": "one", "new_string": "one two"}, "e")
)


def shared(project_dir):
    path = project_dir / "shared.txt"
    return path.read_text(encoding="utf-8") if path.exists() else None


def test_with_both_opened_at_once_the_waiter_is_told_the_card_holds_it_and_goes_on(
    make_client, wait_run, project_dir
):
    """Its Orchestrator waits for both: it cannot take the first card in before the second is
    back - so the second does not wait for it, and its answer says the change is not in."""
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
    ((status, said),) = calls(snap, "Coder 2", "write_file")
    assert (status, said) == ("failed", HOLDS)
    assert shared(project_dir) == "one"  # (taken in after; Coder 2 wrote nothing over it)
    assert snap["claims"] == [] and waits(snap, "Coder 2") is None


def test_a_background_waiter_waits_for_the_take_in_and_goes_on_with_the_change_in(
    make_client, wait_run, project_dir
):
    """Its Orchestrator went on beside both: woken at the first one's end, with who waits for its
    card's file, it takes the card in - and the second reads the file as it is now, then adds."""
    first, second = Gate(), Gate()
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
            "Coder": [step(write("shared.txt", "one")), first.step(text("A done"))],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), READ, APPEND, text("B")],
        },
    )
    first.wait_partial()
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") == ("Coder", "shared.txt"), timeout=LONG)
    first.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    lead = model.calls_of["Lead"]
    woken = [m for one in lead for m in one if CARD_WAITED.split("{what}")[1] in str(m["content"])]
    assert woken, [str(m["content"])[:120] for m in lead[-1]]
    assert "Coder 2 waits for shared.txt (Coder's)" in str(woken[0]["content"])
    # Coder 2's first write is refused - the file is not as it last saw it - and the next goes in.
    statuses = [one[0] for one in calls(snap, "Coder 2", "write_file")]
    assert statuses == ["failed"], calls(snap, "Coder 2", "write_file")
    assert result_of(model, "t2").startswith("TAKEN"), result_of(model, "t2")
    assert shared(project_dir) == "one two"
    assert snap["claims"] == []


def test_answered_without_the_take_in_the_waiter_goes_on_and_the_turn_ends(
    make_client, wait_run, project_dir
):
    """Woken for it, the Orchestrator answers without take_in: whoever waited is told the card
    holds the file, goes on, and the turn ends - the card waits for the user."""
    first, second = Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                text("both at work"),
                text("I leave it to you"),
                text("done"),
                text("done again"),
            ],
            "Coder": [step(write("shared.txt", "one")), first.step(text("A done"))],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), text("B gave up")],
        },
    )
    first.wait_partial()
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") == ("Coder", "shared.txt"), timeout=LONG)
    first.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert calls(snap, "Coder 2", "write_file") == [("failed", HOLDS)]
    assert agent(snap, "Coder 2")["status"] == "completed"
    assert shared(project_dir) is None  # (nothing went in: the card waits)
    assert [m["status"] for m in snap["merges"]] == ["kept"]
    assert snap["claims"] == []


def test_the_users_discard_frees_the_file_and_the_waiter_writes_it(
    make_client, wait_run, project_dir
):
    """The user's Discard on the card decides it: the file is free, and the agent that waited
    makes its change (in its copy, waiting on its own card). Its Orchestrator is in a step all
    the while (held by `busy`): it could still take the card in, so nobody is turned away."""
    first, second, busy = Gate(), Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                busy.step(text("both at work")),
                text("done"),
                text("done again"),
                text("and again"),
            ],
            "Coder": [step(write("shared.txt", "one")), first.step(text("A done"))],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), text("B done")],
        },
    )
    first.wait_partial()
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") == ("Coder", "shared.txt"), timeout=LONG)
    first.release()
    snap = until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"])
    (card,) = snap["merges"]
    assert {"path": "shared.txt", "agent_id": agent(snap, "Coder")["id"]} in snap["claims"]
    assert waits(snap, "Coder 2") == ("Coder", "shared.txt")  # (still: its lead can take it in)
    assert client.post(f"/api/merges/{card['id']}/reject").status_code == 200
    until(client, cid, lambda s: agent(s, "Coder 2")["status"] == "completed", timeout=LONG)
    busy.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one[0] for one in calls(snap, "Coder 2", "write_file")] == ["succeeded"]
    assert shared(project_dir) is None  # (discarded; Coder 2's waits on its own card)
    assert snap["claims"] == []


def test_stop_while_an_agent_waits_for_a_cards_file_lets_everything_go(
    make_client, wait_run, project_dir
):
    """The turn's end bounds the hold: Stop ends the wait, the card stays, nothing is held."""
    first, second, busy = Gate(), Gate(), Gate()
    client, model, cid, run_id = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                step(bg("Coder", "do A", "s1"), bg("Coder", "do B", "s2")),
                busy.step(text("both at work")),
            ],
            "Coder": [step(write("shared.txt", "one")), first.step(text("A done"))],
            "Coder 2": [second.step(step(write("shared.txt", "two"))), text("B done")],
        },
    )
    first.wait_partial()
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") == ("Coder", "shared.txt"), timeout=LONG)
    first.release()
    until(client, cid, lambda s: [m["status"] for m in s["merges"]] == ["kept"], timeout=LONG)
    assert client.post(f"/api/runs/{run_id}/cancel").status_code in (200, 202)
    busy.release()
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["claims"] == []
    assert all(a["status"] != "blocked" and not a.get("waiting_for") for a in snap["agents"])
    assert "kept" in [m["status"] for m in snap["merges"]]


def test_a_wait_begun_once_the_orchestrator_is_parked_for_its_agents_is_refused_at_once(
    make_client, wait_run, project_dir
):
    """The card is kept first; the Orchestrator, woken for it, answers and waits for the second -
    which only then wants the file: nothing would wake anyone, so it is told at once."""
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
    until(
        client,
        cid,
        lambda s: (
            [m["status"] for m in s["merges"]] == ["kept"]
            and len(model.calls_of["Lead"]) >= 3
            and agent(s, "Lead")["status"] == "waiting"
        ),
        timeout=LONG,
    )
    second.release()
    snap = ended(client, cid, run_id, wait_run)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert calls(snap, "Coder 2", "write_file") == [("failed", HOLDS)]
    assert snap["claims"] == []


def test_the_orchestrator_writing_its_agents_waiting_file_is_told_to_take_it_in_first(
    make_client, wait_run, project_dir
):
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
    yours = "error: " + CARD_YOURS.format(name="Coder", path="shared.txt")
    assert calls(snap, "Lead", "write_file") == [("failed", yours)]
    assert shared(project_dir) is None and [m["status"] for m in snap["merges"]] == ["kept"]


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
