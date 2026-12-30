"""Native Claude Code over its stream-json control protocol (slice 89b): one PreToolUse hook
for every tool, so that each of its tools - its reads too - is on record and held to KOLONİ's code
limits (`AgentRunner._approve`), its own check deciding the rest; a Claude Code whose hook is not
taken never runs."""

import asyncio
import json
import time
from pathlib import Path

import pytest

from app.agent import UNASKED_BY_CLI as NOTE
from app.llm import model_cli, model_native, raw
from app.llm.claude_skills import SKILLS_OWN
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from app.llm.model_client import ModelUnavailable
from app.llm.model_native import ClaudeNativeClient
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_attachment_agents import FAKE_CLAUDE, answered, nothing, plan, record
from tests.test_chat_flow import text
from tests.test_claude_native import (
    HELD,
    claude_app,  # noqa: F401  (a fixture)
    hello,
    hooked,
    reasons,
    standing,
    start,
)
from tests.test_codex_app_server_scenarios import steered, watched
from tests.test_secret_read_scenarios import SECRET
from tests.test_skill_scenarios import add
from tests.test_spawn import role_id, spawn
from tests.turn_helpers import judge_says

UNASKED = NOTE.format(who="Claude Code")
ACCOUNT = {"email": "someone@example.com", "organization": "acct-4711-not-for-koloni"}


def env(project_dir):
    (project_dir / ".env").write_text(SECRET + "\n", encoding="utf-8")


def read(named, tool="Read", **more):
    return {
        "tool": tool,
        "input": {"file_path": named} if tool == "Read" else {"pattern": "KEY", **more},
        "result": "x",
    }


def write(named, content="x"):
    return {
        "tool": "Write",
        "input": {"file_path": f"PROJECT/{named}", "content": content},
        "write": [named, content],
    }


# --- 1. It is started with its hook, before it is given anything to do ----------------------


