"""K-bekleyen: one desktop notice when something starts to wait for the user, where the project
has desktop notifications on - and none for what was answered meanwhile."""

import asyncio

import pytest

import app.toolbox.web
from app.agent.ctx import Ctx
from app.agent.tiers_mixin import WAITS_SECONDS
from tests.test_agent_writes import wait_status
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_lead_decides import (
    OWN,
    ask,
    asked_me,
    fire,
    held,
    lead_timers,
    question_of,
    says,
)
from tests.test_spawn import call, step


@pytest.fixture
def shown(monkeypatch):
    said: list = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, text: said.append((title, text)))
    return said


def chat(client, project_dir, desktop=True, mode="full_auto"):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert (
        client.patch(
            f"/api/projects/{pid}", json={"notify_desktop": desktop}, headers=OWN
        ).status_code
        == 200
    )
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode}, headers=OWN)
    return pid, cid


def say(client, cid):
    return client.post(
        f"/api/conversations/{cid}/messages", json={"content": "sort it"}, headers=OWN
    ).json()["run"]["id"]


def tell(client, clock, shown):
    (timer,) = until(lambda: lead_timers(clock, WAITS_SECONDS))  # (set once the Lead let go)
    clock.set.remove(timer)
    fire(client, timer)
    for _ in range(200):  # (shown off the event loop)
        if shown:
            break
        client.portal.call(asyncio.sleep, 0.01)
    return shown


def test_a_question_that_waits_is_told_once_on_the_desktop(
    make_client, wait_run, project_dir, shown
):
    client, _model = make_client([ask(), text("ok")])
    clock = held(client)
    pid, cid = chat(client, project_dir)
    run_id = say(client, cid)
    wait_status(client, cid, "waiting_approval")
    name = client.get(f"/api/projects/{pid}").json()["name"]
    assert tell(client, clock, shown) == [(f"KOLONİ — {name}", "Orchestrator asks you a question")]
    client.post(
        f"/api/questions/{question_of(client, cid)['id']}/answer",
        json={"answer": "by name"},
        headers=OWN,
    )
    wait_run(client, cid, run_id)
    assert len(shown) == 1


def test_a_command_card_says_who_waits_and_never_the_command(
    make_client, wait_run, project_dir, shown
):
    client, _model = make_client(
        # (a line that deletes: its card waits at Full auto - a plain echo runs unasked)
        [step(call("run_command", {"command": "rm -rf build; echo TOKEN=s3cret"}, "c")), text("ok")]
    )
    clock = held(client)
    _pid, cid = chat(client, project_dir)
    run_id = say(client, cid)
    snap = wait_status(client, cid, "waiting_approval")
    ((_title, said),) = tell(client, clock, shown)
    assert said == "Orchestrator waits for you"
    client.post(f"/api/commands/{snap['commands'][0]['id']}/reject")
    wait_run(client, cid, run_id)


def test_with_the_setting_off_nothing_is_shown(make_client, wait_run, project_dir, shown):
    client, _model = make_client([ask(), text("ok")])
    clock = held(client)
    _pid, cid = chat(client, project_dir, desktop=False)
    run_id = say(client, cid)
    wait_status(client, cid, "waiting_approval")
    assert lead_timers(clock, WAITS_SECONDS) == []
    client.post(
        f"/api/questions/{question_of(client, cid)['id']}/answer",
        json={"answer": "by name"},
        headers=OWN,
    )
    wait_run(client, cid, run_id)
    assert shown == []


def test_cards_that_open_together_are_one_notice_and_an_answered_one_is_not_told(
    client, project_dir, shown
):
    clock = held(client)
    _pid, cid = chat(client, project_dir)
    runner = client.app.state.runner
    asked: list[asyncio.Future] = []

    def open_cards(names):
        for name in names:
            asked.append(future := asyncio.get_running_loop().create_future())
            runner._tell_waits(
                Ctx(
                    run_id="r",
                    cid=cid,
                    root=None,
                    agent_id=name,
                    role="Coder",
                    tools=(),
                    depth=1,
                    name=name,
                ),
                future,
            )

    client.portal.call(open_cards, ["Coder", "Tester", "Reviewer"])
    client.portal.call(asked[2].set_result, "approve")  # answered before the notice
    assert tell(client, clock, shown)[0][1] == "2 cards wait for you"
    shown.clear()
    client.portal.call(open_cards, ["Coder 2"])
    client.portal.call(asked[3].set_result, "approve")
    (timer,) = lead_timers(clock, WAITS_SECONDS)
    fire(client, timer)
    client.portal.call(asyncio.sleep, 0.05)
    assert shown == []


