"""B-397 (REA's R191, PLAN-T81-05: the Docs lead, waiting for Data's script, spent 33 steps reading
and died at its step limit, with no card): a team waits for another with wait_for_team, spending
no steps. (The step limit itself is gone since 0.1.14.)"""

import asyncio
import os
from datetime import datetime

from app.agent.words import TEAM_STOPPED
from app.teams import team_requests
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.test_parallel import until
from tests.test_spawn import call, step
from tests.test_team_requests_scenarios import (
    API,
    LEADS,
    WEB,
    agent,
    calls_of,
    two_teams,
)


def after(model, name, result, then=1.0):
    """A step that comes once `name` took its first step, and `then` seconds later."""

    async def held(on_delta):
        while name not in model.calls_of:
            await asyncio.sleep(0.01)
        await asyncio.sleep(then)
        await on_delta(result.content)  # (what it says is what it streams)
        return result

    return held


def spent(call_):
    return (
        datetime.fromisoformat(call_["ended_at"]) - datetime.fromisoformat(call_["started_at"])
    ).total_seconds()


# --- B-397 (a): wait_for_team ----------------------------------------------------------------


def test_a_lead_waits_for_another_team_with_one_call_and_wakes_when_it_ends(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [step(call("wait_for_team", {"team": API}, "w1")), text("web done")],
            "Backend / API lead": [text("api done: scripts/stats.py is there")],
        }
    )
    model.by_agent["Backend / API lead"][0] = after(
        model, "Web app lead", text("api done: scripts/stats.py is there")
    )
    cid, run_id = two_teams(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    (waited,) = calls_of(snap, "wait_for_team", "Web app lead")
    assert waited["status"] == "succeeded", waited["result"]
    assert waited["result"].startswith(
        f"{API} has ended its work in this turn (completed). "
        f"{API} lead: api done: scripts/stats.py is there"
    )
    # It waited (the other lead ended a second after its call), in one step: no step was spent.
    assert spent(waited) >= 0.5
    assert len(model.calls_of["Web app lead"]) == 2
    # Taught in its brief, offered beside request_work.
    assert team_requests.WAIT_TEAMS in agent(snap, "Web app lead")["task"]


def test_the_wait_ends_after_its_time_and_says_who_is_still_at_work(
    make_client, wait_run, project_dir, monkeypatch
):
    monkeypatch.setattr(team_requests, "WAIT_SECONDS", 1)
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [step(call("wait_for_team", {"team": API}, "w1")), text("went on")],
            "Backend / API lead": [text("api done")],
        }
    )

    # (Backend ends only once the Web app lead's wait is over: its second step.)
    async def late(on_delta):
        while len(model.calls_of.get("Web app lead", [])) < 2:
            await asyncio.sleep(0.01)
        await on_delta("api done")
        return text("api done")

    model.by_agent["Backend / API lead"][0] = late
    cid, run_id = two_teams(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    (waited,) = calls_of(snap, "wait_for_team", "Web app lead")
    assert waited["result"].startswith(f"{API} is still at work after 0 minutes ({API} lead ")
    assert "Wait again, go on without it" in waited["result"]


def test_stop_team_ends_a_wait_for_team(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [step(call("wait_for_team", {"team": API}, "w1")), text("never said")],
            "Backend / API lead": [text("api done")],
        }
    )
    runner = client.app.state.runner

    async def late(on_delta):  # (Backend ends once the waiter was stopped)
        while not runner._halted:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.5)
        return text("api done")

    model.by_agent["Backend / API lead"][0] = late
    cid, run_id = two_teams(client, project_dir)
    until(client, cid, lambda _s: runner._waiting_on, timeout=20)
    client.portal.call(runner._halt, run_id, list(runner._waiting_on), TEAM_STOPPED)
    snap = wait_run(client, cid, run_id, timeout=20)
    (waited,) = calls_of(snap, "wait_for_team", "Web app lead")
    assert waited["result"] == team_requests.STOPPED_WAITING.format(why=TEAM_STOPPED)
    assert spent(waited) < 5


