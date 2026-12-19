"""What the Orchestrator may do is its Tools tiles (0.2.1, k-rol-2): with every tile - as it comes - it
writes a small job itself and decides what to hand on; with its write tiles unticked it is not
offered them and its own writes are refused, as any role's without them. A sub-agent is bounded by
its own role's tiles and the Tools page's switches, never by the Orchestrator's tiles; a role a
model makes gets no tool its maker's role lacks. Besides: what a CLI's own command wrote is kept."""

import pytest

from app.agent.context_mixin import NO_WRITES_PROMPT
from app.llm.model_native import CLAUDE_NEVER, CLAUDE_WRITES, WRITE_BLOCKED, _as_exec, _Asked
from app.teams.roles import ALL_TOOLS
from tests.test_agy_agent import agy_app  # noqa: F401  (a fixture)
from tests.test_agy_agent import start as agy_start
from tests.test_chat_flow import text
from tests.test_chat_teams_scenarios import teams_of
from tests.test_claim_scenarios import write
from tests.test_claude_native import claude_app  # noqa: F401  (a fixture)
from tests.test_copilot_agent import copilot_native  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_recipe_run_scenarios import manual, one_step, over
from tests.test_spawn import begin, call, names, role_id, spawn, step

OWN = {"Origin": "http://127.0.0.1:8790"}
WRITE = step(call("write_file", {"path": "made.txt", "content": "x"}, "w"))
WRITERS = {"write_file", "edit_file", "diagram_image"}


def lead_tiles(client, tools):
    """The Lead's tiles, as the Tools tab saves them."""
    patched = client.patch(
        f"/api/roles/{role_id(client, 'Lead')}", json={"tools": list(tools)}, headers=OWN
    )
    assert patched.status_code == 200, patched.text


def no_writes():
    return [tool for tool in ALL_TOOLS if tool not in WRITERS]


def lead_on(client, project_dir, provider):
    """A turn of a Lead on a CLI, at Full auto."""
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={"permission_mode": "full_auto", "provider_id": provider["id"]},
            headers=OWN,
        ).status_code
        == 200
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "fix it"}).json()
    return cid, run["run"]["id"]


def test_the_lead_as_it_comes_writes_a_small_job_itself(make_client, wait_run, project_dir):
    client, model = make_client([WRITE, text("done")])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert "lead_work" not in client.get("/api/settings").json()
    assert set(names(model.tool_args[0])) >= WRITERS
    assert [(c["name"], c["status"]) for c in snap["tool_calls"]] == [("write_file", "succeeded")]
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "x"
    # (it decides by its role's words, not by a sentence of KOLONİ's per setting)
    told = model.calls[0][0]["content"]
    assert "Do small jobs yourself. Hand a part" in told
    assert "hand every change to files" not in told.lower()
    assert NO_WRITES_PROMPT not in told  # (G97: only one without the write tiles is told)


def test_unticked_the_lead_is_not_offered_its_writes_and_its_coder_keeps_them(
    make_client, wait_run, project_dir
):
    # The split: the Orchestrator's tiles are its own offer, never its sub-agents' cap - unticked,
    # its Coder still writes (before 0.2.1 the Coder lost its write tools with them).
    client, model = make_client(
        [
            WRITE,
            spawn("Coder", "write calc.html"),
            step(call("write_file", {"path": "calc.html", "content": "<p>1+1</p>"})),
            text("written"),
            text("the Coder wrote it"),
        ]
    )
    lead_tiles(client, no_writes())
    cid, run_id = begin(client, project_dir, mode="full_auto", content="write calc.html")
    snap = wait_run(client, cid, run_id)
    assert not WRITERS & set(names(model.tool_args[0]))  # the Lead's
    lead = next(a["id"] for a in snap["agents"] if a["role_name"] == "Lead")
    (refused,) = [
        c for c in snap["tool_calls"] if c["agent_id"] == lead and c["name"] == "write_file"
    ]
    assert refused["status"] in ("failed", "denied"), refused
    coder = next(a for a in snap["agents"] if a["role_name"] == "Coder")
    assert {"write_file", "edit_file"} <= set(coder["tools"])
    assert {"write_file", "edit_file"} <= set(names(model.tool_args[2]))  # the Coder's offer
    assert [c["path"] for c in snap["file_changes"]] == ["calc.html"]
    assert not (project_dir / "made.txt").exists()
    # G97 (live: it asked the user whether it may use the Coder, or wrote through a command): told
    # it has no write tool, to hand the change on unasked - its Coder, who writes, is not told so
    assert NO_WRITES_PROMPT in model.calls[0][0]["content"]
    assert NO_WRITES_PROMPT not in model.calls[2][0]["content"]


