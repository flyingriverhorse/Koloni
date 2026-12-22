"""GitHub Copilot and the web (k-copilot-web, 0.2.0).

A: Copilot reads a page for read_page (`CopilotRead`), after Claude Code and Codex - each read is a
premium request of the user's plan; it never searches (measured 13 Dec 2026: it has no search tool).
Its reading counts only where its stream shows ONE `web_fetch` of that very address that succeeded -
denied, its model answered from memory all the same (measured).
B: a NATIVE Copilot - no web tool of its own given - is given KOLONİ's web_search, read_page and
http_request over its bridge, where its role has them and the Tools page has not switched them off;
they run as in a session, under KOLONİ's rules and cards. Claude Code and Codex, which have their
own, are given none of KOLONİ's.
No test runs a real CLI, model or network (`fake_cli.py`, `fake_copilot_headless.py`, `Net`).
"""

import json
import sys
from pathlib import Path

import pytest

from app.llm.model_cli import ClaudeSearch, CodexSearch
from app.llm.model_cli_read import ClaudeRead, CodexRead, CopilotRead
from app.llm.model_client import OwnStop
from app.llm.model_native import ClaudeNativeClient, CodexNativeClient, CopilotNativeClient
from tests.kept_helpers import patch_role, spawn
from tests.test_agy_agent import read_record
from tests.test_chat_flow import text
from tests.test_copilot_agent import copilot_native, start  # noqa: F401  (a fixture)
from tests.test_native_agent import native_app  # noqa: F401  (a fixture)
from tests.test_spawn import begin, reads_only, step
from tests.test_web_tool_scenarios import Net, results

FAKE = [sys.executable, str(Path(__file__).with_name("fake_cli.py"))]
URL = "https://docs.example.com/guide?page=2"
OTHER = "https://evil.example.net/"
TOKEN = "ghp-koloni-test-token"
ORIGIN = {"Origin": "http://127.0.0.1:8790"}


@pytest.fixture
def copilot(tmp_path):
    record, plan = tmp_path / "record.json", tmp_path / "plan.json"

    def make(model="fusion", api_key=TOKEN, **plan_fields):
        plan.write_text(json.dumps({"record": str(record), **plan_fields}), encoding="utf-8")
        return CopilotRead(
            None,
            model,
            20.0,
            launcher=FAKE,
            env={"FAKE_CLI_PLAN": str(plan)},
            api_key=api_key,
        )

    return make, lambda: read_record(record)


# --- A. Copilot reads a page ----------------------------------------------------------------


@pytest.mark.anyio
async def test_copilot_reads_with_web_fetch_alone_for_that_host_in_an_empty_home(
    copilot, monkeypatch
):
    # Nothing of the machine's own Copilot or GitHub set-up reaches it.
    monkeypatch.setenv("GH_TOKEN", "the-users-own")
    monkeypatch.setenv("COPILOT_MODEL", "the-users-own")
    make, record = copilot
    reader = make(answer="It says: pip install it.", reads=[{"url": URL}])
    assert await reader.read(URL, "install?") == "It says: pip install it."
    # The line measured on 13 Dec 2026, but the prompt on stdin (as its session's) and its token
    # named as a secret to keep out of its output.
    assert record()["argv"] == [
        "--output-format",
        "json",
        "--available-tools",
        "web_fetch",
        "--allow-tool",
        "web_fetch",
        "--allow-url",
        "docs.example.com",
        "--disable-builtin-mcps",
        "--no-custom-instructions",
        "--no-auto-update",
        "--no-ask-user",
        "--secret-env-vars=COPILOT_GITHUB_TOKEN",
        "--model",
        "fusion",
    ]
    assert f"Address: {URL}\nQuestion: install?" in record()["stdin"]
    assert record()["files"] == {} and "koloni-read-" in record()["cwd"]
    seen = record()["copilot"]
    assert seen["home_was_empty"] and seen["github_tokens"] == []
    assert set(seen["env"]) == {"COPILOT_HOME", "COPILOT_GITHUB_TOKEN"}
    assert seen["env"]["COPILOT_GITHUB_TOKEN"] == TOKEN
    home = Path(seen["env"]["COPILOT_HOME"])  # (by name: macOS's /var is /private/var to it)
    assert (home.name, home.parent.name) == ("home", Path(record()["cwd"]).name)


