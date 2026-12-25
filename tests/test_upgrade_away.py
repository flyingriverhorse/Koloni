"""Step 8 (0.2.0): no night starts any more, and since S5b nothing of one runs or is read - its
runner, its rules, its parked rows and its clock are gone. A database from before - a night left
"running", rows it parked that nobody decided, a job's command left "parked", a job's going-on turn
queued - is not converted ("old chats may break"); what must hold is a limit: KOLONİ starts on it
and its pages load, nothing of it ever runs, no route starts, stops or goes on with a night or runs
what one parked, and nothing on screen says a night runs. A night left "running" stays so: a
record nobody reads (no `settle` ends it any more)."""

from sqlalchemy import select

from app.db.away_models import Parked
from app.db.models import Agent, AwayRun, BacklogTask, Command, Conversation, Message, Run
from tests.keyed import OWN
from tests.test_chat_flow import text


def earlier_night(make_client, project_dir):
    """An app's database as a night left it: a running night of chat `cid`, its job's chat with an
    undecided parked row, a command of its own left "parked" and a going-on turn queued - then
    KOLONİ closed and started again on it. (client, pid, cid, job_chat, ids)."""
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
        worked = Run(conversation_id=job_chat, status="completed", task_id=task.id)
        queued = Run(conversation_id=job_chat, status="queued", task_id=task.id)
        session.add_all([worked, queued])
        session.flush()
        lead = Agent(run_id=worked.id, role_name="Lead", name="Lead", tools=[], status="completed")
        session.add(lead)
        session.flush()
        command = Command(
            run_id=worked.id,
            agent_id=lead.id,
            command="rm -rf b",
            location="host",
            status="parked",
            cwd=".",
            timeout_seconds=0,
        )
        session.add(command)
        session.flush()
        row = Parked(
            away_run_id=night.id,
            task_id=task.id,
            seq=1,
            kind="command",
            what="rm -rf b",
            ref_id=command.id,
        )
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
        ids = {
            "night": night.id,
            "task": task.id,
            "row": row.id,
            "queued": queued.id,
            "command": command.id,
        }
    first.__exit__(None, None, None)
    client, _model = make_client([text("hello"), text("hello again")])
    client.headers.update(OWN)
    return client, pid, cid, job_chat, ids


def test_a_running_night_stays_a_record_and_runs_nothing(make_client, wait_run, project_dir):
    client, pid, cid, job_chat, ids = earlier_night(make_client, project_dir)
    with client.app.state.session_factory() as session:
        # (nobody ends it now - and nobody reads it: the row is as it was)
        assert session.get_one(AwayRun, ids["night"]).status == "running"
        # (its queued going-on turn is cut at the start as any turn left open is, never run)
        assert session.get_one(Run, ids["queued"]).status == "interrupted"
    # a message in the chat gone from, and in the job's chat, is a plain turn: never a job's
    sent = [
        client.post(f"/api/conversations/{chat}/messages", json={"content": "hi"}).json()["run"][
            "id"
        ]
        for chat in (cid, job_chat)
    ]
    for chat, run_id in zip((cid, job_chat), sent, strict=True):
        assert wait_run(client, chat, run_id)["runs"][-1]["status"] == "completed"
    with client.app.state.session_factory() as session:
        assert session.get_one(AwayRun, ids["night"]).status == "running"
        for run_id in sent:
            assert session.get_one(Run, run_id).task_id is None
        assert session.get_one(BacklogTask, ids["task"]).away_state == "waits"  # (untouched)
    # Stop everything holds no night and says none (the night's row is no "project at work")
    held = client.post("/api/hold")
    assert held.status_code == 200 and "nights" not in held.json(), held.json()
    assert client.post("/api/hold/resume").status_code == 200


def test_undecided_parked_rows_stay_undecided_and_no_route_runs_them(make_client, project_dir):
    client, pid, _cid, job_chat, ids = earlier_night(make_client, project_dir)
    night, task, row = ids["night"], ids["task"], ids["row"]
    for path, body in (
        (f"/api/away/{night}/waiting/{row}", {"word": "run"}),
        (f"/api/away/{night}/jobs/{task}/stop", None),
        (f"/api/away/{night}/jobs/{task}/again", None),
        (f"/api/away/{night}/back", None),
        (f"/api/away/{night}/stop", None),
    ):
        assert client.post(path, json=body).status_code in (404, 405), path
    for path in (f"/api/away/{night}/waiting", f"/api/projects/{pid}/away"):
        assert client.get(path).status_code == 404, path
    # its command left "parked" is no card: Approve does not run it (0.2.1: the route is gone, 410)
    approved = client.post(f"/api/commands/{ids['command']}/approve", json={"remember": False})
    assert approved.status_code == 410, approved.text
    with client.app.state.session_factory() as session:
        parked = session.get_one(Parked, row)
        assert (parked.decision, parked.went_on) == (None, None)
        assert session.get_one(Command, ids["command"]).status == "parked"
    snap = client.get(f"/api/conversations/{job_chat}").json()
    assert [one["status"] for one in snap["commands"]] == ["parked"]


def test_an_old_database_with_night_rows_still_answers(make_client, project_dir):
    """The morning report, Ready's night parts and the runner are gone, the rows stay. An old night
    - its parked rows, its line in the chat it was gone from - neither breaks the chat, Ready for
    you's reads, Decided for you, read_status nor a delete."""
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
        "/api/hold",
    ):
        assert client.get(path).status_code == 200, path
    said = client.get(f"/api/conversations/{cid}").json()["messages"]
    assert "away" in [one["role"] for one in said]  # (an old row, read as it is)
    from app.toolbox import status_now

    with client.app.state.session_factory() as session:
        read = status_now.answer(session, pid)
    assert "rm -rf b" not in read and "away" not in read.casefold(), read
    # (a night left "running" holds no chat from its delete: archived, it goes)
    assert client.patch(f"/api/conversations/{cid}", json={"archived": True}).status_code == 200
    gone = client.post("/api/conversations/delete", json={"ids": [cid]})
    assert gone.status_code == 200 and gone.json()["deleted"] == [cid], gone.json()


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


def test_a_parked_command_holds_no_older_turn_on_the_first_page(make_client, project_dir):
    # (nothing answers a "parked" command - Approve is 409, recovery skips it: an older night's, or
    # one a crash left as a woken answer's card was closed, before 0.2.0 - so its turn is no turn that
    # still waits; a "proposed" one's is)
    client, _model = make_client([])
    client.headers.update(OWN)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    turns = {}
    with client.app.state.session_factory() as session:
        for status in ("parked", "proposed", None):  # (None: the newest turn, the page's own)
            turn = Run(conversation_id=cid, status="completed")
            session.add(turn)
            session.flush()
            turns[status] = turn.id
            if status is not None:
                lead = Agent(run_id=turn.id, role_name="Lead", tools=[], status="completed")
                session.add(lead)
                session.flush()
                session.add(
                    Command(
                        run_id=turn.id,
                        agent_id=lead.id,
                        command="rm -rf b",
                        location="host",
                        status=status,
                        cwd=".",
                        timeout_seconds=0,
                    )
                )
            session.commit()
    snap = client.get(f"/api/conversations/{cid}", params={"turns": 1}).json()
    assert {r["id"] for r in snap["runs"]} == {turns["proposed"], turns[None]}, snap["runs"]
    assert snap["older"] == 1  # (the parked one: the other is on the page)
