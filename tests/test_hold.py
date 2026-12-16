"""Stop everything (K-hepsini-durdur, `app.api.hold`): every turn of every chat stops, what
starts by itself waits until Resume, the user's own messages do not, and the hold outlives a
restart."""

import asyncio
import threading
import time

from app.api import hold
from tests.conftest import Gate
from tests.test_chat_flow import text
from tests.turn_helpers import (
    place,
    run_of,
    setup,
    started,  # noqa: F401  (a fixture)
)


def tasks(client, pid):
    return {t["title"]: t for t in client.get(f"/api/projects/{pid}/backlog").json()}


def until(check, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not (seen := check()):
        assert time.monotonic() < deadline, "never came"
        time.sleep(0.02)
    return seen


def test_stop_everything_stops_every_turn_holds_what_starts_by_itself_and_resume_lets_it_go(
    make_client, wait_run, project_dir
):
    task_gate, mine_gate = Gate(), Gate()
    client, model, pid, cid = setup(
        make_client,
        project_dir,
        {
            "Lead": [
                task_gate.step(text("task")),
                mine_gate.step(text("busy")),
                text("mine"),
            ]
        },
    )
    other = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    try:
        # a turn in one chat, a turn of the user's in another and one queued behind it
        first = client.post(f"/api/conversations/{cid}/messages", json={"content": "one"})
        first = first.json()["run"]["id"]
        task_gate.wait_partial()
        busy = client.post(
            f"/api/conversations/{other}/messages", json={"content": "a turn of my own"}
        ).json()["run"]["id"]
        mine_gate.wait_partial()
        queued = client.post(
            f"/api/conversations/{other}/messages", json={"content": "and one after it"}
        ).json()["run"]
        assert queued["status"] == "queued"
        before = client.get("/api/hold").json()
        assert (before["held"], before["running"]) == (False, 3)

        # from the app's own page only
        assert (
            client.post("/api/hold", headers={"Origin": "http://evil.example"}).status_code == 403
        )
        held = client.post("/api/hold").json()
    finally:
        for one_gate in (task_gate, mine_gate):
            one_gate.release()
    assert held["held"] is True and held["since"] and held["running"] == 0
    assert {(s["run_id"], s["conversation_id"]) for s in held["stopped"]} == {
        (busy, other),
        (queued["id"], other),
        (first, cid),
    }
    # B-175: each with its project and when its turn was sent, to tell chats of one title apart
    assert {s["project"] for s in held["stopped"]} == {project_dir.name}
    assert all(s["created_at"] <= held["since"] for s in held["stopped"])
    snap = client.get(f"/api/conversations/{other}").json()
    assert {run_of(snap, busy)["status"], run_of(snap, queued["id"])["status"]} == {"cancelled"}
    # while held the user's own message runs
    mine = client.post(
        f"/api/conversations/{other}/messages", json={"content": "mine, while held"}
    ).json()["run"]["id"]
    assert run_of(wait_run(client, other, mine), mine)["status"] == "completed"
    assert client.get("/api/hold").json()["held"] is True

    assert (
        client.post("/api/hold/resume", headers={"Origin": "http://evil.example"}).status_code
        == 403
    )
    resumed = client.post("/api/hold/resume").json()
    assert (resumed["held"], resumed["stopped"]) == (False, [])
    # R147: what it stopped stays stopped, and Resume says so
    said = "3 stopped answers stay stopped - send a message to go on."
    assert held["stays_stopped"] == said and resumed["stays_stopped"] == said
    assert client.get("/api/hold").json()["stays_stopped"] is None
    # (nothing it stopped starts again by itself)
    assert len(client.get(f"/api/conversations/{cid}").json()["runs"]) == 1


def test_the_hold_outlives_a_restart(started, project_dir):  # noqa: F811
    client = started([])
    place(client, project_dir)
    assert client.post("/api/hold").json()["held"] is True
    client = started([text("one")])
    assert client.get("/api/hold").json()["held"] is True
    assert client.post("/api/hold/resume").json()["held"] is False
    assert client.get("/api/hold").json()["held"] is False


def test_a_turn_slow_to_stop_is_stopped_once_and_its_cleanup_ends(
    make_client, wait_run, project_dir, monkeypatch
):
    begun, cleaned = threading.Event(), []

    async def slow_to_stop(on_delta):
        begun.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            await asyncio.sleep(0.5)  # its cleanup: longer than Stop everything waits
            cleaned.append("done")
            raise

    monkeypatch.setattr(hold, "WAIT_SECONDS", 0.1)
    client, model, pid, cid = setup(make_client, project_dir, {"Lead": [slow_to_stop]})
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()[
        "run"
    ]["id"]
    assert begun.wait(5)
    held = client.post("/api/hold").json()
    # given up waiting: not listed yet, but said to be stopping
    assert (held["stopped"], held["stopping"]) == ([], 1)
    assert run_of(wait_run(client, cid, run_id), run_id)["status"] == "cancelled"
    assert cleaned == ["done"]
    assert client.get("/api/hold").json()["stopping"] == 0
