"""tek-ev, the user 6 Nov, and Settings in one place (0.1.11): a chat's sub-agent limits are the
app's (slice 3; its project's before), and every chat follows them, one made before too and one
with no project; who changes the files, when a sub-agent asks and who answers while you are away
are the app's - a night's job's chat too; a project's change tells no chat (nothing of a chat's own
changes); and what runs without asking in each chat is read in one list."""

from app.db.models import AllowedCommand, AllowedWeb
from tests.test_away_scenarios import ended, evening, go_away
from tests.test_chat_flow import text
from tests.test_koloni_wide import TWO_CODERS, opened_one
from tests.test_lead_hands_code import DECIDES

OWN = {"Origin": "http://127.0.0.1:8790"}
# What a chat's own record no longer says (0.1.11): the app's, or its project's.
NOT_A_CHATS = {
    "lead_work",
    "lead_hands_code",
    "spawn_approval",
    "when_away",
    "away_minutes",
    "spawn_max_depth",
    "spawn_max_agents",
    "spawn_max_parallel",
    "discussion_budget",
}


def test_a_chat_made_before_follows_a_changed_limit(make_client, wait_run, project_dir):
    """A chat made while a turn could open 6 sub-agents, then the app's limit set to 1: its next
    turn opens one, and the second is refused."""
    client, _model = make_client(TWO_CODERS)
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    # (an agent's command against the app's address does not loosen them)
    assert client.patch("/api/settings", json={"spawn_max_agents": 1}).status_code == 403
    sent = {"spawn_max_agents": 1, "spawn_approval": "never"}
    assert client.patch("/api/settings", json=sent, headers=OWN).status_code == 200
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}, headers=OWN)
    snap = wait_run(client, cid, run.json()["run"]["id"])
    assert opened_one(snap) == [("failed", True), ("succeeded", False)], snap["tool_calls"]
    for bad in (0, 21, True):
        assert (
            client.patch("/api/settings", json={"spawn_max_agents": bad}, headers=OWN).status_code
            == 422
        )


def test_a_chat_with_no_project_has_no_limits_of_its_own(client):
    """Its record says none of them: it follows the app's (`tests/test_koloni_wide.py`, a turn)."""
    made = client.post("/api/conversations", headers=OWN).json()
    assert made["project_id"] is None
    assert not NOT_A_CHATS & made.keys()


def test_a_nights_job_follows_the_apps_who_changes_the_files(make_client, wait_run, project_dir):
    client, model, pid, cid, run_id = evening(
        make_client, project_dir, [text("one done"), text("two done")], lead_work="decides"
    )
    wait_run(client, cid, run_id)
    assert go_away(client, cid).json()["status"] == "running"
    jobs = [job["conversation_id"] for job in ended(client, pid)["jobs"]]
    assert len(jobs) == 2
    for job in jobs:
        assert (
            not NOT_A_CHATS & client.get(f"/api/conversations/{job}").json()["conversation"].keys()
        )
    # (each job's Orchestrator was told the app's choice, as the evening's was: it decides)
    told = [call[0]["content"].lower() for call in model.calls]
    assert len(told) == 4 and all(DECIDES in one for one in told), told


def test_what_runs_without_asking_is_listed_by_chat(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    a = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    b = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    client.post(f"/api/projects/{pid}/conversations")  # (one with none: not listed)
    client.patch(f"/api/conversations/{a}", json={"title": "Alpha"}, headers=OWN)
    with client.app.state.session_factory() as session:
        session.add_all(
            [
                AllowedCommand(conversation_id=a, project_id=pid, prefix="python"),
                AllowedCommand(conversation_id=b, project_id=pid, prefix="rm -rf"),
                AllowedCommand(conversation_id=b, project_id="elsewhere", prefix="npm test"),
                AllowedWeb(conversation_id=a, kind="host", host="example.com"),
                AllowedWeb(project_id=pid, kind="page", host="docs.example.com"),
            ]
        )
        session.commit()
    listed = client.get(f"/api/projects/{pid}/allowed").json()
    assert [
        (
            chat["conversation_id"],
            [r["prefix"] for r in chat["commands"]],
            [r["host"] for r in chat["web"]],
        )
        for chat in listed
    ] == [(a, ["python"], ["example.com"]), (b, ["rm -rf"], [])]
    assert listed[0]["title"] == "Alpha"
    # a rule kept from before slice 90 for a command that is asked every time: said so
    assert listed[1]["commands"][0]["danger"]
    assert client.get("/api/projects/nope/allowed").status_code == 404


def test_a_project_change_tells_no_chat(client, project_dir, monkeypatch):
    told = []
    monkeypatch.setattr(
        client.app.state.bus,
        "emit_transient",
        lambda cid, kind, payload: told.append((cid, kind, payload)),
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    client.post(f"/api/projects/{pid}/conversations")
    for change in ({"continue_steps": 5}, {"measure_command": "score"}, {"pass_env": "X"}):
        assert client.patch(f"/api/projects/{pid}", json=change, headers=OWN).status_code == 200
    # (a chat's page shows nothing of these: the app's settings tell every chat, `settings.changed`)
    assert told == []
