"""Slice 59b's acceptance set: how full a model's context is, and compaction for local models.
Written before the code (on top of 59a's `ModelInfo.context_window`).

The user: "local için gerekli sıkıştırma sadece". A model's window is found (llama-server's
`/props` `n_ctx`), else the number the user said of it (since 0.2.3 the
model's own, no role's). The last step's input tokens are how full it
is. When a model that does not compact itself (a local / OpenAI-compatible one; not Anthropic's
API nor a CLI, which do their own) passes 75% of its window, before its next step the older part
of what it is sent is summarised by the same model: the system text, every message of the user's
and the last exchange go as they are; the rest becomes one "earlier conversation, summarised"
message. The record is not changed. Unknown window: nothing is compacted.

Contract:
- `PUT /api/model-windows` `context_window`: a whole number, 1,000 to 100,000,000, or null (none said); own page.
- `AgentOut.context_window` (the window used, or null) and `AgentOut.summarised` (how many
  messages its history has had summarised so far; 0).
- A client with `compacts_itself = True` is never compacted by KOLONİ.
- `OpenAICompatClient.info()` reads llama-server's `/props` (beside `/v1`) for `context_window`.
"""

import json

import httpx2
import pytest

from app.config import load_settings
from app.llm.model_client import ModelInfo, OpenAICompatClient
from app.main import create_app
from tests.fakes import ScriptedModel
from tests.keyed import NO_ORIGIN, TestClient
from tests.test_chat_flow import text
from tests.test_spawn import begin, call, say_window, step

ORIGIN = "http://127.0.0.1:8790"
SUMMARISED = "earlier conversation, summarised"


class Windowed(ScriptedModel):
    """A scripted local model with a window of `window` tokens."""

    def __init__(self, steps, window):
        super().__init__(steps)
        self.window = window

    async def info(self) -> ModelInfo:
        return ModelInfo(self.model_id, True, context_window=self.window)

    async def stream_step(self, model_id, messages, tools, on_delta, on_thinking=None, **_more):
        return await super().stream_step(model_id, messages, tools, on_delta, on_thinking)


@pytest.fixture
def windowed(settings_env):
    opened = []

    def make(steps, window=1000):
        model = Windowed(steps, window)
        client = TestClient(create_app(load_settings(settings_env), model=model), base_url=ORIGIN)
        client.__enter__()
        opened.append(client)
        client.headers["Origin"] = ORIGIN
        return client, model

    yield make
    for client in opened:
        client.__exit__(None, None, None)


# A read whose output is old by the third step; the second step fills 80% of a 1000 window.
WORK = [
    step(call("read_file", {"path": "hello.py"}, "r1"), i=100),
    step(call("list_dir", {}, "l1"), i=800),
]


def ran(client, wait_run, project_dir):
    cid, run_id = begin(client, project_dir, mode="full_auto", content="look at hello please")
    return cid, wait_run(client, cid, run_id)


def sent(messages):
    return "\n".join(str(m.get("content")) for m in messages)


def test_past_three_quarters_the_older_part_is_summarised_and_the_record_kept(
    windowed, wait_run, project_dir
):
    client, model = windowed([*WORK, text("SUMMARY: hello.py prints hi"), text("done")])
    cid, snap = ran(client, wait_run, project_dir)
    assert len(model.calls) == 4  # two steps, the summary, the step after it
    asked, after = model.calls[2], model.calls[3]
    assert "print('hi')" in sent(asked)  # the summary is made of the older part
    assert SUMMARISED in sent(after) and "SUMMARY: hello.py prints hi" in sent(after)
    assert "print('hi')" not in sent(after)  # the old read is gone from what is sent...
    assert "look at hello please" in sent(after)  # ...the user's words never are
    assert after[-1]["role"] == "tool"  # the last exchange goes as it was
    # The record is as it was: both tool calls, the user's message.
    assert [t["name"] for t in snap["tool_calls"]] == ["read_file", "list_dir"]
    assert any(m["content"] == "look at hello please" for m in snap["messages"])
    (lead,) = snap["agents"]
    assert lead["summarised"] >= 1 and lead["context_window"] == 1000