def desktop_on(project_dir):
    """`asked_me`'s `before`: the project's desktop notices on, as `chat` sets them."""

    def on(client):
        pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
        patched = client.patch(f"/api/projects/{pid}", json={"notify_desktop": True}, headers=OWN)
        assert patched.status_code == 200

    return on


# (k-soru: a sub-agent's question goes to the Orchestrator's own session - what it still takes
# for the user is a recipe's Ask me, the team's lead's card)
@pytest.mark.parametrize(
    "lead_says, told", [("go on", []), ("by size", ["Web app lead asks you a question"])]
)
def test_at_full_auto_a_question_the_lead_takes_is_told_only_once_it_did_not_answer(
    make_client, wait_run, project_dir, shown, lead_says, told
):
    client, model, clock, cid, run_id = asked_me(
        make_client,
        project_dir,
        [says(lead_says), text("its lead reports")],
        before=desktop_on(project_dir),
    )
    (waits,) = until(lambda: lead_timers(clock, WAITS_SECONDS))
    clock.set.remove(waits)
    fire(client, waits)  # (before the Lead has answered: not told)
    fire(client, until(lambda: lead_timers(clock, 0.0))[0])
    until(lambda: not client.app.state.runner._lead_taking)  # (the Lead is done with it)
    if told:
        assert [said for _title, said in tell(client, clock, shown)] == told
        client.post(
            f"/api/questions/{question_of(client, cid)['id']}/answer",
            json={"answer": "Go on"},
            headers=OWN,
        )
    wait_run(client, cid, run_id)
    assert [said for _title, said in shown] == told


def test_a_question_the_lead_gave_up_before_its_notice_is_told_once(
    make_client, wait_run, project_dir, shown
):
    client, model, clock, cid, run_id = asked_me(
        make_client,
        project_dir,
        [says("by size"), text("its lead reports")],
        before=desktop_on(project_dir),
    )
    fire(client, until(lambda: lead_timers(clock, 0.0))[0])  # (it gives it up within the 2 s)
    until(lambda: not client.app.state.runner._lead_taking)
    told = tell(client, clock, shown)
    assert [said for _title, said in told] == ["Web app lead asks you a question"]
    client.post(
        f"/api/questions/{question_of(client, cid)['id']}/answer",
        json={"answer": "Go on"},
        headers=OWN,
    )
    wait_run(client, cid, run_id)


def test_a_spawn_card_in_a_to_do_tasks_turn_is_told_on_the_desktop(make_client, project_dir, shown):
    # (k-soru: such a turn's spawn goes on beside its card - `went_on` -, which waits for the user
    # all the same: nobody else answers it, so the desktop is told, as before the change)
    from tests.test_backlog import setup, task_turn
    from tests.test_todo_turn_rules import chat_of

    client, _model = make_client(
        {
            "Lead": [step(call("spawn_agent", {"role": "Coder", "task": "t"}, "s1")), text("done")],
            "Coder": [text("built")],
        }
    )
    clock = held(client)
    pid, (task,) = setup(client, project_dir, "a")
    on = client.patch(f"/api/projects/{pid}", json={"notify_desktop": True}, headers=OWN)
    assert on.status_code == 200
    asks = client.patch("/api/settings", json={"spawn_approval": "always"}, headers=OWN)
    assert asks.status_code == 200, asks.text
    cid = chat_of(client, pid)
    task_turn(client, cid, task)
    name = client.get(f"/api/projects/{pid}").json()["name"]
    assert tell(client, clock, shown) == [(f"KOLONİ — {name}", "Orchestrator waits for you")]
    for run in client.get(f"/api/conversations/{cid}").json()["runs"]:
        client.post(f"/api/runs/{run['id']}/cancel", headers=OWN)
    until(
        lambda: all(
            r["status"] in ("completed", "failed", "cancelled")
            for r in client.get(f"/api/conversations/{cid}").json()["runs"]
        )
    )
