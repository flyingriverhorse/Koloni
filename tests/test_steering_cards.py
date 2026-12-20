"""Cards that wait at Auto-edit on a file that steers agents (0.2.0: Ask before changes, where
every write waited, is gone - AGENTS.md, CLAUDE.md, `.github/` still ask): claims while a holder's
work waits, Copilot's PowerShell patch, a change approved while its agent's turn is held, a steering
write beside a command Full auto's judge looks at. Kept here from their first files, past those files' size. (K3a: no
git in `project_dir` - each agent works in the project itself; a copy's card, the bytes it was
made from and a check's result of an earlier state: the parked old-order tests (deleted, K3b-2),
`test_old_kept_cards`.)"""

import asyncio
import threading

import pytest

from tests.conftest import Gate, scaled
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
)
from tests.test_claude_native import start as start_on
from tests.test_codex_app_server_scenarios import ADD_B
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_copilot_agent import start as copilot_start
from tests.test_copilot_headless_scenarios import (  # noqa: F401  (a fixture)
    REJECT,
    answers,
    here_string,
    p3_natively_where_it_asks,
)
from tests.test_parallel import until
from tests.test_places import _at_once
from tests.test_spawn import step
from tests.turn_helpers import judge_says, on_loop
from tests.turn_helpers import until as until_true

# `.github/` steers agents: a change in it waits on its card at Full auto, where any other file's is
# written at once - the change a holder's work waits on in the claims tests. (0.2.1: AGENTS.md alone
# is written unasked at Full auto, the one level.)
AGENTS = ".github/AGENTS.md"
# A command the list asks about at Full auto: the card a command waits on here.
HARM = "rm -rf build"
HELLO = "print('hello')\n"


def test_after_a_wait_a_change_is_made_when_the_file_is_as_the_waiter_read_it(
    make_client, wait_run, project_dir
):
    """The holder gave the file back as it was (its changes were declined): the waiter
    read exactly that, so its change is made and put before the user - it is not sent to
    read again for nothing. (Since slice 19b the user is asked once per agent, for what
    it changed in its working copy, and the agent holds its files until they have said.)"""
    (project_dir / AGENTS).parent.mkdir()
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
    run_id = claims_start(client, cid, permission_mode="full_auto")

    # (0.2.0: no git here - both work in the project itself, each change of AGENTS.md asked on
    # its own card while its agent holds the file, as before slice 19b)
    def asked(s):
        return [c for c in s["file_changes"] if c["status"] == "proposed"]

    snap = until(client, cid, asked)
    (held_card,) = asked(snap)
    assert agent(snap, "Coder")["copy"] == {"state": "no_branch"}
    second.release()
    until(client, cid, lambda s: waits(s, "Coder 2") is not None)
    assert client.post(f"/api/file-changes/{held_card['id']}/reject").status_code == 200
    # the Coder's are turned down; the file is as Coder 2 read it: its own change is
    # made, and is what the user is asked about now
    snap = until(client, cid, asked)
    (card,) = asked(snap)
    assert card["agent_id"] == agent(snap, "Coder 2")["id"]
    assert snap["claims"] == [{"path": AGENTS, "agent_id": agent(snap, "Coder 2")["id"]}]
    assert client.post(f"/api/file-changes/{card['id']}/approve").status_code == 200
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
    run = claims_start(client, first)
    asked = until(client, first, lambda s: [c["status"] for c in s["file_changes"]] == ["proposed"])
    (mine,) = asked["file_changes"]  # (.github/ asks at Full auto too: yes to the first one)
    assert client.post(f"/api/file-changes/{mine['id']}/approve").status_code == 200
    snap = wait_run(client, first, run)
    change = snap["file_changes"][0]
    assert change["status"] == "applied" and snap["claims"] == []
    # another agent now holds the file: its own change waits for the user (0.2.0: no git
    # here, it works in the project itself and its change is asked on its own card), nothing
    # is written to the project yet - so nothing but the claim stands in the way of the revert
    other = claims_start(client, second, permission_mode="full_auto")
    snap = until(client, second, lambda s: [c["status"] for c in s["file_changes"]] == ["proposed"])
    assert agent(snap, "Writer")["copy"] == {"state": "no_branch"}
    refused = client.post(f"/api/file-changes/{change['id']}/revert")
    assert refused.status_code == 409 and f"Writer is changing {AGENTS}" in refused.text
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "one"
    assert (
        client.post(f"/api/file-changes/{snap['file_changes'][0]['id']}/reject").status_code == 200
    )
    wait_run(client, second, other)
    # when it is done the change is reverted as ever
    assert client.post(f"/api/file-changes/{change['id']}/revert").status_code == 200
    assert not (project_dir / AGENTS).exists()


