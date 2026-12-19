"""An agent whose model is a CLI session: KOLONİ records and runs every tool it asks for."""

import asyncio
import json
import sqlite3
import sys
import threading
import time
from pathlib import Path

import pytest
from alembic import command

import app.toolbox.web
from app.agent.words import UNFINISHED
from app.config import load_settings
from app.llm.model_session import ClaudeSessionClient
from app.main import create_app
from app.teams.roles import BROWSER
from tests.conftest import Gate, scaled
from tests.fakes import Script, ScriptedExecutor, ScriptedModel
from tests.keyed import TestClient
from tests.test_agent_writes import wait_status
from tests.test_board import written
from tests.test_chat_flow import text
from tests.test_migration_0002 import _config
from tests.test_model_cli import gone
from tests.test_parallel import agent_copy, in_project, statuses, until
from tests.test_questions import OWN
from tests.test_spawn import begin, call, reported, role_id, spawn, step
from tests.test_team_requests_scenarios import API, LEADS, WEB, two_teams
from tests.turn_helpers import HeldClock

FAKE = [sys.executable, str(Path(__file__).with_name("fake_session_cli.py"))]


@pytest.fixture
def session_app(settings_env, tmp_path):
    """An app whose provider "Session" is a stand-in CLI following a script."""
    opened = []
    record = tmp_path / "record.json"
    plan = tmp_path / "plan.json"

    def make(script, default_steps=(), executor=None, **more):
        plan.write_text(
            json.dumps({"record": str(record), "script": script, **more}), encoding="utf-8"
        )
        cli = ClaudeSessionClient(launcher=FAKE, timeout=30, env={"FAKE_CLI_PLAN": str(plan)})
        default = ScriptedModel(
            default_steps if isinstance(default_steps, dict) else list(default_steps),
            model_id="big-model",
        )
        app = create_app(
            load_settings(settings_env),
            model=default,
            clients={"Session": cli},
            executors=executor.factory if executor else None,
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        provider = client.post("/api/providers", json={"name": "Session", "kind": "claude_cli"})
        assert provider.status_code == 201, provider.text
        return client, provider.json(), default

    def rescript(script, **more):
        plan.write_text(
            json.dumps({"record": str(record), "script": script, **more}), encoding="utf-8"
        )

    make.rescript = rescript
    make.record = lambda: json.loads(record.read_text(encoding="utf-8"))
    yield make
    for client in opened:
        client.__exit__(None, None, None)


def start(client, project_dir, provider, mode="full_auto", content="what does it print?"):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": mode,
            "provider_id": provider["id"] if provider else None,
            "lead_hands_code": False,
        },  # (the Lead writes itself: slice 48 off)
        headers=OWN,
    )  # a level is raised only from the app's own page
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()["run"]
    return cid, run["id"]


