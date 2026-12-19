"""B-301's acceptance set: a role that may not both write and run works on every CLI.

The user (R94): "bunun düzeltilmesi lazım … her model yapabilmeli bunu". A role short of the write
and command tools (Hive keeper, Spec writer, Reviewer; and, on Codex, a Tester) is started
read-only on the CLI's own side: Codex in its read-only sandbox, Copilot with its view tool only,
agy reading. Its own writes are refused; it writes only with KOLONİ's write_file over the bridge,
which lands where KOLONİ decides. (Until 0.2.1 a recipe's step had a boundary of its own - agy
reading was none - and a ladder passed over a provider a step could not run on: both went with
recipes.)
"""

import asyncio
import json
import sys
from itertools import pairwise
from pathlib import Path

import pytest

from app.config import load_settings
from app.main import create_app
from tests.fakes import ScriptedModel
from tests.kept_helpers import OWN
from tests.kept_helpers_b import by_call
from tests.keyed import TestClient
from tests.test_chat_flow import text
from tests.test_copilot_agent import HEADLESS, SERVER
from tests.test_parallel import until
from tests.test_spawn import begin, reads_only, role_id, spawn

HERE = Path(__file__).parent
CODEX = [sys.executable, str(HERE / "fake_codex_app_server.py")]
AGY = [sys.executable, str(HERE / "fake_agy_cli.py")]
SPEC = "# Spec\n\n- It greets.\n"
# Each CLI tries its own write first, then KOLONİ's read_file and write_file over the bridge.
# (Codex has no shell here: a command of its own would end the turn - its own test below.)
OWN_THEN_KOLONI = {
    "Codex": [
        {"write": "docs/own.md", "content": "mine\n"},
        {"koloni": "read_file", "args": {"path": "hello.py"}},
        {"koloni": "write_file", "args": {"path": "docs/spec.md", "content": SPEC}},
        {"say": "Wrote docs/spec.md."},
    ],
    "Copilot": [
        {"write": "docs/own.md", "content": "mine\n"},
        {"koloni": "write_file", "args": {"path": "docs/spec.md", "content": SPEC}},
        {"say": "Wrote docs/spec.md."},
    ],
}


@pytest.fixture
def clis(settings_env, tmp_path):
    """An app whose Lead is scripted and that has the stand-in Codex, Copilot and agy (reading),
    each with a plan of its own; `make.record(name)` reads what that CLI wrote down."""
    from app.llm.model_agy import AgyClient
    from app.llm.model_native import CodexNativeClient, CopilotNativeClient

    opened, plans = [], {}

    def plan(name, script, **more):
        record, told = tmp_path / f"{name}-record.json", tmp_path / f"{name}-plan.json"
        told.write_text(
            json.dumps({"record": str(record), "script": script, **more}), encoding="utf-8"
        )
        plans[name] = record
        return str(told)

    def make(lead, codex=(), copilot=(), agy=(), fast=()):
        clients = {
            "Codex": CodexNativeClient(
                launcher=CODEX, timeout=30, env={"FAKE_CLI_PLAN": plan("Codex", list(codex))}
            ),
            "Copilot": CopilotNativeClient(
                None,
                "qwen-local",
                timeout=30,
                launcher=HEADLESS,
                env={"FAKE_CLI_PLAN": plan("Copilot", list(copilot))},
                base_url=SERVER["base_url"],
                api_key=SERVER["api_key"],
                options=SERVER["options"],
            ),
            "agy": AgyClient(
                None,
                "gemini-asked",
                timeout=30,
                launcher=AGY,
                env={"FAKE_AGY_PLAN": plan("agy", list(agy))},
            ),
            "Fast": ScriptedModel(list(fast), model_id="quick"),
        }
        app = create_app(
            load_settings(settings_env), model=ScriptedModel(lead, model_id="big"), clients=clients
        )
        client = TestClient(app, base_url="http://127.0.0.1:8790")
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = OWN["Origin"]  # (Copilot's model server is the page's)
        made_ = {}
        for body in (
            {"name": "Codex", "kind": "codex_cli", "mode": "native"},
            {"name": "Copilot", "kind": "copilot_cli", "mode": "native", **SERVER},
            {"name": "agy", "kind": "agy_cli", "mode": "reads", "default_model": "gemini-asked"},
            {
                "name": "Fast",
                "kind": "openai_compat",
                "base_url": "http://127.0.0.1:9/v1",
                "default_model": "quick",
            },
        ):
            answer_ = client.post("/api/providers", json=body)
            assert answer_.status_code == 201, answer_.text
            made_[body["name"]] = answer_.json()
        return client, made_

    make.record = lambda name: json.loads(plans[name].read_text(encoding="utf-8"))
    make.plan = plan  # (a CLI's plan again, before its run)
    yield make
    for client in opened:
        client.__exit__(None, None, None)


