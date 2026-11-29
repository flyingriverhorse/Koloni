"""Settings in one place, slice 3: the monthly budget and the most agents at work count all of
KOLONİ - every project and every chat with no folder - and a chat with no folder follows the
app's limits and search like any other chat."""

import asyncio

import app.toolbox.web
from app.db.settings_models import app_settings
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_board_scenarios import go, talk
from tests.test_budget_scenarios import PRICE
from tests.test_chat_flow import text
from tests.test_max_agents import queued
from tests.test_usage_scenarios import ORIGIN, turn


def koloni_budget(client) -> dict:
    answer = client.get("/api/budget")
    assert answer.status_code == 200, answer.text
    return answer.json()


def setup(make_client, tmp_path, steps, **app):
    """Two projects and a chat with no folder, each at Full auto; the app's settings `app`."""
    client, model = make_client(steps)
    client.headers["Origin"] = ORIGIN
    pids = []
    for name in ("skyulf", "demo"):
        (tmp_path / name).mkdir()
        pids.append(
            client.post("/api/projects", json={"root_path": str(tmp_path / name)}).json()["id"]
        )
    if app:
        assert client.patch("/api/settings", json=app, headers=OWN).status_code == 200
    chats = [talk(client, pid, spawn_approval="never") for pid in pids]
    plain = client.post("/api/conversations", headers=OWN).json()["id"]
    level = {"permission_mode": "full_auto"}
    assert client.patch(f"/api/conversations/{plain}", json=level).status_code == 200
    return client, model, pids, [*chats, plain]


def sent(client, cid, **more):
    return client.post(f"/api/conversations/{cid}/messages", json={"content": "more", **more})


# --- the budget -------------------------------------------------------------------------------


def test_the_budget_counts_every_project_and_chats_with_no_folder(make_client, wait_run, tmp_path):
    """10.5 spent in Skyulf and 10.5 in a chat with no folder, against KOLONİ's 25: 21 of it -
    under; one more turn anywhere makes it over, and every chat is held: Demo, which spent
    nothing, and the chat with no folder too."""
    steps = [text("a", 1_000_000, 500_000), text("b", 1_000_000, 500_000), text("c", 1, 1)]
    client, _model, _pids, (skyulf, demo, plain) = setup(make_client, tmp_path, steps)
    client.put("/api/prices", json=PRICE)
    assert (
        client.patch("/api/settings", json={"monthly_budget": 25}, headers=OWN).status_code == 200
    )
    turn(client, wait_run, skyulf)
    turn(client, wait_run, plain)
    seen = koloni_budget(client)
    assert (seen["budget"], seen["spent"], seen["over"]) == (25, 21.0, False)
    turn(client, wait_run, demo)
    assert koloni_budget(client)["over"] is False
    client.patch("/api/settings", json={"monthly_budget": 20}, headers=OWN)
    for cid in (skyulf, demo, plain):
        refused = sent(client, cid)
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"].startswith("KOLONİ is over this month's budget (21")


def test_one_project_may_now_spend_the_whole_budget(make_client, wait_run, tmp_path):
    """Budgets of 10 and 25 became 35 for all of KOLONİ: Skyulf alone may spend past its old 10."""
    steps = [text("a", 1_000_000, 500_000), text("b", 1_000_000, 500_000), text("c", 1, 1)]
    client, _model, _pids, (skyulf, _demo, _plain) = setup(
        make_client, tmp_path, steps, monthly_budget=35
    )
    client.put("/api/prices", json=PRICE)
    turn(client, wait_run, skyulf)
    turn(client, wait_run, skyulf, "b")  # (21 spent: past what was Skyulf's own 10)
    assert koloni_budget(client)["spent"] == 21.0
    assert sent(client, skyulf).status_code == 201


def test_a_project_with_no_budget_before_is_held_now(make_client, wait_run, tmp_path):
    """Skyulf had 10, Demo none: 10 for all of KOLONİ - Demo's spend counts and Demo is held."""
    steps = [text("a", 1_000_000, 500_000), text("b", 1, 1)]
    client, _model, _pids, (skyulf, demo, _plain) = setup(
        make_client, tmp_path, steps, monthly_budget=10
    )
    client.put("/api/prices", json=PRICE)
    turn(client, wait_run, demo)
    assert koloni_budget(client)["over"] is True
    for cid in (demo, skyulf):
        assert sent(client, cid).status_code == 409
    assert sent(client, demo, over_budget=True).status_code == 201


