"""agy as one session per agent (0.2.1): KOLONİ's tools over its bridge, its own refused by the
hook (it has no switch for them), and KOLONİ's judge and levels as for every CLI's session.

Against tests/fake_agy_cli.py."""

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from app.config import load_settings
from app.llm.agy_session import AgySessionClient
from app.llm.kept_sessions import NotResumed
from app.llm.model_agy import NO_SESSION, USE_KOLONIS
from app.llm.providers import ask_once
from app.main import create_app
from app.shell.command_facts import KOLONI_DATA
from app.toolbox.tools_at_work import STEPS_PROMPT
from tests.fakes import ScriptedModel
from tests.keyed import TestClient
from tests.test_agy_agent import FAKE, SKIP, read_record
from tests.test_agy_hook_scenarios import run_command
from tests.test_codex_app_server_scenarios import hello
from tests.test_native_agent import start
from tests.turn_helpers import judge_says


@pytest.fixture
def agy_session(settings_env, tmp_path):
    """An app whose provider "agy" runs as a session: the stand-in following a script."""
    opened = []
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"

    def make(script, for_agents=True, **more):
        plan.write_text(
            json.dumps({"record": str(record), "script": script, **more}), encoding="utf-8"
        )
        cli = AgySessionClient(launcher=FAKE, timeout=30, env={"FAKE_AGY_PLAN": str(plan)})
        cli.homes = tmp_path / "runtime" / "agy-home"
        app = create_app(load_settings(settings_env), model=ScriptedModel([]), clients={"agy": cli})
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        # (No way named: a new one is a session, as Codex and Copilot.)
        body = {"name": "agy", "kind": "agy_cli", "for_agents": for_agents}
        made = client.post("/api/providers", json=body)
        assert made.status_code == 201, made.text
        assert made.json()["mode"] == "session"
        return client, made.json()

    make.record = lambda: read_record(record)
    make.homes = tmp_path / "runtime" / "agy-home"
    yield make
    for client in opened:
        client.__exit__(None, None, None)


def koloni(tool, **args):
    """One of KOLONİ's tools, called as agy calls a server's: through its call_mcp_tool."""
    return {"koloni": tool, "args": args, "wrapped": True}


def rows(snap):
    return [(t["name"], t["status"], t["origin"]) for t in snap["tool_calls"]]


