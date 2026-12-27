import json
import os
import subprocess
import sys

import httpx2
import pytest

from app.config import REPO_ROOT
from app.llm.model_client import (
    CUT_OFF,
    REACH_CONNECT,
    ModelUnavailable,
    OpenAICompatClient,
    redact_urls,
    safe_url,
)
from tests.conftest import scaled
from tests.fakes import sse_body

pytestmark = pytest.mark.anyio


def client_for(handler) -> OpenAICompatClient:
    # Not llama-server: its `/props` (slice 59b) is not there.
    def served(request):
        return httpx2.Response(404) if request.url.path == "/props" else handler(request)

    return OpenAICompatClient("http://model/v1", transport=httpx2.MockTransport(served))


def reply(*chunks):
    return lambda request: httpx2.Response(200, content=sse_body(*chunks))


async def collect(client, tools=None):
    seen: list[str] = []

    async def on_delta(t: str) -> None:
        seen.append(t)

    result = await client.stream_step("m", [{"role": "user", "content": "hi"}], tools, on_delta)
    return result, seen


async def test_streams_text_and_usage():
    def handler(request):
        body = json.loads(request.content)
        assert body["stream"] is True and body["stream_options"] == {"include_usage": True}
        assert "tools" not in body
        return httpx2.Response(
            200,
            content=sse_body(
                {"choices": [{"delta": {"content": "Hel"}}]},
                {"choices": [{"delta": {"content": "lo"}}]},
                {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 2}},
            ),
        )

    result, seen = await collect(client_for(handler))
    assert seen == ["Hel", "lo"] and result.content == "Hello"
    assert (result.input_tokens, result.output_tokens) == (7, 2)


async def test_an_agents_messages_in_a_row_are_sent_as_one():
    # (Codex's commentary, then its answer: some models' templates refuse two in a row.)
    sent = []

    def handler(request):
        sent.extend(json.loads(request.content)["messages"])
        return reply({"choices": [{"delta": {"content": "x"}}]})(request)

    called = {"role": "assistant", "content": "Read.", "tool_calls": [{"id": "c1"}]}
    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "I sum up."},
        {"role": "assistant", "content": "Done."},
        called,
        {"role": "tool", "tool_call_id": "c1", "content": "it"},
        {"role": "assistant", "content": "All."},
    ]

    async def on_delta(_text: str) -> None: ...

    await client_for(handler).stream_step("m", history, None, on_delta)
    assert sent == [
        history[0],
        {**called, "content": "I sum up.\n\nDone.\n\nRead."},
        *history[4:],
    ]
    assert history[1]["content"] == "I sum up."  # (what KOLONİ counts its answers in stays)


async def test_missing_usage_is_none():
    result, _ = await collect(client_for(reply({"choices": [{"delta": {"content": "x"}}]})))
    assert result.input_tokens is None and result.output_tokens is None


async def test_assembles_fragmented_tool_calls():
    def call(index, **fields):
        return {"choices": [{"delta": {"tool_calls": [{"index": index, **fields}]}}]}

    handler = reply(
        call(0, id="c1", function={"name": "read_file", "arguments": '{"pa'}),
        call(0, function={"arguments": 'th": "a.py"}'}),
        call(1, id="c2", function={"name": "list_dir", "arguments": "{}"}),
    )
    result, _ = await collect(client_for(handler), tools=[{"type": "function"}])
    assert [(c.id, c.name, c.arguments) for c in result.tool_calls] == [
        ("c1", "read_file", '{"path": "a.py"}'),
        ("c2", "list_dir", "{}"),
    ]


async def test_reasoning_goes_to_thinking_not_content():
    handler = reply(
        {"choices": [{"delta": {"reasoning_content": "hmm"}}]},
        {"choices": [{"delta": {"content": "ok"}}]},
    )
    thinking: list[str] = []

    async def on_thinking(t):
        thinking.append(t)

    async def on_delta(_):
        pass

    result = await client_for(handler).stream_step("m", [], None, on_delta, on_thinking)
    assert result.content == "ok" and thinking == ["hmm"]


async def test_connection_error_is_model_unavailable():
    def handler(request):
        raise httpx2.ConnectError("refused")

    with pytest.raises(ModelUnavailable, match="refused"):
        await collect(client_for(handler))


async def test_http_error_carries_server_message():
    def handler(request):
        return httpx2.Response(500, json={"error": {"message": "context too long"}})

    with pytest.raises(ModelUnavailable, match="context too long"):
        await collect(client_for(handler))


async def test_stream_cut_mid_chunk_is_model_unavailable():
    def handler(request):
        return httpx2.Response(200, content=b'data: {"choices": [{"delta": {"content": "Hel')

    with pytest.raises(ModelUnavailable, match=CUT_OFF):
        await collect(client_for(handler))


async def test_info_discovers_model_and_probes_tools():
    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [{"id": "qwen"}]})
        body = json.loads(request.content)
        assert body["tools"][0]["function"]["name"] == "ping" and body["stream"] is False
        return httpx2.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"id": "x", "function": {"name": "ping", "arguments": "{}"}}
                            ]
                        }
                    }
                ]
            },
        )

    info = await client_for(handler).info()
    assert info.model_id == "qwen" and info.tools_supported is True


