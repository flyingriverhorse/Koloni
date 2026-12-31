"""run_command through the agent loop, with a scripted executor."""

import json
import os
import re
import time

import pytest

from app import agent
from app.agent import recover_interrupted
from app.db.models import (
    Agent,
    Command,
    Conversation,
    Message,
    Project,
    Run,
    ToolCall,
)
from app.db.session import make_engine, make_session_factory, upgrade_db
from app.judge import risk_judge
from app.llm.model_client import StepResult, ToolCallRequest
from app.shell.command_facts import line_facts
from app.shell.command_runner import AS_PATCH, AS_SERVER, AS_WRITE, refused_by_rule
from app.shell.commands import with_cwd
from tests.fakes import Script, ScriptedExecutor
from tests.test_chat_flow import start, start_in_mode, text
from tests.test_judge_scenarios import begin, judging  # noqa: F401  (a fixture)
from tests.turn_helpers import judge_says


def cmd(command="pytest -q", id="k1", **extra):
    args = json.dumps({"command": command, **extra})
    return StepResult("", [ToolCallRequest(id, "run_command", args)], 1, 1)


# A line that was a card at Full auto before 0.2.1: it deletes (`harms`) - the judge's now.
HARMS = "rm -rf build"


def test_a_harm_the_judge_lets_by_runs_with_no_card(make_client, wait_run, project_dir):
    # (0.2.1: no command waits on a card - with the judge standing aside, it runs)
    executor = ScriptedExecutor([Script(["2 passed\n"], exit_code=0)])
    client, model = make_client([cmd(HARMS), text("They pass.")], executor=executor)
    cid, run_id = start(client, project_dir, "run the tests")
    snap = wait_run(client, cid, run_id)
    command = snap["commands"][0]
    assert (command["command"], command["cwd"], command["location"]) == (HARMS, ".", "host")
    # (0.1.11: no limit unless the user set one - 0 on its record)
    assert "suggested_prefix" not in command and command["timeout_seconds"] == 0
    done = snap["commands"][0]
    assert (done["status"], done["exit_code"], done["output"]) == ("exited", 0, "2 passed\n")
    assert done["started_at"] and done["ended_at"]
    assert snap["tool_calls"][0]["status"] == "succeeded"
    result = model.calls[1][-1]["content"]
    assert result.startswith("exit code 0 (") and result.endswith("2 passed\n")
    assert "allowed_commands" not in snap
    assert executor.started == [(HARMS, str(project_dir.resolve()))]
    assert snap["runs"][0]["status"] == "completed"


def test_a_judges_refusal_tells_the_model_to_carry_on(
    make_client, wait_run, project_dir, monkeypatch
):
    judge_says(monkeypatch, "refuse")
    executor = ScriptedExecutor([])
    client, model = make_client([cmd("rm -rf build"), text("Understood.")], executor=executor)
    cid, run_id = start(client, project_dir)
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "refused"
    assert snap["tool_calls"][0]["status"] == "denied"
    said = model.calls[1][-1]["content"]
    assert (
        said == risk_judge.REFUSED
        and "the user can ask for it again in their own words, naming it" in said
    )
    assert "Not done" not in said
    # B-321: a no to this command, not to the task - Codex gave the whole task up at "stop"
    assert "carry on" in said.lower() and "stop" not in said.lower()
    assert executor.started == []


@pytest.mark.judge
@pytest.mark.parametrize(
    "patch",
    ["git apply --whitespace=fix fix.diff", "$patch = @'\n*** Begin Patch\n'@\napply_patch $patch"],
)
def test_a_patch_command_refused_says_to_change_the_file_with_the_file_tools(
    judging, wait_run, project_dir, patch
):
    # B-389 (R187, live): refused, the agent gave its change up instead of using edit_file.
    verdict = text(json.dumps({"verdict": "risky", "why": "It changes files."}), i=30, o=10)
    client, model, _judge, _executor = judging([cmd(patch), text("Understood.")], [verdict], [])
    _pid, cid, run_id = begin(client, project_dir, "fix it")
    wait_run(client, cid, run_id)
    said = model.calls[1][-1]["content"]
    assert AS_PATCH in said and "make it with edit_file / write_file" in said


