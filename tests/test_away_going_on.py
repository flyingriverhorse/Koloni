"""☾ Away, park and continue (§10), the morning: once every decision of a job's parked rows is in, what
the user said Run runs in the order parked, as it was recorded - its line, its folder, its copy - with
no card but never an agent's own program nor a place kept out; then the same chat's Orchestrator goes
on in one turn, a job's turn (held to its ceiling, its work kept for Take in), on KOLONİ's message,
never the user's."""

from app.db.models import BacklogTask
from app.nights import away
from app.todo import backlog
from tests.fakes import Script, ScriptedExecutor
from tests.test_away_branch_scenarios import (
    repo,  # noqa: F401  (a fixture)
)
from tests.test_away_scenarios import ORIGIN, ended, evening, go_away, to_do
from tests.test_away_waiting import decide, waiting
from tests.test_backlog_auto import until
from tests.test_chat_flow import text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)

ONE = {"jobs": [{"title": "one"}], "kept_out": []}


def morning(make_client, wait_run, project_dir, steps, plan=ONE, mode="ask"):
    """An evening whose job parks what `steps` asks, the night over (I'm back): (client, pid, the
    night, the job's chat)."""
    client, _m, pid, cid, run_id = evening(make_client, project_dir, steps, mode=mode, plan=plan)
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    return client, pid, done, done["jobs"][0]["conversation_id"]


def held_morning(make_client, wait_run, project_dir, gate, steps, mode="ask", scripts=None):
    """`morning`, its commands played by a script (held open by `gate`, where given; or by
    `scripts`): (client, pid, the night, the job's chat, the executor)."""
    executor = ScriptedExecutor(scripts or [Script(["out\n"], hold=gate)])
    client, _model = make_client([to_do(ONE), text("on your To-do"), *steps], executor=executor)
    client.headers.update(ORIGIN)
    client.away_given = {"kept_out": []}
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.patch(f"/api/conversations/{cid}", json={"permission_mode": mode})
    run_id = client.post(f"/api/conversations/{cid}/messages", json={"content": "sleep"}).json()[
        "run"
    ]["id"]
    wait_run(client, cid, run_id)
    go_away(client, cid)
    done = ended(client, pid)
    return client, pid, done, done["jobs"][0]["conversation_id"], executor


def chat(client, cid):
    return client.get(f"/api/conversations/{cid}").json()


def ran_in_the_morning(client, cid):
    return [c for c in chat(client, cid)["commands"] if c["status"] != "parked"]


def going_on_turn(client, cid):
    """The going-on turn once it is over: its message and its run."""
    until(lambda: len(chat(client, cid)["runs"]) == 2)
    until(lambda: chat(client, cid)["runs"][1]["status"] in backlog.ENDED)
    snap = chat(client, cid)
    going = snap["runs"][1]
    (said,) = [
        m["content"] for m in snap["messages"] if m["role"] == "user" and m["run_id"] == going["id"]
    ]
    return said, going


def stop_the_morning(client, pid, done, cid, executor, gate=None):
    """The user's Stop on the going-on turn while what was Run runs (`gate`: the turn itself, at
    its model step)."""
    (row,) = waiting(client, done["id"])
    assert decide(client, done["id"], row["id"], "run").status_code == 200
    if gate is not None:
        gate.wait_partial()
    else:
        until(lambda: executor.started or None)
    going = chat(client, cid)["runs"][1]
    assert client.post(f"/api/runs/{going['id']}/cancel").status_code == 202


def free_again(client, pid, done):
    """Its task out of "doing", the project at work no more: a new Go away is taken."""
    with client.app.state.session_factory() as session:
        (task,) = session.query(BacklogTask).filter(BacklogTask.away_run_id == done["id"]).all()
        assert task.status != "doing"
        assert away.busy(session, pid, waiting=True) is None
    again = client.post(f"/api/conversations/{done['conversation_id']}/away", json={"kept_out": []})
    assert again.status_code == 200, again.text