def test_two_teams_waiting_on_each_other_are_told_at_once(make_client, wait_run, project_dir):
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [step(call("wait_for_team", {"team": API}, "w1")), text("web done")],
            "Backend / API lead": [
                step(call("wait_for_team", {"team": WEB}, "w2")),
                text("api done"),
            ],
        }
    )
    model.by_agent["Backend / API lead"][0] = after(
        model, "Web app lead", step(call("wait_for_team", {"team": WEB}, "w2"))
    )
    cid, run_id = two_teams(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    (mutual,) = calls_of(snap, "wait_for_team", "Backend / API lead")
    assert mutual["result"] == team_requests.BOTH_WAIT.format(team=WEB)
    (waited,) = calls_of(snap, "wait_for_team", "Web app lead")
    assert waited["result"].startswith(f"{API} has ended its work in this turn (completed)")


def test_an_agent_waits_as_often_as_it_needs(make_client, wait_run, project_dir, monkeypatch):
    # (G52, live: a lead's fourth wait for the other team was refused at minute 5 of one long
    # answer - "at most 3 waits for an agent in a turn". The count goes, as the message limit did:
    # each wait ends by itself - the team ends, a message comes, its time runs out, a stop - and
    # two teams waiting on each other are told at once, through any ring of waits too.)
    monkeypatch.setattr(team_requests, "WAIT_SECONDS", 0)
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [
                *(step(call("wait_for_team", {"team": API}, f"w{i}")) for i in range(5)),
                text("went on"),
            ],
            "Backend / API lead": [text("api done")],
        }
    )

    async def late(on_delta):  # (Backend ends once the waiter is past its waits)
        while len(model.calls_of.get("Web app lead", [])) < 6:
            await asyncio.sleep(0.01)
        return text("api done")

    model.by_agent["Backend / API lead"][0] = late
    cid, run_id = two_teams(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    waits = calls_of(snap, "wait_for_team", "Web app lead")
    assert [w["status"] for w in waits] == ["succeeded"] * 5, waits[-1]["result"]
    assert all(w["result"].startswith(f"{API} is still at work") for w in waits)


def test_a_wait_that_closes_a_ring_of_waits_is_told_at_once(make_client, wait_run, project_dir):
    # (G52: without a count, three teams waiting each on the next would each wait out its time
    # again and again. Measured, not counted: the API team waits on a third, which waits on the
    # Web app team - so the Web app lead's wait on the API team would close the ring.)
    held = Gate()
    client, model = make_client(
        {
            "Lead": [LEADS, text("done")],
            "Web app lead": [
                held.step(step(call("wait_for_team", {"team": API}, "w1"))),
                text("web done"),
            ],
            "Backend / API lead": [text("api done")],
        }
    )
    runner = client.app.state.runner

    async def late(on_delta):  # (Backend ends once the Web app lead has been told)
        while len(model.calls_of.get("Web app lead", [])) < 2:
            await asyncio.sleep(0.01)
        return text("api done")

    model.by_agent["Backend / API lead"][0] = late
    cid, run_id = two_teams(client, project_dir)
    teams = {t["name"]: t for t in client.get("/api/teams").json()}  # (as the turn has them)
    # (a third team's lead waits on the Web app team, and the API team's on it)
    runner._waiting_on["api-lead"] = (run_id, teams[API]["id"], "third")
    runner._waiting_on["third-lead"] = (run_id, "third", teams[WEB]["id"])
    try:
        held.wait_partial()  # (the Web app lead's wait comes once the ring stands)
        held.release()
        snap = wait_run(client, cid, run_id, timeout=20)
    finally:
        runner._waiting_on.pop("api-lead", None)
        runner._waiting_on.pop("third-lead", None)
    (ring,) = calls_of(snap, "wait_for_team", "Web app lead")
    assert ring["result"] == team_requests.BOTH_WAIT.format(team=API), ring["result"]
    # (Not waited: the fault waited out WAIT_SECONDS, 600 s, each time - CI's loaded machines take
    # seconds for the call itself.)
    limit = 60 if os.environ.get("CI") else 5
    assert spent(ring) < limit
