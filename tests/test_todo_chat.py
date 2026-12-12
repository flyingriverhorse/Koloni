"""Helpers of the To-do tests: a task's turn in a chat (`do_in_chat`), the chat and the task as
they stand. (0.1.8's Do in chat queue, which these tested, went in 0.1.14.)"""

from app.db.models import BacklogTask
from app.todo import backlog
from tests.test_backlog import dead_task_turn, task_turn
from tests.test_backlog_auto import until


def do_in_chat(client, pid, ids, cid=None, dead=False) -> str:
    """(Do in chat went in 0.1.14.) Each task of `ids` gets a turn in chat `cid` - a new chat of
    the project where None - one after the other's start (`task_turn`; `dead`: `dead_task_turn`,
    a task of no night, whose turns queue in one chat); the chat's id."""
    cid = cid or client.post(f"/api/projects/{pid}/conversations").json()["id"]
    for task_id in ids:
        (dead_task_turn if dead else task_turn)(client, cid, task_id)
    return cid


def snap(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def turns(client, cid):
    """The chat's turns, oldest first."""
    return snap(client, cid)["runs"]


def task(client, task_id):
    with client.app.state.session_factory() as session:
        one = session.get(BacklogTask, task_id)
        return one and {
            "status": one.status,
            "stuck": one.stuck,
            "conversation_id": one.conversation_id,
        }


def said(client, cid, run_id):
    """What the user (or KOLONİ for a task) said to start the turn."""
    return next(
        m["content"]
        for m in snap(client, cid)["messages"]
        if m["run_id"] == run_id and m["role"] == "user"
    )


def ended(client, cid, count):
    """Waits for `count` turns of the chat to be over; its turns then."""
    return until(
        lambda: (
            (runs := turns(client, cid))
            and len(runs) >= count
            and all(r["status"] in backlog.ENDED for r in runs)
            and runs
        )
    )


def story(client, pid, title, *task_ids):
    story_id = client.post(f"/api/projects/{pid}/stories", json={"title": title}).json()["id"]
    for task_id in task_ids:
        client.patch(f"/api/backlog/{task_id}", json={"story_id": story_id})
    return story_id
