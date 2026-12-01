"""Step limits, slice 2, Task 1 (0.1.11): an agent KOLONİ stopped - its loop guard, or its idle
clock - is reported to its opener with the rule "do not open the same job the same way again" last;
gone on with in a later turn, its opener is told it was stopped last time. Any other end - its
provider's failure, the user's Stop, the Orchestrator's, a step limit - is reported as before."""

from dataclasses import replace
from types import SimpleNamespace

from app.agent.limits_mixin import AGENT_IDLE, STOPPED_BEFORE, STOPPED_CIRCLING, TRY_ANOTHER_WAY
from app.llm.model_client import ModelUnavailable
from app.toolbox import signs
from tests.test_b397 import looking
from tests.test_b413 import fails, lead_heard
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import answer, asked
from tests.test_spawn import begin, call, spawn, step
from tests.test_stuck import quiet, quiet_spell  # noqa: F401  (`quiet`: a fixture)
from tests.test_team_requests_scenarios import agent

ONE_UP = "\n\nOne tier up: a stronger model"


def one_tier_up(child, after_check=False):
    return ONE_UP


def test_the_loop_guards_stop_is_told_with_why_its_record_a_tier_up_and_the_rule_last(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("the Coder could not")],
            "Coder": [*fails(2 * signs.STOP_AT), text("I read gone.py; it is not there.")],
        }
    )
    client.app.state.runner._one_tier_up = one_tier_up
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, run_id, timeout=30)
    heard = lead_heard(model)
    assert heard.startswith("Coder failed: stopped going round in circles: read_file failed 5")
    assert "from KOLONİ's record" in heard, heard  # (its record of what it did)
    assert heard.endswith(f"{ONE_UP}\n\n{TRY_ANOTHER_WAY}"), heard  # (the rule, last)


def test_the_idle_clocks_stop_is_told_the_same(quiet, wait_run):  # noqa: F811
    client, cli, cid, run_id, coder = quiet(("list_dir", {}))
    client.app.state.runner._one_tier_up = one_tier_up
    quiet_spell(client, coder)  # (told)
    quiet_spell(client, coder)  # (stopped)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert agent(snap, "Coder")["error"] == AGENT_IDLE.format(minutes=10)
    said = cli.lead_heard.replace("\\n", "\n")  # (the Lead's messages, as their repr)
    assert "Coder failed: stopped: nothing of its work moved for 10 minutes" in said, said
    assert f"{ONE_UP}\n\n{TRY_ANOTHER_WAY}" in said, said


def test_a_provider_failure_is_told_as_before(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("no")],
            "Coder": [ModelUnavailable("model server unreachable: refused")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, run_id, timeout=30)
    heard = lead_heard(model)
    assert heard.startswith("Coder failed: model server unreachable: refused"), heard
    assert TRY_ANOTHER_WAY not in heard


def stopped_by(quiet, wait_run, by_lead):  # noqa: F811
    client, cli, cid, run_id, coder = quiet()
    runner = client.app.state.runner
    lead = next(c for c in runner._ctxs.values() if c.run_id == run_id and not c.depth)

    async def stop():
        return await runner.stop_agent(coder, by=lead if by_lead else None)

    assert client.portal.call(stop) is None
    snap = wait_run(client, cid, run_id, timeout=30)
    (spawned,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    return spawned["result"]  # (what the Lead was told of it)


def test_the_users_stop_is_told_as_before(quiet, wait_run):  # noqa: F811
    heard = stopped_by(quiet, wait_run, by_lead=False)
    assert "Coder" in heard and TRY_ANOTHER_WAY not in heard, heard


def test_the_orchestrators_stop_is_told_as_before(quiet, wait_run):  # noqa: F811
    heard = stopped_by(quiet, wait_run, by_lead=True)
    assert "Coder" in heard and TRY_ANOTHER_WAY not in heard, heard


def test_a_step_limit_is_told_as_before(make_client, wait_run, project_dir):
    client, model = make_client(
        [spawn("Researcher"), *looking(5, "still looking"), text("gave up")]
    )
    runner = client.app.state.runner
    runner.settings = replace(runner.settings, max_steps=5)
    cid, run_id = begin(client, project_dir)
    answer(client, asked(until(client, cid, asked, timeout=20)), "Stop here")
    wait_run(client, cid, run_id, timeout=20)
    result = model.calls[-1][-1]["content"]
    assert result.startswith("Researcher stopped after 5 steps."), result
    assert TRY_ANOTHER_WAY not in result


# --- gone on with in a later turn ------------------------------------------------------------


def test_gone_on_with_in_a_later_turn_its_opener_hears_it_was_stopped(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                spawn("Coder"),
                text("the Coder could not"),
                step(call("message_agent", {"to": "Coder", "message": "try again"}, "m")),
                text("done"),
            ],
            "Coder": [*fails(2 * signs.STOP_AT), text("not there"), text("found it elsewhere")],
        }
    )
    cid, first = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, first, timeout=30)
    why = agent(client.get(f"/api/conversations/{cid}").json(), "Coder")["error"]
    second = client.post(
        f"/api/conversations/{cid}/messages",
        json={"content": "go on"},
        headers={"Origin": "http://127.0.0.1:8790"},
    ).json()["run"]["id"]
    snap = wait_run(client, cid, second, timeout=30)
    (went,) = [t for t in snap["tool_calls"] if t["name"] == "message_agent"]
    assert STOPPED_CIRCLING.format(name="Coder", why=why) in went["result"], went


def record(status, error, koloni):
    return SimpleNamespace(status=status, error=error, stopped_by_koloni=koloni)


def test_a_later_turn_hears_each_kind_of_end_as_its_own(client):
    runner = client.app.state.runner
    circled = f"{signs.CIRCLING}read_file failed 5 times"
    idle = AGENT_IDLE.format(minutes=10)
    told = {
        "loop guard": record("failed", circled, True),
        "idle clock": record("failed", idle, True),
        "step limit": record("failed", "step_limit", True),
        "provider": record("failed", "model server unreachable: refused", False),
        "the user's Stop": record("cancelled", "stopped by the user", False),
        "the Orchestrator's": record("cancelled", "stopped by the Orchestrator", False),
        "words alike, not KOLONİ's": record("failed", idle, False),
    }
    said = {kind: runner._stopped_before("Coder", past) for kind, past in told.items()}
    assert said == {
        "loop guard": STOPPED_CIRCLING.format(name="Coder", why=circled),
        "idle clock": STOPPED_CIRCLING.format(name="Coder", why=idle),
        "step limit": STOPPED_BEFORE.format(name="Coder", why=f"{runner._app_steps()} steps"),
        "provider": "",
        "the user's Stop": "",
        "the Orchestrator's": "",
        "words alike, not KOLONİ's": "",
    }
