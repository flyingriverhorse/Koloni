"""What is left of a plan, asked again when something goes by it (seen live, 29 Dec 2026: four agents
were given to a Codex whose 5 hours had been used up elsewhere; 1 Jan 2027: the page went on saying
"10% left" after the limit was met): before an agent is opened on a plan whose last reading is old,
and when a model is refused for its plan's limit. No model is called for it. No CLI, no network."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

import app.llm.limits
from app.db.models import Agent, Provider
from app.llm import plan_fresh
from app.llm.model_client import ModelUnavailable
from tests.conftest import scaled
from tests.fakes import ScriptedModel
from tests.kept_helpers import patch_role, spawn
from tests.test_chat_flow import text
from tests.test_limits_scenarios import told_by_codex
from tests.test_provider_limits_picks import reading
from tests.test_spawn import begin, step
from tests.test_team import team  # noqa: F401  (a fixture)

pytestmark = pytest.mark.no_po
LIMIT = ModelUnavailable("Codex reported an error: You've hit your usage limit.")
OLD = timedelta(hours=1)


@pytest.fixture
def codex(team, monkeypatch):  # noqa: F811
    """A Reviewer whose models are Codex's, then Fast's; Codex's plan read `read` ago at 90%, and
    asked now `says` it. `asked` counts that; `steps` are what Codex's model does."""

    def make(lead, steps, read, says=100, listed=("Codex", "Fast"), fast="looked"):
        client, _default, _fast = team(lead, [text(fast) if isinstance(fast, str) else fast])
        client.headers["Origin"] = "http://127.0.0.1:8790"
        ids = {name: one["id"] for name, one in team.providers.items()}
        models = {"Codex": "astra", "Fast": "deep"}
        rows = {"models": [{"name": "astra"}]}
        assert client.patch(f"/api/providers/{ids['Codex']}", json=rows).status_code == 200
        own = [{"provider_id": ids[one], "model_id": models[one]} for one in listed]
        assert patch_role(client, "Reviewer", models=own).status_code == 200
        reading(client, ids["Codex"], 90, read=read)
        model = ScriptedModel(steps, model_id="astra")
        client.app.state.providers.named["Codex"] = model
        asked, resets = [], int(time.time()) + 7200

        async def app_server(executable, timeout, home=None):
            asked.append(says)
            if says is None:
                await asyncio.sleep(scaled(60))
            return told_by_codex(resets, used=says, credits=False)

        monkeypatch.setattr(app.llm.limits, "app_server", app_server)
        return client, ids["Codex"], model, asked, datetime.fromtimestamp(resets, UTC)

    return make


def opened(client, wait_run, project_dir, **chat):
    snap = wait_run(client, *begin(client, project_dir, **chat))
    return snap, [one for one in snap["agents"] if one["depth"]]


def left_now(client, provider_id):
    limits = client.get(f"/api/providers/{provider_id}/limits").json()
    return [window["used_percent"] for window in limits["windows"]]


LEAD = [step(spawn("Reviewer")), text("done")]


def test_an_old_reading_is_asked_again_before_an_agent_is_given_to_the_plan(
    codex, wait_run, project_dir
):
    client, _id, model, asked, _resets = codex(LEAD, [], OLD)
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["provider_name"], reviewer["report"]) == ("Fast", "looked")
    assert (model.calls, asked) == ([], [100])
    assert "plan is used up" in reviewer["chosen_why"]


def test_one_read_a_moment_ago_is_not_asked_again(codex, wait_run, project_dir):
    client, _id, _model, asked, _ = codex(LEAD, [text("by Codex")], timedelta(minutes=5))
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["provider_name"], reviewer["report"], asked) == ("Codex", "by Codex", [])


def test_a_plan_that_does_not_answer_in_time_holds_no_agent_up(
    codex, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(plan_fresh, "FRESH_SECONDS", 0.05)
    client, _id, _model, asked, _ = codex(LEAD, [text("by Codex")], OLD, says=None)
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["provider_name"], reviewer["report"]) == ("Codex", "by Codex")
    assert asked == [None]


