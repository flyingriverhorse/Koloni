"""Cards that wait at Auto-edit on a file that steers agents (0.2.0: Ask before changes, where
every write waited, is gone - AGENTS.md, CLAUDE.md, `.github/` still ask): claims while a holder's
work waits, a copy's card and the bytes it was made from, a command-made file's card, Copilot's
PowerShell patch, a change approved while its agent's turn is held, and a check's result of an
earlier state. Kept here from their first files, past those files' size."""

import asyncio

import pytest

from app.workspace import copies
from tests.conftest import Gate
from tests.test_board_scenarios import ORIGIN, go, talk
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, calls, two, waits, write
from tests.test_claims import edit as claims_edit
from tests.test_claims import read as claims_read
from tests.test_claims import said_first, snapshot, two_conversations
from tests.test_claims import spawn as claims_spawn
from tests.test_claims import start as claims_start
from tests.test_claude_native import (
    STANDING_WRITE,
    claude_app,  # noqa: F401  (a fixture)
    standing,
)
from tests.test_claude_native import start as start_on
from tests.test_codex_app_server_scenarios import ADD_B, card_for
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_agent import start as copilot_start
from tests.test_copilot_headless_scenarios import (  # noqa: F401  (a fixture)
    REJECT,
    answers,
    here_string,
    p3_below_full_auto,
)
from tests.test_copy_runner import commands, merges, python
from tests.test_copy_scenarios import files, one, seen
from tests.test_parallel import until
from tests.test_places import _at_once
from tests.test_spawn import step
from tests.test_take_in_scenarios import CHECKED, LONG, OWN, card, of, own_test, root_runs
from tests.test_take_in_scenarios import start as take_start
from tests.turn_helpers import on_loop
from tests.turn_helpers import until as until_true

# AGENTS.md steers agents: a change of it waits on its card at Auto-edit, where any other file's is
# written at once - the change a holder's work waits on in the claims tests.
AGENTS = "AGENTS.md"


