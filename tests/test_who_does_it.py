"""Who does a job (0.2.3): the Orchestrator is told the models it may give one to, how to choose, and
what is left of each plan."""

from datetime import timedelta

import pytest

from app.agent.context_mixin import TEAM_PROMPT
from tests.kept_helpers import patch_role
from tests.test_chat_flow import text
from tests.test_provider_limits_picks import reading
from tests.test_spawn import begin, call, step
from tests.test_team import results, team  # noqa: F401  (a fixture)
from tests.test_tier_scenarios import WHY, tiered

pytestmark = pytest.mark.no_po


def opened(client, wait_run, project_dir):
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    return snap, *results(snap)


def asked(**more):
    return step(call("spawn_agent", {"role": "Coder", "task": "t", "why": WHY, **more}, "a"))


def test_the_models_are_in_the_instructions_and_what_is_left_after_the_users_message(
    team,  # noqa: F811
    wait_run,
    project_dir,
):
    client, default, _fast = team([step(call("list_files", {}, "l")), text("a"), text("b")])
    codex = team.providers["Codex"]["id"]
    windows = [(None, 300, 40), (None, 10080, 7), ("seven_day_opus", None, 25)]
    reading(client, codex, 7, read=timedelta(minutes=5, seconds=20), windows=windows)
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    first, second = default.calls[0], default.calls[1]
    system = first[0]["content"]
    assert TEAM_PROMPT + "\n\nModels for sub-agents, by provider" in system
    assert '- "Codex" (Codex CLI' in system and "left, read" not in system
    left = (
        "\n\n(KOLONİ: What is left of the plans your sub-agents' models run on: Codex: 60% of its "
        "5 hours, 93% of its week, 75% of its seven_day_opus left, read 5 min ago.)"
    )
    said = [m["content"] for m in first if m["role"] == "user"]
    assert said[-1].endswith(left)
    # The same at the next step, whatever was read since: what came before it stays as it was.
    assert second[: len(first)] == first
    tool = next(t for t in default.tool_args[0] if t["function"]["name"] == "spawn_agent")
    assert '"deep"' not in str(tool) and "in your instructions" in str(tool)
    # The next answer reads it anew, and its own message alone has it.
    reading(client, codex, 7, read=timedelta(days=8))
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "next"}).json()
    wait_run(client, cid, run_id["run"]["id"])
    users = [m["content"] for m in default.calls[-1] if m["role"] == "user"]
    assert users[-1].endswith("Codex: not known.)") and "left, read" not in users[0]


def test_with_no_plan_among_them_nothing_is_said_of_one(team, wait_run, project_dir):  # noqa: F811
    client, default, _fast = team([text("a")])
    codex = team.providers["Codex"]["id"]
    assert client.patch(f"/api/providers/{codex}", json={"for_agents": False}).status_code == 200
    cid, run_id = begin(client, project_dir)
    wait_run(client, cid, run_id)
    assert "What is left of the plans" not in str(default.calls)
