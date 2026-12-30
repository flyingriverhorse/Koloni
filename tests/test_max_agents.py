"""Slice 26, beside its acceptance set: the place an agent at work holds in its project is
given back however its work ends or waits; a provider's own limit; who may set a limit."""

import asyncio
import threading

from app.llm.model_client import ModelUnavailable
from tests.conftest import Gate
from tests.test_board_scenarios import ORIGIN, board, go, on_board, project, talk
from tests.test_chat_flow import text
from tests.test_claim_scenarios import agent, write
from tests.test_dal_takim import repo  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import call, spawn, step
from tests.test_take_in_scenarios import needs_git

# (a card that waits for the user: since 0.2.1's k-yol-kartsiz KOLONİ's own write of a file that
# steers agents is judged, no card - a secret asked for by its name still waits)
ASKS = {"name": "API_KEY", "why": "to run the tests"}
# It asks, and with nothing else to do asks again: that call waits for the user.
ASKS_AND_WAITS = [step(call("ask_secret", ASKS, id)) for id in ("k", "again")]


def queued(client, cid):
    return until(client, cid, lambda s: s["agents"] and agent(s, "Lead")["status"] == "queued")


def cancel(client, run_id):
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 202


# --- the place comes back ----------------------------------------------------------


def test_a_queued_lead_that_is_stopped_leaves_the_line_and_the_next_one_starts(
    make_client, wait_run, project_dir
):
    first = Gate()
    client, model, pid = project(
        make_client, project_dir, [first.step(text("A done")), text("C done")], max_agents=1
    )
    a, b, c = talk(client, pid), talk(client, pid), talk(client, pid)
    run_a = go(client, a)
    first.wait_partial()
    run_b = go(client, b)
    queued(client, b)
    run_c = go(client, c)
    queued(client, c)
    cancel(client, run_b)
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "cancelled"
    assert board(client, pid)["running"] == 1 and len(model.calls) == 1  # C still waits
    first.release()
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"
    assert wait_run(client, c, run_c)["runs"][0]["status"] == "completed"
    assert len(model.calls) == 2  # B's lead was never asked anything
    assert board(client, pid)["running"] == 0


def test_stopping_the_agent_at_work_lets_the_one_in_line_start(make_client, wait_run, project_dir):
    first = Gate()
    client, model, pid = project(
        make_client, project_dir, [first.step(text("A done")), text("B done")], max_agents=1
    )
    a, b = talk(client, pid), talk(client, pid)
    run_a = go(client, a)
    first.wait_partial()
    run_b = go(client, b)
    queued(client, b)
    cancel(client, run_a)
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "cancelled"
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"
    assert board(client, pid)["running"] == 0


def test_an_agent_whose_model_fails_gives_its_place_back(make_client, wait_run, project_dir):
    seen, let_go = threading.Event(), threading.Event()

    async def fails(on_delta):
        seen.set()
        while not let_go.is_set():
            await asyncio.sleep(0.01)
        raise ModelUnavailable("model server unreachable: refused")

    client, model, pid = project(make_client, project_dir, [fails, text("B done")], max_agents=1)
    a, b = talk(client, pid), talk(client, pid)
    run_a = go(client, a)
    assert seen.wait(5)
    run_b = go(client, b)
    queued(client, b)
    let_go.set()
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "failed"
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"
    assert board(client, pid)["running"] == 0


def _pending(snap):
    (asked,) = [one for one in snap["tool_calls"] if one["status"] == "pending"]
    return asked["id"]


def test_an_agent_waiting_for_the_users_word_holds_no_place(make_client, wait_run, project_dir):
    client, model, pid = project(
        make_client,
        project_dir,
        [*ASKS_AND_WAITS, text("B done"), text("A done")],
        max_agents=1,
    )
    a, b = talk(client, pid, permission_mode="full_auto"), talk(client, pid)
    run_a = go(client, a)
    snap = until(client, a, lambda s: s["runs"][0]["status"] == "waiting_approval")
    told = board(client, pid)
    assert told["running"] == 0
    assert [x["status"] for x in on_board(told, a)["agents"]] == ["waiting_approval"]
    # The whole of B's turn fits in while A waits for the user.
    assert wait_run(client, b, go(client, b))["runs"][0]["status"] == "completed"
    given = client.post(
        f"/api/tool-calls/{_pending(snap)}/secret", json={"value": None}, headers={"Origin": ORIGIN}
    )
    assert given.status_code == 200, given.text
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"
    assert board(client, pid)["running"] == 0


