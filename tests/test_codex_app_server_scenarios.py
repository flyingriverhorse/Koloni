"""Native Codex over its app-server (slice 89a): at Full access every command and patch it asks
about is answered by KOLONİ (`AgentRunner._approve`); what it does is on record as before. How it
is started, and its own review: `test_codex_own_check.py`."""

import asyncio
import json
import time
from functools import partial
from pathlib import Path

import pytest

from app.llm import model_native, raw
from app.llm.delivery import NOT_SENT, TAKEN, UNKNOWN
from app.llm.model_native import (
    ASK_WITH_KOLONI,
    ASKS_USER,
    DECLINED_WHY,
    CodexNativeClient,
    _files,
    _heredoc_patch,
    _unwrapped,
)
from tests.conftest import scaled
from tests.test_attachment_agents import FAKE_CODEX, answered, plan, record
from tests.test_chat_flow import text
from tests.test_claude_native import nothing_was_asked
from tests.test_native_agent import native_app, start  # noqa: F401  (a fixture)
from tests.test_spawn import role_id, spawn

RUN = "item/commandExecution/requestApproval"
PATCH = "item/fileChange/requestApproval"
ACCEPT, DECLINE = {"decision": "accept"}, {"decision": "decline"}
ACCOUNT = ("someone@example.com", "acct-4711-not-for-koloni")
FULL = "full_access"


def answers(native_app):  # noqa: F811
    return [(a["method"], a["answer"]) for a in native_app.record()["answers"]]


def watched(client):
    """Every status a run is given from now on."""
    statuses, emit = [], client.app.state.bus.emit

    def watch(conversation_id, run_id, kind, payload):
        if kind.startswith("run."):
            statuses.append(payload["status"])
        return emit(conversation_id, run_id, kind, payload)

    client.app.state.bus.emit = watch
    return statuses


def hello(project_dir):
    return (project_dir / "hello.py").read_text(encoding="utf-8")


def proposed(client, cid, path):
    """The change to `path` waiting for the user, once it is shown."""
    until = time.monotonic() + scaled(10)  # (10 s fell short on CI's macOS, 27 Nov)
    while time.monotonic() < until:
        snap = client.get(f"/api/conversations/{cid}").json()
        waiting = [c for c in snap["file_changes"] if c["status"] == "proposed"]
        if [c["path"] for c in waiting] == [path]:
            return waiting[0]
        time.sleep(0.02)
    raise AssertionError(f"no change to {path} was shown")


# --- 5. Any other request is declined -------------------------------------------------------


def test_every_other_request_of_codexs_is_declined_and_on_record(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"request": "item/tool/requestUserInput", "params": {"questions": []}},
            {"request": "item/permissions/requestApproval", "params": {"permissions": {}}},
            {"request": "mcpServer/elicitation/request", "params": {"serverName": "s"}},
            {"request": "item/tool/call", "params": {"tool": "t", "arguments": {}}},
            # a command's request to write to a terminal, a patch asking for a whole folder, and
            # one for a patch it never said it was making: none of them is answered yes
            {"request": RUN, "params": {"kind": "writeStdin", "command": "y"}},
            {"request": PATCH, "params": {"grantRoot": "C:/"}},
            {"request": PATCH, "params": {}},
            # whose account it is: of such a request only its name is put on record
            {
                "request": "account/chatgptAuthTokens/refresh",
                "params": {"previousAccountId": "acct-4711-not-for-koloni"},
            },
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    told = answers(native_app)
    assert [method for method, _ in told[:4]] == [
        "item/tool/requestUserInput",
        "item/permissions/requestApproval",
        "mcpServer/elicitation/request",
        "item/tool/call",
    ]
    assert told[2][1] == {"action": "decline"}
    assert all("error" in answer for method, answer in told[:4] if "elicitation" not in method)
    assert [answer for _, answer in told[4:7]] == [DECLINE, DECLINE, DECLINE]
    assert "error" in told[7][1]
    declined = [t for t in snap["tool_calls"] if t["status"] == "denied"]
    assert len(declined) == 8 and all("KOLONİ" in t["result"] for t in declined)
    assert json.loads(declined[-1]["arguments"]) == {}
    assert ACCOUNT[1] not in json.dumps(snap)