def test_with_no_known_window_nothing_is_summarised(windowed, wait_run, project_dir):
    client, model = windowed([*WORK, text("done")], window=None)
    _cid, snap = ran(client, wait_run, project_dir)
    assert len(model.calls) == 3 and SUMMARISED not in sent(model.calls[2])
    assert snap["agents"][0]["summarised"] == 0 and snap["agents"][0]["context_window"] is None


def test_a_window_said_of_the_model_is_used(windowed, wait_run, project_dir):
    client, model = windowed([*WORK, text("SUMMARY: x"), text("done")], window=None)
    say_window(client, 1000)
    _cid, snap = ran(client, wait_run, project_dir)
    assert len(model.calls) == 4 and SUMMARISED in sent(model.calls[3])
    assert snap["agents"][0]["context_window"] == 1000


def test_a_model_that_compacts_itself_is_left_alone(windowed, wait_run, project_dir):
    client, model = windowed([*WORK, text("done")])
    model.compacts_itself = True
    ran(client, wait_run, project_dir)
    assert len(model.calls) == 3 and SUMMARISED not in sent(model.calls[2])


def test_the_window_is_set_only_from_the_apps_own_page_and_must_make_sense(windowed):
    client, _model = windowed([])
    url, asked = "/api/model-windows", {"model_id": "qwen", "context_window": 1000}
    asked["provider_id"] = client.get("/api/providers").json()[0]["id"]

    # A number that is known says where it is from; one that is not has no source.
    deepseek = {
        "name": "D",
        "kind": "openai_compat",
        "base_url": "https://api.deepseek.com",
        "default_model": "deepseek-v4-pro",
    }
    made = client.post("/api/providers", json=deepseek).json()["id"]
    sources = {row["provider_id"]: row["source"] for row in client.get(url).json()}
    assert sources == {asked["provider_id"]: None, made: "models.dev"}

    def said():
        rows = client.get(url).json()
        return [row["said_by_you"] for row in rows if row["model_id"] == "qwen"]

    del client.headers["Origin"]
    assert client.put(url, json=asked, headers=NO_ORIGIN).status_code == 403
    client.headers["Origin"] = ORIGIN
    for wrong in (0, -5, True, "50", 1.5):
        assert client.put(url, json={**asked, "context_window": wrong}).status_code == 422
    for wrong in (0, 1, 999, 100_000_001, 9_999_999_999):  # (no model reads that: said why)
        refused = client.put(url, json={**asked, "context_window": wrong})
        assert refused.json()["detail"].endswith("type a number from 1,000 to 100,000,000.")
    assert client.put(url, json={**asked, "model_id": "two\nlines"}).status_code == 422
    assert client.put(url, json={**asked, "provider_id": "none"}).status_code == 404
    assert said() == []
    assert client.put(url, json=asked).status_code == 204 and said() == [1000]
    # (Saving the provider's models, which the Models page sends whole, keeps it.)
    saved = {"models": [{"name": "qwen", "tier": "fast"}]}
    assert client.patch(f"/api/providers/{asked['provider_id']}", json=saved).status_code == 200
    assert said() == [1000]
    assert client.put(url, json={**asked, "context_window": None}).status_code == 204
    assert said() == [None]


@pytest.mark.anyio
async def test_llama_server_says_its_window():
    def handler(request):
        if request.url.path == "/props":
            return httpx2.Response(200, json={"default_generation_settings": {"n_ctx": 80128}})
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"data": [{"id": "qwen"}]})
        assert json.loads(request.content)["stream"] is False
        return httpx2.Response(200, json={"choices": [{"message": {"content": ""}}]})

    client = OpenAICompatClient("http://model/v1", transport=httpx2.MockTransport(handler))
    assert (await client.info()).context_window == 80128

    def no_props(request):
        if request.url.path == "/props":
            return httpx2.Response(404)
        return handler(request)

    bare = OpenAICompatClient("http://model/v1", transport=httpx2.MockTransport(no_props))
    assert (await bare.info()).context_window is None  # not llama-server: unknown, not guessed
