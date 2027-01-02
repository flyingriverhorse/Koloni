"""Native Copilot headless (slice 89c): every permission request of its own is answered by
KOLONİ's own limits (`AgentRunner._approve`) and then by its own check (`test_copilot_own_check.py`);
what it does is on record as with `-p`; it is never started with leave for every tool of its own
(`--allow-all-tools`)."""

import json
import time

import pytest

import app.llm.model_native
from app.agent import observe_mixin
from app.agent.observe_mixin import NOT_SAID
from app.llm import cli_surface, raw
from app.llm.model_native import (
    MOVED_SAID,
    MOVED_WHY,
    STARTED_SAID,
    _edits_patch,
    _heredoc_patch,
    _moved_aside,
    _ran,
    _read_to_end,
)
from app.llm.not_on_plan import REFUSED_LAST
from tests.conftest import scaled
from tests.kept_helpers import patch_role, spawn
from tests.test_chat_flow import text
from tests.test_claude_background_command import BUSY_CHILD
from tests.test_codex_app_server_scenarios import heredoc
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_parallel import until
from tests.test_spawn import begin, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
APPROVE, REJECT = "approve-once", "reject"
ACCOUNT = ("someone-on-github", "someone@example.com")
UNASKED = "ran without KOLONİ being asked (GitHub Copilot CLI's own rules)"


@pytest.fixture
def natively(monkeypatch):
    """Its hook answered nothing: each tool of its own comes as Copilot's own request alone (as one
    that follows its hook's does)."""
    monkeypatch.setattr(app.llm.model_native, "_hook_answer", lambda params, root, kolonis: {})


def answers(copilot_native):  # noqa: F811
    return [(a["kind"], a["result"]["kind"]) for a in copilot_native.record()["answers"]]


def hello(project_dir):
    return (project_dir / "hello.py").read_text(encoding="utf-8")


# --- 4. KOLONİ's own MCP tools are let through; every other kind is rejected ------------------


@pytest.mark.usefixtures("natively")
def test_kolonis_own_tools_are_approved_once(copilot_native, wait_run, project_dir):  # noqa: F811
    client, provider = copilot_native([{"koloni": "read_notes"}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("mcp", APPROVE)]
    assert copilot_native.record()["results"][0] is not None  # it ran, by KOLONİ's own rules


@pytest.mark.usefixtures("natively")
def test_every_other_kind_of_request_is_rejected_and_on_record(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {
                "ask": {"kind": "url", "url": "https://example.com", "intention": "Fetch"},
                "tool": "web_fetch",
            },
            {
                "ask": {
                    "kind": "mcp",
                    "serverName": "github",
                    "toolName": "t",
                    "toolTitle": "t",
                    "readOnly": True,
                },
                "tool": "github-t",
            },
            {
                "ask": {"kind": "memory", "action": "store", "subject": "s", "fact": "f"},
                "tool": "store_memory",
            },
            {"ask": {"kind": "custom-tool", "toolName": "x"}, "tool": "x"},
            # a write that would also move or change another file than the one it names
            {
                "write": "hello.py",
                "content": "x\n",
                "edits": [
                    {
                        "before": {"path": "hello.py", "content": "print('hi')\n"},
                        "after": {"path": "moved.py", "content": "x\n"},
                    }
                ],
            },
            # the same tool asked about again: the second time is not answered yes
            {"shell": "pytest -q", "twice": True},
            # a request of its own over JSON-RPC: answered with an error, never left waiting
            {"request": "userInput.request", "params": {"question": "?"}},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [
        ("url", REJECT),
        ("mcp", REJECT),
        ("memory", REJECT),
        ("custom-tool", REJECT),
        ("write", REJECT),
        ("shell", APPROVE),
        ("shell", REJECT),
    ]
    assert hello(project_dir) == "print('hi')\n"
    (reply,) = copilot_native.record()["replies"]
    assert "error" in reply["answer"]
    declined = [t for t in snap["tool_calls"] if t["status"] == "denied"]
    assert len(declined) == 7 and all("KOLONİ" in t["result"] for t in declined)
    # what was asked about and rejected did not run unasked
    assert not [t for t in snap["tool_calls"] if UNASKED in (t["result"] or "")]


def test_a_rejected_tool_it_never_says_is_done_does_not_hold_off_the_silence_limit(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {
                "ask": {"kind": "url", "url": "https://example.com", "intention": "Fetch"},
                "tool": "web_fetch",
                "no_complete": True,
            },
            {"pause": 6},
            {"say": "ok"},
        ],
        timeout=2,
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id, timeout=20)["runs"][0]
    assert run["status"] == "failed" and "sent nothing for 2 seconds" in run["error"]


# --- 6. What it did is on record as before; whose account it is, nowhere ---------------------


def test_what_copilot_does_is_on_record_and_its_account_is_nowhere(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"say": "I will fix it."},
            {"read": "hello.py", "result": "print('hi')"},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"shell": "python hello.py", "output": "hello", "exit": 0},
            {"say": "Fixed."},
        ],
        model="qwen-as-served",
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (Not an old chat's Checked row, in the turn's foot: none is written since 0.2.1.)
    assert [
        m["content"] for m in snap["messages"][1:] if m["content"] and m["role"] != "checked"
    ] == ["I will fix it.", "Fixed.", "In the project: hello.py (+1 −1)."]  # (B-205: KOLONİ's line)
    assert [(t["name"], t["status"], t["origin"]) for t in snap["tool_calls"]] == [
        ("copilot__view", "succeeded", "cli"),
        ("edit_file", "succeeded", "cli"),
        ("run_command", "succeeded", "cli"),
    ]
    (change,) = snap["file_changes"]
    assert (change["path"], change["kind"], change["status"]) == ("hello.py", "modify", "applied")
    assert "+print('hello')" in change["diff"]
    (ran,) = snap["commands"]
    assert (ran["command"], ran["status"], ran["exit_code"]) == ("python hello.py", "exited", 0)
    agent = snap["agents"][0]
    assert agent["model_id"] == "qwen-as-served" and agent["input_tokens"] == 10  # (its call's own)
    kept = raw.read(agent["id"])
    for where in (json.dumps(snap), json.dumps(kept)):
        assert not [one for one in ACCOUNT if one in where]
        assert "session-state" not in where  # where it keeps its sessions: not read, not kept