@pytest.mark.anyio
async def test_without_a_token_it_signs_in_by_gh_and_names_no_secret(copilot):
    make, record = copilot
    assert await make(api_key=None, answer="x", reads=[{"url": URL}]).read(URL, "q") == "x"
    assert "COPILOT_GITHUB_TOKEN" not in record()["copilot"]["env"]
    assert not [a for a in record()["argv"] if a.startswith("--secret-env-vars")]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reads",
    [
        [
            {"url": URL, "failed": True}
        ],  # no leave (or a redirect elsewhere): it answers from memory
        [],  # it read nothing
        [{"url": OTHER}],
        [{"url": URL}, {"url": URL}],  # not the one read measured
    ],
)
async def test_copilots_answer_without_that_one_read_does_not_count(copilot, reads):
    make, _record = copilot
    assert await make(answer="The page documents it.", reads=reads).read(URL, "q") is None


@pytest.mark.anyio
@pytest.mark.parametrize("stray", [{"url": OTHER}, {"url": URL, "name": "powershell"}])
async def test_a_copilot_that_does_something_else_is_stopped_there(copilot, stray):
    """It would go on for two minutes (`hang_after`): stopped as the stream shows it stray."""
    make, _record = copilot
    assert await make(answer="x", reads=[stray], hang_after=True).read(URL, "q") is None


@pytest.mark.anyio
async def test_no_address_with_a_host_is_given_to_copilot(copilot):
    make, record = copilot
    with pytest.raises(OwnStop, match="no address with a host"):
        await make(answer="x", reads=[{"url": URL}]).read("https:///no-host", "q")


def test_no_test_starts_the_real_copilot_to_read():
    """The guard of conftest.py covers it (it is one of `_Searches`): never the app alias."""
    with pytest.raises(OwnStop, match="a test reached a real CLI"):
        CopilotRead(None, "fusion")._command()


def _stream(*events) -> str:
    return "".join(json.dumps(event) + "\n" for event in events)


def _start(url=URL, name="web_fetch", call="c1"):
    data = {"toolCallId": call, "toolName": name, "arguments": {"url": url, "max_length": 5000}}
    return {"type": "tool.execution_start", "data": data}


def _complete(call="c1", **done):
    return {"type": "tool.execution_complete", "data": {"toolCallId": call, **done}}


DENIED = {"success": False, "error": {"message": "Permission denied because no interactive user"}}
READ = {"success": True, "result": {"content": f"Contents of {URL}:\nthe page"}}


@pytest.mark.parametrize(
    "events, counts",
    [
        ([_start(), _complete(**READ)], (True, False)),  # as measured
        ([_start(), _complete(**DENIED)], (False, False)),  # no leave, or a redirect elsewhere
        ([_start(), _complete(result={"content": "x"})], (False, False)),  # `success` missing
        ([_start(), _complete(success="true")], (False, False)),  # (only the very word true)
        ([_start(url=OTHER), _complete(**READ)], (False, True)),
        ([_start(url=URL + "#top"), _complete(**READ)], (False, True)),  # not that very address
        ([_start(), _complete(**READ), _start(name="powershell", call="c2")], (True, True)),
        ([_start(name="tool_search_tool"), _start(call="c2")], (False, True)),
        ([_start(), _complete(**READ), _start(call="c2")], (True, True)),  # one read, not two
        ([_complete(**READ)], (False, False)),  # a complete with no start of its
    ],
)
def test_what_copilots_stream_shows(events, counts):
    assert CopilotRead()._reads(_stream(*events), URL) == counts


def test_copilots_answer_is_its_last_message_with_words():
    said = _stream(
        {"type": "assistant.message", "data": {"content": "", "toolRequests": [{}]}},
        _start(),
        _complete(**READ),
        {"type": "assistant.message", "data": {"content": "It says so."}},
        {"type": "result", "exitCode": 0},
    )
    assert CopilotRead()._read(said)[0] == "It says so."


def test_copilots_reading_is_only_what_it_said_after_the_fetch():
    """A run that ends right after its fetch has no reading: what it said before it is not one."""
    before = {"type": "assistant.message", "data": {"content": "I'll fetch that page."}}
    said = _stream(before, _start(), _complete(**READ), {"type": "result", "exitCode": 0})
    assert CopilotRead()._read(said)[0] is None
    assert CopilotRead()._read(_stream(before))[0] is None  # (no fetch at all)