def test_after_a_wait_a_change_is_made_when_the_file_is_as_the_waiter_read_it(
    make_client, wait_run, project_dir
):
    """The holder gave the file back as it was (its changes were declined): the waiter
    read exactly that, so its change is made and put before the user - it is not sent to
    read again for nothing. (Since slice 19b the user is asked once per agent, for what
    it changed in its working copy, and the agent holds its files until they have said.)"""
    (project_dir / AGENTS).write_text("print('hi')\n", encoding="utf-8")
    second = Gate()
    client, model = make_client(
        {
            "Lead": [two(), text("done")],
            "Coder": [claims_edit("'hi'", "'hello'", path=AGENTS), text("A done")],
            "Coder 2": [
                claims_read(AGENTS),
                second.step(claims_edit("print", "PRINT", path=AGENTS)),
                text("B done"),
            ],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    run_id = claims_start(client, cid, permission_mode="auto_edit")

    def asked(s):
        return [m for m in s["merges"] if m["status"] == "pending"]

    snap = until(client, cid, asked)
    (held_card,) = asked(snap)
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") is not None)
    assert client.post(f"/api/merges/{held_card['id']}/reject").status_code == 200
    # the Coder's are turned down; the file is as Coder 2 read it: its own change is
    # made, and is what the user is asked about now
    snap = until(client, cid, asked)
    (card,) = asked(snap)
    assert card["agent_id"] == agent(snap, "Coder 2")["id"]
    assert snap["claims"] == [{"path": AGENTS, "agent_id": agent(snap, "Coder 2")["id"]}]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = wait_run(client, cid, run_id)
    assert [said_first(one) for one in calls(snap, "Coder 2", "edit_file")] == [
        ("succeeded", f"applied: {AGENTS} (+1 -1)")
    ]
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "PRINT('hi')\n"
    assert [f["status"] for f in snap["file_changes"]] == ["rejected", "applied"]


def test_a_change_is_not_reverted_around_the_agent_that_is_changing_the_file_now(
    make_client, wait_run, project_dir
):
    client, model, first, second = two_conversations(
        make_client,
        project_dir,
        {
            "Lead": [
                step(write(AGENTS, "one")),
                text("done"),
                claims_spawn("Writer"),
                text("done"),
            ],
            "Writer": [step(write(AGENTS, "two")), text("B done")],
        },
    )
    snap = wait_run(client, first, claims_start(client, first))
    change = snap["file_changes"][0]
    assert change["status"] == "applied" and snap["claims"] == []
    # another agent now holds the file: its own change waits for the user (since slice
    # 19b in its working copy, asked about once its work is over), nothing is written
    # to the project yet - so nothing but the claim stands in the way of the revert
    other = claims_start(client, second, permission_mode="auto_edit")
    snap = until(client, second, lambda s: [m["status"] for m in s["merges"]] == ["pending"])
    refused = client.post(f"/api/file-changes/{change['id']}/revert")
    assert refused.status_code == 409 and f"Writer is changing {AGENTS}" in refused.text
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "one"
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/reject").status_code == 200
    wait_run(client, second, other)
    # when it is done the change is reverted as ever
    assert client.post(f"/api/file-changes/{change['id']}/revert").status_code == 200
    assert not (project_dir / AGENTS).exists()


def test_claude_code_takes_the_file_it_asks_for_so_that_another_agent_waits_for_it(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    standing(project_dir)  # (its write of AGENTS.md waits on its card at Auto-edit)
    client, provider, default = claude_app(
        [
            STANDING_WRITE,
            {"tool": "Bash", "input": {"command": "pytest -q"}, "result": "2 passed"},
            {"say": "Fixed."},
        ],
        default_steps=[claims_edit("'hello'", "'two'", path=AGENTS), text("done")],
    )
    client.headers["Origin"] = ORIGIN
    second, other = start_on(client, project_dir, provider, "auto_edit")
    proposed = until(
        client, second, lambda s: any(f["status"] == "proposed" for f in s["file_changes"])
    )
    claude = agent(proposed, "Lead")["id"]
    assert proposed["claims"] == [{"path": AGENTS, "agent_id": claude}]
    assert (
        client.post(f"/api/file-changes/{proposed['file_changes'][0]['id']}/approve").status_code
        == 200
    )
    # Claude Code has written and now asks for its command: it still holds the file
    until(client, second, lambda s: any(c["status"] == "proposed" for c in s["commands"]))
    pid = client.get("/api/projects").json()[0]["id"]
    first = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    one = claims_start(client, first)
    snap = until(client, first, lambda s: waits(s, "Lead") is not None)
    assert waits(snap, "Lead") == ("Lead", AGENTS)
    command = snapshot(client, second)["commands"][0]
    assert client.post(f"/api/commands/{command['id']}/reject").status_code == 200
    wait_run(client, second, other, timeout=15)
    snap = wait_run(client, first, one, timeout=15)
    ((status, said),) = calls(snap, "Lead", "edit_file")
    assert status == "failed" and "read it again" in said
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "print('hello')\n"


def test_apply_goes_by_the_bytes_the_diff_was_made_from(make_client, wait_run, project_dir):
    """The project's file changes after its diff was read: the yes was not to that. (AGENTS.md
    steers agents: a copy's change of it waits on its card at Auto-edit. Before 0.2.0 the change
    came inside the read, `_merge_file`; at Auto-edit one made there already showed on the card as
    a conflict (seen, not traced) - so it comes between the card and the click.)"""
    client, model, cid, run_id = one(
        make_client,
        project_dir,
        [step(write("AGENTS.md", "A")), text("A done")],
        permission_mode="auto_edit",
    )
    snap = until(client, cid, lambda s: merges(s) == ["pending"])
    (shown,) = snap["merges"][0]["files"]
    assert shown["state"] == "ready"
    (project_dir / "AGENTS.md").write_text("THE USER'S OWN", encoding="utf-8")
    assert "THE USER'S OWN" not in shown["diff"]
    said = client.post(f"/api/merges/{snap['merges'][0]['id']}/approve")
    assert said.status_code == 409
    assert files(client.get(f"/api/conversations/{cid}").json()["merges"][0]) == {
        "AGENTS.md": "conflict"
    }
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "THE USER'S OWN"
    assert client.post(f"/api/merges/{snap['merges'][0]['id']}/reject").status_code == 200
    wait_run(client, cid, run_id)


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


@pytest.mark.usefixtures("p3_below_full_auto")
def test_a_rejected_powershell_patch_writes_nothing_and_closes_its_card(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (0.2.0: at Auto-edit a PowerShell patch of an ordinary file is written at once; one of a file
    # that steers agents stays a command, on its command card.)
    add = ADD_B.replace("b.py", "AGENTS.md")
    client, provider = copilot_native(
        [{"shell": here_string(add), "touches": {"AGENTS.md": "x"}}, {"say": "ok"}]
    )
    cid, run_id = copilot_start(client, project_dir, provider, mode="auto_edit")
    card = card_for(client, cid, here_string(add))
    client.post(f"/api/commands/{card['id']}/reject")
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", REJECT)]
    assert not (project_dir / "AGENTS.md").exists()
    assert snap["file_changes"] == []
    assert [c["status"] for c in snap["commands"]] == ["rejected"]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


def test_a_change_approved_while_its_agents_turn_is_held_is_on_record_at_once(
    make_client, wait_run, project_dir
):
    """Not only a place is waited for before an approved change is made: another agent
    may hold this one's turn (it answers a message, it speaks in a discussion). The
    user's word is on record before that wait too - the answer comes at once, and a
    second click finds it decided."""
    client, model = make_client({"Lead": [step(write("AGENTS.md", "A")), text("done")]})
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    a = talk(client, pid, permission_mode="auto_edit", lead_hands_code=False)  # (the Lead writes)
    run_a = go(client, a)
    snap = until(client, a, lambda s: s["runs"][0]["status"] == "waiting_approval")
    change = snap["file_changes"][0]["id"]
    turn = on_loop(client, lambda: client.app.state.runner._turn_of(agent(snap, "Lead")["id"]))
    on_loop(client, lambda: asyncio.ensure_future(turn.acquire()))
    until_true(turn.locked, "the lead's turn is held")
    assert _at_once(client, f"/api/file-changes/{change}/approve")["status"] == "approved"
    assert client.post(f"/api/file-changes/{change}/approve").status_code == 409
    assert not (project_dir / "AGENTS.md").exists()
    on_loop(client, turn.release)
    snap = wait_run(client, a, run_a)
    assert [c["status"] for c in snap["file_changes"]] == ["applied"]
    assert snap["runs"][0]["status"] == "completed"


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


@pytest.mark.parametrize("command", ["reject", "approve"])
def test_another_agents_approved_steering_write_while_a_command_waits_is_not_the_commands(
    make_client, wait_run, project_dir, command
):
    """A Tester's command waits on its card; meanwhile the user takes the Coder's AGENTS.md in.
    Whatever the command's card then says, AGENTS.md is the Coder's: not taken back, not asked
    about as the Tester's (it was: "Tester wrote `AGENTS.md` without naming it - Keep it?")."""
    from tests.fakes import Script, ScriptedExecutor
    from tests.test_parallel import SPAWN_BOTH, statuses
    from tests.test_spawn import begin, call

    client, _model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [step(call("write_file", {"path": AGENTS, "content": "x\n"}, "w")), text("A")],
            "Tester": [step(call("run_command", {"command": "pytest"}, "c")), text("B done")],
        },
        executor=ScriptedExecutor([Script(["1 passed\n"])]),
    )
    cid, run_id = begin(client, project_dir, mode="auto_edit", spawn_approval="never")
    snap = until(client, cid, lambda s: s["merges"] and s["commands"])
    card, asked = snap["merges"][0], snap["commands"][0]
    client.headers["Origin"] = ORIGIN
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    said = client.post(f"/api/commands/{asked['id']}/{command}", json={})
    assert said.status_code == 200, said.text
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [], snap["questions"]
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "x\n"


def test_a_steering_file_koloni_writes_after_a_commands_look_began_stands_whatever_its_record(
    tmp_path,
):
    """A command's look (`merge._put_back`) runs in a thread; another agent's approved write of
    AGENTS.md - its record made long before, its seen write logged after an await - can land on
    disk between the look's snapshot and its reading. What KOLONİ itself wrote there stands, by
    the bytes; an agent's own write after it is still put back."""
    import time

    from app.agent.merge import _put_back
    from app.workspace import write_bytes
    from app.workspace.project_view import standing as standing_files

    root = tmp_path / "p"
    root.mkdir()
    (root / AGENTS).write_bytes(b"old\n")
    before, since = standing_files(root), time.monotonic()
    write_bytes(root / AGENTS, b"approved\n")  # (KOLONİ's write, inside the gap)
    taken, let = _put_back(root, before, set(), since=since, keep_in=tmp_path / "kept")
    assert (taken, AGENTS in let) == ([], True)
    assert (root / AGENTS).read_bytes() == b"approved\n"
    before, since = standing_files(root), time.monotonic()
    (root / AGENTS).write_bytes(b"the command's\n")  # (no write of KOLONİ's)
    taken, _let = _put_back(root, before, set(), since=since, keep_in=tmp_path / "kept")
    assert [one[0] for one in taken] == [AGENTS]
    assert (root / AGENTS).read_bytes() == b"approved\n"