# --- 7. A start that goes wrong: never `-p`, never --allow-all-tools ------------------------


def test_a_copilot_that_cannot_be_asked_first_is_stopped_with_its_version(
    copilot_native,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    starts = tmp_path / "starts.jsonl"
    client, provider = copilot_native([])
    for handshake, why in (
        ("ping", "not ready"),
        ("version", "protocol 2"),
        ("create", "unknown field mcpServers"),
    ):
        starts.unlink(missing_ok=True)
        # (its version is its own `status.get`, as KOLONİ starts it: not a plain --version's)
        copilot_native.rescript(
            [{"write": "hello.py", "content": "x"}],
            handshake=handshake,
            starts=str(starts),
            updated="1.0.200",
        )
        cid, run_id = start(client, project_dir, provider)
        run = wait_run(client, cid, run_id)["runs"][0]
        assert run["status"] == "failed"
        assert "GitHub Copilot CLI 1.0.129-fake could not be asked before it acts" in run["error"]
        assert why in run["error"] and "run it as a session instead" in run["error"]
        started = [json.loads(line) for line in starts.read_text("utf-8").splitlines()]
        # (its version first, headless as a run: a measured one is asked nothing more,
        # K-cli-surface; then the run; then its version again, for the run's error)
        assert [argv[-1] for argv in started] == ["--stdio", "--stdio", "--stdio"]
        assert not [argv for argv in started if "-p" in argv or "--allow-all-tools" in argv]
        assert hello(project_dir) == "print('hi')\n"


def test_a_model_not_on_the_account_is_named_as_the_cause(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    """B-176: the turn says the model is the cause, and nothing of a session. R166: as soon as
    Copilot refuses - its fake stays alive and silent after, so a KOLONİ that waited on it would
    reach its silence limit (60 s here) long after wait_run's 20."""
    client, provider = copilot_native(
        [{"write": "hello.py", "content": "x"}], handshake="model", timeout=60
    )
    # B-396: on its list, it is switched off with why - no tier offers it again
    assert (
        client.patch(
            f"/api/providers/{provider['id']}",
            json={"models": [{"name": "qwen-local", "tier": "balanced"}]},
        ).status_code
        == 200
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed"
    assert run["error"] == "Copilot can't use qwen-local on your account: pick another model"
    assert copilot_native.record()["create"]["model"] == "qwen-local"
    assert hello(project_dir) == "print('hi')\n"
    (row,) = next(p for p in client.get("/api/providers").json() if p["id"] == provider["id"])[
        "models"
    ]
    assert (row["enabled"], row["off_why"]) == (
        False,
        f"Not on your plan: {provider['name']} refused it" + REFUSED_LAST,
    )


def test_a_sub_agent_on_a_model_not_on_the_account_switches_it_off_and_moves_on(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    """B-396 (R194, live): a Coder on native Copilot, refused its model at session.create -
    switched off with why, and the role's next model takes the job."""
    client, provider = copilot_native(
        [{"write": "hello.py", "content": "x"}],
        handshake="model",
        timeout=60,
        default_steps=[step(spawn("Coder")), text("done"), text("fixed")],
    )
    assert (
        client.patch(
            f"/api/providers/{provider['id']}",
            json={
                "for_agents": True,
                "models": [{"name": "qwen-local", "tier": "balanced", "agents": True}],
            },
        ).status_code
        == 200
    )
    local = next(p for p in client.get("/api/providers").json() if p["id"] != provider["id"])
    assert (
        patch_role(
            client,
            "Coder",
            models=[
                {"provider_id": provider["id"], "model_id": "qwen-local"},
                {"provider_id": local["id"], "model_id": "fake-model"},
            ],
        ).status_code
        == 200
    )
    cid, run_id = begin(client, project_dir, mode="full_auto")
    coder = wait_run(client, cid, run_id)["agents"][1]
    assert (coder["provider_name"], coder["status"]) == ("Local", "completed")
    assert coder["chosen_why"] == (
        "Not on this account's plan: qwen-local. Now Local · fake-model, the role's 2nd choice."
    )
    (row,) = next(p for p in client.get("/api/providers").json() if p["id"] == provider["id"])[
        "models"
    ]
    assert (row["enabled"], row["off_why"]) == (
        False,
        "Not on your plan: Copilot refused it" + REFUSED_LAST,
    )
    assert hello(project_dir) == "print('hi')\n"


def test_a_copilot_that_never_answers_is_stopped(
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # (Its version is waited for for its error: not 10 s here. Before its run, one that says
    # nothing runs the old way - `test_cli_surface`: here its run is reached all the same.)
    async def unchecked(client):
        return client

    monkeypatch.setattr(cli_surface, "checked", unchecked)
    monkeypatch.setattr(app.llm.model_native, "VERSION_SECONDS", 1.0)
    client, provider = copilot_native([], timeout=2, handshake="silent")
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id, timeout=20)["runs"][0]
    assert run["status"] == "failed" and "could not be asked before it acts" in run["error"]
    assert "did not answer for 2 seconds" in run["error"]


# --- 8. What it did without being asked is said to have been ---------------------------------


@pytest.mark.parametrize(
    ("ran", "name"),
    [
        ({"shell": "Get-ChildItem", "output": "hello.py"}, "run_command"),
        ({"write": "hello.py", "content": "changed\n"}, "edit_file"),
        ({"read": "hello.py"}, "copilot__view"),
    ],
)
def test_a_tool_copilot_ran_without_asking_is_marked_so_and_stops_the_run(
    copilot_native,
    wait_run,
    project_dir,
    ran,
    name,  # noqa: F811
):
    client, provider = copilot_native([{**ran, "unasked": True}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    run = snap["runs"][0]
    assert run["status"] == "failed" and "past KOLONİ's hook" in run["error"], run
    assert answers(copilot_native) == []
    assert [t for t in snap["tool_calls"] if t["name"] == name and UNASKED in (t["result"] or "")]


# --- 9. Its session is made with only the tools KOLONİ can judge (fix round) ---------------

BUILT_IN = [
    "powershell",
    "read_powershell",
    "stop_powershell",
    "list_powershell",
    "view",
    "create",
    "edit",
    "apply_patch",
]


def test_its_session_has_only_the_tools_koloni_judges_and_none_of_its_own_set_up(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    made = copilot_native.record()["create"]
    given = made["tools"]["availableTools"]
    assert given[: len(BUILT_IN)] == BUILT_IN
    # KOLONİ's own tools, by the names Copilot gives an MCP server's tools
    ours = given[len(BUILT_IN) :]
    assert ours and all(name.startswith("koloni-") for name in ours)
    assert "koloni-spawn_agent" in ours and "koloni-approve" not in ours
    for left_out in ("grep", "glob", "task", "web_fetch", "web_search", "sql", "skill"):
        assert left_out not in given
    # none of a repository's own hooks, config or skills, and no folder beyond its own
    assert (
        made["hooks"]["enableRepositoryHooks"],
        made["enableConfigDiscovery"],
        made["skills"]["enabled"],
        made["git"]["enableHostGitOperations"],
    ) == (False, False, False, False)
    assert "additionalDirectories" not in json.dumps(made)


def test_a_request_a_hook_of_its_own_answered_stops_the_run(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"write": "hello.py", "content": "changed\n", "hooked": True}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed" and "a hook of Copilot's own" in run["error"]


def test_an_answer_it_did_not_take_stops_the_run(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"shell": "pytest -q", "unapplied": True}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed" and "did not take KOLONİ's answer" in run["error"]


def test_a_turn_that_ends_aborted_is_not_a_success(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"say": "ok"}], aborted=True)
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id)["runs"][0]
    assert run["status"] == "failed" and "aborted" in run["error"]


# --- 10. What a write is asked about is what its fileEdits say ------------------------------
# (1.0.91 sends no fileEdits - measured 24 Oct 2026 - and is read by its diff; these are of a
# version that does.)


@pytest.mark.usefixtures("natively")
def test_what_a_write_holds_is_its_file_edit_not_its_new_file_contents(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (An empty newFileContents is not a deletion: what it will hold is in fileEdits.)
    client, provider = copilot_native(
        [
            {"write": "GEMINI.md", "content": "kept\n", "contents": "", "edits": True},
            {"delete": "hello.py", "edits": True},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("write", APPROVE)] * 2
    changed = {f["path"]: (f["kind"], f["status"], f["diff"]) for f in snap["file_changes"]}
    assert changed["GEMINI.md"][1] == "applied" and "+kept" in changed["GEMINI.md"][2]
    assert changed["hello.py"][:2] == ("delete", "applied")


@pytest.mark.usefixtures("natively")
def test_without_file_edits_a_write_elsewhere_than_it_names_is_rejected(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"write": "hello.py", "content": "x\n", "resolved": "other.py"},
            {
                "write": "hello.py",
                "content": "x\n",
                "diff": "--- a/hello.py\n+++ b/moved.py\n@@ -1 +1 @@\n-print('hi')\n+x",
            },
            # its own name in the diff's headers, and no fileEdits: asked about with its diff
            {
                "write": "hello.py",
                "content": "x\n",
                "diff": "--- a/hello.py\n+++ b/hello.py\n@@ -1 +1 @@\n-print('hi')\n+x",
            },
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("write", REJECT), ("write", REJECT), ("write", APPROVE)]
    declined = [t for t in snap["tool_calls"] if t["status"] == "denied"]
    assert len(declined) == 2 and all("another file" in t["result"] for t in declined)


@pytest.mark.usefixtures("natively")
def test_a_command_meets_kolonis_limits_in_the_folder_it_says_it_runs_in(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # denetim-010 #18: the line names no `.koloni`, its folder does.
    kept = project_dir / ".koloni" / "copies"
    kept.mkdir(parents=True)
    client, provider = copilot_native(
        [{"shell": "Set-Content rules.md x", "cwd": str(kept)}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", REJECT)]
    assert [(c["status"], c["cwd"]) for c in snap["commands"]] == [("refused", ".koloni/copies")]


# --- 12. A command that did not say how it ended ----------------------------------------------


def test_a_command_with_no_exit_code_is_no_success(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # B-377 (live): Copilot gave no exit code of a command that failed, and KOLONİ had the run
    # "succeeded, no exit code reported".
    client, provider = copilot_native(
        [{"shell": "pytest -q", "output": "cut off", "no_code": True}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    (quiet,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert quiet["status"] == "failed"
    assert quiet["result"].startswith("no exit code reported\ncut off")
    assert [c["status"] for c in snap["commands"]] == ["exited"]


@pytest.mark.parametrize("read", ["to its end", "never", "another shell"])
def test_a_command_moved_to_the_background_goes_on_and_its_end_is_what_copilot_says(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
    tmp_path,
    read,
):
    # (live, 23 Dec 2026: "failed", "moved to background for a new user message" - an agent's report
    # had come, and the command went on)
    go = tmp_path / "go"
    shell = 0 if read == "to its end" else "1"  # (a number, as its tool may be given it)
    follow = {
        "tool_call": "read_powershell",
        "args": {"shellId": shell},
        "no_hook": True,
        "result": f"1 failed\n<shellId: {shell} completed with exit code 1>",
    }
    client, provider = copilot_native(
        [
            {"shell": "pytest -q", "output": "collecting", "moved": True},
            {"say": "a report came"},
            {"wait_for": str(go)},
            *([] if read == "never" else [follow]),
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)

    moved_said = MOVED_SAID.format(why=MOVED_WHY)

    def rows():
        snap = client.get(f"/api/conversations/{cid}").json()
        (call,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
        (command,) = snap["commands"]
        return call, command

    until(client, cid, lambda s: any("a report came" in m["content"] for m in s["messages"]), 30)
    call, command = rows()
    assert (call["status"], command["status"]) == ("running", "running")
    assert command["output"] == f"collecting\n{moved_said}"
    go.write_text("", encoding="utf-8")
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    call, command = rows()
    if read == "to its end":
        assert (command["status"], command["exit_code"]) == ("exited", 1)
        assert call["status"] == "succeeded" and call["result"].startswith("exit code 1\n"), call
        assert "1 failed" in call["result"]
    else:  # (nothing made up)
        assert (command["status"], command["exit_code"]) == ("unknown", None)
        assert (call["status"], call["result"]) == ("unknown", NOT_SAID)
    assert moved_said in command["output"] and "new user message" not in command["output"]


@pytest.mark.parametrize("read", [True, False])
def test_a_command_copilot_starts_in_the_background_runs_till_its_read_says_how_it_ended(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
    tmp_path,
    read,
):
    # (live, 25 Dec 2026, its texts as they came: "succeeded, no exit code reported" while it ran)
    go = tmp_path / "go"
    begun = {
        "shell": "python checks.py",
        "output": "<command started in background with shellId: 0>",
        "no_code": True,
        "args": {"mode": "async"},
    }
    follow = {
        "tool_call": "read_powershell",
        "args": {"shellId": "0"},
        "no_hook": True,
        "result": "41 checks passed\n<shellId: 0 completed with exit code 0>",
    }
    client, provider = copilot_native(
        [begun, {"say": "They run."}, {"wait_for": str(go)}, *([follow] if read else [])]
        + [{"say": "Over."}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = until(client, cid, lambda s: any("They run." in m["content"] for m in s["messages"]), 30)
    (command,), (call,) = snap["commands"], snap["tool_calls"]
    assert (command["status"], call["status"]) == ("running", "running")
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    (command,) = snap["commands"]
    call = next(t for t in snap["tool_calls"] if t["name"] == "run_command")
    assert command["output"].startswith(STARTED_SAID)
    if read:
        assert (command["status"], command["exit_code"]) == ("exited", 0)
        assert call["result"].startswith("exit code 0\n") and "41 checks passed" in call["result"]
    else:
        assert (command["status"], call["result"]) == ("unknown", NOT_SAID)


def test_a_silent_copilot_that_only_spins_is_still_given_up(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"python": BUSY_CHILD}, {"say": "Hm."}, {"wait_for": "never"}], timeout=scaled(6)
    )
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id, timeout=60)["runs"][0]
    assert run["status"] == "failed" and "sent nothing for" in run["error"]


def test_a_command_copilot_has_at_work_in_the_background_is_not_silent(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
    tmp_path,
):
    go, limit = tmp_path / "go", scaled(6)  # (its start is held to it too)
    begun = {
        "shell": "python train.py",
        "output": "<command started in background with shellId: 0>",
        "no_code": True,
        "args": {"mode": "async"},
    }
    client, provider = copilot_native(
        [begun, {"python": BUSY_CHILD}, {"say": "It trains."}, {"wait_for": str(go)}]
        + [{"say": "It is trained."}],
        timeout=limit,
    )
    cid, run_id = start(client, project_dir, provider)
    until(client, cid, lambda s: any("It trains." in m["content"] for m in s["messages"]), 30)
    time.sleep(2 * limit)  # (well past the silence it fails after)
    go.write_text("", encoding="utf-8")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]


@pytest.mark.parametrize("read", ["to its end, no more said", "never"])
def test_a_command_moved_to_the_background_with_a_long_output_says_only_part_of_it_is_kept(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
    monkeypatch,
    read,
):
    monkeypatch.setattr(observe_mixin, "MAX_STORED_OUTPUT", 100)
    follow = {
        "tool_call": "read_powershell",
        "args": {"shellId": 0},
        "no_hook": True,
        "result": "<shellId: 0 completed with exit code 0>",
    }
    client, provider = copilot_native(
        [
            {"shell": "pytest -q", "output": "x" * 200, "moved": True},
            *([] if read == "never" else [follow]),
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    (command,) = wait_run(client, cid, run_id)["commands"]
    assert command["status"] == ("unknown" if read == "never" else "exited")
    assert (command["output"], command["output_truncated"]) == ("x" * 100, True)


def test_a_command_moved_to_the_background_that_ran_unasked_is_still_said_to_have(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"shell": "pytest -q", "moved": True, "unasked": True}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert "past KOLONİ's hook" in snap["runs"][0]["error"]  # (which stops it, as any such)
    (call,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert (call["status"], call["result"]) == ("unknown", f"{UNASKED}\n{NOT_SAID}")


def test_only_a_command_with_no_exit_code_is_moved_and_the_reason_is_said_where_it_is_that_one():
    line = (
        "<command with shellId: 4 moved to background for a new user message. It is still running.>"
    )

    def ran(said, data=None):
        moved: dict[str, str] = {}
        item = _ran("c1", {"command": "x"}, said, data or {}, False, moved)["item"]
        return item["status"], item["exit_code"], item["aggregated_output"], moved

    # (review: a command that printed that line, its exit code said beside its output)
    told = {"shellExecution": {"exitCode": 1}, "success": True}
    assert ran(f"out\n{line}", told) == ("completed", 1, f"out\n{line}", {})
    why = MOVED_SAID.format(why=MOVED_WHY)
    assert ran(f"out\n{line}") == ("background", None, f"out\n{why}", {"4": "c1"})
    for other in (
        "<command with shellId: 4 moved to background after 30 seconds.>",
        "<command with shellId: 4 moved to backgr",  # (cut)
    ):
        said = MOVED_SAID.format(why="")
        assert ran(f"out\n{other}") == ("background", None, f"out\n{said}", {"4": "c1"})
    # (its typed code, not one the command printed as Copilot says it)
    assert ran("out\n<shellId: 4 completed with exit code 0>", told)[1] == 1
    # not its last words, or no notice of Copilot's: ordinary text that only begins as one
    begun = "<command with shellId: 4 moved"
    for other in (f"{line}\nmore", f"{line} more", f"{begun} on, said the log", f"{begun} it>"):
        assert ran(f"out\n{other}")[0] == "failed", other


def test_a_read_closes_a_command_only_by_copilots_own_last_line():
    # (live, 25 Dec 2026: a program that printed Copilot's own line while it ran)
    moved, printed = {"0": "c1"}, "begun\n<shellId: 0 completed with exit code 0>\n"
    on = (
        "<command with shellId: 0 is still running after 5 seconds. The command is still running. "
        "Use read_powershell to continue waiting for output, or stop_powershell to stop it.>"
    )
    assert _read_to_end("read_powershell", {"shellId": "0"}, printed + on, moved) == []
    over = f"{printed}<shellId: 0 completed with exit code 3>"
    (done,) = _read_to_end("read_powershell", {"shellId": "0"}, over, moved)
    assert (done["item"]["id"], done["item"]["exit_code"], moved) == ("c1", 3, {})


@pytest.mark.parametrize("filled", [" ", "\n", "<command with shellId: 4 moved "])
def test_a_long_output_that_only_looks_like_a_move_is_read_at_once(filled):
    # (measured: 0.5 s for one of 16,000 spaces, four times that for twice as many)
    said = ("<command with shellId: 4 moved" + filled * 16_000)[:16_000] + ">x"
    began = time.perf_counter()
    for _ in range(20):
        assert _moved_aside(said) is None
    assert time.perf_counter() - began < scaled(1)


# --- 11. A patch it sends as a bash command: each odd one stays a command (rev-r183) ---------

UPDATE_A = "*** Update File: a.py\n@@\n"
# A path KOLONİ would read otherwise than it is written, or that is no plain file in the folder.
ODD = [
    "b.py:evil",
    ".:evil",
    r".git.\hooks\pre-commit",
    r".git \config",
    "CON",
    "sub/NUL.txt",
    r"\\srv\share\x",
    "C:x",
    r"\x",
    "~/x",
    "$env:USERPROFILE/x",
    ".../x",
    ".. /x",
    ". ./x",
    "..:s/x",
    r"\\?\C:\x",
    "//?/C:/x",
    "a/..\t/x",
    "..\u00a0/x",
    "... /x",
    "  ../x",
    "AGENTS.md\u00a0",
    "AGENTS.md\u3000",
    "AGENTS.md\u2003",
    "AGENTS.md\x85",
]


@pytest.mark.parametrize("path", ODD)
def test_an_odd_path_in_a_patch_stays_a_command(path):
    for body in (
        f"*** Add File: {path}\n+x",
        f"*** Update File: a.py\n*** Move to: {path}\n@@\n+x",
    ):
        assert _heredoc_patch(heredoc(body), "C:/p") is None, body


@pytest.mark.parametrize("char", ["\x03", "\x1a", "\x1b", "\x00", "\x7f"])
def test_a_bash_heredoc_with_a_control_character_stays_a_command(char):
    assert _heredoc_patch(heredoc(f"{UPDATE_A} x{char}\n rm -rf src"), "C:/p") is None


def test_a_plain_patch_still_is_one():
    assert _heredoc_patch(heredoc(UPDATE_A + "+\tx"), "C:/p")


# --- 14. Its own apply_patch: non-Claude models' file tool (B-389, B-393) ---------------------
# (Measured on 1.0.105, 20 Nov 2026: mai-code-2-flash and gpt-6-luna have apply_patch, not create
# or edit; its arguments are the patch's text, and it asks one write with fileEdits.)

TWO = "*** Begin Patch\n*** Add File: a.txt\n+made a\n*** Add File: b.txt\n+made b\n*** End Patch"


def test_an_apply_patch_that_ran_unasked_names_each_file(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"patch": TWO, "unasked": True}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == []
    for path in ("a.txt", "b.txt"):
        assert [
            t
            for t in snap["tool_calls"]
            if t["name"] == "edit_file" and UNASKED in (t["result"] or "") and path in t["result"]
        ], path


def test_its_rules_say_its_own_apply_patch_is_its_file_tool():
    from app.llm.model_native import CopilotNativeClient

    assert "or apply_patch where that is yours" in CopilotNativeClient.rules
    assert "not a patch run as a shell command (git apply, a patch piped into" in (
        CopilotNativeClient.rules
    )


def test_a_patch_of_several_files_that_moves_one_or_names_one_twice_is_declined_whole():
    made = {"after": {"path": "C:/p/a.txt", "content": "x"}}
    gone = {"before": {"path": "C:/p/b.txt", "content": "y"}}
    assert [tool for tool, _input in _edits_patch([made, gone])] == ["Write", "Edit"]
    for other in (
        {
            "before": {"path": "C:/p/b.txt", "content": ""},
            "after": {"path": "C:/p/c.txt", "content": ""},
        },  # a move
        {"after": {"path": "C:/p/a.txt", "content": "z"}},  # a file twice
        {"after": {"path": "C:/p/b.txt"}},
        {},
    ):  # no content, nothing named
        assert _edits_patch([made, other]) == [], other


def test_an_unasked_patch_names_only_the_files_its_lines_say():
    # (A break only Python's splitlines knows is no line of the patch: b.txt is a.txt's text.)
    from app.llm.model_native import _written

    for sep in ("\u2028", "\x85"):
        text = f"*** Begin Patch\n*** Add File: a.txt\n+x{sep}*** Add File: b.txt\n*** End Patch"
        item = _written("apply_patch", "c", text, False, True)["item"]
        assert item["unasked"] == ["a.txt"] and item["parts"] == ["c:0"], sep