@pytest.mark.parametrize(
    ("command", "patch"),
    [
        ("cat x.diff | apply_patch", True),
        ("  apply_patch <<'EOF'", True),
        ("echo hi; apply_patch $p", True),
        ("git am 0001.patch", True),
        ("grep -rn apply_patch app", False),
        ("git apply --check x.diff", False),
        ("pytest -q", False),
    ],
)
def test_only_a_command_that_applies_a_patch_is_told_of_the_file_tools(command, patch):
    assert (AS_PATCH in refused_by_rule({}, command)) is patch


@pytest.mark.parametrize(
    ("command", "writes"),
    [
        ("[System.IO.File]::WriteAllText('a.py', $text)", True),
        ("$t = [IO.File]::ReadAllText('a.py'); [IO.File]::AppendAllLines('a.py', $l)", True),
        ("Set-Content -Path a.py -Value $t", True),
        ("$t | Out-File a.py", True),
        ("add-content a.py 'x'", True),
        ("New-Item b.py -ItemType File -Value 'x = 1'", True),
        ("echo hi > out.txt", True),
        ("echo hi >>log.txt", True),
        ("[IO.File]::ReadAllText('a.py')", False),
        ("pytest -q 2>&1", False),
        ("git status >$null", False),
        ("dir > NUL", False),
        ("New-Item -ItemType Directory b", False),
        ("$x | Out-Null", False),
        ("Get-Content a.py | % { $_ -replace 'a', 'b' }", False),
        ("rm -rf build > log.txt", False),
    ],
)  # (refused for its delete: not told it was the write)
def test_a_refused_command_that_writes_a_file_is_told_of_the_file_tools(command, writes):
    # B-393 (R188, live): refused a patch, Copilot's Coder wrote the file with PowerShell, refused
    # again - and again; only the wording changes, not whether it is asked.
    assert (AS_WRITE in refused_by_rule({}, command)) is writes
    assert ("make it with edit_file / write_file" in refused_by_rule({}, command)) is writes


def test_a_long_line_of_new_item_without_a_value_is_judged_at_once():
    # (review: one pattern over it took seconds, on the event loop)
    import time

    began = time.perf_counter()
    assert refused_by_rule({}, "new-item " * 22_000) == risk_judge.REFUSED  # ~200 KB, no -Value
    # (1.5 s on CI: a shared runner measuring coverage took 0.66 s; the bug took seconds)
    assert time.perf_counter() - began < (1.5 if os.environ.get("CI") else 0.5)


@pytest.mark.parametrize(
    "refusal",
    [
        agent.NO_COMMANDS,
        agent.NO_CHANGES,
        agent.ONLY_READS,
        agent.READ_ONLY_WRITE,
    ],
)
def test_a_refusal_forbids_that_action_only_and_says_to_carry_on(refusal):
    # B-321: each says not to do it some other way, and (but the one that names the tools to
    # write with instead) to carry on with the rest of the task
    assert re.search(
        r"another way|any other way|anything that does the same|any tool|"
        r"anything else",
        refusal,
    ), refusal
    assert (agent.CARRY_ON in refusal) is (refusal is not agent.READ_ONLY_WRITE), refusal
    assert "stop" not in refusal.lower(), refusal


