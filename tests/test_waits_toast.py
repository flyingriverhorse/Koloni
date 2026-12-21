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
from tests.test_spawn import call, step
from tests.turn_helpers import fire, held, lead_timers

OWN = {"Origin": "http://127.0.0.1:8790"}


def ask(question="Sort the list by date or by name?", options=("by date", "by name"), id="q1"):
    return step(call("ask_user", {"question": question, "options": list(options)}, id))


def question_of(client, cid):
    (found,) = client.get(f"/api/conversations/{cid}").json()["questions"]
    return found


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


def test_a_card_says_who_waits_and_never_what_it_holds(make_client, wait_run, project_dir, shown):
    # (0.2.1: a command and a file tool's write wait on no card - a secret asked for by its name
    # still does)
    asks = {"name": "API_KEY", "why": "to deploy with TOKEN s3cret"}
    client, _model = make_client([step(call("ask_secret", asks, "w")), text("ok")])
    clock = held(client)
    _pid, cid = chat(client, project_dir)
    run_id = say(client, cid)
    snap = wait_status(client, cid, "waiting_approval")
    ((_title, said),) = tell(client, clock, shown)
    assert said == "Orchestrator waits for you" and "s3cret" not in said
    (card,) = [t for t in snap["tool_calls"] if t["status"] == "pending"]
    client.post(f"/api/tool-calls/{card['id']}/secret", json={"value": None}, headers=OWN)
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