def on(client, providers, provider, *roles):
    for role in roles:
        assert (
            client.patch(
                f"/api/roles/{role_id(client, role)}",
                json={"provider_id": providers[provider]["id"]},
            ).status_code
            == 200
        )


LEAD = [
    spawn("Hive keeper", "plan the greeting work", "p0"),
    spawn("Spec writer", "write docs/spec.md", "s0"),
    text("done"),
]


def spec_written(client, project_dir, wait_run):
    """The Orchestrator opens a Hive keeper and a Spec writer - no git here, so they work in the
    project itself and the spec is there as it is written (0.2.0). Their spawn results. (Until
    0.2.1 a team's lead ran them as a recipe's steps.)"""
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=60)
    assert (project_dir / "docs" / "spec.md").read_bytes() == SPEC.encode()
    assert not (project_dir / "docs" / "own.md").exists()  # its own write never happened
    return by_call(snap), snap


# --- only Codex ------------------------------------------------------------------------------


def test_only_codex_runs_read_only_roles_writing_through_koloni(clis, wait_run, project_dir):
    client, providers = clis(LEAD, codex=OWN_THEN_KOLONI["Codex"])
    on(client, providers, "Codex", "Hive keeper", "Spec writer")
    calls, snap = spec_written(client, project_dir, wait_run)
    assert [status for status, _said in calls] == ["succeeded", "succeeded"], calls
    seen = clis.record("Codex")  # (the Spec writer's, the last run)
    assert seen["thread"]["sandbox"] == "read-only" and "sandboxPolicy" not in seen["turn"]
    assert set(pairwise(seen["argv"])) >= NO_SHELL  # no shell of its own at all
    # its own patch declined; KOLONİ's read and write tools over the bridge instead
    assert [(a["method"], a["answer"]) for a in seen["answers"]][:1] == [
        ("item/fileChange/requestApproval", {"decision": "decline"})
    ]
    assert {"read_file", "list_dir", "search", "write_file"} <= set(seen["tools"])
    assert "print('hi')" in json.dumps(seen["results"][0])  # its read_file, through KOLONİ
    # told before it starts, after the rules that speak of its own tools: read with KOLONİ's
    told = seen["stdin"][: seen["stdin"].index("\n\n{")]
    assert "started you read-only" in told and "list_dir and search" in told
    assert snap["file_changes"] and all(c["origin"] != "cli" for c in snap["file_changes"])


NO_SHELL = {("-c", "features.shell_tool=false"), ("-c", "features.unified_exec=false")}


def test_a_codex_reviewers_own_command_ends_its_turn_even_one_it_runs_unasked(
    clis, wait_run, project_dir
):
    # A command its own allow rules cover runs unasked at "untrusted" (its known-safe ones did,
    # once), and the read-only sandbox keeps writes, not reads: with no shell that cannot come;
    # if it comes all the same, the run stops.
    client, providers = clis(
        [spawn("Reviewer", "review it", "r0"), text("done")],
        codex=[{"run": "type .env", "unasked": True, "output": "TOKEN=x"}, {"say": "read it"}],
    )
    on(client, providers, "Codex", "Reviewer")
    reads = {"tools": reads_only(client)}  # (Run commands unticked: a role with no shell)
    assert client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json=reads).is_success
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "failed" and "started without its shell" in said
    assert set(pairwise(clis.record("Codex")["argv"])) >= NO_SHELL


