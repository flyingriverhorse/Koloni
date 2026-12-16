"""K3a: a test of `test_steering_cards` left on the old order (take_in off: `tests/conftest`'s switch),
unchanged.

- `test_a_result_of_an_earlier_state_says_so`: Take in's own check (its result stale once the project's
  file changed, run again on the user's side choice) - a later slice deletes that check and the side
  choices; left as it was until then.

(`test_a_command_that_is_asked_about_gets_the_agent_its_copy_when_it_may_run` moved to
test_k3b_routes, onto the Architect line's lazy branch: K3b-1.)"""

from tests.test_chat_flow import text
from tests.test_claim_scenarios import write
from tests.test_copy_scenarios import files, seen
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_scenarios import CHECKED, LONG, OWN, card, of, own_test, root_runs
from tests.test_take_in_scenarios import start as take_start


def test_a_result_of_an_earlier_state_says_so(make_client, wait_run, project_dir):
    # (Its work is its own test - 0.1.7 - and AGENTS.md, which steers agents: at Auto-edit that
    # waits on the card, its test taken by itself once the check passed.)
    client, _pid, cid, run_id = take_start(
        make_client,
        project_dir,
        [own_test("one"), step(write("AGENTS.md", "A", "w9")), text("A done")],
        project=root_runs(),
        permission_mode="auto_edit",
    )
    merge = card(client, cid)  # (its check ran by itself before it)
    snap = until(client, cid, lambda s: s["merges"][0]["check"]["state"] == "passed", timeout=LONG)
    assert snap["merges"][0]["check"]["stale"] is False
    # the project gets a file of that name by another hand: the card's file is not as checked
    (project_dir / "AGENTS.md").write_bytes(b"THE USER'S OWN")
    assert client.post(f"/api/merges/{merge['id']}/approve").status_code == 409
    said = card(client, cid)
    assert of(said, "AGENTS.md")["state"] == "conflict"
    assert said["check"]["state"] == "passed" and said["check"]["stale"] is True
    # (slice 3b, no button: Take in runs it again first, on what the user now chooses)
    chose = {"choices": {"AGENTS.md": "project"}, "shown": seen(said)}
    client.post(f"/api/merges/{merge['id']}/approve", json=chose)
    snap = until(
        client,
        cid,
        lambda s: (
            s["merges"][0]["status"] != "pending"
            or s["merges"][0]["check"]["state"] != "running"
            and s["merges"][0]["check"]["stale"] is False
        ),
        timeout=LONG,
    )
    if snap["merges"][0]["status"] == "pending":
        chose["shown"] = seen(snap["merges"][0])
        assert client.post(f"/api/merges/{merge['id']}/approve", json=chose).status_code == 200
    snap = wait_run(client, cid, run_id, timeout=LONG)
    assert (project_dir / "AGENTS.md").read_bytes() == b"THE USER'S OWN"
    assert files(snap["merges"][0]) == {"AGENTS.md": "refused", OWN: "applied"}
    assert len([c for c in snap["commands"] if c["command"] == CHECKED]) == 2  # (run again)
