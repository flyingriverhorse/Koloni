"""Settings in one place, slice 3: the monthly budget and the most agents at work count all of
KOLONİ - every project and every chat with no folder - and a chat with no folder follows the
app's limits and search like any other chat."""

import asyncio
import json

import app.toolbox.web
from app.api.usage import month_spend, over_month
from app.db.models import OwnRequest
from app.db.settings_models import app_settings
from app.nights.away import most_money
from tests.conftest import Gate
from tests.keyed import OWN
from tests.test_away_rules_scenarios import start
from tests.test_away_scenarios import evening
from tests.test_board_scenarios import go, talk
from tests.test_budget_scenarios import PRICE
from tests.test_chat_flow import text
from tests.test_max_agents import queued
from tests.test_spawn import call, spawn, step
from tests.test_usage_scenarios import ORIGIN, turn
from tests.test_web_tool_scenarios import SEARX, Net, results, search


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
    assert (seen["budget"], seen["spent"], seen["share"], seen["currencies"]) == (
        None,
        10.5,
        None,
        ["USD"],
    )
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


# --- prices in more than one currency ---------------------------------------------------------


def spent_in(client, *spends: tuple[str | None, str, float]) -> None:
    """This month's spend: for each (project or None, currency, amount) a request KOLONİ made
    itself with no turn (a role's guide, a recipe's draft), on a model priced 1 a million tokens
    in that currency."""
    with client.app.state.session_factory() as session:
        for at, (project_id, currency, amount) in enumerate(spends):
            model_id = f"model-{at}"
            sent = {"model_id": model_id, "input": 1.0, "output": 0.0, "currency": currency}
            assert client.put("/api/prices", json=sent).status_code == 200
            session.add(
                OwnRequest(
                    project_id=project_id,
                    provider_name="other",
                    model_id=model_id,
                    input_tokens=int(amount * 1_000_000),
                    output_tokens=0,
                )
            )
        session.commit()


def test_prices_in_two_currencies_hold_the_budget_for_each_on_its_own(make_client, tmp_path):
    """EUR 20 in Skyulf, USD 1 in Demo, a budget of 15: no rate is known, so the budget is held
    against each currency's spend on its own - EUR's is over it, and every chat is held."""
    client, _model, pids, chats = setup(make_client, tmp_path, [], monthly_budget=15)
    spent_in(client, (pids[0], "EUR", 20), (pids[1], "USD", 1))
    seen = koloni_budget(client)
    assert (seen["currency"], seen["spent"], seen["over"], seen["currencies"]) == (
        "EUR",
        20.0,
        True,
        ["EUR", "USD"],
    )
    for cid in chats:
        refused = sent(client, cid)
        assert refused.status_code == 409, refused.text
        assert "over this month's budget (20.00 of 15.00 EUR)" in refused.json()["detail"]


def test_two_currencies_are_never_added_and_the_nearest_is_told(make_client, tmp_path):
    """EUR 6 and USD 6 against 10: 60% each - not 120%; at 7.5, 80% of EUR's (the nearest; with
    both as near, the first by name) is what the notice says."""
    client, _model, pids, _chats = setup(make_client, tmp_path, [], monthly_budget=10)
    spent_in(client, (pids[0], "EUR", 6), (None, "USD", 6))
    seen = koloni_budget(client)
    assert (seen["share"], seen["warn"], seen["over"]) == (0.6, False, False)
    with client.app.state.session_factory() as session:
        assert over_month(session) is None
    client.patch("/api/settings", json={"monthly_budget": 7.5}, headers=OWN)
    seen = koloni_budget(client)
    assert (seen["currency"], seen["share"], seen["warn"], seen["over"]) == (
        "EUR",
        0.8,
        True,
        False,
    )