def held_judge(monkeypatch, verdict):
    """Full auto's judge's model stood in (`judge_says`), each answer held till `release` is set:
    (the lines it was asked of, release)."""
    from app.agent.risk_judge_mixin import RiskJudgeMixin

    asked, release = judge_says(monkeypatch, verdict), threading.Event()
    answer = RiskJudgeMixin._judge_once

    async def held(*args, **more):
        await asyncio.to_thread(release.wait, scaled(20))
        return await answer(*args, **more)

    monkeypatch.setattr(RiskJudgeMixin, "_judge_once", held)
    return asked, release


def test_claude_code_takes_the_file_it_asks_for_so_that_another_agent_waits_for_it(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    (project_dir / AGENTS).parent.mkdir()  # (its write in .github/ waits on its card)
    (project_dir / AGENTS).write_text("print('hi')\n", encoding="utf-8")
    write_it = {**STANDING_WRITE, "input": {"file_path": f"PROJECT/{AGENTS}", "content": HELLO}}
    client, provider, default = claude_app(
        [
            {**write_it, "write": [AGENTS, HELLO]},
            {"tool": "Bash", "input": {"command": HARM}, "result": "removed"},
            {"say": "Fixed."},
        ],
        default_steps=[claims_edit("'hello'", "'two'", path=AGENTS), text("done")],
    )
    asked, release = held_judge(monkeypatch, "refuse")
    client.headers["Origin"] = ORIGIN
    second, other = start_on(client, project_dir, provider, "full_auto")
    proposed = until(
        client, second, lambda s: any(f["status"] == "proposed" for f in s["file_changes"])
    )
    claude = agent(proposed, "Lead")["id"]
    assert proposed["claims"] == [{"path": AGENTS, "agent_id": claude}]
    assert (
        client.post(f"/api/file-changes/{proposed['file_changes'][0]['id']}/approve").status_code
        == 200
    )
    # Claude Code has written and now its command is looked at: it still holds the file
    assert until_true(lambda: HARM in asked, "the judge is asked")
    pid = client.get("/api/projects").json()[0]["id"]
    first = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    one = claims_start(client, first)
    snap = until(client, first, lambda s: waits(s, "Lead") is not None)
    assert waits(snap, "Lead") == ("Lead", AGENTS)
    release.set()  # (the judge refuses it)
    wait_run(client, second, other, timeout=15)
    assert snapshot(client, second)["commands"][0]["status"] == "refused"
    snap = wait_run(client, first, one, timeout=15)
    ((status, said),) = calls(snap, "Lead", "edit_file")
    assert status == "failed" and "read it again" in said
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "print('hello')\n"


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_a_refused_powershell_patch_writes_nothing(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    # (0.2.0: at Auto-edit a PowerShell patch of an ordinary file is written at once; one of a file
    # that steers agents stays a command - 0.2.1: the judge's, told it steers)
    add = ADD_B.replace("b.py", AGENTS)
    client, provider = copilot_native(
        [{"shell": here_string(add), "touches": {AGENTS: "x"}}, {"say": "ok"}]
    )
    asked = judge_says(monkeypatch, "refuse")
    cid, run_id = copilot_start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", REJECT)]
    assert asked and "steering" in asked.kinds(asked[0])
    assert not (project_dir / AGENTS).exists()
    assert snap["file_changes"] == []
    assert [c["status"] for c in snap["commands"]] == ["refused"]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


def test_a_change_approved_while_its_agents_turn_is_held_is_on_record_at_once(
    make_client, wait_run, project_dir
):
    """Not only a place is waited for before an approved change is made: another agent
    may hold this one's turn (it answers a message, it speaks in a discussion). The
    user's word is on record before that wait too - the answer comes at once, and a
    second click finds it decided."""
    client, model = make_client({"Lead": [step(write(AGENTS, "A")), text("done")]})
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    a = talk(client, pid, permission_mode="full_auto")  # (the Lead writes)
    run_a = go(client, a)
    snap = until(client, a, lambda s: s["runs"][0]["status"] == "waiting_approval")
    change = snap["file_changes"][0]["id"]
    turn = on_loop(client, lambda: client.app.state.runner._turn_of(agent(snap, "Lead")["id"]))
    on_loop(client, lambda: asyncio.ensure_future(turn.acquire()))
    until_true(turn.locked, "the lead's turn is held")
    assert _at_once(client, f"/api/file-changes/{change}/approve")["status"] == "approved"
    assert client.post(f"/api/file-changes/{change}/approve").status_code == 409
    assert not (project_dir / AGENTS).exists()
    on_loop(client, turn.release)
    snap = wait_run(client, a, run_a)
    assert [c["status"] for c in snap["file_changes"]] == ["applied"]
    assert snap["runs"][0]["status"] == "completed"


@pytest.mark.parametrize("verdict", ["refuse", "fine"])
def test_another_agents_approved_steering_write_while_a_command_waits_is_not_the_commands(
    make_client, wait_run, project_dir, verdict, monkeypatch
):
    """A Tester's command waits on Full auto's judge; meanwhile the user takes the Coder's
    AGENTS.md in. Whatever the judge then says, AGENTS.md is the Coder's: not taken back, not asked
    about as the Tester's (it was: "Tester wrote `AGENTS.md` without naming it - Keep it?")."""
    from tests.fakes import Script, ScriptedExecutor
    from tests.test_parallel import SPAWN_BOTH, statuses
    from tests.test_spawn import begin, call

    client, _model = make_client(
        {
            "Lead": [SPAWN_BOTH, text("done")],
            "Coder": [step(call("write_file", {"path": AGENTS, "content": "x\n"}, "w")), text("A")],
            "Tester": [step(call("run_command", {"command": HARM}, "c")), text("B done")],
        },
        executor=ScriptedExecutor([Script(["1 passed\n"])]),
    )
    asked, release = held_judge(monkeypatch, verdict)
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    # (0.2.0: no git here - both work in the project itself, the Coder's AGENTS.md asked on the
    # change's own card)
    # (each agent's copy said too: on Linux 3.13 the Tester's was still None when the change and
    # the judge's call had come - its record is written a moment after it starts)
    snap = until(
        client,
        cid,
        lambda s: (
            s["file_changes"]
            and HARM in asked
            and all(agent(s, name)["copy"] for name in ("Coder", "Tester"))
        ),
    )
    card = snap["file_changes"][0]
    assert card["status"] == "proposed" and snap["merges"] == []
    assert agent(snap, "Coder")["copy"] == agent(snap, "Tester")["copy"] == {"state": "no_branch"}
    client.headers["Origin"] = ORIGIN
    assert client.post(f"/api/file-changes/{card['id']}/approve").status_code == 200
    until(client, cid, lambda s: statuses(s)["Coder"] == "completed")
    release.set()
    snap = wait_run(client, cid, run_id)
    assert snap["questions"] == [], snap["questions"]
    assert (project_dir / AGENTS).read_text(encoding="utf-8") == "x\n"