def test_it_works_with_kolonis_tools_and_its_own_are_refused(agy_session, wait_run, project_dir):
    client, provider = agy_session(
        [
            {"say": "I will change the greeting."},
            {
                "tool": "write_to_file",
                "parameters": {"TargetFile": str(project_dir / "hello.py"), "CodeContent": "x"},
                "touches": {str(project_dir / "hello.py"): "x"},
            },
            {"tool": "view_file", "parameters": {"AbsolutePath": str(project_dir / "hello.py")}},
            koloni("read_file", path="hello.py"),
            koloni("write_file", path="hello.py", content="print('hello')\n"),
            {"say": "Written."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hello(project_dir) == "print('hello')\n"
    # KOLONİ's own rows for its tools; its own tools' refusals are no work of the agent's
    assert rows(snap) == [
        ("read_file", "succeeded", "koloni"),
        ("write_file", "succeeded", "koloni"),
    ]
    assert snap["agents"][0]["provider_mode"] == "session"
    seen = agy_session.record()
    answers = [json.loads(ran["out"]) for ran in seen["hooks"]]
    assert [one["decision"] for one in answers] == ["deny", "deny", "allow", "allow"]
    assert answers[0]["reason"] == USE_KOLONIS
    assert "--mode" not in seen["argv"] and SKIP not in seen["argv"]
    # not in the project: an empty folder of KOLONİ's, gone after
    assert Path(seen["cwd"]) != project_dir and not Path(seen["cwd"]).exists()
    prompt = json.loads(seen["stdin"])["message"]["content"]
    assert "are switched off here" in prompt and "call_mcp_tool" in prompt
    assert json.dumps(str(project_dir))[1:-1] in prompt
    # every tool of KOLONİ's an agent has is offered, those agy has of its own among them
    assert {"read_file", "write_file", "run_command", "spawn_agent"} <= set(seen["tools"])


def test_its_orchestrator_is_told_to_show_its_steps_and_they_are_kept(
    agy_session, wait_run, project_dir
):
    steps = [{"step": "Read it", "status": "completed"}, {"step": "Mend it", "status": "pending"}]
    client, provider = agy_session([koloni("update_plan", steps=steps), {"say": "Done."}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert rows(snap) == [("update_plan", "succeeded", "koloni")]
    assert json.loads(snap["tool_calls"][0]["arguments"]) == {"steps": steps}
    prompt = json.loads(agy_session.record()["stdin"])["message"]["content"]
    assert prompt.count(STEPS_PROMPT) == 1


@pytest.mark.parametrize(("verdict", "status"), [("fine", "exited"), ("refuse", "refused")])
def test_kolonis_judge_looks_at_what_it_runs(
    agy_session, wait_run, project_dir, monkeypatch, verdict, status
):
    asked = judge_says(monkeypatch, verdict)
    client, provider = agy_session(
        [koloni("run_command", command="rm -rf build"), {"say": "Done."}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(asked) == 1, asked
    assert [c["status"] for c in snap["commands"]] == [status], snap["commands"]


def test_no_command_of_its_reaches_another_agents_home(agy_session, wait_run, project_dir):
    own = {"tool": "run_command", "parameters": {"CommandLine": "dir %USERPROFILE%\\.."}}
    kept = agy_session.homes.with_name("cli-homes") / "agy-sessions" / ("b" * 32) / "x.db"
    # (KOLONİ's own command runs in the user's environment, not in agy's home)
    script = [own, koloni("run_command", command=f'type "{kept}"'), {"say": "Done."}]
    client, provider = agy_session(script)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    answers = [json.loads(ran["out"]) for ran in agy_session.record()["hooks"]]
    assert (answers[0]["decision"], answers[0]["reason"]) == ("deny", USE_KOLONIS)
    ((name, status, _origin),) = rows(snap)
    assert (name, status) == ("run_command", "denied")
    assert KOLONI_DATA in snap["tool_calls"][0]["result"]


def test_a_folder_of_its_last_run_still_held_starts_it_anew(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(shutil, "rmtree", lambda *_a, **_k: None)  # (a program holds it)
    cli = AgySessionClient(launcher=FAKE, homes=tmp_path / "agy-home")
    home = tmp_path / "agy-home" / "agy-x"

    async def quiet(*_):
        return True, "{}"

    home.mkdir(parents=True)
    (tmp_path / "koloni-cli-agy-x").mkdir()
    monkeypatch.setattr(cli, "_new_home", lambda: home)
    with pytest.raises(NotResumed, match="could not be cleared"):
        asyncio.run(cli.run_session("m", [{"role": "user", "content": "x"}], [], quiet, quiet))


def test_one_whose_server_never_starts_is_stopped(agy_session, wait_run, project_dir, monkeypatch):
    from app.llm import model_agy

    monkeypatch.setattr(model_agy, "BRIDGE_SECONDS", 0.5)
    client, provider = agy_session([{"say": "hello"}], no_bridge=True)
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    # (natively it would work on with its own tools: here it has none)
    assert (run["status"], run["error"]) == ("failed", NO_SESSION)


def test_one_too_old_to_be_offered_any_tool_is_stopped(
    agy_session, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(AgySessionClient, "collaborates", False)
    client, provider = agy_session([{"say": "I could do nothing."}])
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert (run["status"], run["error"]) == ("failed", NO_SESSION)


def test_kolonis_tools_go_by_its_wrapper_alone(agy_session, wait_run, project_dir):
    client, provider = agy_session(
        [
            {
                "tool": "mcp__koloni__write_file",
                "parameters": {"path": "hello.py", "content": "x"},
                "touches": {str(project_dir / "hello.py"): "x"},
            },
            {"say": "Refused."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hello(project_dir) == "print('hi')\n"
    (ran,) = agy_session.record()["hooks"]
    assert json.loads(ran["out"])["decision"] == "deny"


def test_a_tool_of_its_own_that_runs_unasked_ends_it(agy_session, wait_run, project_dir):
    client, provider = agy_session(
        [
            {"tool": "run_command", "unhooked": True, "parameters": {"CommandLine": "echo x"}},
            {"say": "Never said."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed" and "hook" in run["error"], run["error"]


def test_a_question_of_kolonis_own_is_answered_with_no_tools(tmp_path):
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"
    script = [run_command("echo x", touches={"x.txt": "x"}), {"say": "Yes."}]
    plan.write_text(json.dumps({"record": str(record), "script": script}), encoding="utf-8")
    client = AgySessionClient(launcher=FAKE, timeout=30, env={"FAKE_AGY_PLAN": str(plan)})
    asked = [{"role": "user", "content": "Is it so?"}]
    said, result = asyncio.run(ask_once(client, "gemini-asked", asked, max_tokens=5))
    assert (said, result.output_tokens) == ("Yes.", 45)
    seen = read_record(record)
    assert [json.loads(ran["out"])["decision"] for ran in seen["hooks"]] == ["deny"]
    assert "mcp_config.json" not in seen["config"]