def test_a_question_that_hangs_is_waited_for_once_however_many_ask(client, monkeypatch):
    waits, asked = [], []

    async def wait(readings, timeout):
        waits.append(timeout)
        return await asyncio.wait(readings, timeout=timeout)

    async def app_server(executable, timeout, home=None):
        asked.append(1)
        await asyncio.sleep(scaled(60))

    async def three_agents():
        plan, limits = Provider(id="p", name="Codex", kind="codex_cli"), client.app.state.providers
        return [await plan_fresh.fresh(limits.limits, plan) for _agent in range(3)]

    monkeypatch.setattr(plan_fresh, "FRESH_SECONDS", 0.3)
    monkeypatch.setattr(plan_fresh, "asyncio", SimpleNamespace(wait=wait))
    monkeypatch.setattr(app.llm.limits, "app_server", app_server)
    assert asyncio.run(three_agents()) == [False] * 3
    assert len(asked) == 1
    assert sum(waits) < 0.5  # (not 0.3 for each of the three; a clock may end a wait a tick early)


def test_a_failure_of_another_kind_asks_nothing(codex, wait_run, project_dir):
    broke = ModelUnavailable("Codex exited with code 1: boom")
    client, _id, _model, asked, _ = codex(LEAD, [broke], timedelta(0), listed=("Codex",))
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["status"], reviewer["failure"], asked) == ("failed", "cli_crashed", [])


def test_a_refused_agent_moves_and_the_page_has_the_new_number(codex, wait_run, project_dir):
    client, codex_id, _model, asked, resets = codex(LEAD, [LIMIT], timedelta(0))
    assert left_now(client, codex_id)[1] == 90
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["provider_name"], reviewer["status"]) == ("Fast", "completed")
    left = reviewer["left_full"]
    assert left["provider"] == "Codex"
    assert datetime.fromisoformat(left["resets_at"]) == resets
    assert (left_now(client, codex_id), asked) == ([100], [100])
    # Renamed, what it left goes by the new name too.
    client.patch(f"/api/providers/{codex_id}", json={"name": "Codex 2"})
    with client.app.state.session_factory() as session:
        kept = session.get_one(Agent, reviewer["id"]).left_full
    assert kept == {**left, "provider": "Codex 2", "resets_at": resets.isoformat()}


def test_nor_is_a_refused_agent_moved_onto_a_plan_used_up_since_it_was_read(
    codex, wait_run, project_dir
):
    client, _id, model, asked, _ = codex(LEAD, [], OLD, listed=("Fast", "Codex"), fast=LIMIT)
    _snap, (reviewer,) = opened(client, wait_run, project_dir)
    assert (reviewer["provider_name"], reviewer["status"]) == ("Fast", "failed")
    assert (model.calls, asked) == ([], [100])


def test_agents_refused_together_know_when_the_plan_is_back_and_ask_once(
    codex, wait_run, project_dir
):
    both = step(spawn("Reviewer", id="s1"), spawn("Reviewer", id="s2"))
    client, _id, _model, asked, resets = codex(
        [both, text("done")], [LIMIT, LIMIT], timedelta(0), listed=("Codex",)
    )
    _snap, agents = opened(client, wait_run, project_dir)
    assert [(one["status"], one["failure"], one["left_full"]) for one in agents] == [
        ("failed", "rate_limited", None)
    ] * 2
    assert {datetime.fromisoformat(one["failure_resets_at"]) for one in agents} == {resets}
    assert asked == [100]


def test_the_orchestrators_own_limit_says_when_it_is_back(codex, wait_run, project_dir):
    client, codex_id, _model, asked, resets = codex([], [LIMIT], timedelta(0))
    snap, _ = opened(client, wait_run, project_dir, provider_id=codex_id, model_id="astra")
    lead = snap["agents"][0]
    assert (snap["runs"][0]["status"], lead["failure"]) == ("failed", "rate_limited")
    assert datetime.fromisoformat(lead["failure_resets_at"]) == resets
    assert asked == [100]