async def test_info_reports_no_tool_support_when_probe_answers_in_text():
    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [{"id": "plain"}]})
        return httpx2.Response(
            200, json={"choices": [{"message": {"content": "I would call ping"}}]}
        )

    assert (await client_for(handler).info()).tools_supported is False


async def test_tool_probe_runs_once_per_model():
    probes = 0

    def handler(request):
        nonlocal probes
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [{"id": "qwen"}]})
        probes += 1
        return httpx2.Response(200, json={"choices": [{"message": {"content": ""}}]})

    client = client_for(handler)
    await client.info()
    await client.info()
    assert probes == 1


async def test_info_that_has_nothing_more_to_ask_does_not_fail_on_a_closed_props():
    # As before the closed server was asked once: an agent's start is not failed by `/props`.
    def handler(request):
        if request.url.path == "/props":
            raise httpx2.ConnectError("refused", request=request)
        return httpx2.Response(200, json={"choices": [{"message": {"content": ""}}]})

    client = OpenAICompatClient(
        "http://model/v1", model_id="m", transport=httpx2.MockTransport(handler)
    )
    client._tools_cache["m"] = False
    assert (await client.info()).model_id == "m"


async def test_only_the_health_checks_connection_to_this_machine_is_short():
    # Windows tries a refused connection again for about 2 s: a closed local server's /health
    # took that long (measured 2.2 s). A model's own requests, and a far server's, keep 5 s.
    connects = []

    def handler(request):
        connects.append(
            (request.url.host, request.url.path, request.extensions["timeout"]["connect"])
        )
        return httpx2.Response(404)

    for base in ("https://api.example.com/v1", "http://[::1]:8080/v1", "http://localhost:8080/v1"):
        client = OpenAICompatClient(base, model_id="m", transport=httpx2.MockTransport(handler))
        await client.reach()
    client._tools_cache["m"] = True
    await client.info()  # (this machine's server: its own requests keep 5 s too)
    assert connects == [
        ("api.example.com", "/props", 5.0),
        ("::1", "/props", REACH_CONNECT),
        ("localhost", "/props", REACH_CONNECT),
        ("localhost", "/props", 5.0),
    ]


async def test_an_error_names_no_password_or_key_of_the_address():
    # httpx names the URL it asked in its error, user name and password and all.
    def handler(request):
        if request.url.path.endswith("/models"):
            return httpx2.Response(401, request=request)
        raise httpx2.ConnectError(f"refused for {request.url}?key=k2")

    client = OpenAICompatClient(
        "http://user:s3cret@model/v1", transport=httpx2.MockTransport(handler)
    )
    with pytest.raises(ModelUnavailable) as listed:
        await client.models()
    with pytest.raises(ModelUnavailable) as streamed:
        await collect(client)
    # (The list's answer was a status: said as one, which names no address at all.)
    assert str(listed.value).startswith("model server returned 401")
    assert "http://model/v1/" in str(streamed.value)
    for told in (str(listed.value), str(streamed.value)):
        assert "s3cret" not in told and "user" not in told and "k2" not in told