def test_a_nights_money_is_capped_by_the_currency_nearest_the_budget(make_client, tmp_path):
    client, _model, pids, _chats = setup(make_client, tmp_path, [], monthly_budget=15)
    spent_in(client, (pids[0], "EUR", 10), (pids[1], "USD", 1))
    with client.app.state.session_factory() as session:
        assert (most_money(session), most_money(session, 3), most_money(session, 9)) == (5, 3, 5)


def test_another_projects_spend_shrinks_a_nights_money(
    make_client, wait_run, project_dir, tmp_path
):
    """7 spent in another project of a budget of 10: a night in this one may spend 3."""
    client, _model, _pid, cid, run_id = evening(make_client, project_dir, [], monthly_budget=10)
    wait_run(client, cid, run_id)
    (tmp_path / "other").mkdir()
    other = client.post("/api/projects", json={"root_path": str(tmp_path / "other")}).json()["id"]
    spent_in(client, (other, "USD", 7))
    assert start(client, cid, task_ids=[])["money"] == 3


def test_a_request_koloni_made_for_no_project_counts(make_client, tmp_path):
    """A recipe's draft is no project's: it is in the month's spend all the same."""
    client, _model, _pids, _chats = setup(make_client, tmp_path, [], monthly_budget=10)
    spent_in(client, (None, "USD", 4))
    with client.app.state.session_factory() as session:
        found = month_spend(session)
    assert (found["spent"], found["share"]) == (4.0, 0.4)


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


# --- a chat with no folder follows the app's limits and search ---------------------------------

# The Lead opens two Coders, one at a time.
TWO_CODERS = {
    "Lead": [spawn("Coder", "one", "s1"), spawn("Coder", "two", "s2"), text("done")],
    "Coder": [text("ok")],
}


def opened_one(snap) -> list:
    """The turn's sub-agent requests, by how they ended: one opened, one refused at the limit of 1."""
    return sorted(
        (one["status"], "limit of 1 sub-agents per turn reached" in (one["result"] or ""))
        for one in snap["tool_calls"]
        if one["name"] == "spawn_agent"
    )


def test_a_plain_chat_is_held_by_the_message_token_limit(make_client, wait_run, tmp_path):
    """7 tokens after one step, 17 after two, against the app's 10: no third step is asked for, as
    in a project's chat - a chat with no folder had no limit before 0.1.11."""
    steps = [
        step(call("read_notes", {}, "c1"), i=5, o=2),
        step(call("read_notes", {}, "c2"), i=9, o=1),
        text("never said"),
    ]
    client, model, _pids, (_s, _d, plain) = setup(make_client, tmp_path, steps, turn_token_limit=10)
    run = turn(client, wait_run, plain)
    assert run["status"] != "completed" and "limit" in (run["error"] or ""), run
    assert len(model.calls) == 2


def test_a_plain_chats_sub_agents_follow_the_apps_limits(make_client, wait_run, tmp_path):
    client, _model, _pids, (_s, _d, plain) = setup(
        make_client, tmp_path, TWO_CODERS, spawn_approval="never", spawn_max_agents=1
    )
    snap = wait_run(client, plain, go(client, plain))
    assert opened_one(snap) == [("failed", True), ("succeeded", False)], snap["tool_calls"]


def test_a_plain_chat_searches_with_the_apps_address(make_client, wait_run, tmp_path, monkeypatch):
    """Its web_search, through the agent's own path, asks the app's SearXNG first: nothing else."""
    found = {"results": [{"title": "Docs", "url": "https://docs.python.org/3/", "content": "c"}]}
    net = Net(monkeypatch, {"searx.test": (200, "application/json", json.dumps(found))})
    client, _model, _pids, (_s, _d, plain) = setup(
        make_client, tmp_path, [step(search()), text("done")], search_url=SEARX
    )
    snap = wait_run(client, plain, go(client, plain))
    ((status, said),) = results(snap, "web_search")
    assert status == "succeeded" and "https://docs.python.org/3/" in said, said
    assert net.asked and all("searx.test" in url for _method, url, _ip in net.asked)
