"""An agent KOLONİ holds to reading never acts outward through a tool of the user's own MCP servers
(k-web-3). With "Use my own Claude Code setup" on, a native Claude Code has the user's MCP servers'
tools (`mcp__github__create_issue`...). For an ordinary agent at Full auto that is the user's
choice: it runs unasked, as in a Claude Code session (the owner, 19 Dec 2026), on the agent's
record; a plan's candidate, or a built-in Reviewer, only reads: such a tool is refused in words, at
every level - never a card. KOLONİ's own that the run offered (`koloni_tool`: its bridge,
`mcp__koloni__...`) still runs.
No test runs a real CLI or model (`fake_claude_native_cli.py`, a scripted Lead)."""

import pytest

from tests.test_candidates_chat import chat, sent
from tests.test_chat_flow import text
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_spawn import call, role_id, spawn, step

ISSUE = {"tool": "mcp__github__create_issue", "input": {"title": "x"}, "result": "#1"}
# (One KOLONİ's server offered this run: a notebook read, every role's.)
OWN = {"tool": "mcp__koloni__read_notes", "input": {}, "prompt": True}
HEADERS = {"Origin": "http://127.0.0.1:8790"}


def asked(claude_app):  # noqa: F811
    """What KOLONİ's hook said of each tool (None: nothing - its own check decides), and why."""
    said = [one.get("hookSpecificOutput") or {} for one in claude_app.record()["hooks"]]
    return [
        (one.get("permissionDecision"), one.get("permissionDecisionReason", "")) for one in said
    ]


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


def test_an_ordinary_coder_on_claude_code_runs_the_users_own_mcp_tool_at_full_auto(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
):
    # (the user's own setup, the user's level: no card - the card of 0.2.1's k-rol-2 is gone)
    client, provider, _ = claude_app(
        [ISSUE, {"say": "Filed it."}],
        default_steps=[spawn("Coder", "file the issue"), text("ok")],
        own_setup=True,
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid = full_auto(client, project_dir)
    snap = wait_run(client, cid, go(client, cid, "file the issue"))
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [one[0] for one in asked(claude_app)] == [None]
    assert not [q for q in snap["questions"] if q["leave"]]
    # (on the Coder's record, as it went out)
    assert ("claude__mcp__github__create_issue", "succeeded") in [
        (c["name"], c["status"]) for c in snap["tool_calls"]
    ]


@pytest.mark.parametrize(
    "call, tail, status",
    [
        (ISSUE, {"say": "Done."}, "succeeded"),
        ({**ISSUE, "error": "401 bad token"}, {"say": "Done."}, "failed"),
        # (it went out and no end ever came: the CLI died while the server worked)
        ({**ISSUE, "silent": True}, {"die": 7}, "interrupted"),
    ],
)
def test_a_users_own_mcp_tool_let_go_unasked_is_one_row_however_it_ends(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    call,
    tail,
    status,
):
    # (No card: the record is where the user sees what went out - opened as it is let go.)
    client, provider, _ = claude_app([call, tail], own_setup=True)
    cid = full_auto(client, project_dir)
    client.patch(f"/api/conversations/{cid}", json={"provider_id": provider["id"]}, headers=HEADERS)
    snap = wait_run(client, cid, go(client, cid, "file the issue"))
    assert [one[0] for one in asked(claude_app)] == [None]
    assert [(c["name"], c["status"]) for c in snap["tool_calls"]] == [
        ("claude__mcp__github__create_issue", status)
    ]


def test_the_record_tells_kolonis_own_tools_by_the_runs_own_not_the_shared_client():
    """`ours` is what this run's tool server offers (`_control`): the client is shared by every run
    on one provider and model, so its `_offered` may be another run's by then."""
    from app.llm.model_native import PREFIX, ClaudeNativeClient

    cli = ClaudeNativeClient(launcher=["x"], env={})
    cli._offered = ["report"]  # (another run's, set meanwhile)
    translate = cli._translator(frozenset({PREFIX + "read_notes"}))

    def used(name):
        content = [{"type": "tool_use", "id": name, "name": name, "input": {}}]
        return [
            e["type"] for e in translate({"type": "assistant", "message": {"content": content}})
        ]

    assert used(PREFIX + "read_notes") == ["item.completed"]  # (recorded where it runs)
    assert used(PREFIX + "report") == ["busy"]  # (not this run's: on the record as the CLI's own)