def test_once_the_user_has_spoken_the_agent_waits_for_a_place_not_for_them(
    make_client, wait_run, project_dir
):
    held = Gate()
    client, model, pid = project(
        make_client,
        project_dir,
        [*ASKS_AND_WAITS, held.step(text("B done")), text("A done")],
        max_agents=1,
    )
    a, b = talk(client, pid, permission_mode="full_auto"), talk(client, pid)
    run_a = go(client, a)
    snap = until(client, a, lambda s: s["runs"][0]["status"] == "waiting_approval")
    run_b = go(client, b)
    held.wait_partial()  # B's lead has the one place now
    given = client.post(
        f"/api/tool-calls/{_pending(snap)}/secret", json={"value": None}, headers={"Origin": ORIGIN}
    )
    assert given.status_code == 200, given.text
    snap = queued(client, a)
    assert snap["runs"][0]["status"] == "running"  # nothing is asked of the user
    assert board(client, pid)["running"] == 1 and len(model.calls) == 3
    held.release()
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"


@needs_git
def test_a_finished_sub_agent_whose_copy_the_user_decides_takes_no_place_again(
    make_client, wait_run, repo
):
    # (0.2.0: A's Lead waits for its Coder - its place given up meanwhile; the Coder's work waits on
    # its branch's kept card; B's lead, in line behind the Coder, has the one place when it ends, and
    # A's Lead waits for it; the user takes A's card in meanwhile - and that takes no place)
    from tests.test_take_in_scenarios import LONG

    held, coded = Gate(), Gate()
    waited = step(call("spawn_agent", {"role": "Coder", "task": "do it", "background": False}, "s"))
    client, model = make_client(
        {
            "Lead": [waited, held.step(text("B done")), text("A done")],
            "Coder": [step(write("notes.txt", "x")), coded.step(text("coded"))],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(repo)}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"max_agents": 1}).status_code == 200
    a = talk(client, pid, permission_mode="full_auto")
    b = talk(client, pid)
    run_a = go(client, a)
    until(client, a, lambda s: "write_file" in [t["name"] for t in s["tool_calls"]], LONG)
    coded.wait_partial()  # (A's Coder at work: the one place is its)
    run_b = go(client, b)
    queued(client, b)
    coded.release()
    held.wait_partial()  # B's lead has the one place now
    snap = queued(client, a)  # A's Lead, its Coder's call back, waits for B's place
    (card,) = snap["merges"]
    assert card["status"] == "kept"  # the Coder is done; its work waits for you, on its branch
    assert card["branch"]["name"].startswith("koloni/coder-"), card["branch"]
    assert client.post(f"/api/merges/{card['id']}/approve").status_code == 200
    snap = until(client, a, lambda s: s["merges"][0]["status"] == "applied")
    assert agent(snap, "Coder")["status"] == "completed"
    assert (repo / "notes.txt").read_text() == "x"  # taken in without a place
    assert agent(queued(client, a), "Lead")["status"] == "queued"  # (still waiting for B's)
    assert board(client, pid)["running"] == 1  # (B's lead alone)
    held.release()
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"


def test_a_sub_agent_counts_and_its_waiting_lead_does_not(make_client, wait_run, project_dir):
    held = Gate()
    client, model = make_client(
        {
            "Lead": [spawn("Coder"), text("A done"), text("B done")],
            "Coder": [held.step(text("coded"))],
        }
    )
    client.headers["Origin"] = ORIGIN
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert client.patch(f"/api/projects/{pid}", json={"max_agents": 1}).status_code == 200
    a, b = talk(client, pid), talk(client, pid)
    run_a = go(client, a)
    held.wait_partial()
    told = board(client, pid)
    assert told["running"] == 1  # the Coder; its lead only waits
    assert {x["name"]: x["status"] for x in on_board(told, a)["agents"]} == {
        "Lead": "waiting",
        "Coder": "running",
    }
    run_b = go(client, b)
    queued(client, b)
    held.release()
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"


