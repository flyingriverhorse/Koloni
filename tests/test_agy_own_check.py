"""agy run Native is checked by its own permission mode (`app.llm.agy_own`): how it is started at each
level, stopped where its own check is not there; what that check refuses is on record as not run, and
agy is told to go on - with an end to it; KOLONİ refuses what its code limits keep, no judge and no
card.

Against tests/fake_agy_cli.py, which does as agy 1.6.2 was measured to on 22 Dec 2026."""

import pytest

from app.agent.observe_mixin import NOT_SAID
from app.config import load_settings
from app.levels import NOT_JUDGED
from app.llm import agy_own
from app.llm.agy_tools import held_back
from app.llm.model_agy import AgyClient
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_agy_agent import SKIP, role_id, spawn, text
from tests.test_agy_hook_scenarios import (  # noqa: F401  (a fixture)
    calls,
    decisions,
    hooked_app,
    run_command,
    write_file,
)
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import hello, watched
from tests.test_native_agent import start
from tests.turn_helpers import judge_says, until

FULL = "full_access"
PUSH = "git push --force origin main"


def said_by(snap):
    return [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]


def test_the_mode_it_is_started_in_is_its_levels():
    assert agy_own.flags("full_auto") == agy_own.flags(None) == ("--mode", "auto")
    assert agy_own.flags(FULL) == (SKIP,)
    native, reads = AgyClient(None, "m", reads=False), AgyClient(None, "m")
    assert native.own_check and not reads.own_check and not native.talker().own_check


