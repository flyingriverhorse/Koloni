"""What the other test files use to start tasks (`auto`, `worked`, `until`): `run_todo` gives each
task to do a turn in a new chat of its own. (The Scout's view at a task turn's end went in 0.2.0.)"""

import time

from app import agent
from app.todo import backlog
from tests.conftest import scaled
from tests.test_backlog import (  # noqa: F401  (run_todo: others import it here)
    run_todo,
    setup,
    task_turn,
)
from tests.test_team import team  # noqa: F401  (a fixture)

OWN = {"Origin": "http://127.0.0.1:8790"}


def tasks(client, pid):
    return {t["title"]: t for t in client.get(f"/api/projects/{pid}/backlog").json()}


def auto(client, pid, on=True, **_headers):
    """(Runs by itself went in 0.1.8, Do in chat in 0.2.0.) The first task to do - alone, as the
    chat's queue began with it - gets a turn in a new chat (`task_turn`), at the level `full_auto`
    set; the chat's id."""
    if not on:
        return None
    first = next(
        one for one in client.get(f"/api/projects/{pid}/backlog").json() if one["status"] == "todo"
    )
    cid = client.post(f"/api/projects/{pid}/conversations", headers=OWN).json()["id"]
    if mode := getattr(client, "todo_mode", None):
        client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode}, headers=OWN)
    task_turn(client, cid, first["id"])
    return cid


def full_auto(client, pid, **_more):
    """The chats `run_todo` makes start at Full auto (the To-do page's level went in 0.1.8)."""
    client.todo_mode = "full_auto"


def worked(client, wait_run, pid, title):
    """Wait for the first turn of a task that was started to end, and return that turn."""
    task = until(lambda: (t := tasks(client, pid)[title])["conversation_id"] and t)
    cid = task["conversation_id"]
    first = until(
        lambda: next(
            (
                r
                for r in client.get(f"/api/conversations/{cid}").json()["runs"]
                if r["task_id"] == task["id"]
            ),
            None,
        )
    )
    runs = wait_run(client, cid, first["id"])["runs"]
    return next(r for r in runs if r["id"] == first["id"])


def until(check, seconds=20.0):
    # A ceiling, not a pace (as `wait_run`'s): a night of two jobs, 0.2 s here, did not end in
    # 5 s on a CI runner; a story's two turns and its close on a branch (git, 7-15 s alone) went
    # past 20 s under the whole suite - `scaled` on a runner, as `wait_run`'s.
    deadline = time.monotonic() + scaled(seconds)
    while not (seen := check()):
        assert time.monotonic() < deadline, "never came"
        time.sleep(0.02)
    return seen


def test_the_backlog_knows_when_a_turn_is_over_as_the_runner_does():
    assert set(backlog.ENDED) == agent.TERMINAL
