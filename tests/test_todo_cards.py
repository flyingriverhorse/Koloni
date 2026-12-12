"""0.1.8, the To-do cards in a chat: the queue's Remove puts a task back on To-do, Fix it gives a
stuck task another round in its topic, and a turn says its task, a topic its story."""

from tests.test_backlog import setup

OWN = {"Origin": "http://127.0.0.1:8790"}


def test_a_task_added_to_a_closed_story_opens_it_again(client, project_dir):
    # (T1b: a closed story with a todo task under it read "done".)
    from tests.test_todo_chat import story

    pid, (a,) = setup(client, project_dir, "a")
    s = story(client, pid, "S", a)
    client.patch(f"/api/backlog/{a}", json={"status": "done"})
    assert client.patch(f"/api/stories/{s}", json={"closed": True}).json()["closed_at"]
    added = client.post(f"/api/projects/{pid}/backlog", json={"title": "b", "story_id": s})
    assert added.status_code == 201
    (row,) = client.get(f"/api/projects/{pid}/stories").json()["stories"]
    assert (row["closed_at"], row["state"]) == (None, "todo")