def test_an_orchestrator_stands_before_the_sub_agents_in_line(make_client, wait_run, project_dir):
    """Chat A opens ten Coders where the provider lets three work: seven stand in line. Chat B's
    Orchestrator, which came last, has the first place that comes free; the Coders follow as they
    were opened."""
    names = ["Coder", *(f"Coder {n}" for n in range(2, 11))]
    gates = {name: Gate() for name in names}
    client, _model = make_client(
        {
            "Lead": [
                step(
                    *(
                        call("spawn_agent", {"role": "Coder", "task": name}, f"s{n}")
                        for n, name in enumerate(names)
                    )
                ),
                text("B done"),
                text("A done"),
            ],
            **{name: [gate.step(text("coded"))] for name, gate in gates.items()},
        }
    )
    client.headers["Origin"] = ORIGIN
    (provider,) = client.get("/api/providers").json()
    limited = client.patch(f"/api/providers/{provider['id']}", json={"max_running": 3})
    assert limited.status_code == 200, limited.text
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    a, b = talk(client, pid), talk(client, pid)

    def at_work(snap):
        return [x["name"] for x in snap["agents"] if x["status"] == "running"]

    try:
        run_a = go(client, a)
        until(client, a, lambda s: len(s["agents"]) == 11 and at_work(s) == names[:3], 15)
        run_b = go(client, b)
        queued(client, b)
        gates["Coder"].release()
        assert wait_run(client, b, run_b)["messages"][-1]["content"] == "B done"
        until(client, a, lambda s: at_work(s) == names[1:4])
    finally:
        for gate in gates.values():
            gate.release()
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"


# --- the limits themselves ---------------------------------------------------------


def test_raising_the_limit_lets_the_waiting_agent_start_at_once(make_client, wait_run, project_dir):
    first = Gate()
    client, model, pid = project(
        make_client, project_dir, [first.step(text("A done")), text("B done")], max_agents=1
    )
    a, b = talk(client, pid), talk(client, pid)
    run_a = go(client, a)
    first.wait_partial()
    run_b = go(client, b)
    queued(client, b)
    assert client.patch(f"/api/projects/{pid}", json={"max_agents": None}).status_code == 200
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"  # A still works
    first.release()
    wait_run(client, a, run_a)


def test_the_limit_is_the_users_to_set_from_the_apps_own_page(client):
    """KOLONİ's since slice 3 of Settings in one place: one limit for all of its chats."""
    assert client.get("/api/settings").json()["max_agents"] is None
    assert client.patch("/api/settings", json={"max_agents": 3}).status_code == 403
    client.headers["Origin"] = ORIGIN
    assert client.patch("/api/settings", json={"max_agents": 3}).json()["max_agents"] == 3
    for bad in (0, -1, "3", True, 1.5, 1001):
        assert client.patch("/api/settings", json={"max_agents": bad}).status_code == 422
    # Another setting leaves it alone; null takes it away.
    assert client.patch("/api/settings", json={"canary": False}).json()["max_agents"] == 3
    assert client.patch("/api/settings", json={"max_agents": None}).json()["max_agents"] is None


def test_a_providers_limit_holds_agents_of_any_project(
    make_client, wait_run, project_dir, tmp_path
):
    first = Gate()
    client, model, pid = project(
        make_client, project_dir, [first.step(text("A done")), text("B done")]
    )
    elsewhere = tmp_path / "other"
    elsewhere.mkdir()
    other = client.post("/api/projects", json={"root_path": str(elsewhere)}).json()["id"]
    provider = client.get("/api/providers").json()[0]
    assert provider["max_running"] is None
    # The user's to say from the app's own page, as the project's limit is.
    assert (
        client.patch(
            f"/api/providers/{provider['id']}", json={"max_running": 1}, headers={"Origin": ""}
        ).status_code
        == 403
    )
    for bad in (0, -1, "2", True):
        assert (
            client.patch(f"/api/providers/{provider['id']}", json={"max_running": bad}).status_code
            == 422
        )
    assert (
        client.patch(f"/api/providers/{provider['id']}", json={"max_running": 1}).json()[
            "max_running"
        ]
        == 1
    )
    a, b = talk(client, pid), talk(client, other)
    run_a = go(client, a)
    first.wait_partial()
    run_b = go(client, b)
    queued(client, b)
    assert len(model.calls) == 1 and board(client, other)["limit"] is None
    assert (
        client.patch(f"/api/providers/{provider['id']}", json={"note": "busy"}).json()[
            "max_running"
        ]
        == 1
    )
    assert (
        client.patch(f"/api/providers/{provider['id']}", json={"max_running": None}).status_code
        == 200
    )
    assert wait_run(client, b, run_b)["runs"][0]["status"] == "completed"  # A still works
    first.release()
    assert wait_run(client, a, run_a)["runs"][0]["status"] == "completed"


def test_the_board_of_a_project_that_is_not_there(client):
    assert client.get("/api/projects/nope/board").status_code == 404
