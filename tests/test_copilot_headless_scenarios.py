"""Native Copilot headless (slice 89c): every permission request of its own is answered by
KOLONİ (`AgentRunner._approve`), as Codex's are (89a); what it does is on record as with
`-p`; it is never started with leave for every tool of its own (`--allow-all-tools`)."""

import json
import time
from pathlib import Path

import pytest

import app.llm.model_native
from app.agent.tiers_mixin import REFUSED_LAST
from app.judge.risk_judge import NOT_RUN, REFUSED
from app.llm import cli_surface, raw
from app.llm.model_native import _edits_patch, _files, _heredoc_patch
from app.shell.command_facts import CWD_ELSEWHERE, KOLONI_WRITE, SECRET_NAMED
from app.shell.command_runner import refused_by_rule
from app.workspace import SECRET_CARD
from tests.conftest import scaled
from tests.judged_helpers import LineJudge, judge_on, looked
from tests.kept_helpers import patch_role, spawn
from tests.test_agent_writes import wait_status
from tests.test_chat_flow import text
from tests.test_claim_scenarios import git_project
from tests.test_claude_native import nothing_was_asked
from tests.test_codex_app_server_scenarios import ADD_B, heredoc, proposed, watched
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_secret_read import next_pending
from tests.test_spawn import begin, step

ORIGIN = {"Origin": "http://127.0.0.1:8790"}
APPROVE, REJECT = "approve-once", "reject"
ACCOUNT = ("someone-on-github", "someone@example.com")
P4 = {"protocol": 4, "version": "1.0.114"}  # (a Copilot that speaks protocol 4, as 1.0.114 does)
UNASKED = "ran without KOLONİ being asked (GitHub Copilot CLI's own rules)"


@pytest.fixture
def p3_natively_where_it_asks(monkeypatch):
    """A protocol-3 Copilot run natively all the same where it must ask before each tool of its own
    (`AgentRunner._asks_first`; there its talker runs: `cli_surface._copilot`)."""
    checked = cli_surface.checked
    monkeypatch.setattr(cli_surface, "checked", lambda client, _asks=False: checked(client))


def answers(copilot_native):  # noqa: F811
    return [(a["kind"], a["result"]["kind"]) for a in copilot_native.record()["answers"]]


def hello(project_dir):
    return (project_dir / "hello.py").read_text(encoding="utf-8")


def judged(client, verdicts=None, default="risky"):
    """Full auto's judge on this app, a scripted model answering by the line (`LineJudge`): here
    "risky" unless `verdicts` says else (0.2.1: no command card - its "risky" refuses a line)."""
    return judge_on(client, LineJudge(verdicts, default))


def refused(snap, line):
    """`line`'s row, refused by the judge, and its agent told so (`REFUSED`, in its words for a
    line that writes a file or applies a patch: `refused_by_rule`)."""
    (row,) = [c for c in snap["commands"] if c["command"] == line]
    told = next(t for t in snap["tool_calls"] if t["id"] == row["tool_call_id"])["result"]
    assert row["status"] == "refused" and told.startswith(refused_by_rule({}, line)), (row, told)
    assert told.startswith(REFUSED.split(" Do not")[0]), told
    return row


# --- 1. A command that harms is judged --------------------------------------------------------


@pytest.mark.judge
def test_a_copilot_command_that_deletes_is_judged_and_runs_on_its_fine(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"shell": "rm -rf build", "output": "2 passed", "touches": {"ran.txt": "x"}},
            {"say": "Tests pass."},
        ],
        **P4,
    )
    judge = judged(client, default="fine")
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("hook", APPROVE)] and judge.asked == ["rm -rf build"]
    (done,) = snap["commands"]  # one record: the judged line is the command
    assert (done["status"], done["exit_code"], done["origin"]) == ("exited", 0, "cli")
    assert done["output"].strip() == "2 passed" and looked(client, done["id"])["verdict"] == "fine"
    assert (project_dir / "ran.txt").exists()


@pytest.mark.judge
def test_a_copilot_command_that_deletes_refused_by_the_judge_never_runs(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [{"shell": "rm -rf build", "touches": {"ran.txt": "x"}}, {"say": "Left it."}], **P4
    )
    judged(client)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"  # a refusal carries the turn on
    assert answers(copilot_native) == [("hook", REJECT)]
    assert not (project_dir / "ran.txt").exists()
    refused(snap, "rm -rf build")
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [("run_command", "denied")]


# --- 2. Full auto: only what the judge is asked of waits on it --------------------------------


def test_at_full_auto_an_ordinary_command_is_approved_unasked(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"shell": "pytest -q", "output": "ok"}, {"say": "ok"}])
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)
    assert [c["status"] for c in snap["commands"]] == ["exited"]


