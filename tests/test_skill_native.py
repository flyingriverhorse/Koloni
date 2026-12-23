"""Skills on a CLI run Native (0.2.2). Codex, Copilot and agy are offered use_skill and
run_skill_script over KOLONİ's bridge, as a session is, and told each skill's name and line: given
its text alone they looked for its files in the project (measured 23 Dec 2026, Codex and Copilot).
Claude Code's go as its own (`test_claude_control_scenarios.py`)."""

import json
import os
import sys
from pathlib import Path

import pytest

from app.shell.command_facts import SKILL_ASKED
from tests.kept_helpers import patch_role
from tests.test_agy_agent import agy_app, short_bridge_wait  # noqa: F401  (fixtures)
from tests.test_agy_hook_scenarios import hooked_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_read_only_roles_scenarios import clis, on  # noqa: F401  (a fixture)
from tests.test_skill_scenarios import ORIGIN, TITLE, add, give, skill_dir  # noqa: F401
from tests.test_spawn import begin, reads_only, spawn
from tests.turn_helpers import judge_says

LINE = "tidy: Keep changes small and plain."
USES = [
    {"koloni": "use_skill", "args": {"name": "tidy"}},
    {"koloni": "run_skill_script", "args": TITLE},
    {"say": "done"},
]
OFFERED = {"use_skill", "run_skill_script"}


@pytest.fixture(autouse=True)
def this_python_first(monkeypatch):
    here = str(Path(sys.executable).parent)
    monkeypatch.setenv("PATH", os.pathsep.join([here, os.environ.get("PATH", "")]))


def told(seen):
    """What the stand-in CLI was sent, whichever field its record keeps it in."""
    return json.dumps(seen.get("stdin") or seen["prompt"], ensure_ascii=False)


def lead_of(snap):
    return next(agent for agent in snap["agents"] if agent["depth"] == 0)


@pytest.mark.parametrize("cli", ["native_app", "copilot_native", "hooked_app"])
def test_a_native_cli_reads_its_skill_and_runs_its_script_through_koloni(
    request,
    wait_run,
    project_dir,
    skill_dir,
    cli,  # noqa: F811
):
    app = request.getfixturevalue(cli)
    client, provider = app(USES)[:2]
    add(client, skill_dir)
    give(client, "Lead", "tidy")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = app.record()
    assert set(seen["tools"]) >= OFFERED and "run_command" not in seen["tools"]
    assert LINE in told(seen) and "SECRET-BODY" not in told(seen)
    calls = {one["name"]: (one["status"], one["result"]) for one in snap["tool_calls"]}
    assert calls["use_skill"][0] == "succeeded" and "SECRET-BODY" in calls["use_skill"][1], calls
    assert calls["run_skill_script"][0] == "succeeded" and "ok" in calls["run_skill_script"][1]
    assert [(one["status"], one["exit_code"]) for one in snap["commands"]] == [("exited", 0)]
    # on record as read, not as given in full in its brief
    assert lead_of(snap)["skills"]["in_brief"] == []
    (row,) = client.get("/api/record").json()["skills"]
    assert (row["used"], row["in_brief"]) == (1, 0)


@pytest.mark.judge
def test_its_script_without_your_leave_goes_to_the_judge_as_a_sessions(
    native_app,
    wait_run,
    project_dir,
    skill_dir,
    monkeypatch,  # noqa: F811
):
    asked = judge_says(monkeypatch, "refuse")
    client, provider, _ = native_app(USES)
    skill = add(client, skill_dir)
    asks = {"scripts_run_unasked": False}
    assert client.patch(f"/api/skills/{skill['id']}", json=asks, headers=ORIGIN).is_success
    give(client, "Lead", "tidy")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    (line,) = asked
    assert "check.py" in line and ("skill", SKILL_ASKED.format(said='"tidy"')) in asked.facts[line]
    assert [one["status"] for one in snap["commands"]] == ["refused"]


def test_a_read_only_sub_agent_with_no_run_command_is_offered_no_script(
    clis,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
):
    client, providers = clis([spawn("Reviewer", "review it", "r0"), text("done")], codex=USES)
    on(client, providers, "Codex", "Reviewer")
    assert patch_role(client, "Reviewer", tools=reads_only(client)).is_success
    add(client, skill_dir)
    give(client, "Reviewer", "tidy")
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    seen = clis.record("Codex")
    assert OFFERED & set(seen["tools"]) == {"use_skill"} and LINE in told(seen)
    # (called all the same, it is no tool of its own: nothing ran)
    assert snap["commands"] == []


def test_an_agy_that_only_reads_is_offered_no_script(
    agy_app,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
):
    client, provider, _ = agy_app(USES[:1] + USES[2:])
    add(client, skill_dir)
    give(client, "Lead", "tidy")
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    seen = agy_app.record()
    assert OFFERED & set(seen["tools"]) == {"use_skill"} and LINE in told(seen)


@pytest.mark.parametrize("why", ["older", "no bridge"])
def test_a_cli_without_kolonis_tools_is_given_its_skills_whole(
    agy_app,
    wait_run,
    project_dir,
    skill_dir,
    short_bridge_wait,
    why,  # noqa: F811
):
    how = {"version": "1.4.8"} if why == "older" else {"no_bridge": True}
    client, provider, _ = agy_app([{"say": "done"}], mode="native", **how)
    add(client, skill_dir)
    give(client, "Lead", "tidy")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert "SECRET-BODY" in told(agy_app.record())
    if why == "older":
        assert lead_of(snap)["skills"]["in_brief"] == ["tidy"]
