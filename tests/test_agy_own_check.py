"""agy run Native is checked by its own permission mode (`app.llm.agy_own`): how it is started at each
level, stopped where its own check is not there; what that check refuses is on record as not run, and
agy is told to go on - with an end to it; KOLONİ refuses what its code limits keep, no judge and no
card.

Against tests/fake_agy_cli.py, which does as agy 1.6.2 was measured to on 22 Dec 2026."""

import json

import pytest

from app.levels import NOT_JUDGED
from app.llm import agy_own
from app.llm.agy_tools import held_back
from app.llm.model_agy import AgyClient
from tests.conftest import scaled
from tests.keyed import OWN
from tests.test_agy_agent import SKIP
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
    assert more == agy_own.GO_ON.format(steps=json.dumps(PUSH))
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
    assert [PUSH in one for one in hooked_app.record()["more"]] == [True, False]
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
            run_command("echo x > .koloni/rules.md"),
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
    # shortcut: how a sub-agent's steps come is not measured (`fake_agy_cli`, "sub")
    client, provider = hooked_app(
        [
            run_command("one"),  # (its own step 2)
            run_command("inside", sub="another", at=2),
            run_command("echo x > .koloni/a", sub="another", at=3),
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
        ("echo x > .koloni/a", "refused"),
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