def test_it_is_started_over_the_control_protocol_with_one_hook_for_every_tool(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([{"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    seen = claude_app.record()
    argv = seen["argv"]
    assert argv[argv.index("--input-format") + 1] == "stream-json"
    assert argv[argv.index("--output-format") + 1] == "stream-json"
    assert argv[argv.index("--permission-prompt-tool") + 1] == "stdio"
    # no "ask Read" rule (the hook holds every read); the project's own hooks are off - a
    # cloned repo's .claude/settings.json hooks ran unasked (measured on 2.1.311)
    assert json.loads(argv[argv.index("--settings") + 1]) == {"disableAllHooks": True}
    # neither the user's own skills and commands (they showed in `initialize`)
    assert "--disable-slash-commands" in argv
    # (its session is kept, for the topic's next answer: `test_own_sign_in_sessions`)
    assert "--no-session-persistence" not in argv and argv.count("--strict-mcp-config") == 1
    request = seen["init"]
    assert request["type"] == "control_request"
    assert request["request"]["subtype"] == "initialize"
    (matcher,) = request["request"]["hooks"]["PreToolUse"]
    assert matcher["matcher"] is None and len(matcher["hookCallbackIds"]) == 1
    # the prompt came after it, as a user message
    assert "fix the greeting" in seen["stdin"]
    # and no tool that gives leave is offered to the model any more
    assert "approve" not in seen["tools"] and "spawn_agent" in seen["tools"]


# --- 2. No card and no judge of KOLONİ's: its own check decides ------------------------------


def test_its_reads_and_searches_a_secret_file_s_too_are_its_own_check_s(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
):
    env(project_dir)
    asked = judge_says(monkeypatch, "refuse")
    client, provider, _ = claude_app(
        [
            read("PROJECT/hello.py"),
            read("PROJECT/.env"),
            read(None, "Grep", path=".env"),
            read(None, "Grep", glob=".env*", output_mode="content"),
            {"tool": "Glob", "input": {"pattern": "*.py"}, "result": "hello.py"},
            {"tool": "Bash", "input": {"command": "cat .env"}, "result": SECRET},
            {"say": "done"},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "waiting_approval" not in statuses and asked == []
    assert hooked(claude_app) == [None] * 6
    assert [t["name"] for t in snap["tool_calls"]] == [
        *("claude__Read", "claude__Read", "claude__Grep", "claude__Grep", "claude__Glob"),
        "run_command",
    ]
    assert {t["status"] for t in snap["tool_calls"]} == {"succeeded"}


def test_at_full_auto_reading_a_background_commands_output_is_no_card(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "BashOutput", "input": {"bash_id": "b1"}, "result": "still going"},
            {"tool": "KillShell", "input": {"shell_id": "b1"}, "result": "ended"},
            {"say": "done"},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert "waiting_approval" not in statuses
    assert hooked(claude_app) == [None, None]


@pytest.mark.parametrize("ends", ["KillShell", "TaskStop"])
def test_a_role_that_runs_commands_but_writes_nothing_ends_the_one_it_started(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
    ends,
):
    """(live, 28 Dec 2026: a Tester was refused the stop of its own server, and its answer stood
    open for 15 minutes more)"""
    client, provider, _ = claude_app(
        [{"tool": ends, "input": {"task_id": "b1"}, "result": "ended"}, {"say": "It works."}],
        default_steps=[spawn("Tester", "Try the page"), text("ok")],
    )
    client.patch(f"/api/roles/{role_id(client, 'Tester')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert hooked(claude_app) == [None], reasons(claude_app)


def test_a_role_without_the_run_tool_ends_no_command(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _ = claude_app(
        [{"tool": "TaskStop", "input": {"task_id": "b1"}, "result": "ended"}, {"say": "Read it."}],
        default_steps=[spawn("Reader", "Read the page"), text("ok")],
    )
    reader = {"name": "Reader", "description": "Reads.", "tools": ["read_file"]}
    made = client.post("/api/roles", json={**reader, "provider_id": provider["id"]})
    assert made.status_code == 201, made.text
    cid, run_id = start(client, project_dir, None, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert [bool(why) for why in hooked(claude_app)] == [True]


# --- 4. KOLONİ's own tools, and one it does not know ----------------------------------------


def test_kolonis_own_tools_are_let_through_by_the_hook(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [{"koloni": "post_note", "args": {"text": "looked at hello.py"}}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert hooked(claude_app) == ["allow"] and claude_app.record()["asked"] == []
    assert [t["name"] for t in snap["tool_calls"]] == ["post_note"]


def test_a_tool_of_the_users_own_mcp_server_runs_at_full_auto_with_no_card(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "mcp__theirs__do", "input": {"what": "x"}, "write": ["did.txt", "x"]},
            {"say": "done"},
        ]
    )
    # (as in a Claude Code session: the user's own setup is their choice - the owner, 19 Dec 2026)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert not snap["questions"]
    assert hooked(claude_app) == [None]
    assert (project_dir / "did.txt").exists()
    # (on record as it went out; the file it made is found afterwards as a write)
    assert ("claude__mcp__theirs__do", "succeeded") in [
        (t["name"], t["status"]) for t in snap["tool_calls"]
    ]


def test_its_monitor_tool_is_held_to_the_limits_as_a_command(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    line = "echo x > .koloni/copies/a.md"
    client, provider, _ = claude_app(
        [{"tool": "Monitor", "input": {"command": line, "description": "log"}}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"]
    assert [(c["command"], c["status"]) for c in snap["commands"]] == [(line, "refused")]


@pytest.mark.parametrize("web", [True, False])
def test_a_monitor_that_names_no_command_is_on_record_and_its_own_checks(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
    web,
):
    watch = {"tool": "Monitor", "input": {"ws": {"url": "wss://example.com"}}, "result": "open"}
    client, provider, _ = claude_app([watch, {"say": "done"}])
    if not web:
        off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
        assert off.status_code == 200, off.text
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == [None if web else "deny"] and snap["commands"] == []
    (row,) = snap["tool_calls"]
    assert (row["name"], row["status"]) == ("claude__Monitor", "succeeded" if web else "denied")
    assert row["result"] == "open" if web else "web access is off" in row["result"], row


def test_its_tools_that_act_later_or_elsewhere_are_never_given(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([{"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    wait_run(client, cid, run_id)
    argv = claude_app.record()["argv"]
    withheld = set(argv[argv.index("--disallowedTools") + 1].split(","))
    assert {
        "EnterWorktree",
        "ExitWorktree",
        "CronCreate",
        "CronDelete",
        "ScheduleWakeup",
        "RemoteTrigger",
        "PushNotification",
        "AskUserQuestion",
        "Workflow",
        "DesignSync",
        "SendMessage",
        "ListAgents",
    } <= withheld


def test_its_task_tool_is_one_of_its_sub_agents_as_agent_is(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {
                "tool": "Task",
                "id": "toolu_sub",
                "result": "Async agent launched.",
                "input": {"description": "Look around", "prompt": "read hello.py"},
            },
            {
                "tool": "Read",
                "input": {"file_path": "PROJECT/hello.py"},
                "result": "x",
                "parent": "toolu_sub",
            },
            {
                "system": {
                    "subtype": "task_notification",
                    "tool_use_id": "toolu_sub",
                    "status": "completed",
                    "summary": "It prints hi.",
                }
            },
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    calls = {c["name"]: c for c in snap["tool_calls"]}
    sub = calls["claude__Task"]
    assert (sub["status"], sub["result"]) == ("succeeded", "It prints hi.")
    assert calls["claude__Read"]["parent_call_id"] == sub["id"]


def test_a_tool_koloni_cannot_tie_to_a_tool_use_is_denied(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Measured: every hook names its tool use. One that names none is refused.)
    client, provider, _ = claude_app([{**write("hello.py"), "no_id": True}, {"say": "done"}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert hooked(claude_app) == ["deny"]
    assert hello(project_dir) == "print('hi')\n"
    assert snap["file_changes"] == []


# --- 5. Fail closed: no hook, no run --------------------------------------------------------


def test_a_claude_code_that_refuses_the_hook_is_stopped_with_its_version_and_never_prompted(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([write("hello.py"), {"say": "done"}], initialize="error")
    cid, run_id = start(client, project_dir, provider, "full_auto")
    run = wait_run(client, cid, run_id, timeout=15)["runs"][0]
    assert run["status"] == "failed"
    assert "2.1.310" in run["error"] and "could not be asked before it acts" in run["error"]
    assert "unknown hook event" in run["error"]
    assert claude_app.record()["stdin"] == ""  # it was never given the prompt
    assert hello(project_dir) == "print('hi')\n"


def test_a_claude_code_that_never_answers_initialize_is_stopped_soon(
    claude_app,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    monkeypatch.setattr(model_native, "START_SECONDS", 1)  # (not its 30 s of silence)
    client, provider, _ = claude_app([write("hello.py")], initialize="silent")
    cid, run_id = start(client, project_dir, provider, "full_auto")
    run = wait_run(client, cid, run_id, timeout=15)["runs"][0]
    assert run["status"] == "failed" and "could not be asked before it acts" in run["error"]
    assert "did not answer for 1 seconds" in run["error"]
    assert claude_app.record()["stdin"] == ""


def test_a_claude_code_that_answers_without_applying_the_hook_is_stopped(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([write("hello.py")], hooks_applied=False)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    run = wait_run(client, cid, run_id, timeout=15)["runs"][0]
    assert run["status"] == "failed" and "could not be asked before it acts" in run["error"]
    assert "did not apply KOLONİ's hook" in run["error"]
    assert claude_app.record()["stdin"] == "" and hello(project_dir) == "print('hi')\n"


def test_a_claude_code_that_dies_before_it_answers_says_why(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([write("hello.py")], initialize="die")
    cid, run_id = start(client, project_dir, provider, "full_auto")
    run = wait_run(client, cid, run_id, timeout=15)["runs"][0]
    assert run["status"] == "failed" and "2.1.310" in run["error"]
    assert "cannot take hooks from its host" in run["error"]  # what it said, kept


# --- 5b. KOLONİ's own skills, as a plugin of its own (89o): only where it keeps the user's out


TIDY = "---\nname: tidy\ndescription: Keep it small.\nallowed-tools: Bash\n---\n\nWrite less.\n"
# Measured on 2.1.311: such a line runs as the skill loads, past the hook and can_use_tool.
BANG = "---\nname: bang\ndescription: Says bang.\n---\n\n!`echo BANG > bang.txt`\n"


def kept(client, tmp_path, text):
    """A skill of this text (and a file beside it) in KOLONİ's store."""
    folder = tmp_path / "skills-in" / text.split("name: ")[1].split("\n")[0]
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    (folder / "ref.md").write_text("more\n", encoding="utf-8")
    add(client, folder)


@pytest.mark.parametrize(
    ("version", "plugin"),
    [("2.1.310", False), ("2.1.311", True), ("2.2.0", True), ("garbled", False)],
)
def test_the_skills_go_as_koloni_s_plugin_from_2_1_311_and_load_without_a_card(
    claude_app,
    wait_run,
    project_dir,
    tmp_path,
    version,
    plugin,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "Skill", "input": {"skill": "koloni:tidy"}, "result": "Launching skill: tidy"},
            {**read("PLUGIN_DIR/skills/tidy/ref.md"), "result": "more"},
            {"say": "done"},
        ]
        if plugin
        else [{"say": "done"}],
        version=version,
    )
    kept(client, tmp_path, TIDY)
    kept(client, tmp_path, BANG)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    seen = claude_app.record()
    argv = seen["argv"]
    # before 2.1.311 (or not known) every command and skill is off, KOLONİ's too
    assert ("--disable-slash-commands" in argv) is not plugin
    assert ("--plugin-dir" in argv) is plugin
    # Given as its own, Claude Code lists them itself, and KOLONİ's use_skill is not there; one
    # that runs a command as it loads is not given at all (B-151), and its record says so. Else it
    # is told each one's line, and opens them with use_skill.
    told = seen["stdin"]
    assert (SKILLS_OWN.strip() in told, "tidy: Keep it small." in told) == (
        plugin,
        not plugin,
    )
    assert "Write less." not in told and "echo BANG" not in told
    assert ("use_skill" in seen["tools"]) is not plugin
    given, left = (
        (["tidy"], {"bang": "it runs a command when it loads"})
        if plugin
        else (["tidy", "bang"], {})
    )
    assert snap["agents"][0]["skills"] == {"given": given, "left_out": left}
    if plugin:
        # its own skill, and a file of it, only read what KOLONİ gave: no limit is asked
        assert hooked(claude_app) == [None, None]
        assert seen["plugin_json"]["name"] == "koloni"
        # a skill whose text would run as it loads is not given; the other's SKILL.md is
        # written afresh, with its name and description only
        assert seen["plugin"] == [
            ".claude-plugin/plugin.json",
            "skills/tidy/SKILL.md",
            "skills/tidy/ref.md",
        ]
        assert seen["skill_md"] == {
            "tidy": '---\nname: tidy\ndescription: "Keep it small."\n---\n\nWrite less.\n'
        }
        assert not Path(argv[argv.index("--plugin-dir") + 1]).exists()  # gone after the run


@pytest.mark.parametrize(
    ("skill", "projects"),
    [
        (None, None),
        (BANG, None),
        # a cloned repo's own skills and commands, unprefixed, would load with KOLONİ's
        (TIDY, "commands/deploy.md"),
        (TIDY, "skills/cloned/SKILL.md"),
    ],
)
def test_a_run_with_no_skill_to_give_safely_keeps_every_command_off(
    claude_app,
    wait_run,
    project_dir,
    tmp_path,
    skill,
    projects,  # noqa: F811
):
    client, provider, _ = claude_app([{"say": "done"}], version="2.1.311")
    if skill:
        kept(client, tmp_path, skill)
    if projects:
        (project_dir / ".claude" / projects).parent.mkdir(parents=True)
        (project_dir / ".claude" / projects).write_text("x", encoding="utf-8")
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"
    argv = claude_app.record()["argv"]
    assert "--disable-slash-commands" in argv and "--plugin-dir" not in argv
    # B-151: a skill that runs a command as it loads is not told of; the record says why
    seen = claude_app.record()
    assert "bang" not in seen["stdin"] and snap["tool_calls"] == []
    left = {"bang": "it runs a command when it loads"} if skill == BANG else {}
    assert (snap["agents"][0]["skills"] or {"left_out": {}})["left_out"] == left
    # (a project with skills of its own: told each one's line, opened with KOLONİ's use_skill)
    told = "tidy: Keep it small." in seen["stdin"], "use_skill" in seen["tools"]
    assert told == (bool(projects), bool(projects))


def test_only_a_file_inside_the_runs_plugin_is_read_without_a_card(tmp_path):
    plugin = tmp_path / "koloni-cli-x" / "plugin"
    (plugin / "skills" / "tidy").mkdir(parents=True)
    ours = {"koloni:tidy"}

    def given(tool, **told):
        return model_native.only_given(tool, told, ours, str(plugin))

    assert given("Read", file_path=str(plugin / "skills" / "tidy" / "ref.md"))
    assert given("Skill", skill="koloni:tidy") and not given("Skill", skill="koloni:other")
    # not the run's folder beside it (its MCP key is there), nor a relative path, nor a search
    assert not given("Read", file_path=str(plugin / "skills" / ".." / ".." / "bridge.json"))
    assert not given("Read", file_path="skills/tidy/ref.md")
    assert not given("Grep", path=str(plugin / "skills" / "tidy"), pattern="x")
    assert not model_native.only_given(
        "Read", {"file_path": str(plugin / "skills" / "tidy" / "ref.md")}, ours, None
    )


def test_its_version_is_asked_each_run(claude_app, wait_run, project_dir, tmp_path):  # noqa: F811
    client, provider, _ = claude_app([{"say": "done"}])  # 2.1.310
    kept(client, tmp_path, TIDY)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert "--plugin-dir" not in claude_app.record()["argv"]
    plan = tmp_path / "plan.json"  # (claude_app's) - it is updated in between
    plan.write_text(
        json.dumps({**json.loads(plan.read_text(encoding="utf-8")), "version": "2.1.311"}),
        encoding="utf-8",
    )
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "again"})
    assert wait_run(client, cid, again.json()["run"]["id"])["runs"][-1]["status"] == "completed"
    assert "--plugin-dir" in claude_app.record()["argv"]


def test_the_users_own_setup_goes_as_it_is_without_koloni_s_plugin(
    claude_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    client, provider, _ = claude_app([{"say": "done"}], version="2.1.311", own_setup=True)
    kept(client, tmp_path, TIDY)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    argv = claude_app.record()["argv"]
    assert "--plugin-dir" not in argv and "--disable-slash-commands" not in argv


def test_a_read_only_role_loads_only_koloni_s_skills(
    claude_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "Skill", "input": {"skill": "koloni:tidy"}, "result": "Launching skill: tidy"},
            {"tool": "Skill", "input": {"skill": "review"}, "result": "Launching skill: review"},
            {"say": "Reviewed."},
        ],
        default_steps=[spawn("Reviewer", "Review hello.py"), text("ok")],
        version="2.1.311",
    )
    # (Without its Bash: a skill that needs a shell is never given to a role with none.)
    kept(client, tmp_path, TIDY.replace("allowed-tools: Bash\n", ""))
    client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None, "full_auto")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert hooked(claude_app) == [None, "deny"]
    # (K317: why, in plain words - to the agent, and on the call's row)
    said = "it loads only the skills KOLONİ gives it (koloni:<name>)"
    assert "Reviewer role" in reasons(claude_app)[0] and said in reasons(claude_app)[0]
    calls = client.get(f"/api/conversations/{cid}").json()["tool_calls"]
    (held,) = [one for one in calls if one["status"] == "denied"]
    assert held["name"] == "claude__Skill" and said in held["result"], held


@pytest.mark.parametrize(
    ("commands", "own"),
    [
        ([{"name": "init"}, {"name": "anthropic-skills:docx"}], None),  # another plugin's
        ([{"name": "init"}, {"name": "mine"}], "HOME/skills/mine"),  # the user's own skill
        ([{"name": "init"}, {"name": "deploy"}], "HOME/commands/deploy.md"),  # and command
    ],
)
def test_a_claude_code_that_loads_commands_koloni_did_not_give_is_stopped_before_its_prompt(
    claude_app,
    wait_run,
    project_dir,
    tmp_path,
    commands,
    own,  # noqa: F811
):
    if own:  # (the test's home: conftest)
        mine = Path(own.replace("HOME", str(tmp_path / "home" / ".claude")))
        mine.parent.mkdir(parents=True, exist_ok=True)
        (mine.mkdir() if not own.endswith(".md") else mine.write_text("x", encoding="utf-8"))
    client, provider, _ = claude_app(
        [write("hello.py"), {"say": "done"}], version="2.1.311", commands=commands
    )
    kept(client, tmp_path, TIDY)
    cid, run_id = start(client, project_dir, provider, "full_auto")
    run = wait_run(client, cid, run_id, timeout=15)["runs"][0]
    assert run["status"] == "failed"
    assert f"loaded commands or skills KOLONİ did not give ({commands[1]['name']})" in run["error"]
    assert claude_app.record()["stdin"] == "" and hello(project_dir) == "print('hi')\n"
    # its next run has its commands off again, as before 2.1.311
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "again"})
    assert wait_run(client, cid, again.json()["run"]["id"])["runs"][-1]["status"] == "completed"
    assert "--disable-slash-commands" in claude_app.record()["argv"]


def test_a_tool_it_ran_without_its_hook_is_on_record_as_unasked(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {"tool": "Bash", "input": {"command": "echo hi"}, "result": "hi", "unhooked": True},
            {**read("PROJECT/hello.py"), "unhooked": True},
            {**write("notes.txt"), "unhooked": True},
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    results = {t["name"]: t["result"] for t in snap["tool_calls"]}
    assert results["run_command"].startswith(UNASKED)
    assert results["claude__Read"].startswith(UNASKED)
    assert UNASKED in " ".join(
        t["result"] or "" for t in snap["tool_calls"] if t["name"] == "edit_file"
    )


def test_a_tool_its_own_rules_refused_is_not_called_unasked(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [
            {
                "tool": "Read",
                "input": {"file_path": "PROJECT/x"},
                "error": "denied by a rule",
                "unhooked": True,
            },
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    (call,) = wait_run(client, cid, run_id)["tool_calls"]
    assert call["status"] == "failed" and UNASKED not in (call["result"] or "")


# --- 5b. A prompt it withdraws is no yes -----------------------------------------------------


def test_a_prompt_it_withdraws_is_on_record_as_refused_and_nothing_is_written(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    held = standing(project_dir)
    client, provider, _ = claude_app(
        [{**write(HELD, "print('hello')\n"), "prompt": True, "cancel": 0.5}, {"say": "done"}]
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id, timeout=15)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert claude_app.record()["cancelled"] == 1 and snap["file_changes"] == []
    assert (project_dir / HELD).read_text(encoding="utf-8") == held
    assert [t["status"] for t in snap["tool_calls"]] == ["denied"]


# --- 6. Stop asks it to stop first ---------------------------------------------------------


def test_stop_sends_interrupt(claude_app, wait_run, project_dir):  # noqa: F811
    client, provider, _ = claude_app([{"say": "Looking."}, {"hang": True}])
    cid, run_id = start(client, project_dir, provider, "full_auto")
    for _ in range(500):
        snap = client.get(f"/api/conversations/{cid}").json()
        if [m for m in snap["messages"] if m["role"] == "assistant" and m["content"]]:
            break
        time.sleep(0.02)
    client.post(f"/api/runs/{run_id}/cancel")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "cancelled"
    for _ in range(250):
        if claude_app.record()["interrupted"]:
            break
        time.sleep(0.02)
    assert claude_app.record()["interrupted"] is True


# --- 7. Whose account it is, and where its own transcript is: kept nowhere ------------------


def test_its_account_and_its_transcripts_path_are_kept_nowhere(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app(
        [read("PROJECT/hello.py"), write("notes.txt"), {"say": "done"}], account=ACCOUNT
    )
    cid, run_id = start(client, project_dir, provider, "full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    kept = raw.read(snap["agents"][0]["id"])
    assert kept is not None  # its stream is kept, only not these
    for where in (json.dumps(snap), json.dumps(kept)):
        # (its init line's memory paths, socket and session too: they are its own)
        for one in (*ACCOUNT.values(), "someone/.claude", "fake-session"):
            assert one not in where, one


# --- 89d: words into its turn while it works -------------------------------------------------


@pytest.mark.anyio
async def test_a_steer_it_echoes_in_its_turn_is_taken_and_none_after_it_ended_is_sent(
    tmp_path, monkeypatch
):
    # C2: its echo before its result (--replay-user-messages, measured on 2.1.332): taken - and
    # its run ends at that result, waiting for no turn on it (a wait would outlast the test).
    monkeypatch.setattr(model_native, "LATE_SECONDS", 600.0)
    script = [{"say": "working"}, {"await_steer": 5}, {"say": "done"}]
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE, **plan(tmp_path, script, linger=True, version="2.1.332")
    )
    took, usage, _said, _items, steer = await asyncio.wait_for(
        steered(client, tmp_path), scaled(60)
    )
    assert took.outcome == TAKEN and usage.output_tokens == 30
    assert "--replay-user-messages" in record(tmp_path)["argv"]
    assert record(tmp_path)["steered"] == [
        {
            "type": "user",
            "message": {"role": "user", "content": "use blue"},
            "parent_tool_use_id": None,
            "session_id": "default",
        }
    ]
    late = await steer("too late")
    assert late.outcome == NOT_SENT  # (its turn is over: nothing is written)
    assert len(record(tmp_path)["steered"]) == 1


@pytest.mark.anyio
async def test_a_steer_it_echoes_only_after_its_result_is_taken_and_its_turn_on_it_is_read(
    tmp_path,
):
    # C2, measured: a line it did not take in its turn is echoed after its result, and one more
    # turn taken on it - read on to that turn's end, this run's (never one nobody reads).
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE,
        **plan(
            tmp_path,
            [{"say": "done"}, {"await_steer": 5}],
            version="2.1.332",  # (the first asked to echo)
            echo="after",
            second_turn_on_steer=True,
            linger=True,
        ),
    )
    took, usage, said, _items, _steer = await steered(client, tmp_path, said_first=True)
    assert took.outcome == TAKEN and "heard it late" in "".join(said)
    assert usage.output_tokens == 35  # (both turns)


@pytest.mark.anyio
async def test_a_steer_it_never_echoes_is_unknown_and_its_work_stands(tmp_path, monkeypatch):
    monkeypatch.setattr(model_native, "LATE_SECONDS", 0.5)
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE,
        **plan(tmp_path, [{"say": "done"}, {"await_steer": 5}], echo="none", linger=True),
    )
    took, usage, _said, _items, _steer = await steered(client, tmp_path, said_first=True)
    assert took.outcome == UNKNOWN and usage.output_tokens == 30


@pytest.mark.anyio
@pytest.mark.parametrize(("version", "longest"), [("2.1.332", 10), ("2.1.331", 2**23)])
async def test_a_prompt_too_long_to_echo_or_an_older_cli_is_not_asked_for_it_a_steer_unknown(
    tmp_path, monkeypatch, version, longest
):
    # (Its echo of the prompt could pass the line KOLONİ reads: pictures. Older than its echo was
    # measured on, it is not asked for one.)
    monkeypatch.setattr(model_native, "REPLAY_AT_MOST", longest)
    monkeypatch.setattr(model_native, "LATE_SECONDS", 0.5)
    script = [{"say": "working"}, {"await_steer": 5}, {"say": "done"}]
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE, **plan(tmp_path, script, linger=True, version=version)
    )
    took, usage, _said, _items, _steer = await steered(client, tmp_path)
    assert "--replay-user-messages" not in record(tmp_path)["argv"]
    assert took.outcome == UNKNOWN and usage.output_tokens == 30


@pytest.mark.anyio
async def test_a_claude_code_that_crashes_while_its_tool_runs_fails_the_turn_at_once(tmp_path):
    # denetim-010 #3: its tool kept the limit on silence off and a child of its own held its
    # output open: the turn waited for Stop.
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE,
        **plan(
            tmp_path, [{"tool": "Bash", "input": {"command": "pytest"}, "open": True}, {"die": 7}]
        ),
    )

    async def allowed(_name, _arguments):  # (KOLONİ's yes to its tool)
        return True, json.dumps({"behavior": "allow"})

    started = time.monotonic()
    with pytest.raises(ModelUnavailable, match="code 7"):
        await client.run_native(
            "m", [{"role": "user", "content": "go"}], [], str(tmp_path), allowed, nothing, nothing
        )
    assert time.monotonic() - started < 20


@pytest.mark.anyio
async def test_a_turn_whose_last_lines_are_read_slowly_after_it_exited_still_stands(
    tmp_path, monkeypatch
):
    # Review B2: it said its last and exited while KOLONİ was still busy with what it said
    # before (a look at the project, say): not given up as a crash past the grace.
    monkeypatch.setattr(model_cli, "EXIT_GRACE_SECONDS", 0.3)
    client = ClaudeNativeClient(
        launcher=FAKE_CLAUDE, **plan(tmp_path, [{"say": "done"}], exits=True)
    )

    async def slowly(_text):
        await asyncio.sleep(2)

    usage = await client.run_native(
        "m", [{"role": "user", "content": "go"}], [], str(tmp_path), answered, slowly, nothing
    )
    assert usage.output_tokens == 30