def test_a_codex_reviewer_with_its_run_commands_tile_has_its_shell_read_only_in_the_project(
    clis, wait_run, project_dir
):
    # (k-dokum-21: the built-in Reviewer's tile, ticked as it comes - its shell, in the read-only
    # sandbox, started in the project; a read Codex's own rules allow runs unasked, as for an
    # Orchestrator on Codex)
    client, providers = clis(
        [spawn("Reviewer", "review it", "r0"), text("done")],
        codex=[{"run": "type .env", "unasked": True, "output": "TOKEN=x"}, {"say": "read it"}],
    )
    on(client, providers, "Codex", "Reviewer")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    seen = clis.record("Codex")
    assert status == "succeeded" and "read it" in said, said
    assert seen["thread"]["sandbox"] == "read-only"
    assert not set(pairwise(seen["argv"])) & NO_SHELL
    assert Path(seen["thread"]["cwd"]).resolve() == project_dir.resolve()  # (no copy of its own)


@pytest.mark.parametrize("slow", [False, True])
def test_a_codex_reviewers_read_of_a_secret_through_koloni_is_a_card(
    clis, wait_run, project_dir, monkeypatch, slow
):
    """`slow`: the call is written down a while before it starts - a pending row with no start yet
    is no card (the page draws one only once it started, `asksOutside`); a slow Windows runner
    once read that row as the card, with no reason on it."""
    from app.agent import AgentRunner
    from app.workspace import SECRET_CARD
    from tests.test_secret_read import next_pending

    if slow:
        run = AgentRunner._run_from_cli

        async def held(self, ctx, call_id, request):
            await asyncio.sleep(0.5)  # (written down, not started: the test looks meanwhile)
            return await run(self, ctx, call_id, request)

        monkeypatch.setattr(AgentRunner, "_run_from_cli", held)
    (project_dir / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    client, providers = clis(
        [spawn("Reviewer", "review it", "r0"), text("done")],
        codex=[{"koloni": "read_file", "args": {"path": ".env"}}, {"say": "read it"}],
    )
    on(client, providers, "Codex", "Reviewer")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    card = next_pending(client, cid, set())
    assert card["name"] == "read_file" and card["why_asked"] == SECRET_CARD, card
    assert client.post(f"/api/tool-calls/{card['id']}/reject").status_code == 200
    wait_run(client, cid, run_id)
    assert "TOKEN=x" not in json.dumps(clis.record("Codex")["results"])


def test_a_codex_that_answers_read_only_with_a_writable_sandbox_is_stopped(
    clis, wait_run, project_dir
):
    client, providers = clis(
        [spawn("Reviewer", "review it", "r0"), text("done")], codex=[{"say": "never"}]
    )
    on(client, providers, "Codex", "Reviewer")
    clis.plan("Codex", [{"say": "never"}], handshake="writable")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "failed" and '"workspaceWrite", not read-only' in said


def test_a_codex_tester_runs_its_command_in_the_read_only_sandbox_through_kolonis_approval(
    clis, wait_run, project_dir
):
    client, providers = clis(
        [spawn("Tester", "run the tests", "t0"), text("done")],
        # (a line that deletes: its card waits at Full auto - a plain test line runs unasked)
        codex=[{"run": "rm -rf build", "output": "1 passed"}, {"say": "1 passed"}],
    )
    on(client, providers, "Codex", "Tester")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    snap = until(
        client, cid, lambda s: any(c["status"] == "proposed" for c in s["commands"]), timeout=30
    )
    # its command is a card, as such a command of any role that runs them is
    (card,) = [c for c in snap["commands"] if c["status"] == "proposed"]
    assert client.post(f"/api/commands/{card['id']}/approve", json={}).status_code == 200
    snap = wait_run(client, cid, run_id)
    assert [status for status, _said in by_call(snap)] == ["succeeded"]
    seen = clis.record("Codex")
    assert seen["thread"]["sandbox"] == "read-only"
    assert not NO_SHELL & set(pairwise(seen["argv"]))  # its shell, read-only
    assert [(a["method"], a["answer"]) for a in seen["answers"]] == [
        ("item/commandExecution/requestApproval", {"decision": "accept"})
    ]


def test_a_codex_coder_still_works_in_its_writable_sandbox(clis, wait_run, project_dir):
    client, providers = clis(
        [spawn("Coder", "fix it", "c0"), text("done")], codex=[{"say": "nothing to fix"}]
    )
    on(client, providers, "Codex", "Coder")
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    wait_run(client, cid, run_id)
    seen = clis.record("Codex")
    assert seen["thread"]["sandbox"] == "workspace-write"
    assert "started you read-only" not in seen["stdin"]


# --- only Copilot ----------------------------------------------------------------------------


def test_only_copilot_runs_read_only_roles_with_its_view_tool_only(clis, wait_run, project_dir):
    client, providers = clis(LEAD, copilot=OWN_THEN_KOLONI["Copilot"])
    on(client, providers, "Copilot", "Hive keeper", "Spec writer")
    calls, _snap = spec_written(client, project_dir, wait_run)
    assert [status for status, _said in calls] == ["succeeded", "succeeded"], calls
    seen = clis.record("Copilot")
    given = seen["create"]["availableTools"]
    assert "view" in given and not {"powershell", "create", "edit"} & set(given)
    assert "koloni-write_file" in given and "koloni-read_file" in given
    # its own write, asked all the same, is refused (KOLONİ's answer)
    assert [(a["kind"], a["result"]["kind"]) for a in seen["answers"]][0] == ("write", "reject")


# --- only agy ----------------------------------------------------------------------------------


def test_agy_reading_runs_read_only_roles_writing_the_spec_through_koloni(
    clis, wait_run, project_dir
):
    # B-310: KOLONİ's bridge in agy's home, so a Spec writer reading only writes its document
    # with KOLONİ's write_file.
    client, providers = clis(
        LEAD,
        agy=[
            {
                "tool": "run_command",
                "asks": True,
                "parameters": {"CommandLine": "echo x > a.txt"},
                "touches": {"a.txt": "x"},
            },
            {
                "tool": "write_to_file",
                "asks": True,
                "parameters": {"TargetFile": "docs/own.md", "CodeContent": "mine\n"},
                "touches": {"docs/own.md": "mine\n"},
            },
            {"koloni": "write_file", "args": {"path": "docs/spec.md", "content": SPEC}},
            {"say": "Wrote docs/spec.md."},
        ],
    )
    on(client, providers, "agy", "Hive keeper", "Spec writer")
    calls, snap = spec_written(client, project_dir, wait_run)
    assert [status for status, _said in calls] == ["succeeded", "succeeded"], calls
    seen = clis.record("agy")  # (the Spec writer's, the last run)
    # started reading - without leave to write or run - its own command and write refused by
    # agy itself; KOLONİ's write_file allowed by name, and told to write with it
    assert "--dangerously-skip-permissions" not in seen["argv"]
    assert "write_file" in seen["tools"] and "mcp(koloni/write_file)" in seen["allowed"]
    assert "started you read-only" in json.loads(seen["stdin"])["message"]["content"]
    assert not (project_dir / "a.txt").exists()
    refused = [t for t in snap["tool_calls"] if t["name"].endswith("run_command")]
    assert refused and all(t["status"] in ("denied", "failed") for t in refused), refused
    assert snap["file_changes"] and all(c["origin"] != "cli" for c in snap["file_changes"])


PO_TOOLS = {
    "read_file",
    "list_dir",
    "search",
    "ask_user",
    "message_agent",
    "read_backlog",
    "add_task",
    "change_task",
    "assess_task",
    "post_note",
    "read_notes",
    "remember",
    "recall",
}


def test_a_hive_keeper_on_agy_reads_the_backlog_through_kolonis_bridge(clis, wait_run, project_dir):
    # B-315 (R106): without it, it searched the files for the To-do list for 17 minutes.
    client, providers = clis(
        [spawn("Hive keeper", "plan the work", "p0"), text("done")],
        agy=[{"koloni": "read_backlog", "args": {}}, {"say": "The list is empty."}],
    )
    on(client, providers, "agy", "Hive keeper")
    cid, run_id = begin(client, project_dir, spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "succeeded", said
    seen = clis.record("agy")
    # every tool of its role, through the bridge, each allowed by its own rule
    assert set(seen["tools"]) >= PO_TOOLS, set(seen["tools"])
    assert seen["allowed"] == sorted(f"mcp(koloni/{tool})" for tool in seen["tools"])
    assert not seen["results"][0]["isError"], seen["results"]
    assert ("read_backlog", "succeeded") in [(t["name"], t["status"]) for t in snap["tool_calls"]]


def test_a_hive_keeper_on_an_agy_whose_bridge_never_comes_is_not_left_to_wander(
    clis, wait_run, project_dir, monkeypatch
):
    import app.llm.model_agy

    monkeypatch.setattr(app.llm.model_agy, "BRIDGE_SECONDS", 0.5)
    client, providers = clis(
        [spawn("Hive keeper", "plan the work", "p0"), text("done")],
        agy=[{"say": "never told its task"}],
    )
    clis.plan("agy", [{"say": "never told its task"}], no_bridge=True)
    on(client, providers, "agy", "Hive keeper")
    cid, run_id = begin(client, project_dir, spawn_approval="never")
    snap = wait_run(client, cid, run_id)
    ((status, said),) = by_call(snap)
    assert status == "failed" and "needs KOLONİ's own tools (add_task, assess_task" in said, said
    assert "agy did not start KOLONİ's bridge" in said
    assert clis.record("agy")["stdin"] in (None, "")  # never given its task


# --- B-314: where a read-only role runs when sub-agents may use only Copilot ------------------


def only_copilot(client, providers, used):
    """Copilot the one provider for agents: its strong model balanced, its quick one fast, a step
    down from 80% of its plan, and its plan last read `used`% as `of_copilot` names it."""
    from datetime import UTC, datetime

    from app.db.models import LimitReading, Provider
    from app.llm.limits import account

    copilot = providers["Copilot"]["id"]
    assert (
        client.patch(
            f"/api/providers/{copilot}",
            json={
                "for_agents": True,
                "step_down_at": 80,
                "models": [
                    {"name": "qwen-big", "tier": "balanced"},
                    {"name": "qwen-local", "tier": "fast"},
                ],
            },
        ).status_code
        == 200
    )
    with client.app.state.session_factory() as session:
        session.merge(
            LimitReading(
                account=json.dumps(account(session.get_one(Provider, copilot))),
                read_at=datetime.now(UTC),
                reading={
                    "source": None,
                    "plan": None,
                    "credits": None,
                    "windows": [
                        {
                            "name": "premium requests",
                            "minutes": None,
                            "used_percent": used,
                            "resets_at": None,
                            "stale": False,
                        }
                    ],
                },
            )
        )
        session.commit()


def test_a_read_only_role_on_a_copilot_past_its_share_says_its_model_and_why(
    clis, wait_run, project_dir
):
    client, providers = clis(
        [spawn("Reviewer", "review hello.py", "r0"), text("done")], copilot=[{"say": "Looks fine."}]
    )
    only_copilot(client, providers, 92)
    reads = {"tools": reads_only(client)}  # (Run commands unticked: started read-only)
    assert client.patch(f"/api/roles/{role_id(client, 'Reviewer')}", json=reads).is_success
    cid, run_id = begin(client, project_dir, spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=60)
    reviewer = next(a for a in snap["agents"] if a["role_name"] == "Reviewer")
    # (its model as the stand-in Copilot names it; the tier is the one it was picked at)
    assert (reviewer["provider_name"], reviewer["tier"]) == ("Copilot", "fast")
    assert reviewer["chosen_why"] == "Copilot's plan 92% used: fast instead of balanced"
    # started read-only (B-301): of its own tools only its view tool, the rest KOLONİ's bridge
    given = clis.record("Copilot")["create"]["availableTools"]
    assert [tool for tool in given if not tool.startswith("koloni-")] == ["view"]
    row = next(
        r
        for r in client.get(f"/api/roles/models?conversation_id={cid}").json()
        if r["role"] == "Reviewer"
    )
    assert (row["provider_name"], row["model_id"], row["source"]) == (
        "Copilot",
        "qwen-local",
        "tier",
    )
    assert row["moved"] == "Copilot's plan 92% used: fast instead of balanced"


MADE = "*** Begin Patch\n*** Add File: made.py\n+x\n*** End Patch"


def test_a_tester_tier_lands_on_a_native_copilot_whose_write_is_refused_and_harmful_command_asked(
    clis, wait_run, project_dir
):
    # A Tester runs commands, which Copilot has no read-only sandbox for: it works with its own
    # tools, each asked through KOLONİ's hook (protocol 4), as a Claude Code one's is - its write
    # refused by its role, its harmful command a card (a plain one runs unasked at Full auto).
    client, providers = clis([spawn("Tester", "test hello.py", "t0"), text("done")])
    steps = [{"patch": MADE}, {"shell": "rm -rf build"}, {"say": "ok"}]
    clis.plan("Copilot", steps, protocol=4, version="1.0.114")
    only_copilot(client, providers, 10)
    cid, run_id = begin(client, project_dir, "full_auto", spawn_approval="never")
    asked = until(
        client,
        cid,
        lambda s: (
            s["runs"][0]["status"] == "waiting_approval"
            and [c for c in s["commands"] if c["status"] == "proposed"]
        ),
        timeout=30,
    )
    assert [(c["command"], c["origin"]) for c in asked["commands"]] == [("rm -rf build", "cli")]
    tester = next(a for a in asked["agents"] if a["role_name"] == "Tester")
    assert (tester["provider_name"], tester["provider_mode"]) == ("Copilot", "native"), tester
    assert client.post(f"/api/commands/{asked['commands'][0]['id']}/reject").status_code == 200
    wait_run(client, cid, run_id, timeout=60)
    said = [(a["kind"], a["result"]["kind"]) for a in clis.record("Copilot")["answers"]]
    assert said == [("hook", "reject"), ("hook", "reject")]
    assert not list(project_dir.parent.rglob("made.py"))


def test_at_full_auto_a_tester_on_a_protocol_3_copilot_works_as_its_session(
    clis, wait_run, project_dir
):
    # (Protocol 3 runs some tools of its own unasked: a role that may not write them all, as the
    # tier held it before, gets KOLONİ's session - `cli_surface._copilot`.)
    client, providers = clis([spawn("Tester", "test hello.py", "t0"), text("done")])
    clis.plan("Copilot", [{"say": "ok"}], version="1.0.105")
    only_copilot(client, providers, 10)
    cid, run_id = begin(client, project_dir, "full_auto", spawn_approval="never")
    snap = wait_run(client, cid, run_id, timeout=60)
    tester = next(a for a in snap["agents"] if a["role_name"] == "Tester")
    assert (tester["provider_name"], tester["status"]) == ("Copilot", "completed"), tester
    assert "--headless" not in clis.record("Copilot")["argv"]