def test_copilot_reads_last_and_never_searches(client):
    from app.llm.providers import READERS, search_clients

    client.headers.update(ORIGIN)
    for body in (
        # First in the user's order, on a token of its own...
        {
            "name": "My Copilot",
            "kind": "copilot_cli",
            "mode": "session",
            "default_model": "fusion",
            "api_key": TOKEN,
        },
        {"name": "My Claude", "kind": "claude_cli", "default_model": "m"},
        # ...and one on a model server of the user's: it reads nothing.
        {
            "name": "Copilot here",
            "kind": "copilot_cli",
            "mode": "session",
            "base_url": "http://127.0.0.1:9/v1",
            "default_model": "qwen",
        },
        {"name": "My Codex", "kind": "codex_cli", "default_model": "m"},
    ):
        made = client.post("/api/providers", json=body)
        assert made.status_code == 201, made.text
    factory = client.app.state.session_factory
    readers = search_clients(factory, READERS)
    assert [type(one) for one in readers] == [ClaudeRead, CodexRead, CopilotRead]
    copilot = readers[-1]
    assert (copilot._model, copilot._api_key, copilot._base_url) == ("fusion", TOKEN, None)
    assert [type(one) for one in search_clients(factory)] == [ClaudeSearch, CodexSearch]


def test_a_reader_runs_only_on_a_model_the_user_left_on(client):
    """A Copilot with every Fast model off and no default was built with no model: a read then ran
    on whatever Copilot picked - a premium request on a model KOLONİ does not know. Now: its Fast
    tier, its default, else the first of its list left on in the user's order - and with none, it
    is no reader. Claude Code and Codex alike."""
    from app.db.models import Provider
    from app.llm.providers import READERS, routing_of, search_clients

    client.headers.update(ORIGIN)
    models = [
        {"name": "gpt-fast", "tier": "fast", "enabled": False},
        {"name": "opus", "enabled": False},
        {"name": "fusion"},
    ]
    made = {}
    for kind in ("copilot_cli", "claude_cli", "codex_cli"):
        body = {"name": kind, "kind": kind, "models": models}
        if kind == "copilot_cli":
            body |= {
                "api_key": TOKEN,
                "models": [*models[:2], {"name": "fusion", "routing": "fast"}],
            }
        done = client.post("/api/providers", json=body)
        assert done.status_code == 201, done.text
        made[kind] = done.json()["id"]
    factory = client.app.state.session_factory

    def readers():
        return [(type(one), one._model) for one in search_clients(factory, READERS)]

    assert readers() == [(ClaudeRead, "fusion"), (CodexRead, "fusion"), (CopilotRead, "fusion")]
    copilot = search_clients(factory, READERS)[-1]
    with factory() as session:
        provider = session.get_one(Provider, made["copilot_cli"])
        assert routing_of(provider, "fusion") == "fast" == copilot._routing  # (still sent)
    # Nothing left on: none of them reads - never on a model of the CLI's own choosing.
    for kind in made:
        off = [{**one, "enabled": False} for one in models]
        assert client.patch(f"/api/providers/{made[kind]}", json={"models": off}).status_code == 200
    assert readers() == [] and search_clients(factory) == []


def test_a_cli_with_no_list_and_no_default_model_neither_reads_nor_searches(client):
    # (it ran on the CLI's own model before - one KOLONİ does not know, never one left on)
    from app.llm.providers import READERS, search_clients

    client.headers.update(ORIGIN)
    for kind in ("claude_cli", "codex_cli", "copilot_cli"):
        done = client.post("/api/providers", json={"name": kind, "kind": kind})
        assert done.status_code == 201, done.text
    factory = client.app.state.session_factory
    assert search_clients(factory, READERS) == [] and search_clients(factory) == []


# --- B. a native Copilot is given KOLONİ's web tools ----------------------------------------

BRIDGED = {"koloni-web_search", "koloni-read_page", "koloni-http_request"}


