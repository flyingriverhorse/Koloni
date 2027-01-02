"""Slice 49: which model writes the plan, and what never plans."""

import pytest

from tests.fakes import ScriptedModel
from tests.test_chat_flow import text
from tests.test_claude_native import (  # noqa: F401  (a fixture)
    BASH,
    WRITE,
    claude_app,
    hello,
    hooked,
    reasons,
)
from tests.test_spawn import begin
from tests.test_team import team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import ORIGIN

PLAN = "# PLAN: 1. look. 2. say done."


def lead_of(snap, run_id):
    return next(a for a in snap["agents"] if a["run_id"] == run_id and a["depth"] == 0)


def test_the_plan_is_written_by_the_teams_strongest_model_and_the_work_by_the_conversations(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    client, _default, _fast = team([text("done")], [text(PLAN)])
    client.headers["Origin"] = ORIGIN
    fast = team.providers["Fast"]["id"]
    assert (
        client.patch(
            f"/api/providers/{fast}",
            json={"models": [{"name": "quick"}, {"name": "deep", "tier": "strongest"}]},
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id)
    plan = next(r for r in snap["runs"] if r["id"] == run_id)["plan"]
    assert (plan["text"], plan["status"], plan["strongest"]) == (PLAN, "proposed", True)
    assert lead_of(snap, run_id)["provider_name"] == "Fast" and ("Fast", "deep") in team.asked
    work = client.post(f"/api/runs/{run_id}/plan/approve", json={}).json()["run_id"]
    snap = wait_run(client, cid, work)
    assert lead_of(snap, work)["provider_name"] == "Local"
    # approved as it was, a second answer finds nothing to decide
    assert client.post(f"/api/runs/{run_id}/plan/reject", json={}).status_code == 409


def test_with_no_strongest_model_the_conversations_own_writes_the_plan(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    client, _default, _fast = team([text(PLAN)])
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id)
    plan = next(r for r in snap["runs"] if r["id"] == run_id)["plan"]
    assert (plan["text"], plan["strongest"], plan["model_id"]) == (PLAN, False, "big-model")
    assert lead_of(snap, run_id)["provider_name"] == "Local"
    # turned off only from the app's own page; on, from anywhere
    off = {"plan_first": False}
    assert client.patch(f"/api/conversations/{cid}", json=off).status_code == 403
    assert (
        client.patch(f"/api/conversations/{cid}", json=off, headers={"Origin": ORIGIN}).status_code
        == 200
    )
    assert client.patch(f"/api/conversations/{cid}", json={"plan_first": True}).status_code == 200


@pytest.mark.usefixtures("kept_roles")
def test_plan_first_plans_with_the_planner_role_switched_off(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    # k-uzman-kutucuk: the Planner has an off switch now; Plan first is the Orchestrator's own
    # step (`Run.plan_turn`), never the Planner role's - it plans, and the work runs, without it.
    from tests.kept_helpers import patch_role

    client, _default, _fast = team([text(PLAN), text("done")])
    assert patch_role(client, "Planner", enabled=False).status_code == 200
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id)
    plan = next(r for r in snap["runs"] if r["id"] == run_id)["plan"]
    assert (plan["text"], plan["status"]) == (PLAN, "proposed")
    approved = client.post(f"/api/runs/{run_id}/plan/approve", json={}, headers={"Origin": ORIGIN})
    snap = wait_run(client, cid, approved.json()["run_id"])
    assert next(r for r in snap["runs"] if r["id"] == approved.json()["run_id"])["status"] == (
        "completed"
    )


def test_a_plans_writer_is_told_the_roles_it_may_name_and_what_they_can_do(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    """(Seen live, 29 Dec 2026: told of none, it planned "a separate reviewer opens every page".)"""
    from tests.kept_helpers import patch_role

    client, default, _fast = team([text(PLAN), text(PLAN)])
    assert patch_role(client, "Researcher", enabled=False).status_code == 200
    cid, run_id = begin(client, project_dir, plan_first=True)
    wait_run(client, cid, run_id)
    assert "spawn_agent" not in {t["function"]["name"] for t in default.tool_args[0]}
    roles = default.calls[0][0]["content"].split("\n\nThe roles:\n")[1]
    assert "- Tester — " in roles and "(can only read files, run commands, open pages" in roles
    assert "problems. (can only read files, run commands)" in roles
    assert "- Researcher" not in roles and "- Orchestrator" not in roles
    # one that opens nobody is told of none
    tools = next(r for r in client.get("/api/roles").json() if r["name"] == "Lead")["tools"]
    kept = [tool for tool in tools if tool != "spawn_agent"]
    assert patch_role(client, "Lead", tools=kept).status_code == 200
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "b"}).json()
    wait_run(client, cid, again["run"]["id"])
    assert "The roles:" not in default.calls[1][0]["content"]


def test_an_older_plan_is_not_approved_once_a_later_turn_has_started_but_may_be_turned_down(
    team,
    wait_run,
    project_dir,  # noqa: F811
):
    client, _default, _fast = team([text(PLAN), text("# PLAN B"), text("done")])
    client.headers["Origin"] = ORIGIN
    cid, first = begin(client, project_dir, plan_first=True)
    wait_run(client, cid, first)
    second = client.post(f"/api/conversations/{cid}/messages", json={"content": "b"}).json()
    wait_run(client, cid, second["run"]["id"])
    stale = client.post(f"/api/runs/{first}/plan/approve", json={})
    assert stale.status_code == 409 and "a later answer has started" in stale.json()["detail"]
    assert client.post(f"/api/runs/{first}/plan/reject", json={}).status_code == 200
    before = client.get(f"/api/conversations/{cid}").json()["conversation"]["updated_at"]
    work = client.post(f"/api/runs/{second['run']['id']}/plan/approve", json={}).json()["run_id"]
    snap = wait_run(client, cid, work)
    assert snap["conversation"]["updated_at"] > before  # its turn is activity, as a message is
    assert [r["plan"]["status"] for r in snap["runs"][:2]] == ["rejected", "approved"]


def test_a_cli_with_tools_of_its_own_plans_with_them_off(team, wait_run, project_dir):  # noqa: F811
    client, _default, _fast = team([])
    client.headers["Origin"] = ORIGIN
    codex = team.providers["Codex"]["id"]
    # as it speaks in a discussion: one step at a time, KOLONİ's reading tools only
    talker = ScriptedModel([text(PLAN)], model_id="codex-talk")
    team.stubs["Codex"].talker = lambda: talker
    cid, run_id = begin(client, project_dir, "full_auto", plan_first=True, provider_id=codex)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert (run["status"], run["plan"]["text"]) == ("completed", PLAN), run["error"]
    offered = {t["function"]["name"] for t in talker.tool_args[0]}
    assert team.stubs["Codex"].started == 0 and not {"write_file", "run_command"} & offered
    assert "update_plan" in offered  # (its plan's steps, for the map)
    # one that cannot be had so says why, and starts nothing
    team.stubs["Codex"].talker = lambda: team.stubs["Codex"]
    again = client.post(f"/api/conversations/{cid}/messages", json={"content": "b"}).json()
    run = wait_run(client, cid, again["run"]["id"])["runs"][1]
    assert run["status"] == "failed" and "cannot write a plan" in run["error"]
    assert team.stubs["Codex"].started == 0


def test_claude_code_plans_with_its_writing_and_running_tools_disallowed_and_no_mcp(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = claude_app([WRITE, BASH, {"say": PLAN}])
    cid, run_id = begin(
        client, project_dir, "full_auto", plan_first=True, provider_id=provider["id"]
    )
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["plan"]["text"] == PLAN, snap["runs"][0]["error"]
    argv = claude_app.record()["argv"]
    assert {"Write", "Edit", "Bash"} <= set(argv[argv.index("--disallowedTools") + 1].split(","))
    assert hooked(claude_app) == ["deny", "deny"]
    # (by the plan answer, not by its role: told the role may not, agy believed it after the
    # approval too)
    for why in reasons(claude_app):
        assert "not in a plan answer" in why and "Orchestrator role" not in why, why
    assert hello(project_dir) == "print('hi')\n" and snap["agents"][0]["mcp"] == []


def test_a_command_of_a_plan_turn_is_refused_by_the_turn_and_one_no_role_has_by_the_role(
    make_client, wait_run, project_dir
):
    from tests.test_spawn import call, role_id, step

    def refused(**patch):
        asks = step(call("run_command", {"command": "echo hi"}, "c"))
        client, _model = make_client([asks, text(PLAN)])
        if patch:
            client.patch(f"/api/roles/{role_id(client, 'Lead')}", json=patch)
        cid, run_id = begin(client, project_dir, "full_auto", plan_first=True)
        snap = wait_run(client, cid, run_id)
        assert snap["commands"] == []
        (row,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "c"]
        return row["result"]

    assert "once the user has approved the plan you can" in refused()
    # (its own role runs none: nor after the plan)
    assert "not available to the Orchestrator role" in refused(tools=["read_file"])


def test_the_jobs_on_the_to_do_are_read_while_a_plan_is_made_and_not_changed(
    make_client, wait_run, project_dir
):
    # A trial, 27 Dec 2026: "/plan do the jobs on To-do" - the plan asked where the list was.
    from tests.kept_helpers import OWN
    from tests.test_knowledge_page import _pid
    from tests.test_spawn import call, step

    client, model = make_client([step(call("read_backlog", {}, "b")), text(PLAN)])
    pid = _pid(client, project_dir)
    client.post(f"/api/projects/{pid}/backlog", json={"title": "Write a README"}, headers=OWN)
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id)
    (row,) = [t for t in snap["tool_calls"] if t["provider_call_id"] == "b"]
    assert "Write a README" in row["result"]
    # (the work reads the plan, not the list: the plan is to say that its tasks are ticked)
    assert "write among its details, with each task's id: with change_task" in row["result"]
    offered = {schema["function"]["name"] for schema in model.tool_args[0]}
    assert "read_backlog" in offered and not offered & {"add_task", "change_task"}


def test_a_plan_first_answer_still_looks_into_what_the_project_learned(
    make_client, wait_run, project_dir
):
    from app.memory import knows
    from tests.kept_helpers import OWN
    from tests.test_knowledge_page import PAY, _pages, _pid
    from tests.test_spawn import call, step

    client, model = make_client(
        [step(call("recall", {"query": "champion alias"}, "k")), text(PLAN)]
    )
    _pages(project_dir, {"0001.md": 'set_alias("m", "champion", 3)'}, ["0001.md"])
    row = client.post(f"/api/projects/{_pid(client, project_dir)}/knowledge", json=PAY, headers=OWN)
    assert row.status_code == 201, row.text
    cid, run_id = begin(client, project_dir, plan_first=True)
    snap = wait_run(client, cid, run_id)
    (found,) = [t["result"] for t in snap["tool_calls"] if t["provider_call_id"] == "k"]
    assert knows.LOOKED in found and 'set_alias("m", "champion", 3)' in found, found
    assert next(r for r in snap["runs"] if r["id"] == run_id)["plan"]["text"] == PLAN