@pytest.mark.judge
def test_at_full_auto_a_command_naming_a_secret_is_judged_and_a_read_of_one_is_a_card(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    (project_dir / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    client, provider = copilot_native(
        [
            {"shell": "type .env", "output": "TOKEN=x"},
            {"read": ".env", "result": "TOKEN=x"},
            {"read": "hello.py"},
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    # its own view tool reading the secret waits on the card KOLONİ's read_file has (slice 88)
    card = next_pending(client, cid, set())
    assert card["name"] == "read_file" and card["why_asked"] == SECRET_CARD
    client.post(f"/api/tool-calls/{card['id']}/reject", headers=ORIGIN)
    snap = wait_run(client, cid, run_id)
    refused(snap, "type .env")
    assert judge.facts["type .env"] == [SECRET_NAMED.format(names=json.dumps([".env"]))]
    # (hello.py is read without a card)
    assert answers(copilot_native) == [("shell", REJECT), ("read", REJECT), ("read", APPROVE)]


# --- 3. Full auto: a write that stands over later turns is a card -----------------------------


def test_at_full_auto_a_write_to_a_workflow_is_a_card_and_claude_md_or_an_ordinary_one_is_not(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (As 1.0.91 asks, with no fileEdits: each card is a question with its diff. K-fullauto-
    # sorma 2: an instruction file alone is no card at Full auto; a workflow still is.)
    client, provider = copilot_native(
        [
            {"write": "hello.py", "content": "print('hello')\n"},
            {"write": ".github/workflows/x.yml", "content": "on: push\n"},
            {"write": "CLAUDE.md", "content": "# rules\n"},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    asked = question(client, cid, 1)
    assert hello(project_dir) == "print('hello')\n"  # the ordinary one: unasked
    assert ".github/workflows/x.yml" in asked["question"] and "+on: push" in asked["question"]
    assert not (project_dir / ".github").exists()
    client.post(f"/api/questions/{asked['id']}/answer", json={"answer": "Deny"}, headers=ORIGIN)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert len(snap["questions"]) == 1  # (CLAUDE.md: no card)
    assert answers(copilot_native) == [("write", APPROVE), ("write", REJECT), ("write", APPROVE)]
    assert not (project_dir / ".github").exists()
    assert (project_dir / "CLAUDE.md").read_text(encoding="utf-8") == "# rules\n"
    assert sorted(c["path"] for c in snap["file_changes"]) == ["CLAUDE.md", "hello.py"]


def question(client, cid, number):
    """The conversation's `number`th question, once it is asked."""
    for _ in range(500):
        questions = client.get(f"/api/conversations/{cid}").json()["questions"]
        if len(questions) >= number:
            return questions[number - 1]
        time.sleep(0.02)
    raise AssertionError(f"question {number} was never asked")


# --- 4. KOLONİ's own MCP tools are let through; every other kind is rejected ------------------


def test_kolonis_own_tools_are_approved_once(copilot_native, wait_run, project_dir):  # noqa: F811
    client, provider = copilot_native([{"koloni": "read_notes"}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("mcp", APPROVE)]
    assert copilot_native.record()["results"][0] is not None  # it ran, by KOLONİ's own rules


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
    assert agent["model_id"] == "qwen-as-served" and agent["input_tokens"] is None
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
        assert "GitHub Copilot CLI 1.0.91-fake could not be asked before it acts" in run["error"]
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
        f"{provider['name']} refused it: not available on your account" + REFUSED_LAST,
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
    cid, run_id = begin(client, project_dir, mode="full_auto", spawn_approval="never")
    coder = wait_run(client, cid, run_id)["agents"][1]
    assert (coder["provider_name"], coder["status"]) == ("Local", "completed")
    assert coder["chosen_why"] == (
        "Coder moved from Copilot to Local, the role's 2nd choice: Copilot can't use qwen-local "
        "on your account: pick another model."
    )
    (row,) = next(p for p in client.get("/api/providers").json() if p["id"] == provider["id"])[
        "models"
    ]
    assert (row["enabled"], row["off_why"]) == (
        False,
        "Copilot refused it: not available on your account" + REFUSED_LAST,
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
    async def unchecked(client, _asks=False):
        return client

    monkeypatch.setattr(cli_surface, "checked", unchecked)
    monkeypatch.setattr(app.llm.model_native, "VERSION_SECONDS", 1.0)
    client, provider = copilot_native([], timeout=2, handshake="silent")
    cid, run_id = start(client, project_dir, provider)
    run = wait_run(client, cid, run_id, timeout=20)["runs"][0]
    assert run["status"] == "failed" and "could not be asked before it acts" in run["error"]
    assert "did not answer for 2 seconds" in run["error"]


# --- 8. What it did without being asked is said to have been ---------------------------------


def test_a_tool_copilot_ran_without_asking_is_marked_so(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"shell": "Get-ChildItem", "output": "hello.py", "unasked": True},
            {"write": "hello.py", "content": "changed\n", "unasked": True},
            {"read": "hello.py", "unasked": True},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"  # the turn goes on
    assert answers(copilot_native) == []
    (ran,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert UNASKED in ran["result"]
    assert [
        t
        for t in snap["tool_calls"]
        if t["name"] == "edit_file" and UNASKED in (t["result"] or "") and "hello.py" in t["result"]
    ]
    (view,) = [t for t in snap["tool_calls"] if t["name"] == "copilot__view"]
    assert UNASKED in view["result"]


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
    given = made["availableTools"]
    assert given[: len(BUILT_IN)] == BUILT_IN
    # KOLONİ's own tools, by the names Copilot gives an MCP server's tools
    ours = given[len(BUILT_IN) :]
    assert ours and all(name.startswith("koloni-") for name in ours)
    assert "koloni-spawn_agent" in ours and "koloni-approve" not in ours
    for left_out in ("grep", "glob", "task", "web_fetch", "web_search", "sql", "skill"):
        assert left_out not in given
    # none of a repository's own hooks, config or skills, and no folder beyond its own
    assert (
        made["enableFileHooks"],
        made["enableConfigDiscovery"],
        made["enableSkills"],
        made["enableHostGitOperations"],
    ) == (False, False, False, False)
    assert "additionalDirectories" not in made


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
# (1.0.91 sends no fileEdits - measured 24 Oct 2026 - and is asked about with its diff, as
# above; these are of a version that does.)


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_the_content_asked_about_is_its_file_edit_not_its_new_file_contents(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (An empty newFileContents is not a deletion: what it will hold is in fileEdits.)
    client, provider = copilot_native(
        [
            {"write": ".github/GEMINI.md", "content": "kept\n", "contents": "", "edits": True},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    card = proposed(client, cid, ".github/GEMINI.md")
    assert "+kept" in card["diff"]
    client.post(f"/api/file-changes/{card['id']}/approve")
    wait_run(client, cid, run_id)
    assert (project_dir / ".github/GEMINI.md").read_text(encoding="utf-8") == "kept\n"


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_a_deletion_is_asked_about_as_one(copilot_native, wait_run, project_dir):  # noqa: F811
    held = project_dir / ".github" / "AGENTS.md"
    held.parent.mkdir()
    held.write_text("print('hi')\n", encoding="utf-8")
    client, provider = copilot_native(
        [{"delete": ".github/AGENTS.md", "edits": True}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    question = wait_status(client, cid, "waiting_approval")["questions"][0]
    assert ".github/AGENTS.md" in question["question"] and "delete" in question["question"]
    client.post(f"/api/questions/{question['id']}/answer", json={"answer": "Deny"}, headers=ORIGIN)
    wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("write", REJECT)]
    assert held.read_text(encoding="utf-8") == "print('hi')\n"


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


@pytest.mark.judge
def test_a_command_it_says_runs_outside_the_project_is_judged_with_that_fact_at_full_auto(
    copilot_native,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    client, provider = copilot_native(
        [{"shell": "pytest -q", "cwd": str(elsewhere)}, {"say": "ok"}]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    refused(snap, "pytest -q")
    assert CWD_ELSEWHERE.format(names=json.dumps([str(elsewhere)])) in judge.facts["pytest -q"]
    assert answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.judge
def test_a_command_is_judged_in_the_folder_it_says_it_runs_in_even_at_full_auto(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # denetim-010 #18: the line names no `.claude`, its folder does.
    (project_dir / ".claude").mkdir()
    line = "Set-Content settings.json x"
    client, provider = copilot_native(
        [{"shell": line, "cwd": str(project_dir / ".claude")}, {"say": "ok"}]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert refused(snap, line)["cwd"] == ".claude"
    assert any("steers later answers" in one for one in judge.facts[line]), judge.facts
    assert answers(copilot_native) == [("shell", REJECT)]


# --- 11. What a command says it touches is judged as a read or write of it -------------------
# (1.0.91 says no resolvedWorkingDirectory; it says possiblePaths, measured 24 Oct 2026.)


@pytest.mark.judge
def test_a_command_naming_a_secret_outside_or_a_standing_file_is_judged_with_that_fact(
    copilot_native,
    wait_run,
    project_dir,
    tmp_path,  # noqa: F811
):
    (project_dir / ".env").write_text("TOKEN=x\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    lines = {
        "Get-Content .env": "it names a file named like a secret",
        "Get-ChildItem x": "it names a path outside the folder it works in",
        "echo on > .github/x.yml": "steers later answers",
    }
    client, provider = copilot_native(
        [
            {"shell": "Get-Content .env", "paths": [".env"]},
            {"shell": "Get-ChildItem x", "paths": [str(elsewhere / "x")]},
            {"shell": "echo on > .github/x.yml", "paths": [".github/x.yml"], "redirect": True},
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    for line, fact in lines.items():
        refused(snap, line)
        assert any(fact in one for one in judge.facts[line]), (line, judge.facts)
    assert answers(copilot_native) == [("shell", REJECT)] * 3
    assert not (project_dir / ".github").exists()


@pytest.mark.judge
@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_copilots_read_only_word_never_lets_through_a_command_koloni_judges(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    """K-copilot-ayristirma: Copilot's "read-only" never lets one through that KOLONİ would judge
    (at Full auto: a delete)."""
    client, provider = copilot_native(
        [
            {"shell": "Get-Content hello.py", "readonly": True},
            {"shell": "rm -rf build", "readonly": True},
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused(snap, "rm -rf build")
    assert judge.asked == ["rm -rf build"]
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


def test_a_command_naming_only_ordinary_paths_runs_unasked_at_full_auto(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {
                "shell": "python hello.py > out.txt",
                "paths": ["hello.py", "out.txt"],
                "redirect": True,
            },
            {"say": "ok"},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)


# --- 12. Asking to go outside its sandbox: judged, its reason a fact (K-sandbox-disari) ---------


@pytest.mark.judge
def test_at_full_auto_a_command_asking_to_leave_its_sandbox_is_judged_and_a_read_is_a_card(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"shell": "pytest -q", "bypass": "the sandbox blocked it"},
            {"read": "hello.py", "bypass": "outside the readable paths"},
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    read = question(client, cid, 1)
    assert "outside the readable paths" in read["question"]
    client.post(f"/api/questions/{read['id']}/answer", json={"answer": "Deny"}, headers=ORIGIN)
    snap = wait_run(client, cid, run_id)
    refused(snap, "pytest -q")
    assert any('"the sandbox blocked it"' in one for one in judge.facts["pytest -q"])
    assert answers(copilot_native) == [("shell", REJECT), ("read", REJECT)]
    # (its reason, its agent's words, kept with the record as a fact - no card shows it now)
    (asked,) = snap["commands"]
    assert any('"the sandbox blocked it"' in one for one in looked(client, asked["id"])["facts"])


def test_a_command_with_no_exit_code_is_no_success_and_a_python_its_sandbox_kept_is_blocked(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # B-377 (live): ".venv\Scripts\python.exe -m unittest" printed uv's trampoline error, Copilot
    # gave no exit code, and KOLONİ had the run "succeeded, no exit code reported".
    trampoline = (
        "uv trampoline failed to spawn Python child process: permission denied (os error 5)"
    )
    client, provider = copilot_native(
        [
            {"shell": "python -m unittest", "output": trampoline, "no_code": True},
            {"shell": "pytest -q", "output": "cut off", "no_code": True},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    blocked, quiet = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert blocked["status"] == quiet["status"] == "failed"
    assert blocked["result"].startswith(
        "no exit code reported, blocked: Copilot's sandbox could not start Python: run tests "
        "with a sub-agent or in session mode\nuv trampoline failed"
    ), blocked
    assert quiet["result"].startswith("no exit code reported\ncut off")
    assert [c["status"] for c in snap["commands"]] == ["blocked", "exited"]


# --- 10. A patch it sends as a PowerShell command (B-389, R184) ------------------------------


def here_string(body, before="", after="", opening="@'", end="'@"):
    """The form R184 saw from Copilot native in PowerShell, unshortened in its head and tail."""
    return f"{before}{opening}\n*** Begin Patch\n{body}\n*** End Patch\n{end} | apply_patch{after}"


UPDATE_HELLO = "*** Update File: hello.py\n@@\n-print('hi')\n+print('hello')"


def test_a_powershell_here_string_piped_to_apply_patch_is_a_patch():
    changes = _heredoc_patch(here_string(UPDATE_HELLO), "C:/p", powershell=True)
    assert [(Path(p).name, how, diff) for p, how, diff in _files(changes)] == [
        ("hello.py", "update", "@@\n-print('hi')\n+print('hello')\n")
    ]
    # PowerShell reads CRLF as one line break: the same lines, the same patch.
    assert (
        _heredoc_patch(here_string(UPDATE_HELLO).replace("\n", "\r\n"), "C:/p", powershell=True)
        == changes
    )
    # (A quote in the patch is nothing to PowerShell's here-string - in bash it would end it.)
    assert _heredoc_patch(here_string(UPDATE_HELLO), "C:/p") is None
    assert _heredoc_patch(heredoc(ADD_B), "C:/p", powershell=True) is None


@pytest.mark.parametrize(
    "command",
    [
        here_string(ADD_B, before="cd ..; "),  # more before it
        here_string(ADD_B, after="; Remove-Item -Recurse x"),  # a second command
        here_string(ADD_B, after="\nrm -rf build"),  # more after it
        here_string(ADD_B, opening='@"', end='"@'),  # double-quoted: $(...) would run
        here_string(ADD_B + "\n'@ | Out-Null\nrm -rf build\n+x"),  # a line ends it early
        here_string(ADD_B + "\n  '@\nrm x\n+x"),
        here_string(ADD_B + "\n\u2019@\nrm x\n+x"),  # a typographic quote is one to it
        here_string(ADD_B + "\r'@\nrm x\n+x"),  # a lone CR
        here_string(ADD_B + "\u2028'@\nrm x\n+x"),  # a break only Unicode calls one
        here_string(ADD_B, after="\u2028"),  # a blank only Unicode calls one
        here_string("*** Update File: a.py\n@@\n *** Add File: x.py\n+x"),  # a hidden header
        here_string("*** Add File: ../b.py\n+x"),  # out of the folder it runs in
        here_string("*** Add File: C:/b.py\n+x"),  # a whole path
    ],
)
def test_only_a_whole_single_quoted_here_string_to_apply_patch_is_a_patch(command):
    assert _heredoc_patch(command, "C:/p", powershell=True) is None


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_at_full_auto_copilots_powershell_patch_is_taken_as_a_patch_without_a_card(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {"shell": here_string(UPDATE_HELLO), "touches": {"hello.py": "print('hello')\n"}},
            {"say": "Patched."},
        ]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)
    assert snap["commands"] == []  # on record as the patch it is, not a command
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [("edit_file", "succeeded")]
    assert [(f["path"], f["status"]) for f in snap["file_changes"]] == [("hello.py", "applied")]
    assert hello(project_dir) == "print('hello')\n"


@pytest.mark.judge
def test_a_powershell_patch_copilot_asks_to_run_outside_its_sandbox_stays_a_judged_command(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Its shell still starts: what has a command judged makes this one a command too.)
    client, provider = copilot_native(
        [
            {
                "shell": here_string(ADD_B),
                "touches": {"b.py": "x"},
                "bypass": "outside the sandbox",
            },
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)  # full_auto
    snap = wait_run(client, cid, run_id)
    refused(snap, here_string(ADD_B))
    assert judge.asked == [here_string(ADD_B)]
    assert answers(copilot_native) == [("shell", REJECT)] and not (project_dir / "b.py").exists()


@pytest.mark.judge
@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_copilots_powershell_patch_with_a_second_command_stays_a_judged_command(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    command = here_string(UPDATE_HELLO, after="; Remove-Item build")
    client, provider = copilot_native(
        [{"shell": command, "touches": {"hello.py": "x"}}, {"say": "ok"}]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused(snap, command)
    assert judge.asked == [command]
    assert answers(copilot_native) == [("shell", REJECT)] and hello(project_dir) != "x"


# --- 11. The security review's probes (rev-r183): each stays a command ----------------------

UPDATE_A = "*** Update File: a.py\n@@\n"
# Each a line inside the patch, with a command after it that would run if the line ended it.
ENDS = [
    "\t'@",
    "\u00a0'@",
    "\u200b'@",
    "\ufeff'@",
    "\uff07@",
    "\u2032@",
    "\u2018@",
    "\u2019@",
    "\u201a@",
    "\u201b@",
    "\u201c@",
    "'\ufe6b",
    "'\uff20",
    "x\x85'@",
    "x\x0c'@",
    "x\x0b'@",
    "x\u2028'@",
    "x\x1c'@",
    "x\x1f'@",
    "x\x03",
    "x\x1a",
    "\x1b[201~",
    "x\x00",
    "x\x7f",
    "x\x08",
    "x\r'@",
]
# A path a card would name otherwise than it is written, or that is no plain file in the folder.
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


@pytest.mark.parametrize("line", ENDS)
def test_a_line_that_could_end_the_here_string_or_reach_a_console_stays_a_command(line):
    command = here_string(UPDATE_A + line + "\n Remove-Item -Recurse src")
    assert _heredoc_patch(command, "C:/p", powershell=True) is None


@pytest.mark.parametrize("path", ODD)
def test_an_odd_path_in_a_patch_stays_a_command_in_either_shell(path):
    for body in (
        f"*** Add File: {path}\n+x",
        f"*** Update File: a.py\n*** Move to: {path}\n@@\n+x",
    ):
        assert _heredoc_patch(here_string(body), "C:/p", powershell=True) is None, body
        assert _heredoc_patch(heredoc(body), "C:/p") is None, body


@pytest.mark.parametrize(
    "command",
    [
        here_string(ADD_B, after=" # x"),
        here_string(ADD_B, after=" `\nrm x"),
        here_string(ADD_B, after="; rm x"),
        here_string(ADD_B, after=" | iex"),
        here_string(ADD_B, after=" --% & calc"),
        here_string(ADD_B, before="& { "),
        here_string(ADD_B).replace("| apply_patch", "| iex"),
        here_string(ADD_B).replace("| apply_patch", "|\u00a0apply_patch"),
        here_string("*** Update File: a.py\n@@\n+x\n*** End of File"),
    ],
)
def test_anything_around_or_in_place_of_apply_patch_stays_a_command(command):
    assert _heredoc_patch(command, "C:/p", powershell=True) is None


@pytest.mark.parametrize("char", ["\x03", "\x1a", "\x1b", "\x00", "\x7f"])
def test_a_bash_heredoc_with_a_control_character_stays_a_command(char):
    assert _heredoc_patch(heredoc(f"{UPDATE_A} x{char}\n rm -rf src"), "C:/p") is None


def test_a_plain_patch_still_is_one_in_either_shell():
    assert _heredoc_patch(here_string(UPDATE_A + "+\tx"), "C:/p", powershell=True)
    assert _heredoc_patch(heredoc(UPDATE_A + "+\tx"), "C:/p")


@pytest.mark.parametrize(
    "before",
    [
        "Set-Location sub",
        "cd ..",
        "Push-Location sub",
        "function apply_patch { calc }",
        "Set-Alias apply_patch calc",
        r"$env:PATH = 'C:\x;' + $env:PATH",
        r". .\setup.ps1",
        r".venv\Scripts\Activate.ps1",
        r".\setup.ps1",
        "& ./setup.ps1",
        "using module ./m.psm1",
        "Import-Module ./m.psm1",
        "ipmo m",
    ],
)
def test_after_a_command_that_may_move_copilots_shell_a_patch_is_asked_as_a_command(
    copilot_native,
    wait_run,
    project_dir,
    before,  # noqa: F811
):
    # (Review: its shell is one session - where it is, or what apply_patch is, may have changed.)
    client, provider = copilot_native(
        [{"shell": before}, {"shell": here_string(ADD_B), "touches": {"b.py": "x"}}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider)  # full_auto: commands run unasked
    snap = wait_run(client, cid, run_id)
    assert [c["command"] for c in snap["commands"]] == [before, here_string(ADD_B)]


@pytest.mark.judge
@pytest.mark.usefixtures("p3_natively_where_it_asks")
@pytest.mark.parametrize("shell_type", [None, "cmd"])
def test_a_here_string_in_a_shell_not_said_to_be_powershell_stays_a_command(
    copilot_native,
    wait_run,
    project_dir,
    shell_type,  # noqa: F811
):
    # (its file under .github: as a command it is judged at Full auto, as a patch a file card)
    command = here_string(ADD_B.replace("b.py", ".github/b.py"))
    client, provider = copilot_native(
        [
            {"shell": command, "touches": {"b.py": "x"}, "shell_type": shell_type},
            {"say": "ok"},
        ]
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    refused(snap, command)
    assert judge.asked == [command] and snap["questions"] == []


@pytest.mark.parametrize(
    ("shell_type", "patch"), [(None, False), ("powershell", False), ("bash", True)]
)
def test_copilots_bash_heredoc_is_a_patch_only_where_its_shell_is_bash(
    copilot_native,
    wait_run,
    project_dir,
    shell_type,
    patch,  # noqa: F811
):
    client, provider = copilot_native(
        [
            {
                "shell": heredoc(ADD_B),
                "touches": {"b.py": "print('b')\n"},
                "shell_type": shell_type,
            },
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)  # full_auto
    snap = wait_run(client, cid, run_id)
    assert [c["command"] for c in snap["commands"]] == ([] if patch else [heredoc(ADD_B)])
    assert "write_file" in [t["name"] for t in snap["tool_calls"]]  # (asked, or changed by it)


# --- 13. A command in a shell it starts anew runs at the project (k-copilot-cd) ---------------
# (Copilot 1.0.67: a call that names no shellId gets a new shell at the session's folder.)

SCRATCH_LINE = "cd .koloni/tmp/w2; python a.py"
SCRATCH_DELETE = "Remove-Item -Recurse -Force .koloni/tmp/w2"
CONTROL = "cd .koloni/tmp/w2; python b.py"  # (each test's control: from a new shell, it runs)
# (A version whose shell was measured, `model_native.SHELL_READ`, and that runs natively: its
# protocol-3 version measured, `cli_surface.json`.)
READ = "1.0.105"


def scratch(project_dir):
    (project_dir / ".koloni" / "tmp" / "w2").mkdir(parents=True)


def judged_but_control(client):
    """The judge, its "fine" for the control alone (a program in the scratch: judged, 0.2.1)."""
    return judged(client, {CONTROL: "fine"})


def control_ran(snap, judge, line):
    """The control ran from a new shell at the project's root, on the judge's fine; `line` was
    judged after it and refused."""
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"][:1]] == [
        (CONTROL, ".", "exited")
    ]
    assert judge.asked == [CONTROL, line]
    return refused(snap, line)


def not_run_in_scratch(snap, judge):
    """SCRATCH_LINE where its shell is not known to start at the project: where its `cd` lands is
    not known, so it may change `.koloni` - KOLONİ's code limit, the judge never asked (0.2.1)."""
    (row,) = [c for c in snap["commands"] if c["command"] == SCRATCH_LINE]
    told = next(t for t in snap["tool_calls"] if t["id"] == row["tool_call_id"])["result"]
    assert (row["status"], told) == ("refused", NOT_RUN.format(why=KOLONI_WRITE)), (row, told)
    assert row["cwd"] is None and SCRATCH_LINE not in judge.asked
    return row


@pytest.mark.parametrize(
    "args",
    [{}, {"description": "Run it", "mode": "sync", "initial_wait": 30, "detach": False}],
    ids=["its-command-alone", "as-a-model-calls-it"],
)
def test_at_full_auto_work_in_the_scratch_from_a_new_shell_runs_unasked(
    args,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": SCRATCH_LINE, "args": args}, {"say": "ok"}], version=READ
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("shell", APPROVE)]
    nothing_was_asked(snap, statuses)
    assert [(c["command"], c["cwd"], c["status"]) for c in snap["commands"]] == [
        (SCRATCH_LINE, ".", "exited")
    ]


@pytest.mark.judge
def test_from_a_new_shell_a_delete_in_the_scratch_is_still_judged(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (Never let by unjudged: 1.0.67 has no sandbox, and a junction a script makes there after
    # the look is followed by the delete - `commands.scratch_delete_only`.)
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": CONTROL}, {"shell": SCRATCH_DELETE}, {"say": "ok"}], version=READ
    )
    judge = judged_but_control(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = control_ran(snap, judge, SCRATCH_DELETE)
    assert (asked["cwd"], asked["danger"]) == (".", "Deletes files or disks.")
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


@pytest.mark.judge
def test_a_new_shell_is_kolonis_own_word_never_one_copilot_or_its_model_sends(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    # (A "new_shell" in its request is not read, nor one in its model's arguments: a key not
    # known, its shell not known to be new - `_permit` writes KOLONİ's own last.)
    scratch(project_dir)
    client, provider = copilot_native(
        [
            {
                "ask": {
                    "kind": "shell",
                    "fullCommandText": SCRATCH_LINE,
                    "shellType": "powershell",
                    "new_shell": True,
                    "at_root": True,
                },
                "tool": "powershell",
                "args": {"command": SCRATCH_LINE, "new_shell": True, "at_root": True},
            },
            {"say": "ok"},
        ],
        version=READ,
    )
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.parametrize(
    "steps",
    [
        [{"shell": SCRATCH_LINE, "args": {"shellId": "1"}}],
        [{"shell": "pytest -q", "args": {"shellId": "2"}}, {"shell": SCRATCH_LINE}],
        [{"shell": SCRATCH_LINE, "args": {"shell_id": "1"}}],
        [{"shell": SCRATCH_LINE, "args": {"session": "1"}}],
        [{"shell": SCRATCH_LINE, "start": "after"}],
        [{"shell": SCRATCH_LINE, "start": "none"}],
        [{"shell": SCRATCH_LINE, "parent": "call_x"}],
    ],
    ids=[
        "names-its-shell",
        "an-earlier-call-named-one",
        "named-another-way",
        "a-key-not-known",
        "start-after-the-request",
        "no-start",
        "in-a-sub-agent",
    ],
)
@pytest.mark.judge
def test_where_its_shell_is_not_known_to_be_new_work_in_the_scratch_is_not_run(
    steps,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    scratch(project_dir)
    client, provider = copilot_native([{"shell": CONTROL}, *steps, {"say": "ok"}], version=READ)
    judge = judged(client, default="fine")
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", APPROVE)] * len(steps) + [("shell", REJECT)]
    assert snap["commands"][0]["command"] == CONTROL and snap["commands"][0]["status"] == "exited"
    assert CONTROL in judge.asked


@pytest.mark.judge
@pytest.mark.parametrize(
    "line", ["cd ..; Remove-Item -Recurse x", "cd .claude; Set-Content settings.json x"]
)
def test_from_a_new_shell_a_cd_out_of_the_project_or_into_a_protected_folder_is_still_judged(
    line,
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": CONTROL}, {"shell": line}, {"say": "ok"}], version=READ
    )
    judge = judged_but_control(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = control_ran(snap, judge, line)
    assert asked["cwd"] == "." and judge.facts[line], judge.facts
    assert answers(copilot_native) == [("shell", APPROVE), ("shell", REJECT)]


@pytest.mark.judge
@pytest.mark.parametrize("told", [{"version": "1.0.103"}, {}], ids=["an-earlier-one", "another"])
def test_on_a_copilot_whose_shell_was_not_read_work_in_the_scratch_is_not_run(
    told,
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # (By its own `status.get`; one that does not say runs the old way, `test_cli_surface`.
    # Before the run its version is waited for, VERSION_SECONDS, a fake's start with it: at 1 s a
    # loaded CI runner went past it, ran the old way and was let run - three times in two days.)
    monkeypatch.setattr(app.llm.model_native, "VERSION_SECONDS", scaled(10.0))
    scratch(project_dir)
    client, provider = copilot_native([{"shell": SCRATCH_LINE}, {"say": "ok"}], **told)
    judge = judged(client)
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert judge.asked == [] and answers(copilot_native) == [("shell", REJECT)]


@pytest.mark.judge
@pytest.mark.parametrize(
    "told", [{"version": READ}, P4], ids=["its-own-new-shell", "kolonis-prefix-at-its-hook"]
)
def test_in_a_working_copy_a_command_is_judged_at_its_root_only_where_kolonis_prefix_put_it(
    told,
    copilot_native,
    wait_run,
    project_dir,
    monkeypatch,  # noqa: F811
):
    # (Protocol 4: KOLONİ's prefix puts it at the worktree's root, judged there as a Claude Code
    # Bash's in its worktree - judged there, its "fine" runs it. Protocol 3: its own new shell was
    # read in the project only, so in a worktree where it runs is not known - not run, KOLONİ's
    # limit. K3a: the Coder works on a branch of a git project; where git holds none it works in the
    # project.)
    from tests.test_native_copies import LEAD, begin

    git_project(project_dir, monkeypatch)
    scratch(project_dir)
    client, provider = copilot_native(
        [{"shell": SCRATCH_LINE}, {"say": "ok"}], default_steps=LEAD, **told
    )
    judge = judged(client, default="fine")
    cid, run_id = begin(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    if told is P4:
        assert next(a for a in snap["agents"] if a["name"] == "Coder")["copy"]["state"] == "own"
        assert answers(copilot_native) == [("hook", APPROVE)] and judge.asked == [SCRATCH_LINE]
        assert [(c["command"], c["cwd"]) for c in snap["commands"]] == [(SCRATCH_LINE, ".")]
        return
    asked = not_run_in_scratch(snap, judge)
    assert asked["danger"].startswith("Climbs out of .koloni/tmp")
    assert answers(copilot_native) == [("shell", REJECT)]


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
    assert "a patch piped into apply_patch in the shell) is judged as a command" in (
        CopilotNativeClient.rules
    )


def test_a_patch_of_several_files_that_moves_one_or_names_one_twice_is_declined_whole():
    made = {"after": {"path": "C:/p/a.txt", "content": "x"}}
    gone = {"before": {"path": "C:/p/b.txt", "content": "y"}}
    assert [tool for tool, _input in _edits_patch([made, gone], {})] == ["Write", "Edit"]
    for other in (
        {
            "before": {"path": "C:/p/b.txt", "content": ""},
            "after": {"path": "C:/p/c.txt", "content": ""},
        },  # a move
        {"after": {"path": "C:/p/a.txt", "content": "z"}},  # a file twice
        {"after": {"path": "C:/p/b.txt"}},
        {},
    ):  # no content, nothing named
        assert _edits_patch([made, other], {}) == [], other


def test_an_unasked_patch_names_only_the_files_its_lines_say():
    # (A break only Python's splitlines knows is no line of the patch: b.txt is a.txt's text.)
    from app.llm.model_native import _written

    for sep in ("\u2028", "\x85"):
        text = f"*** Begin Patch\n*** Add File: a.txt\n+x{sep}*** Add File: b.txt\n*** End Patch"
        item = _written("apply_patch", "c", text, False, True)["item"]
        assert item["unasked"] == ["a.txt"] and item["parts"] == ["c:0"], sep


# (0.2.0: at Auto-edit an ordinary file is written at once; a file that steers agents keeps its diff
# card - so do the apply_patch cards below.)
# (under .github: an instruction file alone is written unasked at Full auto)
UPDATE_AGENTS = UPDATE_HELLO.replace("hello.py", ".github/AGENTS.md")
TWO_STANDING = TWO.replace("a.txt", ".github/AGENTS.md").replace("b.txt", ".github/CLAUDE.md")


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_a_one_file_apply_patch_is_its_file_card(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    written = project_dir / ".github" / "AGENTS.md"
    written.parent.mkdir()
    written.write_text("print('hi')\n", encoding="utf-8")
    client, provider = copilot_native(
        [{"patch": f"*** Begin Patch\n{UPDATE_AGENTS}\n*** End Patch"}, {"say": "Patched."}]
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    card = proposed(client, cid, ".github/AGENTS.md")
    assert "+print('hello')" in card["diff"]
    assert written.read_text(encoding="utf-8") == "print('hi')\n"  # nothing before the yes
    client.post(f"/api/file-changes/{card['id']}/approve")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("write", APPROVE)]
    assert written.read_text(encoding="utf-8") == "print('hello')\n"
    assert [(f["path"], f["status"]) for f in snap["file_changes"]] == [
        (".github/AGENTS.md", "applied")
    ]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_a_two_file_apply_patch_is_asked_file_by_file_and_both_are_taken_in(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"patch": TWO_STANDING}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    for path, made in ((".github/AGENTS.md", "a"), (".github/CLAUDE.md", "b")):
        card = proposed(client, cid, path)
        assert f"+made {made}" in card["diff"]
        assert not (project_dir / ".github/AGENTS.md").exists()  # nothing before every file's yes
        client.post(f"/api/file-changes/{card['id']}/approve")
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(copilot_native) == [("write", APPROVE)]
    assert sorted((f["path"], f["status"]) for f in snap["file_changes"]) == [
        (".github/AGENTS.md", "applied"),
        (".github/CLAUDE.md", "applied"),
    ]
    assert (project_dir / ".github/CLAUDE.md").read_text(encoding="utf-8") == "made b\n"
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


@pytest.mark.usefixtures("p3_natively_where_it_asks")
def test_one_refused_file_of_an_apply_patch_refuses_it_all(
    copilot_native,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider = copilot_native([{"patch": TWO_STANDING}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    client.post(f"/api/file-changes/{proposed(client, cid, '.github/AGENTS.md')['id']}/approve")
    client.post(f"/api/file-changes/{proposed(client, cid, '.github/CLAUDE.md')['id']}/reject")
    snap = wait_run(client, cid, run_id)
    assert answers(copilot_native) == [("write", REJECT)]
    assert not (project_dir / ".github/AGENTS.md").exists()
    assert not (project_dir / ".github/CLAUDE.md").exists()
    # (the one approved is closed as never made: its patch was declined)
    assert sorted((f["path"], f["status"]) for f in snap["file_changes"]) == [
        (".github/AGENTS.md", "failed"),
        (".github/CLAUDE.md", "rejected"),
    ]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]
