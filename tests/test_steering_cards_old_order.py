"""K3a: tests of `test_steering_cards` left on the old order (take_in off: `tests/conftest`'s switch),
unchanged.

- `test_a_command_that_is_asked_about_gets_the_agent_its_copy_when_it_may_run`: a PLAIN copy made
  lazily, at the agent's first command the user lets run. Under take_in an agent the Orchestrator opens
  gets its branch's worktree before it starts (or none: it works in the project itself); a lazily made
  plain copy is left only on the routes the plain take-in serves (a candidate's, a named branch git
  refuses). Goes with the plain take-in code.
- `test_a_result_of_an_earlier_state_says_so`: Take in's own check (its result stale once the project's
  file changed, run again on the user's side choice) - a later slice deletes that check and the side
  choices; left as it was until then."""

from app.workspace import copies
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, write
from tests.test_copy_runner import commands, merges, python
from tests.test_copy_scenarios import files, one, seen
from tests.test_parallel import until
from tests.test_spawn import step
from tests.test_take_in_scenarios import CHECKED, LONG, OWN, card, of, own_test, root_runs
from tests.test_take_in_scenarios import start as take_start


def test_a_command_that_is_asked_about_gets_the_agent_its_copy_when_it_may_run(
    make_client, wait_run, project_dir
):
    # (What it makes is AGENTS.md, which steers agents: its copy's card waits at Auto-edit.)
    made = "open('AGENTS.md','w').write('m')"
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [
            step(python("print('no')", "c1")),
            step(python(made, "c2")),
            text("A done"),
        ],
        permission_mode="auto_edit",
    )
    snap = until(client, cid, lambda s: [st for _c, st in commands(s)] == ["proposed"])
    assert agent(snap, "Coder")["copy"] is None  # proposed: nothing is copied
    assert client.post(f"/api/commands/{snap['commands'][0]['id']}/reject").status_code == 200
    snap = until(client, cid, lambda s: [st for _c, st in commands(s)] == ["rejected", "proposed"])
    assert agent(snap, "Coder")["copy"] is None  # refused: no copy for nothing
    assert not copies.folder(client.app.state.settings.runtime_root, project_dir).exists()
    assert (
        client.post(f"/api/commands/{snap['commands'][1]['id']}/approve", json={}).status_code
        == 200
    )
    snap = until(client, cid, lambda s: merges(s) == ["pending"])
    assert agent(snap, "Coder")["copy"] == {"state": "own"}
    assert not (project_dir / "AGENTS.md").exists()
    assert files(snap["merges"][0]) == {"AGENTS.md": "ready"}
    # the agent is told where it is with the first thing it did there
    said = calls(snap, "Coder", "run_command")[1][1]
    assert (
        said.startswith("exit code 0") and "you work in a copy of the project of your own" in said
    )
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "m"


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