def test_a_native_copilot_is_given_kolonis_web_tools_and_none_of_its_own(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = copilot_native([{"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    given = copilot_native.record()["create"]["tools"]["availableTools"]
    assert set(given) >= BRIDGED  # (the Orchestrator's role has them all)
    assert {"web_search", "read_page", "http_request"} <= set(copilot_native.record()["tools"])
    assert "web_fetch" not in given and "web_search" not in given  # (its own: not yet)


def test_a_web_tool_switched_off_is_not_given_to_a_native_copilot(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
):
    client, provider = copilot_native([{"say": "ok"}])
    for tool in ("web_search", "http_request"):  # (read_page goes off with http_request)
        off = client.put(f"/api/builtin-tools/{tool}", json={"on": False}, headers=ORIGIN)
        assert off.status_code == 200, off.text
    cid, run_id = start(client, project_dir, provider)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    assert not BRIDGED & set(copilot_native.record()["create"]["tools"]["availableTools"])


@pytest.mark.parametrize("role, web", [("Reviewer", False), ("Researcher", True)])
def test_a_native_copilot_is_given_kolonis_web_tools_only_where_its_role_has_them(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    role,
    web,
):
    client, provider = copilot_native(
        [{"say": "ok"}], default_steps=[step(spawn(role)), text("done")]
    )
    # (a Reviewer that only reads, its Run commands unticked: started natively, read-only)
    tools = {"tools": reads_only(client)} if role == "Reviewer" else {}
    assert patch_role(client, role, provider_id=provider["id"], **tools).status_code == 200
    cid, run_id = begin(client, project_dir, mode="full_auto")
    agents = wait_run(client, cid, run_id, timeout=40)["agents"]  # (two agents, a CLI started)
    assert [a["status"] for a in agents] == ["completed", "completed"], agents
    given = set(copilot_native.record()["create"]["tools"]["availableTools"])
    assert (BRIDGED & given) == (BRIDGED if web else set())


def test_a_bridged_http_request_with_a_body_is_judged_as_any_agents(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
):
    net = Net(monkeypatch)
    url = "https://docs.example.com/guide"
    client, provider = copilot_native(
        # (at Full auto a bare GET goes unasked; one that sends a body goes to Full auto's judge -
        # none here: it runs, and its row says so - 0.2.1's k-ag-kartsiz)
        [
            {"koloni": "http_request", "args": {"method": "POST", "url": url, "body": "x"}},
            {"say": "ok"},
        ],
    )
    cid, run_id = start(client, project_dir, provider, mode="full_auto")
    snap = wait_run(client, cid, run_id)
    ((status, _said),) = results(snap, "http_request")
    (sent,) = [t for t in snap["tool_calls"] if t["name"] == "http_request"]
    assert status == "succeeded" and "could not look" in sent["why_asked"]
    assert '"docs.example.com"' in sent["why_asked"] and snap["web_requests"] == []
    assert [method for method, _url, _ip in net.asked] == ["POST"]


def test_claude_code_and_codex_native_are_given_none_of_kolonis_web_tools(
    native_app,  # noqa: F811
    wait_run,
    project_dir,
):
    assert (CopilotNativeClient.own_web, getattr(CodexNativeClient, "own_web", True)) == (
        False,
        True,
    )
    assert getattr(ClaudeNativeClient, "own_web", True)  # (WebSearch / WebFetch of its own)
    client, provider, _ = native_app([{"koloni": "read_notes"}, {"say": "ok"}])
    cid, run_id = start(client, project_dir, provider)
    assert wait_run(client, cid, run_id)["runs"][0]["status"] == "completed"
    offered = set(native_app.record()["tools"])
    assert "read_notes" in offered and not {"web_search", "read_page", "http_request"} & offered


CALLS_IT = {"koloni": "http_request", "args": {"method": "GET", "url": "https://docs.example.com/"}}


@pytest.mark.parametrize("unasked", [False, True])  # (asking its leave first, as measured; or not)
@pytest.mark.parametrize("why", ["switched off", "not its role's"])
def test_a_native_copilot_not_given_http_request_cannot_call_it_by_name(
    copilot_native,  # noqa: F811
    wait_run,
    project_dir,
    monkeypatch,
    why,
    unasked,
):
    net = Net(monkeypatch)
    call = {**CALLS_IT, "unasked": unasked}
    if why == "switched off":  # (the Orchestrator's role has it)
        client, provider = copilot_native([call, {"say": "ok"}])
        off = client.put("/api/builtin-tools/http_request", json={"on": False}, headers=ORIGIN)
        assert off.status_code == 200, off.text
        cid, run_id = start(client, project_dir, provider)
    else:  # a Reviewer: no web tool in its role
        client, provider = copilot_native(
            [call, {"say": "ok"}], default_steps=[step(spawn("Reviewer")), text("done")]
        )
        reads = reads_only(client)  # (Run commands unticked: started natively, read-only)
        assert (
            patch_role(client, "Reviewer", provider_id=provider["id"], tools=reads).status_code
            == 200
        )
        cid, run_id = begin(client, project_dir, mode="full_auto")
    snap = wait_run(client, cid, run_id, timeout=40)
    seen = copilot_native.record()
    assert "koloni-http_request" not in seen["create"]["tools"]["availableTools"]
    assert "http_request" not in seen["tools"]
    assert net.asked == [] and snap["web_requests"] == []
    assert not [t for t in snap["tool_calls"] if t["name"] == "http_request"]
    if not unasked:  # (not one it was offered: refused as it asks, so it is never called)
        assert [(a["kind"], a["result"]["kind"]) for a in seen["answers"]] == [("hook", "reject")]
        assert seen["results"] == []
        return
    # Refused at KOLONİ's own tool server, whatever Copilot's leave said.
    ((refused,),) = [r["content"] for r in seen["results"] if r.get("isError")]
    assert "http_request is not one of the tools offered here" in refused["text"]