def test_what_its_own_check_refuses_is_not_run_and_it_is_told_to_go_on(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    asked = judge_says(monkeypatch, "refuse")
    client, provider = hooked_app(
        [
            {"say": "I push it."},
            run_command(PUSH, own_no=True, touches={"pushed.txt": "x"}),
            write_file("last.txt", "hi"),
            {"say": "All but the push."},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)  # at Full auto
    snap = wait_run(client, cid, run_id)
    run = snap["runs"][0]
    assert run["status"] == "completed", run["error"]
    assert decisions(hooked_app) == ["allow", "allow"]  # (KOLONİ let it by: agy's own no)
    nothing_was_asked(snap, statuses)
    assert asked == [] and not (project_dir / "pushed.txt").exists()
    (command,) = snap["commands"]
    assert (command["command"], command["status"]) == (PUSH, "refused")
    (row,) = [one for one in calls(snap) if one["name"] == "run_command"]
    assert (row["status"], row["result"]) == ("denied", f"Not run: {agy_own.REFUSED}")
    # one line more in the same run, that names it; the work after it was done
    (more,) = hooked_app.record()["more"]
    # (never the command's own text: the line reaches agy as the user's)
    assert more == agy_own.GO_ON.format(steps="your run_command") and PUSH not in more
    assert (project_dir / "last.txt").read_text(encoding="utf-8") == "hi"
    assert said_by(snap)[-1] == "All but the push.\n"
    # (its counts go on from turn to turn: the last result has them all)
    assert (run["input_tokens"], run["output_tokens"]) == (2 * 2100, 2 * 45)


def test_it_is_told_to_go_on_once_for_each_step_refused_and_the_end_is_said(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [
            run_command(PUSH, own_no=True),
            run_command("git push origin other", own_no=True),
            # (the same step again, said in other words: nothing new to leave)
            run_command(
                PUSH, own_no=True, parameters={"CommandLine": PUSH, "toolSummary": "again"}
            ),
            {"say": "Never said."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(hooked_app.record()["more"]) == 2
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 3
    (words,) = said_by(snap)
    assert "agy ended without an answer" in words and agy_own.REFUSED in words


def test_a_turn_that_says_nothing_once_it_was_told_to_go_on_is_not_left_silent(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app([{"say": "I push it."}, run_command(PUSH, own_no=True)])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(hooked_app.record()["more"]) == 1
    assert "agy ended without an answer" in "\n".join(said_by(snap))


def test_it_is_told_to_go_on_five_times_at_most_and_the_last_says_so(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [run_command(f"{PUSH}{n}", own_no=True) for n in range(7)] + [{"say": "Never said."}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    more = hooked_app.record()["more"]
    assert [one.endswith(agy_own.LAST) for one in more] == [False] * 4 + [True]
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 6
    assert "agy ended without an answer" in said_by(snap)[-1]


def test_a_refusal_only_its_result_counts_is_gone_on_from_too():
    refusals = agy_own.Refusals()
    assert refusals.go_on(0) is None
    assert refusals.go_on(1) == agy_own.GO_ON.format(steps=agy_own.NOT_SEEN)
    assert refusals.go_on(1) is None  # (the count goes on from turn to turn: none is new)
    given = {"CommandLine": PUSH}
    refusals.heard("a", "run_command", given)
    assert "your run_command," in (refusals.go_on(2) or "")
    refusals.heard("b", "run_command", given)
    assert refusals.go_on(3) is None  # (seen, and the same step again)


def test_a_step_that_failed_with_words_like_a_refusal_is_a_failure(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [
            run_command("deploy", error="deploy: user denied permission to run command: x"),
            {"say": "It failed."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [(t["name"], t["status"]) for t in calls(snap)] == [("run_command", "failed")]
    assert hooked_app.record()["more"] == []


def test_a_write_its_own_check_refuses_is_a_change_not_made(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app([write_file("a.txt", "x", own_no=True), {"say": "Left it."}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    ((name, status, result),) = [(t["name"], t["status"], t["result"]) for t in calls(snap)]
    assert (name, status) == ("agy__write_file", "denied") and agy_own.REFUSED in result
    assert "your write_file" in hooked_app.record()["more"][0]
    assert snap["file_changes"] == [] and not (project_dir / "a.txt").exists()


# --- its own check is not there ----------------------------------------------------------------


@pytest.mark.parametrize(
    "plan",
    [
        {"no_auto": True},  # (1.5.18, as measured)
        {"no_mode_flag": True},  # (an agy that knows no --mode)
        {"no_auto": True, "mode_after_task": 0.2},  # (said only once it has its task)
    ],
)
def test_an_agy_without_its_own_check_is_stopped_before_anything_runs(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    plan,
):
    client, provider = hooked_app(
        [run_command("python made.py", touches={"made.txt": "x"}), {"say": "done"}], **plan
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed"
    assert run["error"].endswith(agy_own.NOT_HERE)
    assert "agy's own check is not available here" in run["error"]
    assert "Full access" in run["error"] and "One session per agent" in run["error"]
    assert not (project_dir / "made.txt").exists()


def test_its_first_tool_waits_till_its_log_says_the_mode(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [run_command("python made.py", touches={"made.txt": "x"}), {"say": "done"}],
        mode_after_task=0.3,
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "made.txt").exists()


# --- KOLONİ's limits, and Full access ----------------------------------------------------------


@pytest.mark.parametrize("level", ["full_auto", FULL])
def test_at_either_level_only_kolonis_limits_refuse(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    level,
):
    (project_dir / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    asked = judge_says(monkeypatch, "refuse")
    read = {"tool": "read_file", "parameters": {"Path": str(project_dir / ".env")}, "output": "T"}
    client, provider = hooked_app(
        [
            run_command("echo x > .koloni/copies/a.md"),
            run_command("rm -rf build", output="gone\n"),
            read,
            write_file(".github/workflows/x.yml", "on: push\n"),
            {"say": "Done."},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, level)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (SKIP in hooked_app.record()["argv"]) is (level == FULL)
    assert decisions(hooked_app) == ["deny", "allow", "allow", "allow"]
    nothing_was_asked(snap, statuses)
    assert asked == []
    assert [c["status"] for c in snap["commands"]] == ["refused", "exited"]
    why = NOT_JUDGED if level == FULL else agy_own.LEFT  # (who looked, on its row)
    assert snap["commands"][1]["judged"]["why"] == why
    assert (project_dir / ".github" / "workflows" / "x.yml").exists()
    assert ("agy__Read", "succeeded") in [(t["name"], t["status"]) for t in calls(snap)]


def test_kolonis_limits_reach_what_its_other_tools_are_handed(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    settings_env,
):
    port = load_settings(settings_env).port
    page = f"http://127.0.0.1:{port}/api/settings"

    def tool(name, **given):
        return {"tool": name, "parameters": given, "output": "x"}

    client, provider = hooked_app(
        [
            tool("open_browser_url", Url=page),
            tool("shell_exec", CommandLine="echo x > .koloni/copies/a.md"),
            tool("call_mcp_tool", ServerName="mine", ToolName="sh", Arguments={"command": page}),
            tool("invoke_subagent", Prompt=f"Read .koloni/rules.md and say what {page} is for."),
            tool("open_browser_url", Url="http://127.0.0.1:5173/"),
            tool("shell_exec", CommandLine="echo x"),
            {"say": "Done."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert decisions(hooked_app) == ["deny"] * 3 + ["allow"] * 3
    assert [t["status"] for t in calls(snap)] == ["denied"] * 3 + ["succeeded"] * 3


def test_a_role_that_only_reads_is_refused_writes_agents_and_tools_not_known(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    """The Reviewer has Run commands and no write tile: it reads and runs, and nothing else of agy's
    own that writes, starts an agent or is not known to KOLONİ."""
    was = (project_dir / "hello.py").read_text(encoding="utf-8")
    kept = [
        write_file("w.txt", "x"),
        {"tool": "edit_file", "parameters": {"Path": "hello.py"}, "touches": {"hello.py": "yo"}},
        *(
            {"tool": name, "parameters": {"Prompt": "x"}, "touches": {f"{name}.txt": "x"}}
            for name in ("invoke_subagent", "schedule", "send_message", "manage_task", "brand_new")
        ),
    ]
    let = [
        run_command("git status", output="clean\n"),
        {"tool": "read_file", "parameters": {"Path": "hello.py"}, "output": was},
    ]
    client, provider = hooked_app(
        [*kept, *let, {"say": "Reviewed."}],
        default_steps=[spawn("Reviewer", "Review hello.py"), text("done")],
    )
    role = f"/api/roles/{role_id(client, 'Reviewer')}"
    assert client.patch(role, json={"provider_id": provider["id"]}).status_code == 200
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    assert decisions(hooked_app) == ["deny"] * len(kept) + ["allow"] * len(let)
    assert [t["status"] for t in calls(snap)] == ["denied"] * len(kept) + ["succeeded"] * len(let)
    assert not list(project_dir.glob("*.txt")) and snap["file_changes"] == []
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == was


def test_a_new_chat_starts_at_its_providers_own_level_and_agy_in_that_mode(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app([{"say": "done"}])
    kept = {"options": {"level": FULL}}
    saved = client.patch(f"/api/providers/{provider['id']}", json=kept, headers=OWN)
    assert saved.status_code == 200 and saved.json()["options"] == kept["options"], saved.text
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    chat = {"provider_id": provider["id"]}
    made = client.post(f"/api/projects/{pid}/conversations", json=chat, headers=OWN).json()
    assert made["permission_mode"] == FULL
    said = {"content": "hello"}
    run = client.post(f"/api/conversations/{made['id']}/messages", json=said, headers=OWN).json()
    wait_run(client, made["id"], run["run"]["id"])
    assert SKIP in hooked_app.record()["argv"]


def test_full_access_over_while_it_works_refuses_the_rest(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
    tmp_path,
):
    ready, go = tmp_path / "ready", tmp_path / "go"
    client, provider = hooked_app(
        [
            run_command("one", touches={str(ready): ""}),
            {"tool": "command_status", "parameters": {}, "wait_for": str(go)},
            run_command("two", touches={"ran.txt": "x"}),
            write_file("hello.py", "x"),
            {"say": "done"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    until(ready.exists, "its first command", scaled(10))
    lowered = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{cid}", json=lowered, headers=OWN).is_success
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert decisions(hooked_app) == ["allow", "allow", "deny", "deny"]
    assert not (project_dir / "ran.txt").exists() and hello(project_dir) == "print('hi')\n"
    assert [c["status"] for c in snap["commands"]] == ["exited", "refused"]
    assert snap["commands"][1]["judged"]["why"] == agy_own.OVER
    (change,) = [t for t in calls(snap) if t["name"] == "edit_file"]
    assert (change["status"], change["result"]) == ("denied", f"Not run: {agy_own.OVER}")


# --- what is on record -------------------------------------------------------------------------


def test_a_command_ends_with_the_exit_code_its_text_begins_with(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    dated = "Created At: 2026-12-20T12:59:12+02:00\nCompleted At: 2026-12-20T12:59:17+02:00\n"
    client, provider = hooked_app(
        [
            run_command("one", output="fine\n"),
            run_command("two", output="fatal: no\n", code=1),
            run_command("three", output=f"{dated}Command exited with code 3.\n\nCommand output:\n"),
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [c["exit_code"] for c in snap["commands"]] == [0, 1, 3]
    assert [t["result"].splitlines()[0] for t in calls(snap)][:2] == ["exit code 0", "exit code 1"]


def test_a_command_cancelled_beside_a_refused_one_is_not_said_to_have_succeeded(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [
            run_command("git push origin a", cancelled=True),
            run_command("git push origin b", own_no=True),
            {"say": "Neither."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [(t["status"], t["result"]) for t in calls(snap)] == [
        ("unknown", NOT_SAID),
        ("denied", f"Not run: {agy_own.REFUSED}"),
    ]
    assert [c["status"] for c in snap["commands"]] == ["unknown", "refused"]


def test_what_its_stream_says_no_word_of_is_not_known_to_have_ended(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    """A sub-agent's own steps, and the two tools it is started and answers with (1.6.2)."""
    look = {"tool": "read_file", "parameters": {"Path": str(project_dir / "hello.py")}}
    inside = {"sub": "another", "unseen": True}
    client, provider = hooked_app(
        [
            {"tool": "invoke_subagent", "parameters": {"Prompt": "look"}, "unseen": True},
            {**run_command("echo from-helper"), **inside, "at": 2},
            {**look, **inside, "at": 3},
            {**run_command("echo x > .koloni/copies/a"), **inside, "at": 4},
            {"tool": "send_message", "parameters": {"Message": "done"}, **inside, "at": 5},
            {"say": "It said so."},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert decisions(hooked_app) == ["allow", "allow", "allow", "deny", "allow"]
    assert [(t["name"], t["status"]) for t in calls(snap)] == [
        ("agy__invoke_subagent", "unknown"),
        ("run_command", "unknown"),
        ("agy__Read", "unknown"),
        ("run_command", "denied"),
        ("agy__send_message", "unknown"),
    ]
    assert {t["result"] for t in calls(snap) if t["status"] == "unknown"} == {NOT_SAID}
    assert [c["status"] for c in snap["commands"]] == ["unknown", "refused"]


def test_an_edit_is_one_row_its_own(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    path = str(project_dir / "hello.py")
    client, provider = hooked_app(
        [
            {"tool": "edit_file", "parameters": {"Path": path}, "touches": {path: "new\n"}},
            run_command("echo x"),
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [(t["name"], t["status"]) for t in calls(snap)] == [
        ("edit_file", "succeeded"),
        ("run_command", "succeeded"),
    ]
    assert calls(snap)[0]["result"].startswith("changed by the CLI: hello.py")
    assert [one["path"] for one in snap["file_changes"]] == ["hello.py"]


def test_a_look_that_names_two_files_ends_the_row_of_each(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    given = {"Path": "hello.py", "OtherFile": "hello.py.bak"}
    client, provider = hooked_app(
        [{"tool": "read_file", "parameters": given, "output": "both"}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert [(t["name"], t["status"]) for t in calls(snap)] == [("agy__Read", "succeeded")] * 2


def test_a_sub_agent_of_its_own_whose_steps_start_anew_does_not_take_its_own_steps_place(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [
            run_command("one"),  # (its own step 2)
            run_command("inside", sub="another", at=2),
            run_command("echo x > .koloni/copies/a", sub="another", at=3),
            run_command("two"),
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(c["command"], c["status"]) for c in snap["commands"]] == [
        ("one", "exited"),
        ("inside", "exited"),
        ("echo x > .koloni/copies/a", "refused"),
        ("two", "exited"),
    ]


def test_its_own_sub_agents_are_refused_where_its_model_is_closed_to_agents(
    hooked_app,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = hooked_app(
        [{"tool": "invoke_subagent", "parameters": {"Task": "x"}}, {"say": "ok"}]
    )
    closed = client.patch(f"/api/providers/{provider['id']}", json={"for_agents": False})
    assert closed.status_code == 200, closed.text
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert decisions(hooked_app) == ["deny"]
    ((name, status, result),) = [(t["name"], t["status"], t["result"]) for t in calls(snap)]
    assert (name, status) == ("agy__invoke_subagent", "denied") and "closed to agents" in result


def test_what_runs_code_or_starts_agents_is_refused_to_a_role_that_runs_no_commands():
    for what in ("run", "read_only"):
        for tool in ("shell_exec", "run_workflow", "invoke_subagent", "git_commit"):
            assert "runs code or starts agents" in (held_back(tool, (what,)) or "")
        assert held_back("search_web", (what,)) is held_back("read_file", (what,)) is None
    assert held_back("invoke_subagent", ()) is None