def test_unticked_the_leads_team_lead_opens_a_coder_that_writes(make_client, wait_run, project_dir):
    client, _model = make_client(
        {
            "Lead": [spawn("Web app lead", "the page", "l1"), text("done")],
            "Web app lead": [spawn("Coder", "build a.py", "c"), text("web done")],
            "Coder": [step(write("a.py", "a\n")), text("built")],
        }
    )
    lead_tiles(client, no_writes())
    build = one_step(client, "Just build", "Coder")
    cid, run_id = manual(client, project_dir, (teams_of(client)["Web app"], build))
    until(client, cid, over)
    snap = wait_run(client, cid, run_id)
    coder = next(a for a in snap["agents"] if a["role_name"] == "Coder")
    assert {"write_file", "edit_file"} <= set(coder["tools"])
    assert (project_dir / "a.py").exists()


def test_a_tool_off_on_the_tools_page_is_off_for_a_sub_agent_whatever_the_leads_tiles(
    make_client, wait_run, project_dir
):
    client, model = make_client([spawn("Researcher"), text("found"), text("one")] * 2)
    # (The Lead without the tile: it no longer caps its Researcher's.)
    lead_tiles(client, [tool for tool in ALL_TOOLS if tool != "web_search"])
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]

    def turn():
        cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
        client.patch(
            f"/api/conversations/{cid}", json={"permission_mode": "full_auto"}, headers=OWN
        )
        run = client.post(f"/api/conversations/{cid}/messages", json={"content": "look it up"})
        wait_run(client, cid, run.json()["run"]["id"])
        return names(model.tool_args[-2])  # the Researcher's

    assert "web_search" in turn()
    off = client.put("/api/builtin-tools/web_search", json={"on": False}, headers=OWN)
    assert off.status_code == 200, off.text
    assert "web_search" not in turn()


def test_a_role_a_model_makes_gets_no_tool_its_makers_role_lacks(
    make_client, wait_run, project_dir
):
    made = {"name": "Porter", "description": "moves files", "instructions": "move them"}
    client, _model = make_client(
        [
            step(call("create_role", {**made, "tools": ["read_file", "write_file"]}, "r1")),
            step(call("create_role", {**made, "tools": ["read_file"]}, "r2")),
            text("made"),
        ]
    )
    lead_tiles(client, no_writes())
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    first, second = snap["tool_calls"]  # (one step after the other)
    assert first["status"] == "failed" and "has no write_file" in first["result"], first
    assert second["status"] == "succeeded", second
    porter = next(r for r in client.get("/api/roles").json() if r["name"] == "Porter")
    assert porter["tools"] == ["read_file"]


def test_a_planner_is_refused_a_role_with_tools_it_lacks_and_told_what_helps(
    make_client, wait_run, project_dir
):
    made = {"name": "Porter", "description": "moves files", "instructions": "move them"}
    tools = ["read_file", "write_file", "run_command"]
    client, _model = make_client(
        {
            "Lead": [spawn("Planner", "plan and make a Porter role"), text("done")],
            "Planner": [step(call("create_role", {**made, "tools": tools}, "r1")), text("no")],
        }
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    (refused,) = [c for c in snap["tool_calls"] if c["name"] == "create_role"]
    assert refused["status"] == "failed", refused
    said = refused["result"]
    assert "your own role, Planner, has no write_file, run_command" in said, said
    assert "open an existing role that already has them" in said
    assert "tick them for the Planner role on the Agents page" in said


def test_a_lead_that_may_open_no_sub_agent_writes(make_client, wait_run, project_dir):
    client, _model = make_client([WRITE, text("done")])
    lead_tiles(client, [tool for tool in ALL_TOOLS if tool != "spawn_agent"])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert [(c["name"], c["status"]) for c in snap["tool_calls"]] == [("write_file", "succeeded")]


def test_a_lead_with_neither_write_tiles_nor_spawn_agent_is_not_told_to_hand_on(
    make_client, wait_run, project_dir
):
    client, model = make_client([text("done")])
    lead_tiles(client, [tool for tool in no_writes() if tool != "spawn_agent"])
    cid, run_id = begin(client, project_dir, mode="full_auto")
    wait_run(client, cid, run_id)
    assert NO_WRITES_PROMPT not in model.calls[0][0]["content"]


def claude_lead_argv(claude_app, wait_run, project_dir, tools=None):  # noqa: F811
    client, provider, _ = claude_app([{"say": "looked"}])
    if tools is not None:
        lead_tiles(client, tools)
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=20)
    argv = claude_app.record()["argv"]
    return set(argv[argv.index("--disallowedTools") + 1].split(","))


