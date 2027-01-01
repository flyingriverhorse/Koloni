"""Skills on a CLI run Native (0.2.2). Codex, Copilot and agy are offered use_skill and
run_skill_script over KOLONİ's bridge, as a session is, and told each skill's name and line: given
its text alone they looked for its files in the project (measured 23 Dec 2026, Codex and Copilot).
Claude Code's go as its own (`test_claude_control_scenarios.py`)."""

import json
import os
import sys
from pathlib import Path

import pytest

from app.agent.skills_mixin import SHUT_WHY
from app.judge import risk_judge
from app.shell.command_facts import SKILL_ASKED
from app.told.everyone import SKILLS_PROMPT, SKILLS_SHUT
from tests.kept_helpers import patch_role
from tests.test_agy_agent import agy_app, short_bridge_wait  # noqa: F401  (fixtures)
from tests.test_agy_hook_scenarios import hooked_app  # noqa: F401  (a fixture)
from tests.test_chat_flow import text
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_read_only_roles_scenarios import clis, on  # noqa: F401  (a fixture)
from tests.test_skill_scenarios import ORIGIN, TITLE, add, skill_dir  # noqa: F401
from tests.test_spawn import begin, reads_only, spawn
from tests.turn_helpers import judge_says, only_temp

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
    skill = add(client, skill_dir)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = app.record()
    assert set(seen["tools"]) >= OFFERED and "run_command" not in seen["tools"]
    assert LINE in told(seen) and "SECRET-BODY" not in told(seen)
    calls = {one["name"]: (one["status"], one["result"]) for one in snap["tool_calls"]}
    assert calls["use_skill"][0] == "succeeded" and "SECRET-BODY" in calls["use_skill"][1], calls
    assert calls["run_skill_script"][0] == "succeeded" and "ok" in calls["run_skill_script"][1]
    (ran,) = snap["commands"]
    assert (ran["status"], ran["exit_code"]) == ("exited", 0)
    # its own script, in KOLONİ's copy of the skill - no other command that prints "ok"
    assert ran["command"].endswith(f'"{Path(skill["folder"], TITLE["script"])}"'), ran["command"]
    # on record as read
    (row,) = client.get("/api/record").json()["skills"]
    assert (row["skill"], row["agents"]) == ("tidy", 1)


@pytest.mark.judge
def test_its_script_without_your_leave_goes_to_the_judge_as_a_sessions(
    native_app,
    wait_run,
    project_dir,
    skill_dir,
    monkeypatch,  # noqa: F811
):
    asked, programs, shown = judge_says(monkeypatch, "refuse"), [], risk_judge.prompt

    def prompt(said, command, earlier, program, *rest, **more):
        programs.append(program)
        return shown(said, command, earlier, program, *rest, **more)

    monkeypatch.setattr(risk_judge, "prompt", prompt)
    client, provider, _ = native_app(USES)
    skill = add(client, skill_dir)
    asks = {"scripts_run_unasked": False}
    assert client.patch(f"/api/skills/{skill['id']}", json=asks, headers=ORIGIN).is_success
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    (line,) = asked
    told = ("skill_look", SKILL_ASKED.format(said='"tidy"'))
    assert "check.py" in line and told in asked.facts[line]
    assert programs[-1][0] == "tidy/scripts/check.py"  # (it reads the script)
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
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    seen = clis.record("Codex")
    assert OFFERED & set(seen["tools"]) == {"use_skill"} and LINE in told(seen)
    # (called all the same, it is no tool of its own: nothing ran)
    assert snap["commands"] == []


def test_a_codex_in_its_read_only_sandbox_is_offered_no_script(
    clis,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
):
    # (the Reviewer as it comes: Run commands, no tool that writes - its commands write nothing on
    # Codex, and KOLONİ would run the script outside that sandbox)
    client, providers = clis([spawn("Reviewer", "review it", "r0"), text("done")], codex=USES)
    on(client, providers, "Codex", "Reviewer")
    add(client, skill_dir)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=60)
    seen = clis.record("Codex")
    only_temp(seen)
    assert OFFERED & set(seen["tools"]) == {"use_skill"} and LINE in told(seen)
    assert snap["commands"] == []  # (called all the same)


def test_an_agy_that_only_reads_is_offered_no_script(
    agy_app,
    wait_run,
    project_dir,
    skill_dir,  # noqa: F811
):
    client, provider, _ = agy_app(USES[:1] + USES[2:])
    add(client, skill_dir)
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    seen = agy_app.record()
    assert OFFERED & set(seen["tools"]) == {"use_skill"} and LINE in told(seen)


@pytest.mark.parametrize("why", ["older", "no bridge"])
def test_a_cli_without_kolonis_tools_is_told_it_cannot_open_the_skills(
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
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    sent = told(agy_app.record())
    assert SKILLS_SHUT in sent and LINE in sent
    assert "SECRET-BODY" not in sent and SKILLS_PROMPT not in sent
    assert lead_of(snap)["skills"] == {"given": [], "left_out": {"tidy": SHUT_WHY}}