def test_codexs_own_question_is_declined_and_it_is_told_to_ask_on_kolonis_card(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    """B-204: told in its turn, before the no (after it its turn may be over), as a refused
    patch is told why; and in the no itself."""
    client, provider, _ = native_app(
        [
            {"request": ASKS_USER, "params": {"questions": [{"id": "q", "question": "Strict?"}]}},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    seen = native_app.record()
    assert [s["input"][0]["text"] for s in seen.get("steers", [])] == [
        DECLINED_WHY.format(why=ASK_WITH_KOLONI)
    ], seen
    ((method, answer),) = answers(native_app)
    assert method == ASKS_USER and ASK_WITH_KOLONI in answer["error"]["message"], answer
    assert seen["answers"][0]["steers_before"] == 1
    # its row: declined, and why in plain words
    (row,) = snap["tool_calls"]
    assert (row["name"], row["status"]) == ("codex__item_tool_requestUserInput", "denied")
    assert "ask_user" in row["result"], row["result"]


# --- 6. What it did is on record as before; whose account it is, nowhere ---------------------


def words(snap):
    """What the chat's agents said, in order."""
    return [m["content"] for m in snap["messages"] if m["role"] == "assistant" and m["content"]]


def test_codexs_words_between_its_steps_are_shown_where_it_said_them(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"say": "I take it you want it clearer.", "phase": "commentary", "deltas": True},
            {"run": "python hello.py", "output": "hi\n"},
            {"say": "A helper's own aside.", "phase": "commentary", "thread": "its-agents"},
            {"say": "It runs; I sum up.", "phase": "commentary"},
            {"say": "Done.", "phase": "final_answer", "deltas": True},
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # Its answer is a message of its own also with no step between: what reads the last one
    # (a report, a plan, what is read aloud) has the answer alone.
    assert words(snap) == ["I take it you want it clearer.", "It runs; I sum up.", "Done."]
    (ran,) = snap["tool_calls"]
    first = next(m for m in snap["messages"] if m["role"] == "assistant")
    assert ran["message_id"] == first["id"]  # (its step under the words before it)


@pytest.mark.parametrize("end", [[], [{"error": "it broke"}]], ids=["ended", "failed"])
def test_a_turn_of_commentary_alone_keeps_it_once(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
    end,
):
    client, provider, _ = native_app(
        [
            {"say": "Looking at it.", "phase": "commentary"},
            {"say": "Reading hello.py.", "phase": "commentary"},
            *end,
        ]
    )
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == ("failed" if end else "completed")
    assert words(snap) == ["Looking at it.\n\nReading hello.py."]


def test_a_codex_sub_agents_report_is_its_answer_alone(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, default = native_app(
        [
            {"say": "I will read it first.", "phase": "commentary"},
            # (nor is it with a call that keeps a sentence: `KEEPS`)
            {"koloni": "remember", "args": {"text": "hello.py prints hi.", "about": "hello.py"}},
            {"say": "It prints hi.", "phase": "final_answer"},
        ],
        default_steps=[spawn("Coder", "What does it print?"), text("It prints hi.")],
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    _lead, coder = snap["agents"]
    assert (coder["status"], coder["report"]) == ("completed", "It prints hi.")
    handed = default.calls[1][-1]["content"]
    assert "It prints hi." in handed and "read it first" not in handed, handed
    # (in its own window, as a Claude Code's words between its steps are)
    assert "I will read it first." in [
        m["content"] for m in snap["messages"] if m["agent_id"] == coder["id"]
    ]


def test_a_report_a_cli_wrote_right_before_it_kept_a_sentence_is_the_report(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"say": "It prints hi."},
            {"koloni": "remember", "args": {"text": "hello.py prints hi.", "about": "hello.py"}},
            {"say": "I changed no files."},
        ],
        default_steps=[spawn("Coder", "What does it print?"), text("It prints hi.")],
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    assert snap["agents"][1]["report"] == "It prints hi.\n\nI changed no files."


ASIDE, ANSWER = {"phase": "commentary"}, {"phase": "final_answer"}
HI = {"say": "It prints hi.", **ANSWER}
LOOKED, LOOKED_AGAIN = ({"run": f"python hello.py {n}", "output": "hi\n"} for n in (1, 2))
KEPT = {"koloni": "remember", "args": {"text": "hello.py prints hi.", "about": "hello.py"}}


@pytest.mark.parametrize(
    "script, said, report",
    [
        (
            [HI, LOOKED, {"say": "Wrapped up.", **ASIDE}],
            ["It prints hi.", "Wrapped up."],
            "It prints hi.",
        ),
        ([HI, {"say": "Wrapped up.", **ASIDE}], ["It prints hi.", "Wrapped up."], "It prints hi."),
        (
            [HI, {"say": "You ask why.", **ASIDE}, {"say": "Because of print.", **ANSWER}],
            ["It prints hi.", "You ask why.", "Because of print."],
            "It prints hi.\n\nBecause of print.",
        ),
        ([{"say": "Looking.", **ASIDE}, LOOKED, LOOKED_AGAIN], ["Looking."], "Looking."),
        (
            [HI, KEPT, {"say": "Noting.", **ASIDE}, {"say": "I changed no files.", **ANSWER}],
            ["It prints hi.", "Noting.", "I changed no files."],
            "It prints hi.\n\nI changed no files.",
        ),
        (
            [HI, LOOKED, {"say": "I look again.", **ASIDE}, {"say": "It prints hello.", **ANSWER}],
            ["It prints hi.", "I look again.", "It prints hello."],
            "It prints hello.",
        ),
    ],
    ids=["work-after", "aside-after", "two-answers", "no-answer", "kept", "worked-on"],
)
def test_a_report_is_the_answer_wherever_the_commentary_stands(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
    script,
    said,
    report,
):
    client, provider, _ = native_app(
        script, default_steps=[spawn("Coder", "What does it print?"), text("ok")]
    )
    client.patch(f"/api/roles/{role_id(client, 'Coder')}", json={"provider_id": provider["id"]})
    cid, run_id = start(client, project_dir, None)
    snap = wait_run(client, cid, run_id)
    coder = snap["agents"][1]
    mine = [m["content"] for m in snap["messages"] if m["agent_id"] == coder["id"]]
    assert [one for one in mine if one in said] == said, mine
    assert (coder["status"], coder["report"]) == ("completed", report)


def test_commentary_and_answer_stay_two_in_the_history_a_summary_counts(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # A summary is anchored by how many answers stand before it (`_Summary`): put together here,
    # the count moved and an answer went missing. They are one only as sent (`in_one`).
    client, provider, default = native_app(
        [{"say": "I sum up.", **ASIDE}, {"say": "Done.", **ANSWER}], default_steps=[text("Yes.")]
    )
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    client.patch(f"/api/conversations/{cid}", json={"provider_id": None})
    run = client.post(f"/api/conversations/{cid}/messages", json={"content": "sure?"}).json()["run"]
    snap = wait_run(client, cid, run["id"])
    assert snap["runs"][-1]["status"] == "completed", snap["runs"][-1]["error"]
    history = [m["content"] for m in default.calls[0] if m["role"] == "assistant"]
    assert history == ["I sum up.", "Done."]


def test_what_codex_does_is_on_record_and_its_account_is_nowhere(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"say": "I will fix it."},
            {"write": "hello.py", "content": "print('hello')\n"},
            {"pause": 0.3},
            {"run": "python hello.py", "output": "hello\n"},
            {"pause": 0.3},
            {"mcp": {"server": "docs", "tool": "lookup", "result": "found"}},
            {"web": "python print"},
            {"say": "Fixed."},
        ]
    )
    cli = client.app.state.providers.named["Codex"]
    limits = client.app.state.providers.limits
    cli.on_limits = partial(limits.codex_said, ("codex_cli", None))
    cid, run_id = start(client, project_dir, provider)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # (Not an old chat's Checked row, in the turn's foot: none is written since 0.2.1.)
    assert [
        m["content"] for m in snap["messages"][1:] if m["content"] and m["role"] != "checked"
    ] == ["I will fix it.", "Fixed.", "In the project: hello.py (+1 −1)."]  # (B-205: KOLONİ's line)
    assert [(t["name"], t["status"], t["origin"]) for t in snap["tool_calls"]] == [
        ("edit_file", "succeeded", "cli"),
        ("run_command", "succeeded", "cli"),
        ("docs__lookup", "succeeded", "cli"),
        ("web_search", "succeeded", "cli"),
    ]
    (change,) = snap["file_changes"]
    assert (change["path"], change["kind"], change["status"]) == ("hello.py", "modify", "applied")
    assert "+print('hello')" in change["diff"]
    (ran,) = snap["commands"]
    assert (ran["command"], ran["status"], ran["exit_code"], ran["output"]) == (
        "python hello.py",
        "exited",
        0,
        "hello\n",
    )
    agent = snap["agents"][0]
    assert (agent["input_tokens"], agent["output_tokens"]) == (4000, 120)  # the thread's total
    # what it said of its plan's limits after the turn is the provider's last reading
    reading = client.get(f"/api/providers/{provider['id']}/limits").json()
    assert reading["windows"][0]["used_percent"] == 7
    # account/updated said whose account this is: kept nowhere, shown nowhere
    kept = raw.read(agent["id"])
    for where in (json.dumps(snap), json.dumps(kept), json.dumps(reading)):
        assert not [one for one in ACCOUNT if one in where]
    # B-343: what its turn was asked with (its level, where one is) is in its raw stream, as
    # sent - the prompt left out
    (sent,) = [json.loads(line["text"]) for line in kept["lines"] if line["stream"] == "stdin"]
    assert sent == {"method": "turn/start", "params": native_app.record()["turn"]}


# --- 7. Its line ------------------------------------------------------------------------------


def test_the_bridge_of_kolonis_tools_and_nothing_of_the_users_is_on_its_line(
    native_app,
    wait_run,
    project_dir,
    tmp_path,
    monkeypatch,  # noqa: F811
):
    home = tmp_path / "codex-home"
    home.mkdir()
    (home / "config.toml").write_text('[mcp_servers.mine]\ncommand = "x"\n', encoding="utf-8")
    monkeypatch.setenv("CODEX_HOME", str(home))
    client, provider, _ = native_app([{"say": "hi"}])
    cid, run_id = start(client, project_dir, provider)
    wait_run(client, cid, run_id)
    argv = native_app.record()["argv"]
    settings = [argv[i + 1] for i, a in enumerate(argv) if a == "-c"]
    # a tool of an MCP server of the user's is not one Codex asks about: it is off
    assert "mcp_servers.mine.enabled=false" in settings
    assert "mcp_servers.koloni.enabled=true" in settings and argv[-1] == "app-server"
    assert Path(native_app.record()["thread"]["cwd"]) == project_dir


# --- 8. Its MCP tool calls are asked about too (measured on 0.164.0, 24 Oct 2026) -----------


def test_kolonis_own_tools_are_let_through_and_a_server_of_its_own_is_not(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"koloni": "read_notes"},
            {"mcp": {"server": "docs", "tool": "lookup", "elicit": True, "result": "found"}},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    # KOLONİ's own tool is held to KOLONİ's own rules where it runs: Codex may call it
    assert [answer for _, answer in answers(native_app)] == [
        {"action": "accept", "content": {}},
        {"action": "decline"},
    ]
    assert native_app.record()["results"][0] is not None  # it ran
    (theirs,) = [t for t in snap["tool_calls"] if t["name"] == "docs__lookup"]
    assert theirs["status"] == "failed" and "rejected" in theirs["result"]


# --- 9. What it did without being asked is said to have been ---------------------------------

UNASKED = "ran without KOLONİ being asked (Codex's own rules)"


def test_a_command_and_a_patch_codex_did_without_asking_are_marked_so(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"run": "Get-ChildItem", "output": "hello.py\n", "unasked": True},
            {"write": "hello.py", "content": "changed\n", "unasked": True},
            {"pause": 0.3},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed"  # the turn goes on
    assert answers(native_app) == []
    (ran,) = [t for t in snap["tool_calls"] if t["name"] == "run_command"]
    assert UNASKED in ran["result"]
    assert [
        t
        for t in snap["tool_calls"]
        if UNASKED in (t["result"] or "") and "hello.py" in t["result"]
    ]


def test_a_file_a_patch_takes_in_after_it_was_asked_about_is_marked_unasked(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {"write": "hello.py", "content": "changed\n", "grows": "extra.py"},
            {"pause": 0.3},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert answers(native_app) == [(PATCH, ACCEPT)]
    marked = [t["result"] for t in snap["tool_calls"] if UNASKED in (t["result"] or "")]
    assert len(marked) == 1 and "extra.py" in marked[0]
    assert sorted(c["path"] for c in snap["file_changes"]) == ["extra.py", "hello.py"]


# --- 10. A request asked again ---------------------------------------------------------------


def test_a_request_asked_again_for_the_same_command_is_declined(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app([{"run": "pytest -q", "twice": True}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert answers(native_app) == [(RUN, ACCEPT), (RUN, DECLINE)]
    assert [t for t in snap["tool_calls"] if t["status"] == "denied" and "again" in t["result"]]


# --- 11. KOLONİ's limits, by the command inside its PowerShell line and where it runs --------

WRAPPED = "\"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe\" -Command '{}'"


# Its line when the command holds a single quote (seen live, 24 Oct: B-45).
DOUBLE = '"C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -Command "{}"'


def test_a_line_that_changes_koloni_is_not_run_whatever_its_quotes_or_cwd(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    kept = project_dir / ".koloni" / "copies" / "w2"
    kept.mkdir(parents=True)
    lines = ["rm -rf .koloni/copies/w2", "Remove-Item -Recurse .koloni/copies/w2"]
    client, provider, _ = native_app(
        [
            {"run": lines[0]},
            {"run": "rm -rf w2", "cwd": str(kept.parent)},
            {"run": WRAPPED.format(lines[1])},
            {"run": DOUBLE.format(lines[1].replace(".koloni/copies/w2", "'.koloni/copies/w2'"))},
            {"run": WRAPPED.format("pytest -q")},
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert answers(native_app) == [(RUN, DECLINE)] * 4 + [(RUN, ACCEPT)]
    assert kept.is_dir() and snap["commands"][-1]["command"] == "pytest -q"
    assert [c["status"] for c in snap["commands"]] == ["refused"] * 4 + ["exited"]


def test_a_patch_is_declined_whole_where_one_of_its_files_is_kolonis(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    kept = project_dir / ".koloni" / "copies" / "x.md"
    client, provider, _ = native_app(
        [{"write": "hello.py", "content": "changed\n", "also": [str(kept)]}, {"say": "ok"}]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert answers(native_app) == [(PATCH, DECLINE)]
    assert hello(project_dir) == "print('hi')\n" and not kept.exists()
    assert [c for c in snap["file_changes"] if c["status"] == "applied"] == []


def test_a_powershell_line_in_double_quotes_is_unwrapped_too():
    inner = _unwrapped(DOUBLE.format("Get-Content -LiteralPath 'notes.md' -Raw"))
    assert inner == "Get-Content -LiteralPath 'notes.md' -Raw"
    assert _unwrapped(DOUBLE.format('Write-Output ""hi""')) == 'Write-Output "hi"'
    # What is not one string in double quotes stays the whole line: a shell's
    for whole in (
        DOUBLE.format('Get-Content a.md" "; Remove-Item x'),
        DOUBLE.format('Write-Output `"hi`"'),
    ):
        assert _unwrapped(whole) == whole


# --- 89d: words into its turn while it works -------------------------------------------------


async def steered(client, tmp_path, words="use blue", said_first=False):
    """A native run with `words` steered into it once its turn is open (`said_first`: and it
    has said something): what the steer gave back, the run's usage, what it said, what it
    did, and the run's steer, to try again."""
    doors, said, items = [], [], []

    async def on_text(text):
        said.append(text)

    async def on_item(phase, item):
        items.append((phase, item))

    async def steer():
        while not doors or said_first and not said:
            await asyncio.sleep(0.05)
        return await doors[0](words)

    trying = asyncio.ensure_future(steer())
    usage = await client.run_native(
        "m",
        [{"role": "system", "content": "s"}, {"role": "user", "content": "go"}],
        [],
        str(tmp_path),
        answered,
        on_text,
        on_item,
        on_live=lambda door: door and doors.append(door),
    )
    return await trying, usage, said, items, doors[0]


@pytest.mark.anyio
async def test_a_steer_goes_into_codexs_turn_and_none_after_it_ended(tmp_path):
    client = CodexNativeClient(
        launcher=FAKE_CODEX,
        **plan(tmp_path, [{"say": "working"}, {"await_steer": True}, {"say": "done"}]),
    )
    took, usage, _said, _items, steer = await steered(client, tmp_path)
    assert took.outcome == TAKEN and usage.output_tokens == 120  # (C2: its answer names its turn)
    assert record(tmp_path)["steers"] == [
        {
            "threadId": "thr_1",
            "expectedTurnId": "turn_1",
            "input": [{"type": "text", "text": "use blue", "text_elements": []}],
        }
    ]
    late = await steer("too late")
    assert late.outcome == NOT_SENT  # (its turn is over: nothing is sent)
    assert len(record(tmp_path)["steers"]) == 1


@pytest.mark.anyio
async def test_a_steer_codex_refuses_is_not_sent_and_its_turn_goes_on(tmp_path):
    client = CodexNativeClient(
        launcher=FAKE_CODEX,
        **plan(tmp_path, [{"await_steer": True}, {"say": "done"}], steer="reject"),
    )
    took, usage, said, _items, _steer = await steered(client, tmp_path)
    assert took.outcome == NOT_SENT and usage.output_tokens == 120 and "done" in "".join(said)


@pytest.mark.anyio
@pytest.mark.parametrize(("answers", "outcome"), [("late", TAKEN), ("late_reject", NOT_SENT)])
async def test_a_steer_codex_answers_after_steer_seconds_is_settled_by_that_answer(
    tmp_path, monkeypatch, answers, outcome
):
    # C2: its answer, however late, says what came of it (not a guess once STEER_SECONDS pass).
    monkeypatch.setattr(model_native, "STEER_SECONDS", 0.2)
    client = CodexNativeClient(
        launcher=FAKE_CODEX,
        **plan(tmp_path, [{"await_steer": True}, {"say": "done"}], steer=answers),
    )
    took, _usage, said, _items, _steer = await steered(client, tmp_path)
    assert took.outcome == outcome and "done" in "".join(said)


@pytest.mark.anyio
async def test_a_steer_codex_never_answers_by_its_turns_end_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(model_native, "STEER_SECONDS", 0.2)
    client = CodexNativeClient(
        launcher=FAKE_CODEX,
        **plan(tmp_path, [{"await_steer": True}, {"say": "done"}], steer="never"),
    )
    took, usage, _said, _items, _steer = await steered(client, tmp_path)
    assert took.outcome == UNKNOWN and usage.output_tokens == 120  # (not refused: not known)


# --- 14. A patch it sends as a command (R175) -----------------------------------------------


def heredoc(body, tag="'EOF'", after=""):
    end = tag.strip("'\"")
    return f"apply_patch <<{tag}\n*** Begin Patch\n{body}\n*** End Patch\n{end}{after}"


ADD_B = "*** Add File: b.py\n+print('b')"


def test_a_patch_codex_runs_as_a_command_is_taken_as_a_patch(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [{"run": heredoc(ADD_B), "touches": {"b.py": "print('b')\n"}}, {"say": "Added."}]
    )
    statuses = watched(client)
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert snap["runs"][0]["status"] == "completed", snap["runs"][0]["error"]
    assert answers(native_app) == [(RUN, ACCEPT)]
    nothing_was_asked(snap, statuses)
    assert snap["commands"] == []  # on record as the patch it is, not a command
    assert [(t["name"], t["status"]) for t in snap["tool_calls"]] == [("write_file", "succeeded")]
    assert [(f["path"], f["status"]) for f in snap["file_changes"]] == [("b.py", "applied")]


def test_a_patch_command_with_anything_more_stays_a_command(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    more = heredoc(ADD_B, after="\nrm -rf .koloni/copies")
    client, provider, _ = native_app([{"run": more, "touches": {"b.py": "x"}}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider, FULL)
    wait_run(client, cid, run_id)
    assert answers(native_app) == [(RUN, DECLINE)] and not (project_dir / "b.py").exists()


@pytest.mark.parametrize(
    "command",
    [
        heredoc(ADD_B, tag="EOF"),  # unquoted: $(...) in it would run
        heredoc(ADD_B + "\nEOF\nrm -rf build\n+x"),  # a line ends the heredoc early
        heredoc(ADD_B, after="\nrm -rf build"),  # more after it
        "cd .. && " + heredoc(ADD_B),  # more before it
        heredoc("*** Delete File: a.py\n+x"),  # a deletion with lines
        heredoc("*** Add File: b.py\nprint('b')"),  # a new file's line without its +
        heredoc("*** Frobnicate File: b.py"),  # not a patch's line
        heredoc("*** Add File: ../b.py\n+x"),  # out of the folder it runs in
        heredoc("*** Add File: /b.py\n+x"),  # a whole path
        heredoc("*** Update File: a.py\n*** Move to: ../c.py\n@@\n+y"),
        # Review: Git Bash drops every CR of a `-c` line, so each of these ends the heredoc early.
        *(
            heredoc(f"*** Update File: a.py\n@@\n{line}\ntouch PWNED")
            for line in ("EOF\r\r", "\rEOF", "EO\rF", "E\rOF", "EOF\r")
        ),
        heredoc(ADD_B).replace("\n", "\r\n"),  # (no CR at all, not even in pairs)
        heredoc(ADD_B, after="\u2028"),  # a blank only Unicode calls one
        heredoc(ADD_B, tag="'EÖF'"),  # a delimiter of more than ASCII
        heredoc("*** Update File: a.py\n@@\n *** Add File: x.py\n+x"),  # a header out of place
        heredoc("*** Update File: a.py\n@@\n\t*** End Patch\n+x"),
    ],
)
def test_only_a_whole_quoted_apply_patch_heredoc_is_a_patch(command):
    assert _heredoc_patch(command, "C:/p") is None


def test_an_apply_patch_heredoc_reads_as_codexs_own_patch():
    body = (
        "*** Add File: b.py\n+one\n+two\n*** Update File: a.py\n*** Move to: c.py\n@@\n-x\n+y"
        "\n*** Delete File: d.py"
    )
    changes = _heredoc_patch(heredoc(body, tag='"PATCH"') + "\n", str(Path("C:/p")))
    assert [(Path(p).name, how, diff) for p, how, diff in _files(changes)] == [
        ("b.py", "add", "one\ntwo\n"),
        ("a.py", "update", "@@\n-x\n+y\n"),
        ("c.py", "move from " + str(Path("C:/p") / "a.py"), None),
        ("d.py", "delete", ""),
    ]


def test_a_patch_command_that_fails_in_its_shell_is_on_record_as_a_failed_patch(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    # (PowerShell has no heredoc: the likely end of one there, not measured.)
    client, provider, _ = native_app(
        [{"run": heredoc(ADD_B), "output": "ParserError\n", "exit": 1}, {"say": "It failed."}]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    snap = wait_run(client, cid, run_id)
    assert answers(native_app) == [(RUN, ACCEPT)] and not (project_dir / "b.py").exists()
    assert not [f for f in snap["file_changes"] if f["status"] in ("applied", "in_copy")]
    assert not [t for t in snap["tool_calls"] if t["status"] in ("pending", "running")]


def test_a_patch_command_to_a_place_of_kolonis_is_declined_and_writes_nothing(
    native_app,
    wait_run,
    project_dir,  # noqa: F811
):
    client, provider, _ = native_app(
        [
            {
                "run": heredoc("*** Add File: .koloni/copies/x.md\n+on: push"),
                "touches": {".koloni/copies/x.md": "on: push\n"},
            },
            {"say": "ok"},
        ]
    )
    cid, run_id = start(client, project_dir, provider, FULL)
    wait_run(client, cid, run_id)
    assert answers(native_app) == [(RUN, DECLINE)]
    assert not (project_dir / ".koloni" / "copies" / "x.md").exists()