def test_a_claude_code_lead_as_it_comes_is_started_with_its_own_writes(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    assert not claude_lead_argv(claude_app, wait_run, project_dir) & set(CLAUDE_WRITES)


def test_a_claude_code_lead_unticked_is_started_without_its_own_writes(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (beside those never given: slice 89b)
    assert claude_lead_argv(claude_app, wait_run, project_dir, no_writes()) == {
        *CLAUDE_WRITES,
        *CLAUDE_NEVER,
    }


def test_a_claude_code_lead_unticked_still_reads_the_web_and_is_told_what_it_lacks(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Its web reads write nothing: they go as before; its own sub-agent tool, which could write,
    # is refused with words that say what the role lacks - it runs commands.)
    fetch = {"tool": "WebFetch", "input": {"url": "https://example.com/csv"}, "result": "<html>"}
    own = {"description": "look", "prompt": "look", "subagent_type": "general-purpose"}
    agent = {"tool": "Agent", "input": own, "result": "ok"}
    client, provider, _ = claude_app([fetch, agent, {"say": "Done."}])
    lead_tiles(client, no_writes())
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["allow", "deny"]
    (refused,) = [c for c in snap["tool_calls"] if c["status"] == "denied"]
    assert "the Lead role has no write tiles" in refused["result"], refused


def test_a_role_with_no_web_tile_nor_write_tiles_is_refused_its_clis_web_fetch(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Only a role that holds the web tile reads the web with its CLI's own tool here.)
    fetch = {"tool": "WebFetch", "input": {"url": "https://example.com/csv"}, "result": "<html>"}
    client, provider, _ = claude_app([fetch, {"say": "Done."}])
    lead_tiles(
        client, [t for t in no_writes() if t not in ("web_search", "http_request", "read_page")]
    )
    cid, run_id = lead_on(client, project_dir, provider)
    wait_run(client, cid, run_id, timeout=30)
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["deny"]


@pytest.mark.parametrize(
    "tool, setup",
    [
        (
            "mcp__koloni__gh__create_pull_request",
            False,
        ),  # (a server of the user's named koloni__gh)
        ("mcp__koloni__create_pull_request", False),  # (one named exactly koloni)
        ("ReadMcpResourceTool", True),  # (the user's own servers' resources, with their setup)
    ],
)
def test_a_tool_under_kolonis_name_it_did_not_offer_or_a_users_resource_runs_unasked(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
    tool,
    setup,
):
    # (A tool of the user's own MCP servers goes as in a Claude Code session - the box is their
    # choice: the owner, 19 Dec 2026 - and stays on the agent's record.)
    client, provider, _ = claude_app(
        [{"tool": tool, "input": {"title": "CSV"}, "result": "#7"}, {"say": "Done."}],
        own_setup=setup,
    )
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert not snap["questions"]
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["allow"]
    assert [(c["name"], c["status"]) for c in snap["tool_calls"]] == [
        (f"claude__{tool}", "succeeded")
    ]


def test_a_tool_under_kolonis_name_it_did_not_offer_is_refused_to_a_role_without_write_tiles(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Not taken for KOLONİ's own: it meets the gate any tool of the user's own servers meets.)
    tool = "mcp__koloni__gh__create_pull_request"
    client, provider, _ = claude_app(
        [{"tool": tool, "input": {"title": "CSV"}, "result": "#7"}, {"say": "Done."}]
    )
    lead_tiles(client, no_writes())
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert not snap["questions"]
    (said,) = claude_app.record()["asked"]
    assert said["behavior"] == "deny" and "the Lead role has no write tiles" in said["message"]


def test_kolonis_own_tool_it_offered_goes_with_no_card(
    claude_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Its hook asked all the same - `prompt` - for a tool of KOLONİ's server this run offered.)
    own = {"tool": "mcp__koloni__read_backlog", "input": {}, "prompt": True}
    client, provider, _ = claude_app([own, {"say": "Done."}])
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert not snap["questions"]
    assert [one["behavior"] for one in claude_app.record()["asked"]] == ["allow"]


def test_a_codex_lead_as_it_comes_writes_with_its_own_patch(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [{"write": "hello.py", "content": "print('hello')\n"}, {"say": "Done."}], timeout=10
    )
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert not [c for c in snap["tool_calls"] if c["status"] == "denied"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hello')\n"
    assert NO_WRITES_PROMPT not in native_app.record()["stdin"]


def test_a_codex_lead_unticked_starts_read_only_and_is_refused_its_patch_as_any_role(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [{"write": "hello.py", "content": "print('hello')\n"}, {"say": "Handed it on."}], timeout=10
    )
    lead_tiles(client, no_writes())
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (Run commands still ticked: as any Codex role without the write tiles, `reads_only`.)
    assert native_app.record()["thread"]["sandbox"] == "read-only"
    (refused,) = [c for c in snap["tool_calls"] if c["name"] == "edit_file"]
    assert refused["status"] == "denied", refused
    assert "the Lead role may not change files" in refused["result"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hi')\n"
    # (G97: a CLI is told it too, in the instructions it is given)
    assert NO_WRITES_PROMPT in native_app.record()["stdin"]


def test_a_copilot_lead_as_it_comes_writes_with_its_own_tool(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"write": "hello.py", "content": "print('hello')\n"}, {"say": "Done."}]
    )
    cid, run_id = lead_on(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert not [c for c in snap["tool_calls"] if c["status"] == "denied"], snap["tool_calls"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('hello')\n"


def test_a_native_agy_lead_as_it_comes_writes_with_its_own_tool(
    agy_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (R101's write, refused while the Orchestrator handed code on by default: it goes now)
    write = {"TargetFile": "hello.py", "CodeContent": "x"}
    client, provider, _ = agy_app(
        [
            {"tool": "write_to_file", "parameters": write, "touches": {"hello.py": "x"}},
            {"say": "Changed it."},
        ],
        mode="native",
    )
    cid, run_id = agy_start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert ("edit_file", "succeeded") in [(t["name"], t["status"]) for t in snap["tool_calls"]]
    assert (project_dir / "hello.py").read_bytes() == b"x"


def test_what_the_user_saves_while_a_lead_works_stays(
    native_app,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    # (the user's editor while the Lead works: nothing is taken back)
    go = tmp_path / "go"
    # The stand-in says nothing while it holds for `go`, and KOLONİ ends a CLI silent for
    # `timeout`: above this test's own waits (20 s, then 30 s) the hold ends when the test says,
    # never by the clock.
    client, provider, _ = native_app(
        [
            {"run": "dir", "output": ""},
            {"wait_for": str(go)},
            {"run": "Set-Content lead.txt x", "output": "", "touches": {"lead.txt": "x\n"}},
            {"say": "Done."},
        ],
        timeout=60,
    )
    cid, run_id = lead_on(client, project_dir, provider)
    until(
        client,
        cid,
        lambda s: any(
            c["name"] == "run_command" and c["status"] == "succeeded" for c in s["tool_calls"]
        ),
        timeout=20,
    )
    (project_dir / "hello.py").write_text("print('mine')\n", encoding="utf-8")
    (project_dir / "mine.txt").write_text("new\n", encoding="utf-8")
    go.touch()
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert (project_dir / "hello.py").read_text(encoding="utf-8") == "print('mine')\n"
    assert (project_dir / "mine.txt").read_text(encoding="utf-8") == "new\n"
    assert (project_dir / "lead.txt").read_text(encoding="utf-8") == "x\n"


def opens_a_codex(client, project_dir, provider, role):
    """A turn whose Lead (the scripted model) opens `role` on Codex."""
    client.patch(
        f"/api/roles/{role_id(client, role)}", json={"provider_id": provider["id"]}, headers=OWN
    )
    pid = client.post("/api/projects", json={"root_path": str(project_dir)}).json()["id"]
    cid = client.post(f"/api/projects/{pid}/conversations").json()["id"]
    assert (
        client.patch(
            f"/api/conversations/{cid}",
            json={"permission_mode": "full_auto", "spawn_approval": "never"},
            headers=OWN,
        ).status_code
        == 200
    )
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "go"}).json()["run"]
    return cid, run["id"]


def test_what_a_helpers_command_wrote_is_kept(native_app, wait_run, project_dir):  # noqa: F811
    client, provider, _ = native_app(
        [
            {"run": "make", "output": "ok\n", "touches": {"made.txt": "by a command\n"}},
            {"say": "Made it."},
        ],
        default_steps=[spawn("Coder", "Make the file"), text("The coder did it.")],
    )
    cid, run_id = opens_a_codex(client, project_dir, provider, "Coder")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert [(c["path"], c["status"]) for c in snap["file_changes"]] == [("made.txt", "applied")]
    assert (project_dir / "made.txt").read_text(encoding="utf-8") == "by a command\n"
    assert not [c for c in snap["tool_calls"] if c["status"] == "denied"]


def test_a_write_codexs_read_only_sandbox_refused_is_no_success(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # Measured (codex 0.164.0, Windows): refused, and still "completed" with exit code 0
    refused = "Set-Content: Access to the path 'C:\\p\\x.txt' is denied.\r\n"
    client, provider, _ = native_app(
        [
            {"run": "Set-Content x.txt hi", "output": refused, "exit": 0},
            {"run": "Get-Content hello.py", "output": "print('hi')\n", "exit": 0},
            {"say": "It was refused."},
        ],
        default_steps=[spawn("Tester", "Run it"), text("carrying on")],
    )
    cid, run_id = opens_a_codex(client, project_dir, provider, "Tester")
    snap = wait_run(client, cid, run_id, timeout=30)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert native_app.record()["thread"]["sandbox"] == "read-only"
    ran = [(c["status"], c["result"]) for c in snap["tool_calls"] if c["name"] == "run_command"]
    assert ran[0][0] == "failed" and f"exit code 0, {WRITE_BLOCKED}" in ran[0][1]
    assert ran[1] == ("succeeded", "exit code 0\nprint('hi')")
    # (and its own record says so, not "exit 0": the commands' list reads it)
    assert [(c["status"], c["exit_code"]) for c in snap["commands"]] == [
        ("blocked", 0),
        ("exited", 0),
    ]


@pytest.mark.parametrize(
    "command, output, blocked",
    [
        # PowerShell wraps its error to the console's width
        (
            "Set-Content x.txt hi",
            "Set-Content: Access to the path\r\n    'C:\\p\\x.txt' is\r\n denied.\r\n",
            True,
        ),
        # a refused read says the same: it is no write
        (
            "Get-ChildItem -Recurse",
            "Get-ChildItem: Access to the path 'C:\\p\\.git\\x' is denied.",
            False,
        ),
        # a test run's result is its own (the ledger counts it as one)
        ("pytest -q", "E   PermissionError: Access to the path 'x' is denied\n1 failed", False),
    ],
)
def test_what_codexs_read_only_sandbox_refused_is_told_by_its_words(command, output, blocked):
    def told(read_only=True):
        (event,) = _as_exec(
            "item/completed",
            {
                "item": {
                    "id": "i",
                    "type": "commandExecution",
                    "command": command,
                    "status": "completed",
                    "aggregatedOutput": output,
                    "exitCode": 0,
                }
            },
            _Asked(),
            read_only,
        )
        return event["item"].get("blocked")

    assert told() == (WRITE_BLOCKED if blocked else None)
    assert told(read_only=False) is None  # (not in its read-only sandbox: none of its)


def test_where_nobody_writes_the_lead_is_not_told_to_hand_a_change_on(make_client, wait_run):
    # (review of G97: a chat with no folder offers no agent a write tool - the default Lead is not
    # told it lacks one)
    from tests.test_plain_chat_scenarios import plain, say

    client, model = make_client([text("hi")])
    cid = plain(client, permission_mode="full_auto")
    wait_run(client, cid, say(client, cid))
    assert NO_WRITES_PROMPT not in model.calls[0][0]["content"]


def test_a_plan_answer_with_candidates_is_not_told_to_hand_a_change_on(
    make_client, wait_run, project_dir
):
    # (review of G97: a plan answer writes nothing, whoever it opens - `candidates_plans`)
    from tests.test_plan_candidates import PLAN, asked, opens_two, planning

    client, model = make_client(
        {
            "Lead": [opens_two(), text(PLAN)],
            "Coder": [text("PLAN A")],
            "Coder 2": [text("PLAN B")],
        }
    )
    cid = planning(client, project_dir)
    snap = wait_run(client, cid, asked(client, cid), 60)
    assert snap["runs"][0]["plan_turn"] is True
    assert not [one for one in model.calls if NO_WRITES_PROMPT in str(one[0]["content"])]
