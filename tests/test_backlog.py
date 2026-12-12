"""Slice 52's own checks beside its acceptance set: the order kept through moves and deletes,
each path of a decision, what an agent's call is refused, the end of a turn, the board's count
and the Lead of an existing database given the tools."""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select

from app.db import models
from app.db.models import Agent, BacklogTask, Run
from app.nights import away
from app.teams import handoff
from app.todo import backlog, stories
from tests.test_chat_flow import text
from tests.test_migration_0002 import _config

ORIGIN = {"Origin": "http://127.0.0.1:8790"}


def setup(client, project_dir, *titles):
    client.headers.update(ORIGIN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    return pid, [
        client.post(f"/api/projects/{pid}/backlog", json={"title": t}).json()["id"] for t in titles
    ]


def task_turn(client, cid, task_id) -> str:
    """A turn of a To-do task's own in chat `cid` as the app starts one (Do in chat went in 0.1.14):
    ☾ Away's Try again (`api.away.try_again`) - the task a job of an earlier night, over, that could
    not be done, worked on again in its chat. The run's id."""
    state = client.app.state
    with state.session_factory() as session:
        task = session.get_one(BacklogTask, task_id)
        night = models.AwayRun(
            project_id=task.project_id, conversation_id=cid, run_id="r", status="ended"
        )
        night.seen_at = models.now()
        session.add(night)
        session.flush()
        task.away_run_id, task.conversation_id, task.away_state = night.id, cid, "failed"
        session.commit()
        url = f"/api/away/{night.id}/jobs/{task_id}/again"
    again = client.post(url, headers=ORIGIN)
    assert again.status_code == 200, again.text
    with state.session_factory() as session:
        return session.scalar(
            select(Run.id).where(Run.task_id == task_id).order_by(Run.created_at.desc()).limit(1)
        )


def dead_task_turn(client, cid, task_id) -> str:
    """The turn of a task of no night (`Run.task_id`, `away_run_id` None) - nothing in the app
    makes one since 0.1.14; only the tests of that dead path (a task's or a story's branch) use it,
    and go with it. The run's id."""
    state = client.app.state
    with state.session_factory() as session:
        task = session.get_one(BacklogTask, task_id)
        task.status, task.conversation_id = "doing", cid
        notes = stories.brief(session, task, None, True)
        return backlog.say(
            session,
            session.get_one(models.Conversation, cid),
            backlog.first_message(task, notes=notes),
            state.bus,
            lambda run_id: client.portal.call(lambda: [state.runner.start(run_id)]),
            task_id=task.id,
        )


def night_task(client, pid, task_id) -> None:
    """The task as a job of an earlier night, over now: ☾ Away's Try again works such a task in
    its chat, and only such a task's turn moves it as it ends (`backlog.turn_ended`)."""
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        night = models.AwayRun(project_id=pid, conversation_id=cid, run_id="r", status="done")
        session.add(night)
        session.flush()
        session.get_one(BacklogTask, task_id).away_run_id = night.id
        session.commit()


def run_todo(client, pid, mode=None, turn=None) -> dict:
    """Each task to do - not one waiting for your OK, nor a night's - gets a turn in a new chat of
    its own (`turn`: `task_turn` where None); at `mode` where given, else at the level `full_auto`
    set for the client. The first's task id and chat."""
    mode = mode or getattr(client, "todo_mode", None)
    first = {"task_id": None, "conversation_id": None}
    for one in client.get(f"/api/projects/{pid}/backlog").json():
        po = one["po"] or {}
        if one["status"] != "todo" or po.get("lead") == "add" and not po.get("seen"):
            continue
        cid = client.post(f"/api/projects/{pid}/conversations", headers=ORIGIN).json()["id"]
        if mode:
            changed = client.patch(
                f"/api/conversations/{cid}", json={"permission_mode": mode}, headers=ORIGIN
            )
            assert changed.status_code == 200, changed.text
        (turn or task_turn)(client, cid, one["id"])
        if first["task_id"] is None:
            first = {"task_id": one["id"], "conversation_id": cid}
    return first


def titles(client, pid):
    return [(t["title"], t["position"]) for t in client.get(f"/api/projects/{pid}/backlog").json()]


def test_moves_up_and_down_keep_the_places_whole_after_a_delete(client, project_dir):
    pid, (a, b, c, d) = setup(client, project_dir, "a", "b", "c", "d")
    assert client.delete(f"/api/backlog/{b}").status_code == 204
    assert titles(client, pid) == [("a", 0), ("c", 1), ("d", 2)]
    # down past c: the place after it, as the page asks
    client.patch(f"/api/backlog/{a}", json={"position": 2})
    assert titles(client, pid) == [("c", 0), ("a", 1), ("d", 2)]
    client.patch(f"/api/backlog/{d}", json={"position": 0})  # up to the top
    assert titles(client, pid) == [("d", 0), ("c", 1), ("a", 2)]
    client.patch(f"/api/backlog/{c}", json={"position": 99})  # past the end: last
    assert titles(client, pid) == [("d", 0), ("a", 1), ("c", 2)]
    assert client.patch(f"/api/backlog/{c}", json={"position": -1}).status_code == 422
    assert client.patch(f"/api/backlog/{c}", json={"title": "  "}).status_code == 422
    assert client.patch(f"/api/backlog/{c}", json={"status": "proposed"}).status_code == 422


def agent(client, pid, name, **args):
    with client.app.state.session_factory() as session:
        said = getattr(backlog, name)(session, pid, args)
        session.commit()
    return said


def test_orchestrator_sets_doing_and_its_chat(client, project_dir):
    """The Orchestrator marks a task doing with change_task: the task names the chat it is worked
    on in, and nothing starts - no turn, no queue (0.1.14: To-do runs no work by itself)."""
    pid, (mine,) = setup(client, project_dir, "mine")
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        said = backlog.change_task(session, pid, {"task_id": mine, "status": "doing"}, chat=cid)
        session.commit()
        assert session.scalar(select(Run.id).where(Run.task_id == mine)) is None
    assert said == f"changed task {mine}: status"
    (row,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert (row["status"], row["conversation_id"]) == ("doing", cid)
    assert client.get(f"/api/conversations/{cid}").json()["runs"] == []


def test_a_task_marked_doing_holds_no_go_away(client, project_dir):
    """Go away waits for what is at work (a task's own turn), not for a task's word "doing" - which
    the Orchestrator sets, and which starts nothing."""
    pid, (mine,) = setup(client, project_dir, "mine")
    with client.app.state.session_factory() as session:
        session.get_one(BacklogTask, mine).status = "doing"
        session.commit()
        assert away.busy(session, pid) is None and away.busy(session, pid, waiting=True) is None


def test_doing_on_a_nights_job_keeps_its_chat(client, project_dir):
    """A job of an earlier night keeps its own chat (`away.job_of`): marked doing elsewhere, it is not
    moved into that chat - an ordinary answer there is no job's turn."""
    pid, (job,) = setup(client, project_dir, "job")
    night_task(client, pid, job)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        backlog.change_task(session, pid, {"task_id": job, "status": "doing"}, chat=cid)
        session.commit()
        assert away.job_of(session, cid) is None
    (row,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert (row["status"], row["conversation_id"]) == ("doing", None)


def test_an_agent_at_work_past_its_answer_holds_no_go_away(client, project_dir):
    """Away's jobs work in a copy or a worktree of their own: a living agent of the project clashes
    with none of them, so it holds no Go away - only a task's own turn at work does."""
    pid, _ = setup(client, project_dir)
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        run = Run(conversation_id=cid, status="completed")
        session.add(run)
        session.flush()
        session.add(Agent(run_id=run.id, role_name="Coder", name="Coder", tools=[], depth=1))
        session.commit()
        assert away.busy(session, pid, waiting=True) is None


def own_turn(client, cid, task_id, status="running") -> None:
    """A turn of the task's own (`Run.task_id`, as a night's job or its Try again has) in `cid`."""
    with client.app.state.session_factory() as session:
        session.add(Run(conversation_id=cid, status=status, task_id=task_id))
        session.commit()


def test_a_task_marked_doing_is_ticked_for_a_night_and_one_at_work_is_not(client, project_dir):
    """Doing is a label: a task the Orchestrator marked doing - its answer stopped, failed or long
    over - is still open for ☾ Away; one whose own turn is at work is not."""
    pid, (marked, working) = setup(client, project_dir, "marked", "working")
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    own_turn(client, cid, working)
    with client.app.state.session_factory() as session:
        for one in (marked, working):
            backlog.change_task(session, pid, {"task_id": one, "status": "doing"}, chat=cid)
        session.commit()
        assert [t.id for t in away._picked(session, pid, [marked])] == [marked]
        with pytest.raises(away.Refused, match="started"):
            away._picked(session, pid, [working])


def test_a_story_runs_while_a_task_of_its_own_turn_works_not_by_the_label(client, project_dir):
    pid, (a, b) = setup(client, project_dir, "a", "b")
    sid = client.post(f"/api/projects/{pid}/stories", json={"title": "s"}).json()["id"]
    for one in (a, b):
        client.patch(f"/api/backlog/{one}", json={"story_id": sid})
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]

    def state():
        with client.app.state.session_factory() as session:
            (story,) = stories.tree(session, pid)["stories"]
            return story["state"]

    agent(client, pid, "change_task", task_id=a, status="doing")
    assert state() == "todo"
    own_turn(client, cid, b)
    assert state() == "running"


def test_change_task_leaves_a_review_to_its_done_card(client, project_dir):
    """A night's job waiting at "done?" is the user's to decide on its card: from another chat the
    Orchestrator cannot move it to doing (which would hide that card) nor anywhere else."""
    pid, (job,) = setup(client, project_dir, "job")
    with client.app.state.session_factory() as session:
        session.get_one(BacklogTask, job).status = "review"
        session.commit()
    for status in ("doing", "todo", "done"):
        with pytest.raises(backlog.Refused, match="Done\\?"):
            agent(client, pid, "change_task", task_id=job, status=status, evidence="e")
    (row,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert row["status"] == "review"


def test_doing_says_the_chat_a_task_was_linked_to(client, project_dir):
    pid, (mine,) = setup(client, project_dir, "mine")
    first, second = (client.post(f"/api/projects/{pid}/conversations").json()["id"] for _ in "12")
    with client.app.state.session_factory() as session:
        backlog.change_task(session, pid, {"task_id": mine, "status": "doing"}, chat=first)
        said = backlog.change_task(session, pid, {"task_id": mine, "status": "doing"}, chat=second)
        session.commit()
    assert (
        said
        == f"changed task {mine}: status; it was linked to chat {first} before, now to this one"
    )
    (row,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert row["conversation_id"] == second


def test_a_tasks_words_are_held_while_its_own_turn_works(client, project_dir):
    """Its turn is given its words: another chat's model rewrites neither title nor criteria then;
    the label doing alone holds nothing."""
    pid, (marked, working) = setup(client, project_dir, "marked", "working")
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    agent(client, pid, "change_task", task_id=marked, status="doing")
    agent(client, pid, "change_task", task_id=marked, title="marked, reworded")
    own_turn(client, cid, working)
    with pytest.raises(backlog.Refused, match="being worked on"):
        agent(client, pid, "change_task", task_id=working, criteria="other")
    own_turn(client, cid, marked, status="completed")
    agent(client, pid, "change_task", task_id=marked, criteria="still mine to word")


def test_read_backlog_lists_what_a_task_waits_for(client, project_dir):
    pid, (first, then) = setup(client, project_dir, "first", "then")
    client.patch(f"/api/backlog/{then}", json={"after": [first]})
    listed = agent(client, pid, "read_backlog")
    assert f"- {then} [todo" in listed and f"; waits for: {first}" in listed
    client.patch(f"/api/backlog/{first}", json={"status": "done"})
    assert "waits for" not in agent(client, pid, "read_backlog")


def test_each_decision_and_what_an_agent_is_refused(client, project_dir):
    pid, (mine,) = setup(client, project_dir, "mine")
    # (Another folder beside it: the one above holds the test's home, which is no project.)
    (project_dir.parent / "theirs").mkdir()
    other, _ = setup(client, project_dir.parent / "theirs", "theirs")
    for name, args in (
        ("add_task", {}),
        ("add_task", {"title": " "}),
        ("add_task", {"title": "x", "priority": "soon"}),
        ("add_task", {"title": "x" * 201}),
        ("change_task", {"task_id": mine}),
        ("change_task", {"task_id": mine, "status": "proposed"}),
        # review is a night's job's
        ("change_task", {"task_id": mine, "status": "review"}),
        ("read_backlog", {"task_id": "nope"}),
        ("change_task", {"task_id": "nope", "title": "x"}),
        ("assess_task", {"task_id": mine, "text": ""}),
    ):
        with pytest.raises(backlog.Refused):
            agent(client, pid, name, **args)
    with pytest.raises(backlog.Refused):  # a task of another project is none of this one's
        agent(client, other, "assess_task", task_id=mine, text="fine")
    # 0.1.14: added and changed at once - nothing waits for the user's word
    agent(client, pid, "add_task", title="added one")
    agent(client, pid, "change_task", task_id=mine, title="first")
    agent(client, pid, "change_task", task_id=mine, status="blocked")
    listed = agent(client, pid, "read_backlog").splitlines()
    assert [line.split("] ", 1)[1] for line in listed[1:]] == ['"first"', '"added one"']
    assert listed[1].startswith(f"- {mine} [blocked, normal, 20")
    assert agent(client, other, "read_backlog").count("\n- ") == 1  # its own task only
    whole = agent(client, pid, "read_backlog", task_id=mine)
    assert 'Title: "first"' in whole and "A change waiting for the user: none" in whole
    assert client.get(f"/api/projects/{pid}/board").json()["backlog_waiting"] == 0
    decide = f"/api/backlog/{mine}/decide"
    assert client.post(decide, json={"decision": "approve"}).status_code == 409  # nothing waits
    assert client.post(decide, json={"decision": "maybe"}).status_code == 422
    assert titles(client, pid) == [("first", 0), ("added one", 1)]


def test_a_task_like_one_not_done_is_still_added_and_said_like_it_and_criteria_keep_lines(
    client, project_dir
):
    """B-91: the Lead proposed a copy of "Fix calc.average" without reading the backlog, and
    haiku's criteria came with their line breaks written out as \\n."""
    pid, (average, done) = setup(client, project_dir, "Fix calc.average", "Add calc.median")
    client.patch(f"/api/backlog/{done}", json={"status": "done"})
    said = agent(
        client,
        pid,
        "add_task",
        title="calc.average: divides by the wrong count",
        criteria="average([1, 2]) is 1.5\\n- AverageTest passes",
    )
    assert said.endswith(
        f'. It looks like task {average}: "Fix calc.average" - if it is the '
        "same work, tell the user, who can remove this one"
    )
    (added,) = [
        t
        for t in client.get(f"/api/projects/{pid}/backlog").json()
        if t["title"].startswith("calc.")
    ]
    assert (
        added["status"] == "todo"
        and added["criteria"] == "average([1, 2]) is 1.5\n- AverageTest passes"
    )
    # Nothing like it, or like only a task that is done: nothing more is said.
    assert "looks like" not in agent(client, pid, "add_task", title="dark mode")
    assert "looks like" not in agent(client, pid, "add_task", title="calc.median for lists")


def test_a_turn_that_did_not_complete_puts_its_task_back(client, project_dir):
    pid, (failed, done, other) = setup(client, project_dir, "failed", "done", "other")
    factory = client.app.state.session_factory
    with factory() as session:
        for task_id, status in ((failed, "doing"), (done, "done"), (other, "doing")):
            task = session.get_one(BacklogTask, task_id)
            task.status, task.conversation_id = status, "c1" if task_id != other else "c2"
            task.away_run_id = "n1"  # (a night's job: only its turn moves its task)
        # A side of a comparison is not c1's own turn: it moves nothing.
        side = Run(conversation_id="c1", compare_id="x", task_id=failed)
        assert not backlog.turn_ended(session, side, "failed")
        assert backlog.turn_ended(session, Run(conversation_id="c1", task_id=failed), "interrupted")
        session.commit()
        # (a turn of no task - the user's own in its chat - moves none)
        assert not backlog.turn_ended(session, Run(conversation_id="c1"), "completed")
    seen = {t["title"]: t for t in client.get(f"/api/projects/{pid}/backlog").json()}
    assert (seen["failed"]["status"], seen["failed"]["conversation_id"]) == ("todo", "c1")
    assert seen["done"]["status"] == "done" and seen["other"]["status"] == "doing"
    assert client.get(f"/api/projects/{pid}/board").json()["backlog_waiting"] == 0


def test_done_tasks_are_listed_last(client, project_dir):
    pid, (done, *_rest) = setup(client, project_dir, *(f"t{n}" for n in range(backlog.LISTED + 1)))
    client.patch(f"/api/backlog/{done}", json={"status": "done"})
    listed = agent(client, pid, "read_backlog")
    more = f"... and 1 more: read_backlog with from {backlog.LISTED} lists them."
    assert done not in listed and listed.endswith(more)
    # the next page: what is left, from where the first ended
    rest = agent(client, pid, "read_backlog", **{"from": backlog.LISTED}).splitlines()
    assert len(rest) == 2 and rest[1].startswith(f"- {done} [done,")
    assert "from 61 on" in agent(client, pid, "read_backlog", **{"from": 61})
    assert agent(client, pid, "read_backlog", **{"from": None}) == listed  # a model's null
    for wrong in (-1, "2", True):
        with pytest.raises(backlog.Refused):
            agent(client, pid, "read_backlog", **{"from": wrong})


def test_work_opens_no_folder_a_task_names_and_says_who_wrote_it(
    make_client, project_dir, tmp_path
):
    client, _model = make_client([text("ok"), text("ok")])
    outside = tmp_path / "outside"
    outside.mkdir()
    pid, _ = setup(client, project_dir)
    agent(client, pid, "add_task", title="tidy", detail=f"Look in `{outside}` first.")
    cid = run_todo(client, pid)["conversation_id"]
    snap = client.get(f"/api/conversations/{cid}").json()
    assert snap["conversation"]["also_in"] == []
    with client.app.state.session_factory() as session:  # (what a night's job is first told)
        (task,) = session.scalars(select(BacklogTask).where(BacklogTask.project_id == pid))
        assert "added by an agent, not approved by you;" in backlog.first_message(task)
    # the same words from the user open it (what was kept from before)
    own = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.post(
        f"/api/conversations/{own}/messages", json={"content": f"Look in `{outside}` first."}
    )
    assert client.get(f"/api/conversations/{own}").json()["conversation"]["read_in"] == [
        str(outside)
    ]


def test_a_tasks_chat_is_listed_as_the_tasks(make_client, wait_run, project_dir):
    client, _model = make_client([text("ok")])
    title = (
        "Let the notes page export every note as CSV, with its tags and its dates kept as they are"
    )
    pid, (tid,) = setup(client, project_dir, title)
    own = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    cid = run_todo(client, pid)["conversation_id"]
    wait_run(client, cid, client.get(f"/api/conversations/{cid}").json()["runs"][0]["id"])
    listed = {c["id"]: c for c in client.get(f"/api/projects/{pid}/conversations").json()}
    assert listed[cid]["backlog_task"] == {"id": tid, "status": "review", "waiting": False}
    assert listed[own]["backlog_task"] is None
    every = {c["id"]: c["backlog_task"] for c in client.get("/api/conversations").json()}
    assert every[cid]["id"] == tid and every[own] is None


# Read off the migration itself: it is renumbered when the slices are merged.
MIGRATION = next(Path(__file__).parents[1].glob("alembic/versions/*_backlog.py"))
_spec = importlib.util.spec_from_file_location("backlog_migration", MIGRATION)
assert _spec and _spec.loader
_migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_migration)


def test_the_lead_of_an_existing_database_is_given_the_backlogs_tools(tmp_path):
    db = tmp_path / "old.db"
    cfg = _config(db)
    command.upgrade(cfg, _migration.down_revision)
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO roles (id, name, description, instructions, tools, builtin, "
            "created_by_agent, created_at, updated_at, skills) VALUES ('l', 'Lead', '', "
            "'', '[\"read_file\"]', 1, 0, '2026-10-20', '2026-10-20', '[]')"
        )
    command.upgrade(cfg, _migration.revision)
    with sqlite3.connect(db) as conn:
        tools = json.loads(conn.execute("SELECT tools FROM roles").fetchone()[0])
    assert tools == ["read_file", "read_backlog", "add_task", "change_task", "assess_task"]
    command.downgrade(cfg, _migration.down_revision)
    with sqlite3.connect(db) as conn:
        assert json.loads(conn.execute("SELECT tools FROM roles").fetchone()[0]) == ["read_file"]


def test_a_task_whose_turn_waits_for_the_user_is_at_work_while_another_agent_of_it_works(
    make_client, project_dir
):
    # (The review of B-147, S8: a turn waiting for an approval may still have an agent at work.)
    from app.db.models import Agent

    client, _model = make_client([])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.runner._factory() as session:
        session.add(
            BacklogTask(
                id="t",
                project_id=pid,
                title="night job",
                status="doing",
                position=0,
                conversation_id=cid,
                created_by="user",
            )
        )
        session.add(Run(id="r", conversation_id=cid, status="waiting_approval", task_id="t"))
        session.flush()
        session.add_all(
            [
                Agent(id="a", run_id="r", role_name="Lead", tools=[], status="waiting"),
                Agent(id="b", run_id="r", role_name="Coder", tools=[], depth=1, status="running"),
            ]
        )
        session.commit()
        assert away.busy(session, pid, waiting=True) is not None
        session.get_one(Agent, "b").status = "waiting_approval"
        session.commit()
        assert away.busy(session, pid, waiting=True) is None


def test_add_task_puts_a_task_in_a_story_named_by_its_title(client, project_dir):
    """0.1.8: an agent's add_task names a story by its title - an open one of the project, whatever
    its case, or a new one of its own - under no goal since 0.1.10, whatever goal an older prompt
    names (the goal level is hidden); its tasks deleted, the story it opened goes."""
    pid, _ = setup(client, project_dir)
    said = agent(
        client, pid, "add_task", title="Mobile button", story="Login", goal="Auth", kind="bug"
    )
    assert "story" in said and "Login" in said
    tree = client.get(f"/api/projects/{pid}/stories").json()
    assert [s["title"] for s in tree["stories"]] == ["Login"]  # (its task is on the list)
    with client.app.state.session_factory() as session:
        (story,) = session.query(models.Story).all()
        assert (story.title, story.created_by, story.goal_id) == ("Login", "agent", None)
        assert session.query(models.Goal).count() == 0
    agent(client, pid, "add_task", title="Check the form", story="login")
    tasks = client.get(f"/api/projects/{pid}/backlog").json()
    assert {(t["title"], t["status"], t["kind"]) for t in tasks} == {
        ("Mobile button", "todo", "bug"),
        ("Check the form", "todo", "task"),
    }
    assert {t["story_id"] for t in tasks} == {story.id}
    # The agents read it so too: each task's story, and a bug said.
    listed = agent(client, pid, "read_backlog")
    assert listed.count("; story: ") == 2 and "Login" in listed and ", bug, " in listed
    bug = next(t for t in tasks if t["kind"] == "bug")
    assert "a bug" in agent(client, pid, "read_backlog", task_id=bug["id"])
    with pytest.raises(backlog.Refused):
        agent(client, pid, "add_task", title="x", kind="epic")
    for task in tasks:
        assert client.delete(f"/api/backlog/{task['id']}").status_code == 204
    with client.app.state.session_factory() as session:
        assert session.query(models.Story).count() == 0 and session.query(models.Goal).count() == 0
    # A story of the user's stays though its tasks go; one closed is not added to.
    mine = client.post(f"/api/projects/{pid}/stories", json={"title": "Mine"}).json()["id"]
    agent(client, pid, "add_task", title="y", story="mine")
    (task,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert task["story_id"] == mine
    assert client.delete(f"/api/backlog/{task['id']}").status_code == 204
    assert client.patch(f"/api/stories/{mine}", json={"closed": True}).status_code == 200
    # A closed one is not added to, nor named again: the agent is told so.
    with pytest.raises(backlog.Refused, match="is closed"):
        agent(client, pid, "add_task", title="z", story="mine")
    assert client.get(f"/api/projects/{pid}/backlog").json() == []


def test_an_agents_task_row_names_its_story_and_a_story_left_empty_goes(client, project_dir):
    """Review M2 / M3: a task's row says its story, and that an agent opened it. A task moved out
    of a story an agent opened for it leaves no empty story behind."""
    pid, _ = setup(client, project_dir)
    agent(client, pid, "add_task", title="Mobile button", story="Login", kind="bug")
    (task,) = client.get(f"/api/projects/{pid}/backlog").json()
    said = (task["story_title"], task["story_by"], task["goal_title"], task["goal_by"])
    assert said == ("Login", "agent", None, None)
    # a story of the user's with the agent's task in it is the user's still
    mine = client.post(f"/api/projects/{pid}/stories", json={"title": "Mine"}).json()["id"]
    client.patch(f"/api/backlog/{task['id']}", json={"story_id": mine})
    assert client.delete(f"/api/backlog/{task['id']}").status_code == 204
    tree = client.get(f"/api/projects/{pid}/stories").json()
    assert [s["title"] for s in tree["stories"]] == ["Mine"]
    agent(client, pid, "add_task", title="Elsewhere", story="Fresh")
    (moved,) = client.get(f"/api/projects/{pid}/backlog").json()
    assert client.patch(f"/api/backlog/{moved['id']}", json={"story_id": None}).status_code == 200
    with client.app.state.session_factory() as session:
        assert [s.title for s in session.query(models.Story).all()] == ["Mine"]


def test_a_tasks_changes_for_the_scout_are_masked_and_kept_to_one_budget(monkeypatch):
    """`diffs` (the Observer's once, the Scout's now): each change quoted with its path, every
    secret KOLONİ knows masked before the cut, and the rest left out once the budget is spent."""
    from types import SimpleNamespace

    from app.llm import raw
    from app.memory import CUT

    monkeypatch.setattr(raw, "_known", lambda fresh=False: ["T0-SECRET-abcdef"])
    monkeypatch.setattr(handoff, "DIFF_CHARS", 45)  # a.txt's header and its first word

    def change(path, after):
        return SimpleNamespace(
            path=path, kind="add", status="applied", before_content="", after_content=after
        )

    seen = handoff.diffs(
        [
            change("a.txt", "T0-SECRET-abcdef is it"),
            change("b.txt", "B-LINE"),
        ]
    )
    assert "T0-SECRET" not in seen and "***" in seen
    assert seen.startswith('"a.txt" (add, applied): ') and "b.txt" not in seen
    assert seen.endswith(CUT)
