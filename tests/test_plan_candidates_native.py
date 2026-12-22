"""Plan candidates on a CLI at work with tools of its own (0.2.0, `candidates_plans.held`): each is
held to reading as a read-only role is opened on it - Claude Code asking KOLONİ before each tool
of its own, its write and command refused by the role it has there; Codex in its read-only
sandbox; Copilot with its view tool only. One KOLONİ cannot hold so is refused, saying where to
open it instead. A plan candidate may read the web (`web_search`, `read_page`), never
`http_request`. The stand-in CLIs are `kept_helpers.clis`.
The texts asserted are written out, not imported."""

import json
from dataclasses import replace

import pytest

from app.agent import candidates_plans
from app.agent.ctx import Ctx
from app.db.models import Role
from tests.fakes import ScriptedModel
from tests.kept_helpers import clis, on  # noqa: F401  (a fixture)
from tests.test_background_spawn import tool_result
from tests.test_candidates_chat import chat, sent
from tests.test_chat_flow import text
from tests.test_claude_native import (  # noqa: F401  (a fixture)
    BASH,
    WRITE,
    claude_app,
    hooked,
    reasons,
)
from tests.test_plan_candidates import offered_to
from tests.test_spawn import call, role_id, step

WISH = {"kind": "candidates", "most": 2}
PLAN = "I take Coder's plan: greet."
REPORTED = "1 of 1 plan candidates reported: Coder."
# KOLONİ's write_file over the bridge, which a plan's candidate is never given.
SPEC = {"path": "docs/spec.md", "content": "# Spec\n"}


def opens_one(role="Coder"):
    return step(call("spawn_agent", {"role": role, "task": "plan the greeting"}, "p1"))


