"""K-symphony: what a task waits for is checked. (Its fix round, the chat's queue and the
night's marker line, `backlog.marked`, went in 0.1.14.)"""

from types import SimpleNamespace

from app.todo import backlog
from tests.test_backlog import setup
from tests.test_backlog_auto import run_todo
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)


def run(client, pid):
    return run_todo(client, pid)


def after(client, task_id, ids):
    return client.patch(f"/api/backlog/{task_id}", json={"after": ids})


def said(client, cid):
    return [
        m["content"]
        for m in client.get(f"/api/conversations/{cid}").json()["messages"]
        if m["role"] == "user"
    ]


def test_what_a_task_waits_for_is_checked(client, project_dir, tmp_path):
    pid, (a, b, c) = setup(client, project_dir, "a", "b", "c")
    (tmp_path / "other").mkdir()
    other, (elsewhere,) = setup(client, tmp_path / "other", "x")
    assert after(client, a, [a]).status_code == 422
    assert after(client, a, [elsewhere]).status_code == 422
    assert after(client, b, [a]).status_code == 200 and after(client, c, [b]).status_code == 200
    circle = after(client, a, [c])  # c waits for b, which waits for a
    assert circle.status_code == 422 and "waits for it" in circle.json()["detail"]
    assert after(client, c, []).json()["after"] == []
    assert other != pid


def test_a_flow_field_with_nothing_is_dropped():
    task = SimpleNamespace(flow=None)
    backlog.set_flow(task, fix="")  # (a fix due for nothing would never come)
    assert task.flow is None
