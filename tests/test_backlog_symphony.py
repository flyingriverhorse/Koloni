"""K-symphony: what a task waits for is checked, and a marker line of a model's answer is read
(`backlog.marked`). (Its fix round and the chat's queue went in 0.1.14.)"""

from types import SimpleNamespace

from app.todo import backlog
from tests.test_backlog import setup
from tests.test_backlog_auto import run_todo
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)

NOT_FINISHED = "Not finished:"  # (a marker as `backlog.NEEDS_PROJECT` is one)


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


def test_a_marked_line_is_found_at_a_lines_start_only():
    assert backlog.marked("x\n- `Not finished:` no db `", NOT_FINISHED) == "no db"
    assert backlog.marked("it is Not finished: maybe", NOT_FINISHED) is None
    # B-350's small item: a name in backticks that starts why keeps its pair
    assert backlog.marked("Not finished: `rea.py` does not exist.", NOT_FINISHED) == (
        "`rea.py` does not exist."
    )
    assert backlog.marked("`Not finished: no db`", NOT_FINISHED) == "no db"
    for wrapped in (
        "`Not finished:` `rea.py` does not exist.",
        "`Not finished: `rea.py` does not exist.`",
    ):  # (one cut: both go)
        assert backlog.marked(wrapped, NOT_FINISHED) == "rea.py does not exist."


# --- K-r135: a backlog task's turns hold to a night's rules, at any level (the user's word) ----


def test_a_marker_with_nothing_after_it_is_no_reason():
    for said in ("Not finished: `", "Not finished:   ", "**Not finished:** ``` "):
        assert backlog.marked(said, NOT_FINISHED) is None, said
    assert backlog.marked("Not finished: `\nNot finished: no db", NOT_FINISHED) == "no db"
    task = SimpleNamespace(flow=None)
    backlog.set_flow(task, fix="")  # (a fix due for nothing would never come)
    assert task.flow is None