def test_safe_url_keeps_the_place_and_drops_what_can_be_a_secret():
    assert safe_url("http://user:pass@127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1"
    assert safe_url("https://token@api.example.com/v1") == "https://api.example.com/v1"
    assert safe_url("https://api.example.com/v1?key=abc#frag") == "https://api.example.com/v1"
    assert safe_url("http://[::1]:8080/v1") == "http://[::1]:8080/v1"
    assert safe_url("") == ""
    assert safe_url("tok@not a url?key=1") == "not a url"
    assert (
        redact_urls("for url 'http://a:b@h/v1?key=c' and http://h2/x#y here")
        == "for url 'http://h/v1' and http://h2/x here"
    )


# What `redact_urls` hides of an address: its user name and password, whatever they hold.
HIDDEN = [
    *[
        (f"failed: https://user:{odd}@host/v1?key=k end", "failed: https://host/v1 end")
        for odd in ('pa"ss', "pa ss", "pa'ss", "pa/ss:x", "p@ss", "1234", "/pass", "pa?ss")
    ],
    ("failed: https://:pass@host/v1 end", "failed: https://host/v1 end"),
    ("at https://tok/en@host/v1", "at https://host/v1"),  # (a token with a slash, alone)
    ("https://a:b c@h1/x then https://d:e@h2/y", "https://h1/x then https://h2/y"),
    ("https://user:p@ss@host:8443/v1?key=k", "https://host:8443/v1"),
    ("https://user@host:8080/v1 for a@b.c", "https://host:8080/v1 for a@b.c"),
    (
        "https://user:pw@host/v1 failed, write admin@example.com",
        "https://host/v1 failed, write admin@example.com",
    ),
    ("https://h/x?to=a@b.c", "https://h/x"),
    ("refused: https://u:pw@host:8080/v1?key=k, retry", "refused: https://host:8080/v1, retry"),
]
# And what it keeps: the host as it is, a port, an e-mail address after it, the next line - and
# the mark that ends a sentence after a port.
KEPT = [
    "http://127.0.0.1:11434: refused (a@b.c)",
    "(http://localhost:11434) for a@b.c",
    "http://localhost:11434, ask a@b.c",
    "http://localhost:11434. Mail a@b.c",
    "http://localhost:11434; a@b.c",
    "http://localhost:11434: refused",
    "(http://localhost:11434)",
    "write to admin@example.com",
    "at https://h1/x, write to admin@example.com",
    "at https://h1/x\nwrite to admin@example.com",
    "https://localhost:8080/v1 failed for a@b.c",
    "https://h1:8080/v1 mail admin@example.com",
    "http://127.0.0.1:11434/api",
    "http://127.0.0.1:11434/api: refused (a@b.c)",
    "https://h/@scope/pkg",
    "http://[::1]:8080/v1",
    "http://[::1]:8080/v1 failed, ask a@b.c",
    "https://host/v1: refused, ask admin@corp.com",
    "'https://h1/x'a@b.c",
]


@pytest.mark.parametrize(("said", "shown"), [*HIDDEN, *((one, one) for one in KEPT)])
def test_an_address_in_an_error_loses_its_user_name_and_password_whole_and_nothing_else(
    said, shown
):
    assert redact_urls(said) == shown


def test_an_address_shown_by_itself_loses_a_token_with_a_slash_too():
    assert safe_url("https://tok/en@host/v1") == "https://host/v1"
    assert safe_url("https://user:pa'ss@host:8443/v1?key=k") == "https://host:8443/v1"


def test_reading_a_long_error_for_urls_takes_no_time(tmp_path):
    """16 KB that could make a pattern try every way (one start, many blanks and quotes; many
    starts), each read in a child process with a time limit: a pattern that never ends is cut."""
    script = tmp_path / "read.py"
    script.write_text(
        "import sys, time\n"
        "from app.llm.model_client import redact_urls\n"
        "for text in ('https://a:' + '\" ' * 8000, 'https://a:\"\" ' * 1100):\n"
        "    started = time.perf_counter()\n"
        "    redact_urls(text)\n"
        "    print(time.perf_counter() - started)\n",
        encoding="utf-8",
    )
    done = subprocess.run(
        [sys.executable, str(script)],
        cwd=REPO_ROOT,
        env={**os.environ, "PYTHONPATH": str(REPO_ROOT)},
        capture_output=True,
        text=True,
        timeout=scaled(60),
    )
    assert done.returncode == 0, done.stderr
    took = [float(line) for line in done.stdout.split()]
    assert len(took) == 2 and max(took) < (4 if os.environ.get("CI") else 1), took


async def test_a_call_id_named_as_kolonis_own_gets_one_of_its_own():
    """k-okuyucu-3, N8: KOLONİ trusts its own calls by their names (`koloni_proof_...`: its own
    test run): a model's id is never one."""

    def call(index, id):
        return {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": index,
                                "id": id,
                                "function": {"name": "run_command", "arguments": "{}"},
                            }
                        ]
                    }
                }
            ]
        }

    handler = reply(call(0, "koloni_proof_x"), call(1, "Cli_1"), call(2, "c3"))
    result, _ = await collect(client_for(handler), tools=[{"type": "function"}])
    ids = [c.id for c in result.tool_calls]
    assert ids[2] == "c3" and not any(one.casefold().startswith(("koloni_", "cli_")) for one in ids)


def said(content=None, **choice):
    delta = {} if content is None else {"content": content}
    return "data: " + json.dumps({"choices": [{"delta": delta, **choice}]}) + "\n\n"


async def test_a_stream_that_only_stops_is_an_answer_cut_off_where_its_server_says_how_one_ends():
    """(live, 26 Dec 2026: half a sentence stood as the whole answer)"""

    def stream(*parts):
        return client_for(lambda request: httpx2.Response(200, content="".join(parts)))

    half = said("Half a", finish_reason=None)
    with pytest.raises(ModelUnavailable) as cut:
        await collect(stream(half))
    assert str(cut.value) == CUT_OFF and cut.value.retry_in == 1.0
    # broken off inside a line (seen live: "Unterminated string starting at: line 1 column 11"),
    # also where its server never says an end
    for came in (half, said("Half a")):
        with pytest.raises(ModelUnavailable) as cut:
            await collect(stream(came, 'data: {"choices": [{"del'))
        assert str(cut.value) == CUT_OFF
    # a garbled line in the middle is no end of the connection's
    with pytest.raises(ModelUnavailable, match="unreadable stream"):
        await collect(stream('data: {"choices": [{"del\n\n', half, "data: [DONE]\n\n"))
    usage = 'data: {"choices": [], "usage": {"prompt_tokens": 1}}\n\n'
    for whole in (
        [half, said(finish_reason="stop")],  # (a server that never says [DONE])
        [half, "data: [DONE]\n\n"],
        [half, said(finish_reason="stop"), "data: [DO"],  # (nothing of the answer is missing)
        [half, usage],
        [said("Half a")],  # (a local one that says neither: nothing tells its end)
    ):
        result, _seen = await collect(stream(*whole))
        assert result.content == "Half a", whole