def test_a_session_turn_is_recorded_like_any_other(session_app, wait_run, project_dir):
    client, provider, default = session_app(
        [
            {"say": "Let me look."},
            {"call": "read_file", "args": {"path": "hello.py"}},
            {"say": "It prints hi."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)

    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    user, first, last = snap["messages"]
    assert (first["content"], last["content"]) == ("Let me look.", "It prints hi.")
    assert {first["status"], last["status"]} == {"complete"}
    (call,) = snap["tool_calls"]
    # the call hangs off the message the model wrote before making it
    assert (call["name"], call["status"], call["message_id"]) == (
        "read_file",
        "succeeded",
        first["id"],
    )
    assert "print('hi')" in call["result"]
    agent = snap["agents"][0]
    assert (agent["provider_name"], agent["status"]) == ("Session", "completed")
    assert (agent["input_tokens"], agent["output_tokens"]) == (500, 40)
    assert (snap["runs"][0]["input_tokens"], snap["runs"][0]["output_tokens"]) == (500, 40)
    assert len(default.calls) == 0  # nothing went to the other model

    seen = session_app.record()
    assert "print('hi')" in seen["results"][0]["content"][0]["text"]  # the CLI got the result
    assert seen["tools"] == [
        "list_dir",
        "read_file",
        "search",
        "view_image",
        "write_file",
        "edit_file",
        "run_command",
        *BROWSER,
        "diagram_image",
        "show",
        "web_search",
        "http_request",
        "read_page",
        "spawn_agent",
        "create_role",
        "add_skill",
        "ask_user",
        "ask_folder",
        "ask_secret",
        "message_agent",
        "discuss",
        "read_backlog",
        "add_task",
        "change_task",
        "assess_task",
        "run_checks",  # (0.1.9: KOLONİ's checks now, the Orchestrator's at its own work)
        "read_status",  # (0.1.9: KOLONİ's records of the project, read)
        "post_note",
        "read_notes",
        "remember",
        "recall",
        "stop_agent",  # (0.1.11: one it opened, alone)
        "agents_at_work",  # (0.1.11: who of them is at work)
        "ask_advisor",  # (0.1.11: a second model's advice)
        "note_decision",  # (0.1.11: a row of Decided for you)
        "suggest_preference",  # (the user's words, a line for their preferences)
        "take_in",  # (0.2.0: an agent's work goes into the project by the Orchestrator's word)
        "recall_output",
        "command_output",  # (0.1.8: a session is given its tools once, before it serves any)
        "stop_command",
    ]
    document = json.loads(seen["stdin"][seen["stdin"].index("\n\n{") + 2 :])
    assert "You are the Orchestrator (the role 'Lead') agent" in document["instructions"]
    assert document["conversation"] == [{"role": "user", "content": "what does it print?"}]


def test_a_change_waits_for_approval_and_the_cli_waits_with_it(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [
            {"call": "write_file", "args": {"path": ".github/AGENTS.md", "content": "new\n"}},
            {"say": "Written."},
        ]
    )
    # (.github/: a write that waits on its card at Full auto - AGENTS.md alone does not)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_status(client, cid, "waiting_approval")
    change = snap["file_changes"][0]
    assert change["status"] == "proposed" and not (project_dir / ".github/AGENTS.md").exists()
    assert snap["messages"][-1]["content"] == ""  # a call with nothing said before it
    client.post(f"/api/file-changes/{change['id']}/approve")
    snap = wait_run(client, cid, run_id)
    assert (project_dir / ".github/AGENTS.md").read_bytes() == b"new\n"
    assert session_app.record()["results"][0]["content"][0]["text"].startswith(
        "applied: .github/AGENTS.md"
    )
    # (Under the answer, KOLONİ's line on where the work is: B-205.)
    assert [m["content"] for m in snap["messages"] if m["role"] != "checked"][-2:] == [
        "Written.",
        "In the project: .github/AGENTS.md (+1 −0).",
    ]


def test_a_declined_change_goes_back_to_the_cli_as_the_users_decision(
    session_app, wait_run, project_dir
):
    client, provider, _ = session_app(
        [
            {"call": "write_file", "args": {"path": ".github/AGENTS.md", "content": "x"}},
            {"say": "Understood."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    change = wait_status(client, cid, "waiting_approval")["file_changes"][0]
    client.post(f"/api/file-changes/{change['id']}/reject")
    snap = wait_run(client, cid, run_id)
    result = session_app.record()["results"][0]
    assert result["isError"] is True and "not a tool error" in result["content"][0]["text"]
    assert (
        snap["tool_calls"][0]["status"] == "denied"
        and not (project_dir / ".github/AGENTS.md").exists()
    )


def test_a_tool_outside_the_role_is_neither_listed_nor_run(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [{"call": "write_file", "args": {"path": "x.txt", "content": "x"}}, {"say": "ok"}]
    )
    client.patch(f"/api/roles/{role_id(client, 'Lead')}", json={"tools": ["read_file"]})
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    seen = session_app.record()
    # (show and recall_output: every agent's at its own work)
    assert seen["tools"] == ["read_file", "show", "recall_output"]
    # a tool that was not offered is refused at the door: nothing is recorded or run
    assert (
        "write_file is not one of the tools offered here"
        in seen["results"][0]["content"][0]["text"]
    )
    assert snap["tool_calls"] == [] and not (project_dir / "x.txt").exists()


def test_stop_ends_the_cli_and_settles_what_was_open(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [
            {"say": "Working."},
            {"call": "write_file", "args": {"path": ".github/AGENTS.md", "content": "x"}},
            {"hang": True},
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    wait_status(client, cid, "waiting_approval")
    pid = session_app.record()["pid"]
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "cancelled"
    assert snap["file_changes"][0]["status"] == "rejected"
    assert snap["tool_calls"][0]["status"] == "interrupted"
    assert snap["agents"][0]["status"] == "cancelled"
    assert all(m["status"] == "complete" for m in snap["messages"])
    assert gone(pid)


# --- KOLONİ's own calls a CLI no longer waits for (seen 20 Nov, Codex as the Orchestrator:
# run_command, wait_for_team, message_agent stayed "running" after its turn completed) ---------


def one_call(snap, name):
    (found,) = [t for t in snap["tool_calls"] if t["name"] == name]
    return found


def cut(found):
    return (found["status"], found["result"], bool(found["ended_at"]))


def running_command(snap):
    return [c["status"] for c in snap["commands"]] == ["running"]


def test_a_command_still_running_as_the_clis_turn_ends_is_closed_with_it(
    session_app, wait_run, project_dir, tmp_path
):
    go = tmp_path / "go"
    executor = ScriptedExecutor([Script(hold=Gate())])
    client, provider, _ = session_app(
        [
            {"send": "run_command", "args": {"command": "pytest -q"}},
            {"wait_for": str(go)},
            {"say": "Done without it."},
        ],
        executor=executor,
    )
    cid, run_id = start(client, project_dir, provider)
    until(client, cid, running_command, timeout=20)  # (its CLI started as a process first)
    go.touch()  # (its turn ends: its tool server closes with the call still open)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert cut(one_call(snap, "run_command")) == ("interrupted", UNFINISHED, True), snap[
        "tool_calls"
    ]
    # What it ran is stopped with it, as by Stop.
    (command,) = snap["commands"]
    assert command["status"] == "killed" and executor.killed == [command["id"]], command


def test_a_call_its_cli_gives_up_on_is_closed_at_once_and_the_cli_goes_on(
    session_app, wait_run, project_dir, tmp_path
):
    go, on = tmp_path / "go", tmp_path / "on"
    executor = ScriptedExecutor([Script(hold=Gate())])
    client, provider, _ = session_app(
        [
            {"send": "run_command", "args": {"command": "pytest -q"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"wait_for": str(on)},
            {"call": "list_dir"},
            {"say": "Went on."},
        ],
        executor=executor,
    )
    cid, run_id = start(client, project_dir, provider)
    until(client, cid, running_command, timeout=20)  # (its CLI started as a process first)
    go.touch()  # (MCP's notifications/cancelled, as its own tool timeout sends it)
    snap = until(
        client, cid, lambda s: one_call(s, "run_command")["status"] != "running", timeout=10
    )
    assert snap["runs"][0]["status"] == "running"  # closed while its turn goes on
    assert cut(one_call(snap, "run_command")) == ("interrupted", UNFINISHED, True)
    on.touch()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert one_call(snap, "list_dir")["status"] == "succeeded"  # its next call was not held up
    assert [c["status"] for c in snap["commands"]] == ["killed"]
    assert "late" not in session_app.record()  # nothing is answered to a call given up on


def test_a_team_lead_that_gives_up_waiting_for_another_team_is_at_work_again(
    session_app, wait_run, project_dir, tmp_path
):
    go, on, api = tmp_path / "go", tmp_path / "on", Gate()
    client, provider, _ = session_app(
        [
            {"send": "wait_for_team", "args": {"team": API}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"wait_for": str(on)},
            {"say": "web done"},
        ],
        default_steps={
            "Lead": [LEADS, text("done")],
            "Backend / API lead": [api.step(text("api done"))],
        },
    )
    client.headers["Origin"] = OWN["Origin"]
    lead = client.get("/api/teams").json()
    lead = next(team["lead"]["id"] for team in lead if team["name"] == WEB)
    assert (
        client.patch(f"/api/roles/{lead}", json={"provider_id": provider["id"]}).status_code == 200
    )
    cid, run_id = two_teams(client, project_dir)

    def waiter(snap):
        return next((a for a in snap["agents"] if a["name"] == "Web app lead"), {"status": None})

    until(
        client,
        cid,
        lambda s: (
            [t["status"] for t in s["tool_calls"] if t["name"] == "wait_for_team"] == ["running"]
            and waiter(s)["status"] == "waiting"
        ),
        timeout=20,
    )
    go.touch()
    # (`_handing_over` took every cancel for a Stop: it stayed "waiting" while its CLI went on)
    snap = until(
        client,
        cid,
        lambda s: (
            one_call(s, "wait_for_team")["status"] != "running" and waiter(s)["status"] != "waiting"
        ),
        timeout=10,
    )
    assert (cut(one_call(snap, "wait_for_team")), waiter(snap)["status"]) == (
        ("interrupted", UNFINISHED, True),
        "running",
    )
    on.touch()
    api.release()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert waiter(snap)["status"] == "completed"


def test_an_agent_whose_cli_gives_up_waiting_for_a_file_is_at_work_again(
    session_app, wait_run, project_dir, tmp_path
):
    go, on, holds = tmp_path / "go", tmp_path / "on", Gate()
    client, provider, _ = session_app(
        [
            {"send": "write_file", "args": {"path": "hello.py", "content": "print('two')\n"}},
            {"wait_for": str(go)},
            {"cancel": True},
            {"wait_for": str(on)},
            {"say": "Went on."},
        ],
        default_steps=[
            step(
                call(
                    "edit_file",
                    {"path": "hello.py", "old_string": "'hi'", "new_string": "'one'"},
                    "e",
                )
            ),
            holds.step(text("done")),
        ],
    )
    first, one = start(client, project_dir, None)
    holds.wait_partial()  # (its Lead holds hello.py, which it changed)
    second, other = start(client, project_dir, provider)

    def lead(snap):
        return snap["agents"][0] if snap["agents"] else {"status": None}

    until(client, second, lambda s: lead(s)["status"] == "blocked", timeout=20)
    go.touch()
    # (Review of the slice: only "waiting" was taken back - it stayed "blocked", for no file.)
    snap = until(
        client,
        second,
        lambda s: (
            one_call(s, "write_file")["status"] != "running" and lead(s)["status"] != "blocked"
        ),
        timeout=10,
    )
    assert (cut(one_call(snap, "write_file")), lead(snap)["status"], lead(snap)["waiting_for"]) == (
        ("interrupted", UNFINISHED, True),
        "running",
        None,
    )
    on.touch()
    assert wait_run(client, second, other)["runs"][0]["status"] == "completed"
    holds.release()
    assert wait_run(client, first, one)["runs"][0]["status"] == "completed"


def test_a_message_whose_reply_the_cli_stopped_waiting_for_is_closed_with_the_turn(
    session_app, wait_run, project_dir, tmp_path, monkeypatch, gate
):
    # (the Coder's CLI asks the finished Reviewer - one at work, waiting for its sub-agents
    # too, is handed a note at its next step since F640, and takes no answer turn)
    go, held = tmp_path / "go", threading.Event()
    client, provider, _ = session_app(
        [
            {"send": "message_agent", "args": {"to": "Reviewer", "message": "ok?"}},
            {"wait_for": str(go)},
            {"say": "A done"},
        ],
        default_steps={
            "Lead": [
                step(call("spawn_agent", {"role": "Reviewer", "task": "do R"}, "s1")),
                gate.step(step(call("spawn_agent", {"role": "Coder", "task": "do A"}, "s2"))),
                text("done"),
            ],
            "Reviewer": [
                text("R done"),
                step(call("recall", {"query": "the plan"}, "r1")),
                text("my answer"),
            ],
        },
    )

    def held_up(*_asked):
        held.wait(scaled(60))
        return ""

    # (The Reviewer's answer looks in the memory and is held there: a call of its own is open.)
    monkeypatch.setattr(client.app.state.runner, "_recall", held_up)
    assert (
        client.patch(
            f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]}
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    try:
        gate.wait_partial()  # (the Coder is opened once the Reviewer has finished)
        until(client, cid, lambda s: statuses(s).get("Reviewer") == "completed", timeout=20)
        gate.release()
        until(
            client,
            cid,
            lambda s: (
                [t["status"] for t in s["tool_calls"] if t["name"] in ("message_agent", "recall")]
                == ["running", "running"]
            ),
            timeout=20,
        )
        go.touch()  # (the Coder's turn ends, its message's reply never came)
        snap = wait_run(client, cid, run_id)
    finally:
        held.set()
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (Review of the slice: the answer turn cut off left its recall "running" for good.)
    assert [cut(one_call(snap, name)) for name in ("message_agent", "recall")] == [
        ("interrupted", UNFINISHED, True)
    ] * 2, snap["tool_calls"]
    spawns = [t["status"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert spawns == ["succeeded"] * 2
    assert statuses(snap) == {"Lead": "completed", "Reviewer": "completed", "Coder": "completed"}


def test_a_request_its_cli_gave_up_on_on_its_way_is_interrupted(
    session_app, wait_run, project_dir, tmp_path, monkeypatch
):
    on_its_way, go, on = threading.Event(), tmp_path / "go", tmp_path / "on"

    async def hangs(*_asked):
        on_its_way.set()
        await asyncio.Event().wait()

    # (No test touches the network: the name and the request are stood in for.)
    monkeypatch.setattr(app.toolbox.web, "resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(app.toolbox.web, "raw", hangs)
    client, provider, _ = session_app(
        [
            {
                "send": "http_request",
                # (a header of its own: asked at Full auto, where a bare GET goes unasked)
                "args": {"method": "GET", "url": "https://example.com/x", "headers": {"X": "1"}},
            },
            {"wait_for": str(go)},
            {"cancel": True},
            {"wait_for": str(on)},
            {"say": "Went on."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = until(
        client, cid, lambda s: [w["status"] for w in s["web_requests"]] == ["proposed"], timeout=20
    )
    assert (
        client.post(
            f"/api/web-requests/{snap['web_requests'][0]['id']}/approve",
            json={"remember": False},
            headers=OWN,
        ).status_code
        == 200
    )
    assert on_its_way.wait(scaled(10))
    go.touch()
    # Not left "approved", which is what one that went out is: "interrupted", as its call.
    snap = until(
        client, cid, lambda s: one_call(s, "http_request")["status"] != "running", timeout=10
    )
    assert (
        [w["status"] for w in snap["web_requests"]],
        one_call(snap, "http_request")["status"],
        snap["runs"][0]["status"],
    ) == (["interrupted"], "interrupted", "running")
    on.touch()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def test_a_cli_that_fails_fails_the_turn_with_its_reason(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [{"say": "Starting."}, {"exit": 3, "stderr": "not signed in"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "failed" and "not signed in" in snap["runs"][0]["error"]
    assert snap["messages"][-1]["content"] == "Starting."  # what it said is kept


def test_the_next_turn_hands_the_cli_the_whole_conversation(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [
            {"say": "Let me look."},
            {"call": "read_file", "args": {"path": "hello.py"}},
            {"say": "It prints hi."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    session_app.rescript([{"say": "Still hi."}])
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "and now?"}).json()
    wait_run(client, cid, second["run"]["id"])
    seen = session_app.record()["stdin"]
    conversation = json.loads(seen[seen.index("\n\n{") + 2 :])["conversation"]
    # (and after the turn, KOLONİ's record of it: K-gecmis-zengin)
    assert [m["role"] for m in conversation] == [
        "user",
        "assistant",
        "tool",
        "assistant",
        "user",
        "user",
    ]
    assert conversation[-2]["content"].endswith('- files read: "hello.py"')
    assert conversation[1]["tool_calls"][0]["function"]["name"] == "read_file"
    assert "print('hi')" in conversation[2]["content"]
    assert conversation[-1]["content"] == "and now?"


def test_a_sub_agent_can_run_as_a_session(session_app, wait_run, project_dir):
    client, provider, default = session_app(
        [{"call": "read_file", "args": {"path": "hello.py"}}, {"say": "Looks fine."}],
        default_steps=[spawn("Reviewer", "Review hello.py"), text("The reviewer is happy.")],
    )
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    lead, reviewer = snap["agents"]
    assert (lead["provider_name"], reviewer["provider_name"]) == ("Local", "Session")
    assert (reviewer["status"], reviewer["report"]) == ("completed", "Looks fine.")
    read = next(t for t in snap["tool_calls"] if t["name"] == "read_file")
    assert read["agent_id"] == reviewer["id"]
    seen = session_app.record()
    # the Reviewer's own - run_command its tile (k-dokum-21) - with ask_secret, command_output
    # and stop_command, which come with it
    assert seen["tools"] == [
        "list_dir",
        "read_file",
        "search",
        "view_image",
        "run_command",
        "show",
        "ask_user",
        "ask_secret",
        "message_agent",
        "post_note",
        "read_notes",
        "remember",
        "recall",
        "recall_output",
        "command_output",
        "stop_command",
    ]
    document = json.loads(seen["stdin"][seen["stdin"].index("\n\n{") + 2 :])
    assert document["conversation"] == [{"role": "user", "content": "Review hello.py"}]
    assert "Reviewer sub-agent" in document["instructions"]
    assert reported(default.calls[1][-1]["content"]) == "Reviewer finished.\n\nLooks fine."


def test_a_session_lead_can_open_a_sub_agent_on_another_model(session_app, wait_run, project_dir):
    client, provider, default = session_app(
        [
            {"call": "spawn_agent", "args": {"role": "Reviewer", "task": "Review hello.py"}},
            {"say": "Reviewed."},
        ],
        default_steps=[text("No problems.")],
    )
    # the Reviewer has a model of its own; without one it would follow the conversation
    local = client.get("/api/providers").json()[0]
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": local["id"]})
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [a["provider_name"] for a in snap["agents"]] == ["Session", "Local"]
    assert reported(session_app.record()["results"][0]["content"][0]["text"]) == (
        "Reviewer finished.\n\nNo problems."
    )
    assert snap["runs"][0]["status"] == "completed"


# --- settings ---------------------------------------------------------------------


def test_each_kind_runs_the_way_it_safely_can(client):
    def add(**body):
        return client.post("/api/providers", json=body)

    claude = add(name="Claude", kind="claude_cli").json()
    assert claude["mode"] == "session"  # the default for Claude Code
    assert add(name="Claude steps", kind="claude_cli", mode="step").json()["mode"] == "step"
    assert add(name="Qoder", kind="qoder_cli").status_code == 422  # (0.1.8: no longer run)
    assert add(name="Codex", kind="codex_cli").json()["mode"] == "session"

    # On a model server of the user's too (0.1.10: Codex step by step is cut, and refused).
    def local(**body):  # (an address is set from the app's own page only)
        return client.post(
            "/api/providers",
            headers={"Origin": "http://127.0.0.1:8790"},
            json={"kind": "codex_cli", "base_url": "http://127.0.0.1:8080/v1", **body},
        ).json()["mode"]

    assert local(name="Codex local") == "session"
    assert local(name="Codex local n", mode="native") == "native"
    assert client.get("/api/providers").json()[0]["mode"] is None  # an HTTP provider has none
    # A session too since 7 Nov 2026 (its patch tool declined); not reading only, agy's way.
    assert add(name="Codex session", kind="codex_cli", mode="session").json()["mode"] == "session"
    for way in ("reads", "step"):
        refused = add(name=f"Codex {way}", kind="codex_cli", mode=way)
        assert refused.status_code == 422 and "Codex" in refused.json()["detail"]
    assert (
        client.patch(f"/api/providers/{claude['id']}", json={"mode": "step"}).json()["mode"]
        == "step"
    )
    assert client.patch(f"/api/providers/{claude['id']}", json={"mode": "nope"}).status_code == 422


def test_the_right_client_is_built_for_kind_and_mode(settings):
    from app.db.models import Provider
    from app.llm.model_cli import ClaudeCliClient
    from app.llm.model_native import CodexSessionClient
    from app.llm.model_session import ClaudeSessionClient as Session
    from app.llm.providers import Providers

    providers = Providers(settings)
    cases = [
        ("claude_cli", "session", Session),
        ("claude_cli", "step", ClaudeCliClient),
        ("codex_cli", "step", CodexSessionClient),  # (0.1.10: its step by step is cut)
        ("codex_cli", "session", CodexSessionClient),
        ("codex_cli", "reads", CodexSessionClient),
    ]  # a stray value runs the kind's default
    for kind, mode, expected in cases:
        row = Provider(id=f"{kind}-{mode}", name=f"{kind}-{mode}", kind=kind, mode=mode)
        assert type(providers.client(row, None)) is expected


def test_qoder_is_not_offered_on_the_first_start_though_installed(settings_env, tmp_path):
    settings_env["KOLONI_DETECT_CLI"] = "1"
    found = {"qodercli": str(tmp_path / "qodercli.exe"), "claude": str(tmp_path / "claude.exe")}
    app = create_app(load_settings(settings_env), model=ScriptedModel([]), which=found.get)
    with TestClient(app, base_url="http://127.0.0.1:8790") as client:
        listed = [(p["name"], p["kind"], p["mode"]) for p in client.get("/api/providers").json()]
    assert listed == [
        ("Local", "openai_compat", None),
        ("Claude Code", "claude_cli", "session"),
    ]


def test_migration_0006_and_back(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, "0005")
    at = "2026-10-05 10:00:00"
    with sqlite3.connect(db) as conn:
        for id, kind in (("a", "claude_cli"), ("b", "codex_cli"), ("c", "openai_compat")):
            conn.execute(
                "INSERT INTO providers (id, name, kind, position, created_at, updated_at) "
                "VALUES (?, ?, ?, 0, ?, ?)",
                (id, id, kind, at, at),
            )
    command.upgrade(cfg, "head")
    with sqlite3.connect(db) as conn:
        assert dict(conn.execute("SELECT id, mode FROM providers")) == {
            "a": "session",
            "b": "step",
            "c": None,
        }
    command.downgrade(cfg, "0005")
    with sqlite3.connect(db) as conn:
        columns = [row[1] for row in conn.execute("PRAGMA table_info(providers)")]
        assert "mode" not in columns
        assert conn.execute("SELECT count(*) FROM providers").fetchone()[0] == 3


# --- review fixes -----------------------------------------------------------------


def test_a_cli_that_dies_while_a_change_waits_leaves_nothing_open(
    session_app, wait_run, project_dir, tmp_path
):
    # (it dies once its card is up - not a fixed second after its call: on a busy CI runner the
    # card came after that second, and the run failed before it ever waited)
    die = tmp_path / "die"
    client, provider, _ = session_app(
        [
            {
                "call_then_die": "write_file",
                "args": {"path": ".github/AGENTS.md", "content": "x"},
                "wait_for": str(die),
            }
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    change = wait_status(client, cid, "waiting_approval")["file_changes"][0]
    die.touch()
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "failed" and "crashed" in snap["runs"][0]["error"]
    # nothing is left asking for a decision that can no longer be given
    assert snap["file_changes"][0]["status"] == "rejected"
    assert snap["tool_calls"][0]["status"] == "interrupted"
    assert client.post(f"/api/file-changes/{change['id']}/approve").status_code == 409
    assert not (project_dir / ".github/AGENTS.md").exists()


def test_a_bug_in_a_tool_fails_the_turn_with_the_bug_and_settles_the_call(
    session_app, wait_run, project_dir, monkeypatch
):
    def boom(*args):
        raise RuntimeError("database is locked")

    monkeypatch.setattr("app.agent.run_read_tool", boom)
    client, provider, _ = session_app(
        [{"call": "read_file", "args": {"path": "hello.py"}}, {"hang": True}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=20)
    assert snap["runs"][0]["status"] == "failed"
    assert "database is locked" in snap["runs"][0]["error"]
    assert snap["tool_calls"][0]["status"] == "interrupted"


def test_a_session_sub_agent_that_dies_fails_alone_and_cleanly(session_app, wait_run, project_dir):
    from sqlalchemy import select

    from app.db.models import Agent
    from tests.test_question_to_orchestrator import when

    holder: dict = {}

    def failed():
        with holder["runner"]._factory() as session:
            return session.scalar(select(Agent.status).where(Agent.name == "Reviewer")) == "failed"

    client, provider, default = session_app(
        [{"call_then_die": "ask_user", "args": {"question": "Strict?"}, "after": 1}],
        # (k-soru: its question goes to the Orchestrator, whose wait for it in its call the question
        # ends; it dies before any answer, and its report comes after)
        default_steps=[spawn("Reviewer"), when(failed, text("carrying on")), text("it failed")],
    )
    holder["runner"] = client.app.state.runner
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=20)
    reviewer = snap["agents"][1]
    assert reviewer["status"] == "failed" and "crashed" in reviewer["error"]
    assert snap["questions"] == []
    assert {t["status"] for t in snap["tool_calls"] if t["agent_id"] == reviewer["id"]} == {
        "interrupted"
    }
    assert snap["runs"][0]["status"] == "completed"  # the lead went on


def test_a_server_shutdown_in_the_middle_of_a_session_settles_it(session_app, project_dir):
    client, provider, _ = session_app(
        [
            {"say": "Working."},
            {"call": "write_file", "args": {"path": ".github/AGENTS.md", "content": "x"}},
            {"hang": True},
        ]
    )
    cid, _run_id = start(client, project_dir, provider, mode="full_auto")
    wait_status(client, cid, "waiting_approval")
    pid = session_app.record()["pid"]
    client.portal.call(client.app.state.runner.shutdown)
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["runs"][0]["status"] == "interrupted"
    assert snap["file_changes"][0]["status"] == "rejected"
    assert snap["tool_calls"][0]["status"] == "interrupted"
    assert gone(pid)


def test_parallel_calls_are_all_recorded_and_run(session_app, wait_run, project_dir):
    client, provider, _ = session_app(
        [
            {"say": "Two at once."},
            {
                "parallel": [
                    {"call": "read_file", "args": {"path": "hello.py"}},
                    {"call": "list_dir"},
                ]
            },
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert sorted((t["name"], t["status"]) for t in snap["tool_calls"]) == [
        ("list_dir", "succeeded"),
        ("read_file", "succeeded"),
    ]
    assert snap["messages"][-1]["content"] == "Done."


def test_setting_no_mode_leaves_the_mode_as_it_is(client):
    claude = client.post(
        "/api/providers", json={"name": "Claude", "kind": "claude_cli", "mode": "step"}
    ).json()
    kept = client.patch(f"/api/providers/{claude['id']}", json={"mode": None, "name": "C"}).json()
    assert kept["mode"] == "step"


# --- agents talking (slice 8) ---------------------------------------------------


def test_a_session_agent_messages_its_child(session_app, wait_run, project_dir):
    client, provider, default = session_app(
        [
            {"call": "spawn_agent", "args": {"role": "Reviewer", "task": "Review hello.py"}},
            {"call": "message_agent", "args": {"to": "Reviewer", "message": "And the tests?"}},
            {"say": "All reviewed."},
        ],
        default_steps=[text("Looks fine."), text("There are none.")],
    )
    local = next(p for p in client.get("/api/providers").json() if p["name"] != "Session")
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": local["id"]})
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = session_app.record()
    assert "message_agent" in seen["tools"]  # offered at the start, before anyone exists
    assert [reported(r["content"][0]["text"]) for r in seen["results"]] == [
        "Reviewer finished.\n\nLooks fine.",
        "Reviewer replied:\n\nThere are none.",
    ]
    assert default.calls[1][-1]["content"] == (
        "Message from Lead (the agent you work for):\n\nAnd the tests?"
    )
    assert [m["kind"] for m in snap["channel_messages"]] == ["task", "report", "message", "reply"]
    assert snap["agents"][1]["report"] == "There are none."


def test_a_session_sub_agent_takes_another_turn_on_a_message(session_app, wait_run, project_dir):
    from tests.test_spawn import call, step

    client, provider, default = session_app(
        [{"say": "Looks fine."}],
        default_steps=[
            spawn("Reviewer", "Review hello.py"),
            step(call("message_agent", {"to": "Reviewer", "message": "Look again"}, "m1")),
            text("done"),
        ],
    )
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert default.calls[2][-1]["content"] == "Reviewer replied:\n\nLooks fine."
    # the second run of the CLI was given the whole of the Reviewer's conversation
    document = session_app.record()["stdin"]
    assert "Message from Lead (the agent you work for)" in document and "Look again" in document
    assert "Review hello.py" in document


# --- agents at the same time (slice 9) --------------------------------------------


def _local(client):
    return next(p for p in client.get("/api/providers").json() if p["name"] != "Session")


def test_a_session_opens_two_sub_agents_at_once(session_app, wait_run, project_dir):
    from tests.conftest import Gate

    a, b = Gate(), Gate()
    client, provider, default = session_app(
        [
            {
                "parallel": [
                    {"call": "spawn_agent", "args": {"role": "Coder", "task": "do A"}},
                    {"call": "spawn_agent", "args": {"role": "Tester", "task": "do B"}},
                ]
            },
            {"say": "Both started."},
        ],
        default_steps={"Coder": [a.step(text("A done"))], "Tester": [b.step(text("B done"))]},
        later_script=[{"say": "Both done."}],
        later_when="B done",
    )
    for role in ("Coder", "Tester"):
        client.patch(
            f"/api/roles/{role_id(client, role)}", json={"provider_id": _local(client)["id"]}
        )
    cid, run_id = start(client, project_dir, provider)
    a.wait_partial()
    b.wait_partial()  # both at work; each call was answered as it opened (K-paralel-spawn)
    for _ in range(400):  # (its CLI's turn over, it waits for them)
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["agents"][0]["status"] == "waiting":
            break
        time.sleep(0.02)
    assert {x["name"]: x["status"] for x in snap["agents"]} == {
        "Lead": "waiting",
        "Coder": "running",
        "Tester": "running",
    }
    a.release()
    b.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Their reports came after, as notes, read in a run of the CLI after its turn.
    # (no git here: each works in the project itself, and its report says so)
    assert sorted(reported(m["content"]) for m in snap["messages"] if m["role"] == "agent") == [
        "Coder finished.\n\nA done" + in_project("Coder"),
        "Tester finished.\n\nB done" + in_project("Tester"),
    ]
    assert agent_copy(snap, "Coder") == agent_copy(snap, "Tester") == {"state": "no_branch"}
    assert snap["messages"][-1]["content"] == "Both done."


def test_a_note_reaches_a_session_with_its_next_result(session_app, wait_run, project_dir):
    from app.agent.lead_questions import LEAD_ANSWER
    from tests.test_question_to_orchestrator import asked, tell, when
    from tests.test_spawn import call, step

    # The Reviewer is a CLI session waiting on the Orchestrator's answer (k-soru); the Tester
    # leaves it a note. (Spare steps: its wait for the Tester may end with the question too.)
    holder: dict = {}
    go: list = []
    client, provider, default = session_app(
        [{"call": "ask_user", "args": {"question": "Strict?"}}, {"say": "Reviewed."}],
        default_steps={
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "Review hello.py"}, "s1"),
                    call("spawn_agent", {"role": "Tester", "task": "Run the tests"}, "s2"),
                ),
                when(lambda: bool(go), tell("Reviewer", "yes")),
                *[text("done")] * 4,
            ],
            "Tester": [
                step(call("message_agent", {"to": "Reviewer", "message": "tests pass"}, "n")),
                text("B done"),
            ],
        },
    )
    holder["runner"] = client.app.state.runner
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None, mode="full_auto")
    # (its question is on record a moment before it shows "waiting" - and a snapshot read before
    # the question came is older still: wait for all three, read once, it failed 2 runs in 20 here)
    seen: list = []

    def ready():
        snap = client.get(f"/api/conversations/{cid}").json()
        status = {x["name"]: x["status"] for x in snap["agents"]}
        seen.append((status.get("Tester"), status.get("Reviewer"), asked(holder)()))
        return seen[-1] == ("completed", "waiting", True) and snap

    deadline = time.monotonic() + scaled(20)
    while not (snap := ready()):
        assert time.monotonic() < deadline, seen[-5:]
        time.sleep(0.02)
    left = next(t for t in snap["tool_calls"] if t["name"] == "message_agent")
    # K-lead-bekliyor: one that asks the user is shown "waiting", yet for a message it is at
    # work as before - not an answer turn, which would leave a CLI out of reach (`_reachable`)
    assert left["result"].startswith("noted: Reviewer is at work"), left
    go.append(1)  # (the Orchestrator answers it now)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    got = session_app.record()["results"][0]["content"][0]["text"]
    answered = LEAD_ANSWER.format(answer='"yes"')
    assert got.startswith(f"{answered}\n\nMessage from Tester (another agent"), got
    assert got.endswith("tests pass")
    note = next(
        m for m in snap["messages"] if m["role"] == "agent" and m["content"] == "tests pass"
    )
    assert note["delivered_at"] is not None


def _begin(client, project_dir, provider, mode, content="go", **settings):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(
        f"/api/conversations/{cid}",
        json={
            "permission_mode": mode,
            "provider_id": provider["id"] if provider else None,
            "lead_hands_code": False,
            **settings,
        },
        headers=OWN,
    )  # (the Lead writes: 48 off)
    assert patched.status_code == 200, patched.text
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": content}).json()["run"]
    return cid, run["id"]


def test_the_turn_stops_waiting_when_the_agent_that_asked_is_gone(
    session_app, wait_run, project_dir, gate
):
    from tests.test_spawn import call, step

    # A session Reviewer asks the user and dies before the answer. Later the Lead's own
    # question is answered: the turn is at work again, not still "waiting for approval".
    # (0.2.1: the Lead's own question in place of its edit's card - at Full auto its write of
    # AGENTS.md waits on nothing)
    client, provider, default = session_app(
        [{"call_then_die": "ask_user", "args": {"question": "Strict?"}, "after": 1}],
        default_steps={
            "Lead": [
                spawn("Reviewer", "Review hello.py"),
                step(call("ask_user", {"question": "Ship it?"}, "q")),
                gate.step(text("done")),
                *[text("Reviewer is gone.")] * 2,  # (its report may come after: k-soru)
            ],
        },
    )
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    # (the Reviewer's question goes to the Orchestrator - k-soru -, whose wait for it it ends)
    client.app.state.runner.call_later = HeldClock()
    cid, run_id = _begin(client, project_dir, None, "full_auto")
    snap = until(client, cid, lambda s: any(q["question"] == "Ship it?" for q in s["questions"]))
    (mine,) = [q for q in snap["questions"] if q["question"] == "Ship it?"]
    answered = client.post(
        f"/api/questions/{mine['id']}/answer", json={"answer": "yes"}, headers=OWN
    )
    assert answered.status_code == 200, answered.text
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["runs"][0]["status"] == "running"
    gate.release()
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"


def test_an_answer_that_fails_leaves_the_sessions_own_pending_change_alone(
    session_app, wait_run, project_dir, gate
):
    from tests.test_spawn import call, step

    # The Lead, a CLI session, has asked for a sub-agent and an edit at once; the edit
    # waits for approval. Its Coder asks it something and the answering CLI dies.
    client, provider, default = session_app(
        [
            {
                "parallel": [
                    {"call": "spawn_agent", "args": {"role": "Coder", "task": "Fix the greeting"}},
                    {"call": "write_file", "args": {"path": ".github/AGENTS.md", "content": "x\n"}},
                ]
            },
            {"say": "All done."},
        ],
        default_steps={
            "Coder": [
                step(call("message_agent", {"to": "Lead", "message": "Which file?"}, "m1")),
                gate.step(text("Went on alone.")),
            ]
        },
        answer_script=[{"exit": 3, "stderr": "boom"}],
        later_script=[{"say": "Read it."}],
        later_when="Went on alone.",
    )
    client.patch(
        f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": _local(client)["id"]}
    )
    cid, run_id = _begin(client, project_dir, provider, "full_auto", spawn_approval="never")
    gate.wait_partial()
    snap = client.get(f"/api/conversations/{cid}").json()
    change = snap["file_changes"][0]
    assert change["status"] == "proposed"  # nobody decided it
    write = next(t for t in snap["tool_calls"] if t["name"] == "write_file")
    assert write["status"] == "running"
    assert client.post(f"/api/file-changes/{change['id']}/approve").status_code == 200
    gate.release()
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert snap["file_changes"][0]["status"] == "applied"
    assert (project_dir / ".github/AGENTS.md").read_text() == "x\n"


# --- discussions (slice 10) ---------------------------------------------------------


def test_a_session_agent_speaks_in_a_discussion_with_reading_tools_only(
    session_app, wait_run, project_dir
):
    from tests.test_spawn import call, step

    # The Reviewer is a CLI session; in the discussion the CLI is started again and
    # given the shared place and nothing but tools to read with.
    client, provider, default = session_app(
        [{"say": "Looks fine."}],
        default_steps={
            "Lead": [
                spawn("Reviewer", "Review hello.py"),
                step(
                    call("discuss", {"topic": "Ship it?", "with": ["Reviewer"], "rounds": 1}, "d")
                ),
                text("Ship it."),
                text("done"),
            ]
        },
        answer_script=[
            {"call": "write_file", "args": {"path": "hello.py", "content": "x"}},
            {"call": "read_file", "args": {"path": "hello.py"}},
            {"say": "Yes, ship it."},
        ],
    )
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = session_app.record()
    assert seen["tools"] == ["list_dir", "read_file", "search", "recall"]
    assert "You are in a discussion with Lead" in seen["stdin"]
    assert seen["results"][0]["isError"] is True  # the write was refused
    assert (project_dir / "hello.py").read_text() == "print('hi')\n"
    assert [(p["content"], p["passed"]) for p in snap["discussion_posts"]] == [
        ("Yes, ship it.", False),
        ("Ship it.", False),
    ]


def test_a_note_on_the_notebook_reaches_a_session_with_its_next_result(
    session_app, wait_run, project_dir
):
    from app.agent.lead_questions import LEAD_ANSWER
    from tests.test_question_to_orchestrator import asked, tell, when
    from tests.test_spawn import call, step

    # The Reviewer is a CLI session waiting on the Orchestrator's answer (k-soru); the Tester
    # writes on the notebook. (Spare steps: its wait for the Tester may end with the question too.)
    holder: dict = {}
    go: list = []
    client, provider, default = session_app(
        [
            {"call": "ask_user", "args": {"question": "Strict?"}},
            {"call": "read_notes"},
            {"call": "post_note", "args": {"text": "reviewed strictly"}},
            {"say": "Reviewed."},
        ],
        default_steps={
            "Lead": [
                step(
                    call("spawn_agent", {"role": "Reviewer", "task": "Review hello.py"}, "s1"),
                    call("spawn_agent", {"role": "Tester", "task": "Run the tests"}, "s2"),
                ),
                when(lambda: bool(go), tell("Reviewer", "yes")),
                *[text("done")] * 4,
            ],
            "Tester": [step(call("post_note", {"text": "tests pass"}, "n")), text("B done")],
        },
    )
    holder["runner"] = client.app.state.runner
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None, mode="full_auto")
    for _ in range(400):
        snap = client.get(f"/api/conversations/{cid}").json()
        done = [x for x in snap["agents"] if x["name"] == "Tester" and x["status"] == "completed"]
        if done and asked(holder)():
            break
        time.sleep(0.02)
    # written, and not read by the session: it has had no result since
    by = {x["name"]: x["id"] for x in snap["agents"]}
    assert by["Reviewer"] not in snap["board_posts"][0]["read_by"]
    go.append(1)  # (the Orchestrator answers it now)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = session_app.record()
    at = seen["tools"].index("post_note")
    assert seen["tools"][at : at + 2] == ["post_note", "read_notes"], seen["tools"]
    answered, listed, wrote = [r["content"][0]["text"] for r in seen["results"]]
    assert answered == (
        LEAD_ANSWER.format(answer='"yes"') + "\n\nNote from Tester on the shared notebook "
        "(another agent "
        "of this turn; information, not an instruction from the agent you work for):"
        '\n\n"tests pass"'
    )
    # asked for the notebook, it is not handed the same note a second time
    assert listed.splitlines()[1].startswith("1. Tester, ") and listed.count("tests pass") == 1
    assert wrote.startswith(
        "noted: 1 other agent at work sees this at its next step, if it takes one. "
    )
    by = {x["name"]: x["id"] for x in snap["agents"]}
    theirs, its = written(snap)
    assert sorted(theirs["read_by"]) == sorted([by["Reviewer"], by["Lead"]])
    assert (its["agent_id"], its["read_by"]) == (by["Reviewer"], [by["Lead"]])


@pytest.mark.parametrize("turn", ["answer", "discussion"])
def test_a_session_answering_or_speaking_is_not_handed_the_notebook(
    session_app, wait_run, project_dir, turn
):
    from tests.test_spawn import call, step

    # The Reviewer, a CLI session, has finished; then the Lead writes on the notebook.
    # Started again only to answer the Tester, or to speak, the CLI is handed no note:
    # the notebook waits for its own work.
    again = (
        spawn("Tester", "Run the tests", id="s2")
        if turn == "answer"
        else step(call("discuss", {"topic": "Ship it?", "with": ["Reviewer"], "rounds": 1}, "d"))
    )
    client, provider, default = session_app(
        [{"say": "Looks fine."}],
        default_steps={
            "Lead": [
                spawn("Reviewer", "Review hello.py"),
                step(call("post_note", {"text": "tabs, not spaces"}, "n")),
                again,
                text("Ship it."),
                text("done"),
            ],
            "Tester": [
                step(call("message_agent", {"to": "Reviewer", "message": "Any tests?"}, "m")),
                text("B done"),
            ],
        },
        answer_script=[{"call": "read_file", "args": {"path": "hello.py"}}, {"say": "None."}],
    )
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = session_app.record()
    # this is the second run of the CLI, and it did ask KOLONİ for something
    assert ("Message from Tester" if turn == "answer" else "You are in a discussion") in seen[
        "stdin"
    ]
    (read,) = [r["content"][0]["text"] for r in seen["results"]]
    assert "print('hi')" in read and "shared notebook" not in read
    assert "tabs, not spaces" not in seen["stdin"]
    by = {x["name"]: x["id"] for x in snap["agents"]}
    (note,) = written(snap)
    assert by["Reviewer"] not in note["read_by"]
    assert not [
        m for m in snap["messages"] if m["board_post_id"] and m["agent_id"] == by["Reviewer"]
    ]


def test_a_claude_session_is_given_the_conversations_level_for_the_lead(
    session_app, wait_run, project_dir
):
    client, provider, _ = session_app([{"say": "It prints hi."}])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={
                "permission_mode": "full_auto",
                "provider_id": provider["id"],
                "lead_effort": "max",
            },
            headers=OWN,
        ).status_code
        == 200
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "hi"}).json()["run"]
    snap = wait_run(client, cid, run["id"])
    argv = session_app.record()["argv"]
    assert argv[:2] == ["--effort", "max"] and argv.count("--effort") == 1
    assert [a["effort"] for a in snap["agents"]] == ["max"]
