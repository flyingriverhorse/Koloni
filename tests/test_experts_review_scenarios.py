"""K-uzman, part 1's review round, an agent and its expert: an agent that makes no web request
of its own makes no expert that does, and one with an address is shown on its card; an expert
reads its address wherever web requests are on on the Tools page, whatever its opener makes; an expert
learns as often as it is asked - once an answer on a model paid per token -, with its own model
where it has one; an unattended turn learns only where
its trigger lets it write; a project with no network learns from no address.
Contract: `tests/test_experts_scenarios.py`.
"""

import pytest

from app.agent import rooms_mixin
from app.teams.roles import ALL_TOOLS
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import OWN
from tests.test_experts_scenarios import (
    EXPERT,
    GUIDE,
    MD,
    OPEN,
    SITE,
    Site,
)
from tests.test_experts_work_scenarios import docs, offered_to
from tests.test_knowledge_page import expert
from tests.test_spawn import begin, call, spawn, step

# --- an agent and its expert ----------------------------------------------------------------

URL_EXPERT = {**EXPERT, "knowledge": {"topic": "Pay", "sources": [f"{SITE}/pay"]}}
STRIPE = call(
    "create_role",
    {
        "name": "Stripe expert",
        "tools": ["read_file", "search"],
        "sources": ["https://docs.stripe.com/payments"],
    },
    "r1",
)


def without_http(client):
    lead = next(r for r in client.get("/api/roles").json() if r["name"] == "Lead")
    tools = [one for one in ALL_TOOLS if one != "http_request"]
    assert (
        client.patch(f"/api/roles/{lead['id']}", json={"tools": tools}, headers=OWN).status_code
        == 200
    )


def test_an_agent_that_makes_no_web_request_makes_no_expert_that_does(
    make_client, wait_run, project_dir
):
    client, _model = make_client({"Lead": [step(STRIPE), text("could not")]})
    without_http(client)
    cid, run_id = begin(client, project_dir, mode="full_auto", content="make a Stripe expert")
    snap = wait_run(client, cid, run_id)
    made = snap["tool_calls"][0]
    assert made["status"] == "failed" and "makes none" in made["result"]


@pytest.mark.parametrize("http_off", [False, True])
def test_an_expert_reads_an_address_where_web_requests_are_on_whatever_its_opener_makes(
    make_client, wait_run, project_dir, http_off
):
    # (Until 0.2.1 an opener without http_request, the Orchestrator's tiles, kept learn from it.)
    client, model = make_client(
        {
            "Lead": [spawn("Pay expert", "what is pay()?", "e"), text("done")],
            "Pay expert": [text("I have not learned yet.")],
        }
    )
    without_http(client)
    if http_off:
        off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=OWN)
        assert off.status_code == 200
    expert(client, project_dir, URL_EXPERT)
    cid, run_id = begin(
        client, project_dir, mode="full_auto", spawn_approval="never", content="ask the Pay expert"
    )
    wait_run(client, cid, run_id)
    assert ("learn" in offered_to(model, "Pay expert")) is not http_off


@pytest.mark.parametrize("paid", [False, True])
def test_an_expert_learns_again_in_the_same_turn_unless_paid_per_token(
    make_client, wait_run, project_dir, monkeypatch, paid
):
    # Refused once on every model: "it learned in this turn already: answer from that guide" -
    # now only where its learning model is paid per token (the scripts' own is on this machine).
    if paid:
        monkeypatch.setattr(rooms_mixin, "per_token", lambda _provider: True)
    Site(
        monkeypatch,
        {
            f"{SITE}/robots.txt": OPEN,
            f"{SITE}/pay/llms.txt": (200, "text/plain", "- [a](/pay/a)\n"),
            f"{SITE}/pay/a": (200, MD, "pay(amount)"),
        },
    )
    client, _model = make_client(
        {
            # (the guide is written by a request with no agent's name: the Lead's script)
            "Lead": [spawn("Pay expert", "learn", "e"), text(GUIDE), text(GUIDE), text("done")],
            "Pay expert": [
                step(call("learn", {}, "l1")),
                step(call("learn", {}, "l2")),
                text("learned"),
            ],
        }
    )
    expert(client, project_dir, URL_EXPERT)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        content="ask the Pay expert to learn",
    )
    snap = wait_run(client, cid, run_id)
    by_id = {t["provider_call_id"]: t for t in snap["tool_calls"]}
    assert by_id["l1"]["status"] == "succeeded", by_id["l1"]["result"]
    assert by_id["l1"]["result"].startswith("learned: 1 read")
    if paid:
        assert by_id["l2"]["status"] == "failed", by_id["l2"]["result"]
        assert "it learned in this turn already" in by_id["l2"]["result"]
    else:
        assert by_id["l2"]["status"] == "succeeded", by_id["l2"]["result"]