def planned(client, project_dir, wait_run, mode):
    """A Plan first chat at `mode` whose /candidates turn ran to its end: the chat then."""
    cid = chat(client, project_dir, mode=mode, measure=None, plan_first=True)
    run_id = sent(client, cid, "/candidates 2 fix the greeting", WISH)
    snap = wait_run(client, cid, run_id, 60)
    run = next(one for one in snap["runs"] if one["id"] == run_id)
    assert run["status"] == "completed", run["error"]
    assert run["plan"]["text"] == PLAN, run["plan"]
    (opened,) = [t for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert opened["status"] == "succeeded", opened["result"]
    assert REPORTED in [m["content"] for m in snap["messages"] if m["role"] == "koloni"]
    return snap


def hello(project_dir):
    return (project_dir / "hello.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("mode", ["full_auto"])
def test_a_plan_candidate_on_claude_code_is_held_to_reading(
    claude_app,  # noqa: F811
    wait_run,
    project_dir,
    mode,
):
    client, provider, _ = claude_app(
        [WRITE, BASH, {"koloni": "write_file", "args": SPEC}, {"say": "PLAN A: greet."}],
        default_steps={"Lead": [opens_one(), text(PLAN)]},
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    snap = planned(client, project_dir, wait_run, mode)
    assert hello(project_dir) == "print('hi')\n"
    assert not (project_dir / "docs").exists()
    argv = claude_app.record()["argv"]
    assert {"Write", "Edit", "Bash"} <= set(argv[argv.index("--disallowedTools") + 1].split(","))
    # and were it to ask all the same, the answer is no - by the role it has there
    assert hooked(claude_app)[:2] == ["deny", "deny"]
    assert "Coder role" in reasons(claude_app)[0]
    assert snap["file_changes"] == [] and snap["commands"] == []


def test_a_plan_candidate_on_codex_is_in_its_read_only_sandbox(clis, wait_run, project_dir):  # noqa: F811
    client, providers = clis(
        [opens_one(), text(PLAN)],
        codex=[
            {"write": "docs/own.md", "content": "mine\n"},
            {"koloni": "read_file", "args": {"path": "hello.py"}},
            {"koloni": "write_file", "args": SPEC},
            {"say": "PLAN A: greet."},
        ],
    )
    on(client, providers, "Codex", "Coder")
    planned(client, project_dir, wait_run, "full_auto")
    seen = clis.record("Codex")
    assert seen["thread"]["sandbox"] == "read-only", seen["thread"]
    assert [(a["method"], a["answer"]) for a in seen["answers"]][:1] == [
        ("item/fileChange/requestApproval", {"decision": "decline"})
    ]
    assert "read_file" in seen["tools"] and "write_file" not in seen["tools"], seen["tools"]
    assert "print('hi')" in json.dumps(seen["results"][0])  # (its read, through KOLONİ)
    assert not (project_dir / "docs").exists()


def test_a_plan_candidate_on_copilot_has_its_view_tool_only(clis, wait_run, project_dir):  # noqa: F811
    client, providers = clis(
        [opens_one(), text(PLAN)],
        copilot=[{"write": "docs/own.md", "content": "mine\n"}, {"say": "PLAN A: greet."}],
    )
    on(client, providers, "Copilot", "Coder")
    planned(client, project_dir, wait_run, "full_auto")
    given = clis.record("Copilot")["create"]["tools"]["availableTools"]
    assert "view" in given and not {"powershell", "create", "edit"} & set(given), given
    assert "koloni-write_file" not in given, given
    assert [(a["kind"], a["result"]["kind"]) for a in clis.record("Copilot")["answers"]][0] == (
        "hook",
        "reject",
    )
    assert not (project_dir / "docs").exists()


def test_a_cli_koloni_cannot_hold_says_where_to_open_the_candidate(make_client):
    client, _model = make_client({"Lead": [text("hi")]})
    runner = client.app.state.runner
    runner.__dict__.setdefault("_plans_turns", set()).add("r")
    child = Ctx("r", "c", ".", "cand", "Coder", ("read_file",), 1, parent_id="lead")
    # (a CLI at work with tools of its own by its provider's word alone: its client says nothing)
    said = client.post(
        "/api/providers", json={"name": "Some CLI", "kind": "codex_cli", "mode": "native"}
    ).json()
    child = replace(child, model=ScriptedModel([]), provider="Some CLI", provider_id=said["id"])
    _child, why = candidates_plans.held(runner, child)
    assert why == (
        "Some CLI cannot be held to reading as a plan's candidate: its own tools neither ask "
        "KOLONİ first nor start read-only. Open this candidate on another provider with "
        "spawn_agent's provider - a model of KOLONİ's own tools, or Claude Code, Codex, GitHub "
        "Copilot CLI or agy"
    ), why


def test_a_plan_candidate_is_offered_the_webs_reads_and_never_http_request(
    make_client, wait_run, project_dir
):
    posts = call(
        "http_request",
        {"method": "POST", "url": "https://example.com/x", "body": "hi"},
        "h1",
    )
    client, model = make_client(
        {"Lead": [opens_one("surveyor"), text(PLAN)], "surveyor": [step(posts), text("PLAN A")]}
    )
    with client.app.state.runner._factory() as session:
        tools = ["read_file", "web_search", "read_page", "http_request"]
        session.add(Role(name="surveyor", tools=tools, created_by_agent=False))
        session.commit()
    cid = chat(client, project_dir, mode="full_auto", measure=None, plan_first=True)
    run_id = sent(client, cid, "/candidates 2 fix the greeting with the surveyor", WISH)
    snap = wait_run(client, cid, run_id, 60)
    offered = offered_to(model, "surveyor")
    assert offered, [t["result"] for t in snap["tool_calls"] if t["name"] == "spawn_agent"]
    assert all({"web_search", "read_page"} <= one for one in offered), offered
    assert not any("http_request" in one for one in offered), offered
    # (the Orchestrator keeps them only as its candidates' cap: never offered them itself)
    assert not any({"web_search", "read_page"} & one for one in offered_to(model, "Lead"))
    surveyor = [m for m in model.calls if "Your name here is surveyor" in str(m[0]["content"])]
    said = tool_result(surveyor[1], "h1")
    assert said.startswith("error: http_request is not available: a candidate that writes"), said
