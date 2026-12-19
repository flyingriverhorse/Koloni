"""An agent KOLONİ holds to reading never acts outward through a tool of the user's own MCP servers
(k-web-3). With "Use my own Claude Code setup" on, a native Claude Code has the user's MCP servers'
tools (`mcp__github__create_issue`...). For an ordinary agent it can send anything out: a card, Full
auto too (0.2.1, k-rol-2); a plan's candidate, or a built-in Reviewer, only reads: such a tool is
refused in words, at every level - never a card. KOLONİ's own that the run offered (`koloni_tool`:
its bridge, `mcp__koloni__...`) still runs.
No test runs a real CLI or model (`fake_claude_native_cli.py`, a scripted Lead)."""

import pytest

from tests.test_agent_writes import wait_status
from tests.test_candidates_chat import chat, sent
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, role_id, spawn, step

ISSUE = {"tool": "mcp__github__create_issue", "input": {"title": "x"}, "result": "#1"}
# (One KOLONİ's server offered this run: a notebook read, every role's.)
OWN = {"tool": "mcp__koloni__read_notes", "input": {}, "prompt": True}
HEADERS = {"Origin": "http://127.0.0.1:8790"}


def asked(claude_app):  # noqa: F811
    return [(one["behavior"], one.get("message", "")) for one in claude_app.record()["asked"]]


def full_auto(client, project_dir):
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    done = client.patch(
        f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=HEADERS
    )
    assert done.status_code == 200, done.text
    return cid


def go(client, cid, content="review hello.py"):
    posted = client.post(f"/api/conversations/{cid}/messages", json={"content": content})
    return posted.json()["run"]["id"]


@pytest.mark.parametrize("role", ["Reviewer", "Security reviewer"])
def test_a_reviewer_on_claude_code_is_refused_the_users_own_mcp_tool_at_full_auto(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    role,
):
    client, provider, _ = claude_app(
        [ISSUE, OWN, {"say": "Reviewed."}],
        default_steps=[spawn(role, "Review hello.py"), text("ok")],
        own_setup=True,
    )
    client.patch(f"/api/roles/{role_id(client, role)}", json={"provider_id": provider["id"]})
    cid = full_auto(client, project_dir)
    snap = wait_run(client, cid, go(client, cid))
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    (issue, own) = asked(claude_app)
    assert issue[0] == "deny" and "mcp__github__create_issue" in issue[1], issue
    assert own[0] == "allow", own  # (KOLONİ's own, judged where it runs)
    assert not [q for q in snap["questions"] if q["leave"]]  # (refused - never a card)


def test_a_plan_candidate_on_claude_code_is_refused_the_users_own_mcp_tool(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    opens = step(call("spawn_agent", {"role": "Coder", "task": "plan the login form"}, "p1"))
    client, provider, _ = claude_app(
        [ISSUE, OWN, {"say": "PLAN: validate the form."}],
        default_steps={"Lead": [opens, text("The plan.")]},
        own_setup=True,
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid = chat(client, project_dir, mode="full_auto", measure=None, plan_first=True)
    run_id = sent(
        client, cid, "/candidates 2 fix the login form", {"kind": "candidates", "most": 2}
    )
    snap = wait_run(client, cid, run_id, 60)
    run = next(one for one in snap["runs"] if one["id"] == run_id)
    assert run["status"] == "completed", run["error"]
    (issue, own) = asked(claude_app)
    assert issue[0] == "deny" and "mcp__github__create_issue" in issue[1], issue
    assert own[0] == "allow", own
    assert not [q for q in snap["questions"] if q["leave"]]


def test_an_ordinary_coder_on_claude_code_asks_before_the_users_own_mcp_tool_at_full_auto(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (0.2.1, k-rol-2: a tool of the user's own MCP server can send anything out - a card for every
    # agent, as for the Orchestrator; allowed there, it runs)
    client, provider, _ = claude_app(
        [ISSUE, {"say": "Filed it."}],
        default_steps=[spawn("Coder", "file the issue"), text("ok")],
        own_setup=True,
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid = full_auto(client, project_dir)
    run_id = go(client, cid, "file the issue")
    card = wait_status(client, cid, "waiting_approval")["questions"][0]
    assert "mcp__github__create_issue" in card["question"] and card["leave"] is True
    client.post(f"/api/questions/{card['id']}/answer", json={"answer": "Allow"}, headers=HEADERS)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one[0] for one in asked(claude_app)] == ["allow"]
