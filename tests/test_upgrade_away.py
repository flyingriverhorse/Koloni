"""Step 8, S4 (0.1.14): no night starts any more. A database from before - a night running, rows
it parked and nobody decided, a job's going-on turn queued - is not converted ("old chats may
break"); what must hold is a limit: KOLONİ starts on it, nothing of it ever runs, no route starts,
stops or goes on with a night or runs what one parked, and nothing on screen says a night runs.
(At start a night left running is over, as any restart ended one: `away.settle`.)"""

from sqlalchemy import select

from app.db.away_models import Parked
from app.db.models import AwayRun, BacklogTask, Conversation, Message, Run
from app.nights import away
from tests.keyed import OWN
from tests.test_chat_flow import text


def earlier_night(make_client, project_dir):
    """An app's database as a night left it: a running night of chat `cid`, its job's chat with an
    undecided parked command and a going-on turn queued - then KOLONİ closed and started again on
    it. (client, pid, cid, ids)."""
    first, _model = make_client([text("never")])
    first.headers.update(OWN)
    pid = first.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = first.post(f"/api/projects/{pid}/conversations").json()["id"]
    job_chat = first.post(f"/api/projects/{pid}/conversations").json()["id"]
    with first.app.state.session_factory() as session:
        gone_from = Run(conversation_id=cid, status="completed")  # (the turn they went away in)
        session.add(gone_from)
        session.flush()
        night = AwayRun(
            project_id=pid,
            conversation_id=cid,
            run_id=gone_from.id,
            status="running",
            jobs=[{"task_id": "", "title": "one"}],
        )
        session.add(night)
        session.flush()
        task = BacklogTask(
            project_id=pid,
            title="one",
            status="doing",
            position=1,
            created_by="user",
            away_run_id=night.id,
            conversation_id=job_chat,
            away_state="waits",
        )
        session.add(task)
        session.flush()
        night.jobs = [{"task_id": task.id, "title": "one"}]
        queued = Run(conversation_id=job_chat, status="queued", task_id=task.id)
        session.add(queued)
        session.flush()
        row = Parked(away_run_id=night.id, task_id=task.id, seq=1, kind="command", what="rm -rf b")
        going = Parked(
            away_run_id=night.id,
            task_id=task.id,
            seq=2,
            kind="question",
            what="which?",
            decision="answer",
            answer="a",
            went_on=queued.id,
        )
        session.add_all([row, going])
        session.commit()
        ids = {"night": night.id, "task": task.id, "row": row.id, "queued": queued.id}
    first.__exit__(None, None, None)
    client, _model = make_client([text("hello"), text("hello again")])
    client.headers.update(OWN)
    return client, pid, cid, job_chat, ids


def test_a_running_night_ends_at_start_and_runs_nothing(make_client, wait_run, project_dir):
    client, pid, cid, job_chat, ids = earlier_night(make_client, project_dir)
    with client.app.state.session_factory() as session:
        night = session.get_one(AwayRun, ids["night"])
        assert night.status == "ended"  # (nothing on screen says it runs)
        assert session.scalars(select(Run).where(Run.conversation_id == job_chat)).all()[
            0
        ].status == ("interrupted")
    # a message in the chat gone from, and in the job's chat, is a plain turn: never a job's
    sent = [
        client.post(f"/api/conversations/{chat}/messages", json={"content": "hi"}).json()["run"][
            "id"
        ]
        for chat in (cid, job_chat)
    ]
    for chat, run_id in zip((cid, job_chat), sent, strict=True):
        wait_run(client, chat, run_id)
    with client.app.state.session_factory() as session:
        assert session.get_one(AwayRun, ids["night"]).status == "ended"
        for run_id in sent:
            run = session.get_one(Run, run_id)
            assert run.task_id is None and not away.job_turn(session, run)
        assert away.running(session, pid) is None


def test_undecided_parked_rows_stay_undecided_and_no_route_runs_them(make_client, project_dir):
    client, _pid, _cid, _job_chat, ids = earlier_night(make_client, project_dir)
    night, task, row = ids["night"], ids["task"], ids["row"]
    for path, body in (
        (f"/api/away/{night}/waiting/{row}", {"word": "run"}),
        (f"/api/away/{night}/jobs/{task}/stop", None),
        (f"/api/away/{night}/jobs/{task}/again", None),
        (f"/api/away/{night}/back", None),
        (f"/api/away/{night}/stop", None),
    ):
        assert client.post(path, json=body).status_code in (404, 405), path
    with client.app.state.session_factory() as session:
        parked = session.get_one(Parked, row)
        assert (parked.decision, parked.went_on) == (None, None)
    # (and no route reads a night any more: S5a)
    for path in (f"/api/away/{night}/waiting", f"/api/projects/{_pid}/away"):
        assert client.get(path).status_code == 404, path


def test_an_old_database_with_night_rows_still_answers(make_client, project_dir):
    """S5a: the morning report and Ready's night parts are gone, the rows stay. An old night - its
    parked rows, its line in the chat it was gone from - neither breaks the chat, Ready for you's
    reads nor Decided for you."""
    client, pid, cid, job_chat, ids = earlier_night(make_client, project_dir)
    with client.app.state.session_factory() as session:
        night = session.get_one(AwayRun, ids["night"])
        session.add(
            Message(
                conversation_id=cid,
                run_id=night.run_id,
                role="away",
                content="While you were away (23:10 – 07:42): 0 of 1 To-do done · 1 waits",
            )
        )
        session.commit()
    for path in (
        f"/api/conversations/{cid}",
        f"/api/conversations/{job_chat}",
        f"/api/projects/{pid}/backlog",
        f"/api/projects/{pid}/decisions",
        f"/api/projects/{pid}/board",
        f"/api/projects/{pid}",
    ):
        assert client.get(path).status_code == 200, path
    said = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert "away" in [one["role"] for one in said]  # (an old row, read as it is)


def test_go_away_is_gone(make_client, project_dir):
    client, _model = make_client([text("hello")])
    client.headers.update(OWN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    # (its path still reads an earlier night's cards: a POST there is no route - 405)
    assert client.post(f"/api/conversations/{cid}/away", json={"task_ids": []}).status_code in (
        404,
        405,
    )
    with client.app.state.session_factory() as session:
        assert session.scalars(select(AwayRun)).all() == []
        assert session.get_one(Conversation, cid) is not None
