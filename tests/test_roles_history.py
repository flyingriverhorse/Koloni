"""0.1.0-ui: the Agents page's History (`/api/roles/history`), counted from the record as it is:
the sub-agents by role (0.2.1: no teams or recipes)."""

from datetime import timedelta

from app.api import roles
from app.db.models import Agent, Run, now


def test_history_counts_roles_and_leaves_the_turns_lead_out(client, monkeypatch):
    cid = client.post("/api/conversations", json={}).json()["id"]
    old = now() - timedelta(days=10)
    with client.app.state.session_factory() as session:

        def turn(at, agents):
            run = Run(conversation_id=cid, status="completed", created_at=at)
            session.add(run)
            session.flush()
            session.add(
                Agent(
                    id=f"lead-{run.id}",
                    run_id=run.id,
                    role_name="Lead",
                    name="Lead",
                    tools=[],
                    depth=0,
                    status="completed",
                    created_at=at,
                )
            )
            for agent_id, role, status in agents:
                session.add(
                    Agent(
                        id=agent_id,
                        run_id=run.id,
                        role_name=role,
                        name=role,
                        tools=[],
                        depth=1,
                        status=status,
                        created_at=at,
                    )
                )

        turn(
            now(),
            [
                ("a1", "Coder", "completed"),
                ("a2", "Tester", "failed"),
                ("a3", "Coder", "running"),
                ("a4", "Coder", "proposed"),
            ],
        )
        turn(now(), [("a5", "Reviewer", "cancelled")])
        turn(old, [("a6", "Coder", "completed")])
        session.commit()

    week = client.get("/api/roles/history", params={"days": 7}).json()
    counts = lambda rows: {  # noqa: E731
        one["name"]: (one["done"], one["failed"], one["running"]) for one in rows
    }
    # done / failed or stopped / in progress; a proposed agent never ran; the Lead is the turn
    assert counts(week["roles"]) == {"Coder": (1, 0, 1), "Tester": (0, 1, 0), "Reviewer": (0, 1, 0)}
    assert week["lead_turns"] == 2
    assert "teams" not in week and "recipes" not in week
    by_id = {job["id"]: job for job in week["jobs"]}
    assert set(by_id) == {"a1", "a2", "a3", "a5"}
    assert by_id["a1"]["conversation_id"] == cid

    month = client.get("/api/roles/history").json()
    assert month["days"] == 30 and month["lead_turns"] == 3
    assert counts(month["roles"])["Coder"] == (2, 0, 1)
    assert client.get("/api/roles/history", params={"days": 31}).status_code == 422

    # the list is the newest few; the counts are of all of them
    monkeypatch.setattr(roles, "HISTORY_JOBS", 2)
    few = client.get("/api/roles/history", params={"days": 7}).json()
    assert few["jobs_limit"] == 2 and len(few["jobs"]) == 2
    assert counts(few["roles"]) == counts(week["roles"]) and few["lead_turns"] == 2