def test_it_learns_with_its_own_model_one_its_provider_may_run(make_client, wait_run, project_dir):
    docs(project_dir)
    client, _model = make_client(
        {
            "Lead": [
                spawn("Pay expert", "learn", "e"),
                text("done"),
                spawn("Pay expert", "learn", "f"),
                text(GUIDE),
                text("done"),
            ],
            "Pay expert": [
                step(call("learn", {}, "l1")),
                text("not learned"),
                step(call("learn", {}, "l2")),
                text("learned"),
            ],
        }
    )
    provider = client.get("/api/providers").json()[0]
    # (Its own model is listed too: the turn runs on it.)
    listed = client.patch(
        f"/api/providers/{provider['id']}",
        headers=OWN,
        json={
            "default_model": "fake-model",
            "models": [{"name": "fake-model"}, {"name": "cheap-1"}],
            "only_listed": True,
        },
    )
    assert listed.status_code == 200, listed.text
    made = expert(
        client,
        project_dir,
        {
            **EXPERT,
            "knowledge": {
                **EXPERT["knowledge"],
                "learn_with": {"provider_id": provider["id"], "model_id": "not-listed"},
            },
        },
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        content="ask the Pay expert to learn",
    )
    snap = wait_run(client, cid, run_id)
    refused = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "l1")
    assert refused["status"] == "failed" and "nothing was learned" in refused["result"]
    patch = {
        **made["knowledge"],
        "learn_with": {"provider_id": provider["id"], "model_id": "cheap-1"},
    }
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    assert (
        client.put(
            f"/api/knowledge/{made['knowledge_id']}",
            params={"project_id": pid},
            json=patch,
            headers=OWN,
        ).status_code
        == 200
    )
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        content="ask the Pay expert to learn",
    )
    snap = wait_run(client, cid, run_id)
    learned = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "l2")
    assert learned["status"] == "succeeded", learned["result"]
    pid = snap["conversation"]["project_id"]
    state = client.get(f"/api/roles/{made['id']}/knowledge", params={"project_id": pid}).json()
    assert state["learned"]["model"].endswith("cheap-1")


def test_a_model_that_does_not_answer_is_said_on_the_knowledge_tab(
    make_client, wait_run, project_dir
):
    from app.llm.model_client import ModelUnavailable

    docs(project_dir)
    client, _model = make_client(
        {
            "Lead": [spawn("Pay expert", "learn", "e"), ModelUnavailable("down"), text("done")],
            "Pay expert": [step(call("learn", {}, "l1")), text("not learned")],
        }
    )
    role = expert(client, project_dir, EXPERT)
    cid, run_id = begin(
        client,
        project_dir,
        mode="full_auto",
        spawn_approval="never",
        content="ask the Pay expert to learn",
    )
    snap = wait_run(client, cid, run_id)
    learned = next(t for t in snap["tool_calls"] if t["provider_call_id"] == "l1")
    assert learned["status"] == "failed" and "isn't answering" in learned["result"]
    pid = snap["conversation"]["project_id"]
    state = client.get(f"/api/roles/{role['id']}/knowledge", params={"project_id": pid}).json()
    assert "isn't answering" in state["failed"]
