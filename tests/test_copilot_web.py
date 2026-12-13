"""GitHub Copilot and the web (k-copilot-web, 0.1.14).

A: Copilot reads a page for read_page (`CopilotRead`), after Claude Code and Codex - each read is a
premium request of the user's plan; it never searches (measured 13 Dec 2026: it has no search tool).
Its reading counts only where its stream shows ONE `web_fetch` of that very address that succeeded -
denied, its model answered from memory all the same (measured).
No test runs a real CLI, model or network (`fake_cli.py`).
"""

import json
import sys
from pathlib import Path

import pytest

from app.llm.model_cli import ClaudeSearch, CodexSearch
from app.llm.model_cli_read import ClaudeRead, CodexRead, CopilotRead
from app.llm.model_client import OwnStop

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

    return make, lambda: json.loads(record.read_text(encoding="utf-8"))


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
    assert Path(seen["env"]["COPILOT_HOME"]).parent == Path(record()["cwd"])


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
        [{"url": URL, "failed": True}],  # no leave (or a redirect elsewhere): it answers from memory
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


def test_copilot_reads_last_and_never_searches(client):
    from app.llm.providers import READERS, search_clients

    client.headers.update(ORIGIN)
    for body in (
        # First in the user's order, on a token of its own...
        {"name": "My Copilot", "kind": "copilot_cli", "default_model": "fusion", "api_key": TOKEN},
        {"name": "My Claude", "kind": "claude_cli", "default_model": "m"},
        # ...and one on a model server of the user's: it reads nothing.
        {
            "name": "Copilot here",
            "kind": "copilot_cli",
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
