"""B-398 (REA's R191, PLAN-T81-05: five teams given, Quality never opened, the Orchestrator out of
steps after merging): the Orchestrator is told once of a team the user gave the chat that it did
not open, and so is the user."""

from tests.test_chat_flow import text
from tests.test_spawn import call, spawn, step
from tests.test_team_requests_scenarios import API, agent, two_teams


def test_a_team_the_user_gave_the_chat_and_the_lead_did_not_open_is_said_once(
    make_client, wait_run, project_dir
):
    client, model = make_client(
        {
            "Lead": [
                spawn("Web app lead", "build the page", "l1"),
                text("done"),
                text("Backend had nothing to do"),
            ],
            "Web app lead": [spawn("Coder", "build the page", "c1"), text("web done")],
            "Coder": [
                step(call("write_file", {"path": "page.html", "content": "<p>hi</p>\n"}, "f1")),
                text("built"),
            ],
        }
    )
    cid, run_id = two_teams(client, project_dir)
    snap = wait_run(client, cid, run_id, timeout=20)
    told = [
        m["content"]
        for m in model.calls_of["Lead"][-1]
        if f"{API} was not opened" in str(m["content"])
    ]
    assert (
        len(told) == 1
        and f"{API} was not opened: open {API} lead with spawn_agent, or say why not" in told[0]
    )
    assert agent(snap, "Lead")["status"] == "completed"
    assert [m["content"] for m in snap["messages"] if m["role"] == "koloni"] == [
        f"{API} was not opened in this turn."
    ]


def test_the_step_limit_is_gone_and_what_an_older_page_sends_of_it_is_ignored(client, project_dir):
    # 0.1.14: Settings' "Steps an agent may take" is gone with its endpoint; a role's max_steps
    # and a project's continue_steps, from a page or a script of before, are no fields any more:
    # what else they carry is saved, and they are read by nothing.
    own = {"Origin": "http://127.0.0.1:8790"}
    assert client.get("/api/steps").status_code == 404
    assert client.put("/api/steps", json={"max_steps": 40}, headers=own).status_code in (404, 405)
    made = client.post(
        "/api/roles", json={"name": "Helper", "tools": ["read_file"], "max_steps": 3}, headers=own
    )
    assert made.status_code == 201, made.text
    assert "max_steps" not in made.json()
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    sent = {"continue_steps": 40, "measure_command": "score"}
    changed = client.patch(f"/api/projects/{pid}", json=sent, headers=own)
    assert changed.status_code == 200, changed.text
    assert "continue_steps" not in changed.json() and changed.json()["measure_command"] == "score"