def test_full_auto_runs_without_asking(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([Script(["ok"])])
    client, _ = make_client([cmd(), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "exited"
    with client.stream("GET", f"/api/conversations/{cid}/events?after=0&once=1") as r:
        assert "waiting_approval" not in r.read().decode()


def test_nonzero_exit_is_a_result_not_a_failure(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([Script(["1 failed\n"], exit_code=1)])
    client, model = make_client([cmd(), text("One test fails.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert (snap["commands"][0]["status"], snap["commands"][0]["exit_code"]) == ("exited", 1)
    assert snap["tool_calls"][0]["status"] == "succeeded"
    assert model.calls[1][-1]["content"].startswith("exit code 1 (")
    assert snap["runs"][0]["status"] == "completed"


def test_timeout_kills_and_reports(make_client, wait_run, project_dir, gate):
    executor = ScriptedExecutor([Script(["started\n"], hold=gate)])
    client, model = make_client([cmd(timeout_seconds=1), text("It hung.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=10)
    command = snap["commands"][0]
    assert command["status"] == "timed_out" and command["exit_code"] is None
    assert executor.killed == [command["id"]]
    assert snap["tool_calls"][0]["status"] == "failed"
    result = model.calls[1][-1]["content"]
    assert "timed out after 1 seconds" in result and "started" in result


def test_stop_kills_the_running_command(make_client, wait_run, project_dir, gate):
    executor = ScriptedExecutor([Script(["working\n"], hold=gate)])
    client, _ = make_client([cmd()], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    for _ in range(200):
        if executor.started:
            break
        time.sleep(0.01)
    client.post(f"/api/runs/{run_id}/cancel")
    snap = wait_run(client, cid, run_id)
    command = snap["commands"][0]
    assert snap["runs"][0]["status"] == "cancelled"
    assert command["status"] == "killed" and command["output"] == "working\n"
    assert executor.killed == [command["id"]]


def test_start_error_is_reported_and_nothing_runs(make_client, wait_run, project_dir):
    executor = ScriptedExecutor([Script(start_error="Docker is not available: daemon not running")])
    client, model = make_client([cmd(), text("I cannot run it.")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["status"] == "failed_to_start"
    assert snap["tool_calls"][0]["status"] == "failed"
    assert "Docker is not available" in model.calls[1][-1]["content"]
    assert executor.started == []


def test_output_is_capped_at_one_mebibyte(make_client, wait_run, project_dir):
    chunk = "x" * (600 * 1024)
    executor = ScriptedExecutor([Script([chunk, chunk, chunk], exit_code=0)])
    client, model = make_client([cmd(), text("big")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    command = wait_run(client, cid, run_id)["commands"][0]
    assert command["status"] == "exited" and command["output_truncated"] is True
    assert len(command["output"]) <= 1024 * 1024 + 200
    assert command["output"].endswith("[output truncated: more than 1 MiB]")
    assert "characters omitted" in model.calls[1][-1]["content"]


def test_bad_arguments_are_tool_errors(make_client, wait_run, project_dir):
    calls = [
        ToolCallRequest("a", "run_command", json.dumps({"command": "   "})),
        # (a drive's root: never opened - another folder outside is asked about)
        ToolCallRequest("b", "run_command", json.dumps({"command": "ls", "cwd": "../" * 40})),
        ToolCallRequest("c", "run_command", json.dumps({"command": "ls", "cwd": "nope"})),
        ToolCallRequest("d", "run_command", json.dumps({"command": "ls", "timeout_seconds": 0})),
        ToolCallRequest(
            "e", "run_command", json.dumps({"command": "ls", "timeout_seconds": 86401})
        ),
        ToolCallRequest("f", "run_command", json.dumps({})),
    ]
    client, _ = make_client(
        [StepResult("", calls, 1, 1), text("ok")], executor=ScriptedExecutor([])
    )
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    results = [t["result"] for t in snap["tool_calls"]]
    assert "command is empty" in results[0]
    assert "never opened" in results[1]
    assert "is not a folder" in results[2]
    assert "timeout_seconds must be between 1 and 86400" in results[3]
    assert "timeout_seconds must be between 1 and 86400" in results[4]
    assert "missing required argument: command" in results[5]
    assert all(t["status"] == "failed" for t in snap["tool_calls"]) and snap["commands"] == []


def test_a_command_runs_in_the_requested_subfolder(make_client, wait_run, project_dir):
    (project_dir / "pkg").mkdir()
    executor = ScriptedExecutor([Script(["ok"])])
    client, _ = make_client([cmd("ls", cwd="pkg"), text("done")], executor=executor)
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["commands"][0]["cwd"] == "pkg"
    assert executor.started == [("ls", str((project_dir / "pkg").resolve()))]


def test_an_old_pages_always_run_rule_is_gone(make_client, wait_run, project_dir):
    # (0.2.1: the rules and their table went - an old page's Remove hears why; nothing adds one)
    client, _ = make_client([text("one")], executor=ScriptedExecutor([]))
    cid, run_id = start(client, project_dir)
    wait_run(client, cid, run_id)
    gone = client.delete("/api/allowed-commands/r1")
    assert gone.status_code == 410 and "Always run" in gone.json()["detail"], gone.text
    made = client.post(f"/api/conversations/{cid}/allowed-commands", json={"prefix": "pytest"})
    assert made.status_code in (404, 405), made.text


def test_snapshot_and_sync_carry_live_output(make_client, project_dir, gate):
    executor = ScriptedExecutor([Script(["first line\n"], hold=gate)])
    client, _ = make_client([cmd()], executor=executor)
    cid, _run_id = start_in_mode(client, project_dir, "full_auto")
    snap = {}
    for _ in range(200):
        snap = client.get(f"/api/conversations/{cid}").json()
        if snap["commands"] and snap["commands"][0]["output"]:
            break
        time.sleep(0.01)
    command = snap["commands"][0]
    assert (command["status"], command["output"]) == ("running", "first line\n")
    url = f"/api/conversations/{cid}/events?after={snap['last_event_id']}&once=1"
    with client.stream("GET", url) as r:
        frames = [f for f in r.read().decode().split("\n\n") if f.startswith("event: command.sync")]
    assert len(frames) == 1
    assert json.loads(frames[0].split("data: ", 1)[1]) == {
        "command_id": command["id"],
        "output": "first line\n",
    }


def test_an_old_pages_run_or_reject_of_a_card_is_a_clear_410(make_client, wait_run, project_dir):
    client, _ = make_client([cmd(HARMS), text("done")], executor=ScriptedExecutor([Script(["ok"])]))
    cid, run_id = start(client, project_dir)
    command = wait_run(client, cid, run_id)["commands"][0]
    for word in ("approve", "reject"):
        said = client.post(f"/api/commands/{command['id']}/{word}", json={})
        assert said.status_code == 410 and "no longer wait on a card" in said.json()["detail"]


def test_the_model_is_told_where_and_in_which_shell_commands_run(
    make_client, wait_run, project_dir
):
    client, model = make_client([text("hi")], executor=ScriptedExecutor([]))
    cid, run_id = start(client, project_dir)
    wait_run(client, cid, run_id)
    system = model.calls[0][0]["content"]
    assert "run_command" in system and "on this machine" in system
    assert "run_command" in [t["function"]["name"] for t in model.tool_args[0]]


def test_recovery_settles_commands(tmp_path):
    db = tmp_path / "r.db"
    upgrade_db(db)
    factory = make_session_factory(make_engine(db))
    with factory() as s:
        s.add(Project(id="p", name="p", root_path=str(tmp_path)))
        s.flush()
        s.add(Conversation(id="c", project_id="p"))
        s.flush()
        s.add(Run(id="r", conversation_id="c", status="running"))
        s.flush()
        s.add(Agent(id="a", run_id="r", role_name="Lead", tools=[]))
        s.flush()
        s.add(Message(id="m", conversation_id="c", run_id="r", role="assistant"))
        s.flush()
        for cid, status in (("k1", "proposed"), ("k2", "running"), ("k3", "exited")):
            s.add(
                ToolCall(
                    id=f"t{cid}",
                    run_id="r",
                    agent_id="a",
                    message_id="m",
                    seq=1,
                    provider_call_id=cid,
                    name="run_command",
                    arguments="{}",
                    status="running",
                )
            )
            s.flush()
            s.add(
                Command(
                    id=cid,
                    run_id="r",
                    agent_id="a",
                    tool_call_id=f"t{cid}",
                    command="x",
                    cwd=".",
                    location="host",
                    status=status,
                    timeout_seconds=120,
                )
            )
        s.commit()
    recover_interrupted(factory)
    with factory() as s:
        assert {c.id: c.status for c in s.query(Command)} == {
            "k1": "rejected",
            "k2": "interrupted",
            "k3": "exited",
        }
        assert s.get(Command, "k2").ended_at is not None


def test_a_clis_command_is_judged_in_the_folder_it_says_it_runs_in():
    # denetim-010 #18: a CLI's line is judged with its cwd, as `run`'s is - `> settings.json` in
    # `.claude` writes Claude Code's settings: the judge is told, though the line names none.
    line = "echo x > settings.json"
    assert line_facts(with_cwd(line, ".")) == []
    assert [kind for kind, _ in line_facts(with_cwd(line, ".claude"))] == ["steering"]


def test_a_real_command_runs_on_this_machine_through_the_agent(make_client, wait_run, project_dir):
    client, model = make_client([cmd("echo koloni-says-hi"), text("done")])  # real executor
    cid, run_id = start_in_mode(client, project_dir, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=30)
    command = snap["commands"][0]
    assert (command["status"], command["exit_code"]) == ("exited", 0)
    assert "koloni-says-hi" in command["output"]
    assert "koloni-says-hi" in model.calls[1][-1]["content"]


def test_a_command_recorded_in_docker_before_021_is_settled_and_still_shown(tmp_path):
    """0.2.1: commands run on this machine alone. A row from before, recorded as run in Docker,
    is settled at start as any other and keeps what it says (`CommandOut.location`)."""
    from app.config import load_settings
    from app.main import create_app
    from tests.fakes import ScriptedModel
    from tests.keyed import TestClient

    settings = load_settings({"KOLONI_RUNTIME_ROOT": str(tmp_path / "rt")})
    upgrade_db(settings.db_path)
    factory = make_session_factory(make_engine(settings.db_path))
    with factory() as s:
        s.add(Project(id="p", name="p", root_path=str(tmp_path)))
        s.flush()
        s.add(Conversation(id="c", project_id="p"))
        s.flush()
        s.add(Run(id="r", conversation_id="c", status="running"))
        s.flush()
        s.add(Agent(id="a", run_id="r", role_name="Lead", tools=[]))
        s.flush()
        s.add(Message(id="m", conversation_id="c", run_id="r", role="assistant"))
        s.flush()
        for cid, location in (("kd", "docker"), ("kh", "host")):
            s.add(
                ToolCall(
                    id=f"t{cid}",
                    run_id="r",
                    agent_id="a",
                    message_id="m",
                    seq=1,
                    provider_call_id=cid,
                    name="run_command",
                    arguments="{}",
                    status="running",
                )
            )
            s.flush()
            s.add(
                Command(
                    id=cid,
                    run_id="r",
                    agent_id="a",
                    tool_call_id=f"t{cid}",
                    command="x",
                    cwd=".",
                    location=location,
                    status="running",
                    timeout_seconds=120,
                )
            )
        s.commit()

    with TestClient(
        create_app(settings, model=ScriptedModel([])), base_url="http://127.0.0.1:8790"
    ) as client:
        shown = client.get("/api/conversations/c")
    assert shown.status_code == 200, shown.text
    commands = {one["id"]: one for one in shown.json()["commands"]}
    assert (commands["kd"]["location"], commands["kh"]["location"]) == ("docker", "host")
    assert "running" not in {one["status"] for one in commands.values()}


def test_a_models_call_id_named_as_kolonis_own_is_never_kolonis(make_client, wait_run, project_dir):
    """k-okuyucu-3 review, N8: KOLONİ trusts its own calls by their names (`koloni_proof_...`: its
    own test run, left out of an agent's history): a model's call is recorded under an id of its
    own - whatever client gave the id - and its result reaches the model under that id."""
    from tests.test_attachment_agents import send, step
    from tests.test_chat_flow import text
    from tests.test_usage_scenarios import began

    client, model, _pid, cid = began(
        make_client,
        project_dir,
        [
            step("list_dir", {"path": "."}, "koloni_proof_x"),
            step("list_dir", {"path": "."}, "Cli_y"),
            step("list_dir", {"path": "."}, "c3"),
            text("done"),
        ],
    )
    snap = wait_run(client, cid, send(client, cid, "look"))
    ids = [call["provider_call_id"] for call in snap["tool_calls"]]
    assert len(ids) == 3 and ids[2] == "c3", ids
    assert not any(one.casefold().startswith(("koloni_", "cli_")) for one in ids)
    sent = [m.get("tool_call_id") for m in model.calls[-1] if m.get("role") == "tool"]
    assert sent == ids


@pytest.mark.parametrize(
    ("command", "hides"),
    [
        ("Start-Process node -ArgumentList server.js -WindowStyle Hidden", True),
        ("nohup npm run dev &", True),
        ("Start-Process notepad", False),
        ("grep -rn nohups .", False),
    ],
)
def test_a_server_refused_for_starting_out_of_sight_says_how_one_is_left_on(command, hides):
    assert (AS_SERVER in refused_by_rule({}, command)) is hides


def test_a_file_dotnet_writes_in_the_temp_folder_is_no_place_built_at_run_time():
    # (31 Dec 2026, live: a Coder's list of what the old program printed was refused for it)
    from app.shell.commands import BUILT_TARGET, reaches_shared_git

    write_to = "[IO.File]::WriteAllText({}, ((python old.py) -join '-'))"
    assert reaches_shared_git(write_to.format('"$env:TEMP\\old.txt"'), "koloni/x") == ""
    for place in (
        '"$env:TEMP\\..\\x"',
        '"$env:TEMP\\$d\\HEAD"',
        '"$(git rev-parse --git-dir)\\HEAD"',
    ):
        assert reaches_shared_git(write_to.format(place), "koloni/x") == BUILT_TARGET, place
    moved = "$env:TEMP = $d; " + write_to.format('"$env:TEMP\\HEAD"')
    assert reaches_shared_git(moved, "koloni/x") == BUILT_TARGET