def test_the_budget_route_is_koloni_wide(make_client, wait_run, tmp_path):
    steps = [text("a", 1_000_000, 500_000)]
    client, _model, pids, (_skyulf, _demo, plain) = setup(make_client, tmp_path, steps)
    client.put("/api/prices", json=PRICE)
    turn(client, wait_run, plain)
    seen = koloni_budget(client)
    assert (seen["budget"], seen["spent"], seen["share"]) == (None, 10.5, None)
    # (no project's own any more)
    assert client.get(f"/api/projects/{pids[0]}/budget").status_code == 404


def test_the_desktop_is_told_once_a_month_for_all_of_koloni(
    make_client, wait_run, tmp_path, monkeypatch
):
    """At 80% of KOLONİ's budget, after a turn in a chat with no folder too: told once, named
    KOLONİ - no project's."""
    shown = []
    monkeypatch.setattr(app.toolbox.web, "has_desktop", lambda: True)
    monkeypatch.setattr(app.toolbox.web, "desktop", lambda title, said: shown.append((title, said)))
    steps = [text("a", 1_000_000, 500_000), text("b", 1, 1)]
    client, _model, _pids, (_skyulf, demo, plain) = setup(
        make_client, tmp_path, steps, notify_desktop=True
    )
    client.put("/api/prices", json=PRICE)
    turn(client, wait_run, plain)
    client.patch("/api/settings", json={"monthly_budget": 12}, headers=OWN)  # 87.5%
    asyncio.run(client.app.state.runner._tell_budget(plain))  # as the turn's end does
    asyncio.run(client.app.state.runner._tell_budget(demo))
    assert shown == [("KOLONİ", "KOLONİ has used 87% of its monthly budget")]
    with client.app.state.session_factory() as session:
        assert app_settings(session).budget_told is not None


def test_an_agent_is_told_once_koloni_has_used_most_of_its_budget(make_client, wait_run, tmp_path):
    """Spent in Skyulf; an agent in a chat with no folder is told KOLONİ's share."""
    from app.agent import BUDGET_NEAR

    told = BUDGET_NEAR.split("{used}")[1]
    steps = [text("a", 1_000_000, 500_000), text("b", 1, 1)]
    client, model, _pids, (skyulf, _demo, plain) = setup(make_client, tmp_path, steps)
    client.put("/api/prices", json=PRICE)
    turn(client, wait_run, skyulf)
    client.patch("/api/settings", json={"monthly_budget": 12}, headers=OWN)
    turn(client, wait_run, plain, "b")
    assert any(told in str(m.get("content")) for m in model.calls[-1])
    assert "KOLONİ has used " in str(model.calls[-1])


# --- the agents at work -----------------------------------------------------------------------


def test_the_agent_limit_counts_every_project_and_plain_chats(make_client, wait_run, tmp_path):
    """At most 1 at work in all of KOLONİ: Skyulf's at work; Demo's and the chat with no
    folder's wait in line, and go in turn as places come free."""
    first = Gate()
    client, _model, _pids, (skyulf, demo, plain) = setup(
        make_client,
        tmp_path,
        {"Lead": [first.step(text("A done")), text("B done"), text("C done")]},
        max_agents=1,
    )
    runs = {skyulf: go(client, skyulf)}
    first.wait_partial()
    runs[demo] = go(client, demo)
    queued(client, demo)
    runs[plain] = go(client, plain)
    queued(client, plain)
    first.release()
    for cid, run in runs.items():
        assert wait_run(client, cid, run)["runs"][0]["status"] == "completed"


def test_raising_the_limit_lets_the_waiting_in(make_client, wait_run, tmp_path):
    first = Gate()
    client, _model, _pids, (skyulf, _demo, plain) = setup(
        make_client, tmp_path, {"Lead": [first.step(text("A done")), text("B done")]}, max_agents=1
    )
    run_a = go(client, skyulf)
    first.wait_partial()
    run_b = go(client, plain)
    queued(client, plain)
    assert client.patch("/api/settings", json={"max_agents": 2}, headers=OWN).status_code == 200
    # (Skyulf's agent still works: the one in line went in at once)
    assert wait_run(client, plain, run_b, timeout=30)["runs"][0]["status"] == "completed"
    first.release()
    wait_run(client, skyulf, run_a)


def test_every_board_shows_koloni_s_limit(client, tmp_path):
    (tmp_path / "a").mkdir()
    pid = client.post("/api/projects", json={"root_path": str(tmp_path / "a")}).json()["id"]
    assert client.patch("/api/settings", json={"max_agents": 4}, headers=OWN).status_code == 200
    assert client.get(f"/api/projects/{pid}/board").json()["limit"] == 4
