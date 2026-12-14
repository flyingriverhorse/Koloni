"""The agents the Orchestrator opened by a call of its own (`ProofMixin._lead_opened`) - who
run_checks' review line may name: never one KOLONİ opened itself (before 0.2.0, its end check's
look), nor a room's or a discussion's members. (0.2.0: the end check's passes, its looks and fixers,
went with it.)"""

from sqlalchemy import select

from app.db.models import Agent, Message, Run, ToolCall


def test_only_the_leads_own_spawns_are_fixers_never_koloni_s_a_rooms_or_a_discussions(
    make_client, project_dir
):
    # (probe S4: a room's or a discussion's members, opened by those calls, stay outside the box)
    client, _model = make_client([])
    runner = client.app.state.runner
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    with client.app.state.session_factory() as session:
        session.add(Run(id="r", conversation_id=cid, status="completed"))
        session.flush()
        session.add(Message(id="m", conversation_id=cid, run_id="r", role="assistant"))
        session.flush()
        session.add(Agent(id="lead", run_id="r", role_name="Lead", name="Lead", tools=[], depth=0))
        session.flush()
        for seq, (name, provider_call) in enumerate(
            [
                ("spawn_agent", "call_1"),
                ("spawn_agent", "koloni_proof_review_x"),
                ("discuss", "call_2"),
                ("open_room", "call_3"),
                ("message_agent", "call_4"),  # (going on with an earlier agent opens it: `_go_on`)
            ]
        ):
            session.add(
                ToolCall(
                    id=f"t{seq}",
                    run_id="r",
                    agent_id="lead",
                    message_id="m",
                    seq=seq,
                    provider_call_id=provider_call,
                    name=name,
                    arguments="{}",
                    status="succeeded",
                )
            )
            session.flush()
            session.add(
                Agent(
                    id=f"a{seq}",
                    run_id="r",
                    role_name="Coder",
                    name=f"Coder {seq}",
                    tools=[],
                    depth=1,
                    parent_agent_id="lead",
                    tool_call_id=f"t{seq}",
                )
            )
        session.commit()
        assert session.scalars(select(Agent.id).where(Agent.run_id == "r")).all()
    assert runner._lead_opened("r", "lead") == ["a0", "a4"]
