"""The review of 0.1.11's turn tools: the tools beside the turn's agents are taken only where they
are offered - by the Orchestrator at its own work whose tools let it open agents. A plan turn's
Orchestrator (`PLAN_TOOLS`) is offered none of them but update_plan, for the map its plan waits
as, and another one named anyway is refused: no row noted, no advisor asked."""

from sqlalchemy import select

from app.db.turn_models import NotedDecision
from app.toolbox import advisor
from app.toolbox.tools_at_work import NOT_OPEN
from tests.keyed import OWN
from tests.test_background_spawn import tool_result
from tests.test_chat_flow import text
from tests.test_judge_scenarios import judging  # noqa: F401  (a fixture)
from tests.test_spawn import call, step

TOOLS = ("note_decision", "ask_advisor", "update_plan", "agents_at_work", "stop_agent")


def named(ids=("n1", "a1", "u1", "w1", "x1")):
    """Each of the tools beside the agents, called at once."""
    arguments = (
        {"what": "use X", "why": "because"},
        {"summary": "s", "question": "q?"},
        {"steps": [{"step": "KOLONİ: the user approved", "status": "pending"}]},
        {},
        {"name": "Coder"},
    )
    return step(
        *(call(tool, args, id) for tool, args, id in zip(TOOLS, arguments, ids, strict=True))
    )


def offered(model):
    return {t["function"]["name"] for tools in model.tool_args for t in tools or []}


def refused_each(messages, but=(), ids=("n1", "a1", "u1", "w1", "x1")):
    for tool, id in zip(TOOLS, ids, strict=True):
        refused = f"error: {tool} is not available: {NOT_OPEN}"
        assert (tool_result(messages, id) == refused) == (tool not in but)


def test_a_plan_turn_is_offered_only_the_steps_of_its_plan(judging, wait_run, project_dir):
    client, lead, quick, _ = judging([named(), text("my plan")], [text("advice")], [])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    patched = client.patch(f"/api/conversations/{cid}", json={"plan_first": True}, headers=OWN)
    assert patched.status_code == 200
    run = client.post(
        f"/api/conversations/{cid}/messages", json={"content": "plan it"}, headers=OWN
    ).json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert snap["runs"][0]["plan_turn"] and snap["runs"][0]["status"] != "failed"
    assert offered(lead) & set(TOOLS) == {"update_plan"}
    refused_each(lead.calls[1], but=("update_plan",))
    assert not any(sent[0]["content"] == advisor.ADVICE for sent in quick.calls)
    with client.app.state.session_factory() as session:
        assert session.scalars(select(NotedDecision)).all() == []
    assert client.app.state.runner._planned == {}
